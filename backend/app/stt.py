import asyncio, json, os, time
from typing import Awaitable, Callable
import websockets
from .config import settings

TranscriptCb = Callable[[str, bool], Awaitable[None]]

class MockStt:
    def __init__(self):
        self.queue: asyncio.Queue[str] = asyncio.Queue()
    async def push(self, text: str):
        await self.queue.put(text)
    async def run(self, cb: TranscriptCb):
        while True:
            await cb(await self.queue.get(), True)

class ToneStt:
    async def run(self, cb: TranscriptCb):
        ffmpeg = await asyncio.create_subprocess_exec(
            "ffmpeg", "-loglevel", "error", "-i", settings.rtmp_input_url,
            "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1",
            stdout=asyncio.subprocess.PIPE,
        )
        headers = {}
        if settings.tone_auth_token:
            headers["Authorization"] = f"Bearer {settings.tone_auth_token}"
        try:
            headers.update(json.loads(settings.tone_extra_headers or "{}"))
        except json.JSONDecodeError:
            pass
        async with websockets.connect(settings.tone_ws_url, additional_headers=headers) as ws:
            sender = asyncio.create_task(self._send_audio(ws, ffmpeg))
            receiver = asyncio.create_task(self._recv_text(ws, cb))
            done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_EXCEPTION)
            for task in pending:
                task.cancel()
            for task in done:
                task.result()

    async def _send_audio(self, ws, ffmpeg):
        assert ffmpeg.stdout
        while chunk := await ffmpeg.stdout.read(3200):
            await ws.send(chunk)
            await asyncio.sleep(0.02)

    async def _recv_text(self, ws, cb: TranscriptCb):
        async for msg in ws:
            data = json.loads(msg) if isinstance(msg, str) else {"text": ""}
            text = data.get("text") or data.get("transcript") or data.get("result", {}).get("text") or ""
            is_final = bool(data.get("final", data.get("is_final", True)))
            if text:
                await cb(text, is_final)
