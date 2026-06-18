import asyncio, logging, time, uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .config import settings
from .logging_config import setup_logging
from .knowledge import KnowledgeBase
from .llm import available_scenarios, suggest
from .stt import MockStt, ToneStt

setup_logging()
logger = logging.getLogger(__name__)
logger.info("backend boot: stt_provider=%s rtmp_input_url=%s knowledge_dir=%s llm_base_url=%s llm_model=%s target_latency_ms=%s", settings.stt_provider, settings.rtmp_input_url, settings.knowledge_dir, settings.openai_base_url, settings.openai_model, settings.prompter_target_latency_ms)

app = FastAPI(title="Realtime Operator Prompter")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
kb = KnowledgeBase(settings.knowledge_dir)
sessions: dict[str, "Session"] = {}

class DemoPhrase(BaseModel):
    text: str
    speaker: str = "Клиент"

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
        self.last_suggested_at = 0.0
        self.stt = MockStt() if settings.stt_provider == "mock" else ToneStt()
        self.task: asyncio.Task | None = None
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
        logger.info("session %s transcript: final=%s chars=%s text=%r", self.id, final, len(text), text[:300])
        await self.broadcast({"type": "transcript", "item": item})
        if final and time.time() - self.last_suggested_at >= settings.suggestion_min_interval_sec:
            self.last_suggested_at = time.time()
            logger.info("session %s scheduling suggestion: transcript_items=%s", self.id, len(self.transcript))
            asyncio.create_task(self.make_suggestion())
    async def make_suggestion(self):
        started = time.perf_counter()
        query = " ".join(x["text"] for x in self.transcript[-6:])
        refs = kb.search(query)
        logger.info("session %s suggestion start: query_chars=%s refs=%s", self.id, len(query), len(refs))
        try:
            suggestion = await suggest(self.transcript, refs, self.scenario)
        except Exception as exc:
            logger.exception("session %s suggestion failed", self.id)
            suggestion = {"summary": self.summary, "next_question": "Уточните ключевую деталь запроса клиента.", "operator_phrase": "Сейчас проверю информацию и подскажу следующий шаг.", "operator_tip": f"LLM недоступна: {exc}. Проверьте OPENAI_BASE_URL/API_KEY.", "intent": self.intent, "emotion": self.emotion, "risk": "средний"}
        self.summary = suggestion["summary"]
        self.intent = suggestion["intent"]
        self.emotion = suggestion["emotion"]
        self.risk = suggestion["risk"]
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info("session %s suggestion ready: elapsed_ms=%s intent=%s emotion=%s risk=%s", self.id, elapsed_ms, self.intent, self.emotion, self.risk)
        await self.broadcast({"type": "suggestion", "suggestion": suggestion, "knowledge": refs, "ts": time.time()})
    def start(self):
        if not self.task or self.task.done():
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

    async def stop(self):
        if self.task:
            logger.info("session %s stopping STT task", self.id)
            self.task.cancel()

@app.get("/api/scenarios")
async def scenarios():
    logger.info("api scenarios requested")
    return {"scenarios": available_scenarios()}

@app.post("/api/sessions")
async def start_session(body: StartSession):
    logger.info("api start_session requested: scenario=%s", body.scenario)
    s = Session(body.scenario); sessions[s.id] = s; s.start()
    return {"session_id": s.id, "stt_provider": settings.stt_provider, "scenario": s.scenario}

@app.post("/api/sessions/{sid}/demo-phrase")
async def demo_phrase(sid: str, body: DemoPhrase):
    logger.info("api demo_phrase: session=%s chars=%s speaker=%s", sid, len(body.text), body.speaker)
    await sessions[sid].on_text(body.text, True)
    return {"ok": True}

@app.post("/api/knowledge/reload")
async def reload_kb():
    chunks = kb.reload()
    logger.info("api knowledge reload: chunks=%s", chunks)
    return {"chunks": chunks}

@app.websocket("/ws/{sid}")
async def ws_endpoint(ws: WebSocket, sid: str):
    await ws.accept()
    s = sessions[sid]
    s.clients.add(ws)
    logger.info("websocket connected: session=%s clients=%s", sid, len(s.clients))
    await ws.send_json({"type": "state", "transcript": s.transcript, "summary": s.summary, "intent": s.intent, "emotion": s.emotion, "risk": s.risk})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        s.clients.discard(ws)
        logger.info("websocket disconnected: session=%s clients=%s", sid, len(s.clients))
