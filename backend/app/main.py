import asyncio, time, uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .config import settings
from .knowledge import KnowledgeBase
from .llm import suggest
from .stt import MockStt, ToneStt

app = FastAPI(title="Realtime Operator Prompter")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
kb = KnowledgeBase(settings.knowledge_dir)
sessions: dict[str, "Session"] = {}

class DemoPhrase(BaseModel):
    text: str
    speaker: str = "Клиент"

class Session:
    def __init__(self):
        self.id = str(uuid.uuid4())
        self.clients: set[WebSocket] = set()
        self.transcript: list[dict] = []
        self.last_suggested_at = 0.0
        self.stt = MockStt() if settings.stt_provider == "mock" else ToneStt()
        self.task: asyncio.Task | None = None
    async def broadcast(self, event: dict):
        for ws in list(self.clients):
            try:
                await ws.send_json(event)
            except Exception:
                self.clients.discard(ws)
    async def on_text(self, text: str, final: bool):
        item = {"speaker": "Клиент", "text": text, "final": final, "ts": time.time()}
        self.transcript.append(item)
        await self.broadcast({"type": "transcript", "item": item})
        if final and time.time() - self.last_suggested_at >= settings.suggestion_min_interval_sec:
            self.last_suggested_at = time.time()
            asyncio.create_task(self.make_suggestion())
    async def make_suggestion(self):
        query = " ".join(x["text"] for x in self.transcript[-6:])
        refs = kb.search(query)
        try:
            text = await suggest(self.transcript, refs)
        except Exception as exc:
            text = f"LLM недоступна: {exc}. Проверьте OPENAI_BASE_URL/API_KEY."
        await self.broadcast({"type": "suggestion", "text": text, "knowledge": refs, "ts": time.time()})
    def start(self):
        if not self.task or self.task.done():
            self.task = asyncio.create_task(self.stt.run(self.on_text))
    async def stop(self):
        if self.task:
            self.task.cancel()

@app.post("/api/sessions")
async def start_session():
    s = Session(); sessions[s.id] = s; s.start()
    return {"session_id": s.id, "stt_provider": settings.stt_provider}

@app.post("/api/sessions/{sid}/demo-phrase")
async def demo_phrase(sid: str, body: DemoPhrase):
    await sessions[sid].on_text(body.text, True)
    return {"ok": True}

@app.post("/api/knowledge/reload")
async def reload_kb():
    return {"chunks": kb.reload()}

@app.websocket("/ws/{sid}")
async def ws_endpoint(ws: WebSocket, sid: str):
    await ws.accept()
    s = sessions[sid]
    s.clients.add(ws)
    await ws.send_json({"type": "state", "transcript": s.transcript})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        s.clients.discard(ws)
