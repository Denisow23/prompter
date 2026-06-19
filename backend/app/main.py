import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .config import settings
from .knowledge import KnowledgeBase
from .llm import available_scenarios, suggest
from .logging_config import setup_logging
from .stt import MockStt, ToneStt

setup_logging()
logger = logging.getLogger(__name__)


def _cors_origins() -> list[str]:
    if settings.cors_origins.strip() == "*":
        return ["*"]
    return [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]


async def run_probe_command(cmd: list[str], timeout: int | None = None) -> dict:
    timeout = timeout or settings.diagnostics_timeout_sec
    started = time.perf_counter()
    logger.info("diagnostic command start: %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        timed_out = False
    except asyncio.TimeoutError:
        proc.kill()
        stdout, stderr = await proc.communicate()
        timed_out = True
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "diagnostic command done: returncode=%s timed_out=%s elapsed_ms=%s",
        proc.returncode,
        timed_out,
        elapsed_ms,
    )
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "elapsed_ms": elapsed_ms,
        "stdout": stdout.decode(errors="replace")[-6000:],
        "stderr": stderr.decode(errors="replace")[-6000:],
    }


class DemoPhrase(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    speaker: str = Field(default="Клиент", max_length=80)


class StartSession(BaseModel):
    scenario: str = "support"


class Session:
    def __init__(self, scenario: str = "support"):
        self.id = str(uuid.uuid4())
        self.clients: set[WebSocket] = set()
        self.transcript: list[dict] = []
        self.scenario = scenario
        self.summary = "Звонок только начался."
        self.intent = "ожидание"
        self.emotion = "нейтрально"
        self.risk = "низкий"
        self.created_at = time.time()
        self.last_suggested_at = 0.0
        self.stt = MockStt() if settings.stt_provider == "mock" else ToneStt()
        self.task: asyncio.Task | None = None
        self.suggestion_task: asyncio.Task | None = None
        logger.info("session created: id=%s scenario=%s stt_provider=%s", self.id, self.scenario, settings.stt_provider)

    async def broadcast(self, event: dict):
        logger.debug("session %s broadcast: type=%s clients=%s", self.id, event.get("type"), len(self.clients))
        for ws in list(self.clients):
            try:
                await ws.send_json(event)
            except Exception as exc:
                logger.warning("session %s websocket send failed: %s", self.id, exc)
                self.clients.discard(ws)

    async def on_text(self, text: str, final: bool):
        item = {"speaker": "Клиент", "text": text, "final": final, "ts": time.time()}
        self.transcript.append(item)
        if len(self.transcript) > settings.max_transcript_items:
            self.transcript = self.transcript[-settings.max_transcript_items :]
        logger.info("session %s transcript: final=%s chars=%s", self.id, final, len(text))
        await self.broadcast({"type": "transcript", "item": item})
        if final and time.time() - self.last_suggested_at >= settings.suggestion_min_interval_sec:
            self.last_suggested_at = time.time()
            self.schedule_suggestion()

    def schedule_suggestion(self):
        if self.suggestion_task and not self.suggestion_task.done():
            logger.info("session %s suggestion skipped: previous request is still running", self.id)
            return
        logger.info("session %s scheduling suggestion: transcript_items=%s", self.id, len(self.transcript))
        self.suggestion_task = asyncio.create_task(self.make_suggestion())
        self.suggestion_task.add_done_callback(self._log_suggestion_done)

    async def make_suggestion(self):
        started = time.perf_counter()
        query = " ".join(x["text"] for x in self.transcript[-6:])
        refs = kb.search(query)
        logger.info("session %s suggestion start: query_chars=%s refs=%s", self.id, len(query), len(refs))
        try:
            suggestion = await suggest(self.transcript, refs, self.scenario)
        except Exception as exc:
            logger.exception("session %s suggestion failed", self.id)
            suggestion = {
                "summary": self.summary,
                "next_question": "Уточните ключевую деталь запроса клиента.",
                "operator_phrase": "Сейчас проверю информацию и подскажу следующий шаг.",
                "operator_tip": f"LLM недоступна: {exc}. Проверьте OPENAI_BASE_URL/API_KEY.",
                "intent": self.intent,
                "emotion": self.emotion,
                "risk": "средний",
            }
        self.summary = suggestion["summary"]
        self.intent = suggestion["intent"]
        self.emotion = suggestion["emotion"]
        self.risk = suggestion["risk"]
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "session %s suggestion ready: elapsed_ms=%s intent=%s emotion=%s risk=%s",
            self.id,
            elapsed_ms,
            self.intent,
            self.emotion,
            self.risk,
        )
        await self.broadcast({"type": "suggestion", "suggestion": suggestion, "knowledge": refs, "ts": time.time()})

    def start(self):
        if self.task and not self.task.done():
            logger.info("session %s STT task already running", self.id)
            return
        logger.info("session %s starting STT task", self.id)
        self.task = asyncio.create_task(self.stt.run(self.on_text))
        self.task.add_done_callback(self._log_task_done)

    def _log_task_done(self, task: asyncio.Task):
        if task.cancelled():
            logger.info("session %s STT task cancelled", self.id)
            return
        exc = task.exception()
        if exc:
            logger.exception("session %s STT task crashed", self.id, exc_info=exc)
        else:
            logger.warning("session %s STT task finished without error", self.id)

    def _log_suggestion_done(self, task: asyncio.Task):
        if task.cancelled():
            logger.info("session %s suggestion task cancelled", self.id)
            return
        exc = task.exception()
        if exc:
            logger.exception("session %s suggestion task crashed", self.id, exc_info=exc)

    async def stop(self):
        logger.info("session %s stopping", self.id)
        for task in (self.task, self.suggestion_task):
            if task and not task.done():
                task.cancel()
        await self.broadcast({"type": "session_stopped", "session_id": self.id})

    def public_state(self):
        return {
            "session_id": self.id,
            "scenario": self.scenario,
            "clients": len(self.clients),
            "transcript_items": len(self.transcript),
            "summary": self.summary,
            "intent": self.intent,
            "emotion": self.emotion,
            "risk": self.risk,
            "created_at": self.created_at,
            "stt_running": bool(self.task and not self.task.done()),
            "suggestion_running": bool(self.suggestion_task and not self.suggestion_task.done()),
        }


kb = KnowledgeBase(settings.knowledge_dir)
sessions: dict[str, Session] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "backend boot: stt_provider=%s rtmp_input_url=%s knowledge_dir=%s llm_base_url=%s llm_model=%s target_latency_ms=%s",
        settings.stt_provider,
        settings.rtmp_input_url,
        settings.knowledge_dir,
        settings.openai_base_url,
        settings.openai_model,
        settings.prompter_target_latency_ms,
    )
    yield
    logger.info("backend shutdown: stopping sessions=%s", len(sessions))
    await asyncio.gather(*(session.stop() for session in sessions.values()), return_exceptions=True)


app = FastAPI(title="Realtime Operator Prompter", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_session(sid: str) -> Session:
    session = sessions.get(sid)
    if not session:
        raise HTTPException(status_code=404, detail="session not found")
    return session


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "stt_provider": settings.stt_provider,
        "rtmp_input_url": settings.rtmp_input_url,
        "sessions": [s.public_state() for s in sessions.values()],
    }


@app.get("/api/diagnostics/rtmp")
async def diagnose_rtmp():
    timeout_us = str(settings.ffmpeg_rw_timeout_ms * 1000)
    ffprobe_cmd = [
        "ffprobe",
        "-hide_banner",
        "-loglevel",
        "info",
        "-rw_timeout",
        timeout_us,
        "-show_streams",
        settings.rtmp_input_url,
    ]
    ffmpeg_cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "info",
        "-rw_timeout",
        timeout_us,
        "-i",
        settings.rtmp_input_url,
        "-vn",
        "-t",
        "3",
        "-f",
        "null",
        "-",
    ]
    return {
        "rtmp_input_url": settings.rtmp_input_url,
        "ffprobe": await run_probe_command(ffprobe_cmd),
        "audio_read": await run_probe_command(ffmpeg_cmd),
    }


@app.get("/api/sessions")
async def list_sessions():
    return {"sessions": [s.public_state() for s in sessions.values()]}


@app.get("/api/scenarios")
async def scenarios():
    logger.info("api scenarios requested")
    return {"scenarios": available_scenarios()}


@app.post("/api/sessions")
async def start_session(body: StartSession):
    if body.scenario not in {item["id"] for item in available_scenarios()}:
        raise HTTPException(status_code=400, detail="unknown scenario")
    if len(sessions) >= settings.max_sessions:
        raise HTTPException(status_code=429, detail="too many active sessions")
    logger.info("api start_session requested: scenario=%s", body.scenario)
    session = Session(body.scenario)
    sessions[session.id] = session
    session.start()
    return {"session_id": session.id, "stt_provider": settings.stt_provider, "scenario": session.scenario}


@app.post("/api/sessions/{sid}/stop")
async def stop_session(sid: str):
    session = get_session(sid)
    await session.stop()
    sessions.pop(sid, None)
    return {"ok": True}


@app.post("/api/sessions/{sid}/demo-phrase")
async def demo_phrase(sid: str, body: DemoPhrase):
    session = get_session(sid)
    logger.info("api demo_phrase: session=%s chars=%s speaker=%s", sid, len(body.text), body.speaker)
    await session.on_text(body.text, True)
    return {"ok": True}


@app.post("/api/knowledge/reload")
async def reload_kb():
    chunks = kb.reload()
    logger.info("api knowledge reload: chunks=%s", chunks)
    return {"chunks": chunks}


@app.websocket("/ws/{sid}")
async def ws_endpoint(ws: WebSocket, sid: str):
    await ws.accept()
    session = sessions.get(sid)
    if not session:
        await ws.close(code=1008)
        return
    session.clients.add(ws)
    logger.info("websocket connected: session=%s clients=%s", sid, len(session.clients))
    await ws.send_json(
        {
            "type": "state",
            "transcript": session.transcript,
            "summary": session.summary,
            "intent": session.intent,
            "emotion": session.emotion,
            "risk": session.risk,
        }
    )
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        session.clients.discard(ws)
        logger.info("websocket disconnected: session=%s clients=%s", sid, len(session.clients))
