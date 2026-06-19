import asyncio, json, logging, time
from typing import Awaitable, Callable
import websockets
from .config import settings

logger = logging.getLogger(__name__)

TranscriptCb = Callable[[str, bool], Awaitable[None]]

class MockStt:
    def __init__(self):
        self.queue: asyncio.Queue[str] = asyncio.Queue()
    async def push(self, text: str):
        logger.info("mock stt enqueue: chars=%s text=%r", len(text), text[:200])
        await self.queue.put(text)
    async def run(self, cb: TranscriptCb):
        logger.info("mock stt started")
        while True:
            text = await self.queue.get()
            logger.info("mock stt emit: chars=%s", len(text))
            await cb(text, True)

class ToneStt:
    async def run(self, cb: TranscriptCb):
        logger.info("tone stt starting: rtmp_input_url=%s tone_ws_url=%s", settings.rtmp_input_url, settings.tone_ws_url)
        ffmpeg = await self._start_ffmpeg()
        headers = self._tone_headers()
        logger.info("tone stt connecting: headers=%s", self._safe_header_names(headers))
        async with websockets.connect(
            settings.tone_ws_url,
            additional_headers=headers,
            ping_interval=settings.tone_ws_ping_interval_sec,
            ping_timeout=settings.tone_ws_ping_timeout_sec,
        ) as ws:
            logger.info("tone stt websocket connected")
            await self._send_init_message(ws)
            sender = asyncio.create_task(self._send_audio(ws, ffmpeg))
            receiver = asyncio.create_task(self._recv_text(ws, cb))
            stderr_reader = asyncio.create_task(self._log_ffmpeg_stderr(ffmpeg))
            done, pending = await asyncio.wait({sender, receiver, stderr_reader}, return_when=asyncio.FIRST_EXCEPTION)
            for task in pending:
                task.cancel()
            for task in done:
                task.result()

    async def _start_ffmpeg(self):
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel", settings.ffmpeg_log_level,
            "-rw_timeout", str(settings.ffmpeg_rw_timeout_ms * 1000),
            "-fflags", "nobuffer",
            "-flags", "low_delay",
            "-i", settings.rtmp_input_url,
            "-vn",
            "-ac", "1",
            "-ar", str(settings.audio_sample_rate),
            "-f", "s16le",
            "pipe:1",
        ]
        logger.info("ffmpeg command: %s", " ".join(cmd))
        ffmpeg = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        logger.info("ffmpeg started: pid=%s", ffmpeg.pid)
        return ffmpeg

    def _tone_headers(self) -> dict:
        headers = {}
        if settings.tone_auth_token:
            headers["Authorization"] = f"Bearer {settings.tone_auth_token}"
        try:
            headers.update(json.loads(settings.tone_extra_headers or "{}"))
        except json.JSONDecodeError:
            logger.exception("invalid TONE_EXTRA_HEADERS JSON; continuing without extra headers")
        return headers

    def _safe_header_names(self, headers: dict) -> list[str]:
        return sorted(headers.keys())

    async def _send_init_message(self, ws):
        if not settings.tone_init_message.strip():
            logger.info("tone stt init message skipped: TONE_INIT_MESSAGE is empty")
            return
        try:
            payload = json.loads(settings.tone_init_message)
        except json.JSONDecodeError:
            logger.exception("invalid TONE_INIT_MESSAGE JSON; init message was not sent")
            return
        await ws.send(json.dumps(payload, ensure_ascii=False))
        logger.info("tone stt init message sent: keys=%s", sorted(payload.keys()) if isinstance(payload, dict) else type(payload).__name__)

    async def _send_audio(self, ws, ffmpeg):
        assert ffmpeg.stdout
        total_bytes = 0
        chunks = 0
        last_log = time.monotonic()
        chunk_size = max(int(settings.audio_sample_rate * 2 * settings.audio_chunk_ms / 1000), 640)
        while chunk := await ffmpeg.stdout.read(chunk_size):
            if chunks == 0:
                logger.info("tone stt first audio chunk read from ffmpeg: bytes=%s", len(chunk))
            await ws.send(chunk)
            total_bytes += len(chunk)
            chunks += 1
            now = time.monotonic()
            if now - last_log >= 5:
                logger.info("tone stt audio sent: chunks=%s bytes=%s ffmpeg_returncode=%s", chunks, total_bytes, ffmpeg.returncode)
                last_log = now
            await asyncio.sleep(settings.audio_chunk_ms / 1000)
        returncode = await ffmpeg.wait()
        logger.warning("ffmpeg stdout ended: chunks=%s bytes=%s returncode=%s", chunks, total_bytes, returncode)

    async def _recv_text(self, ws, cb: TranscriptCb):
        messages = 0
        async for msg in ws:
            messages += 1
            logger.debug("tone stt raw message #%s: %r", messages, msg[:1000] if isinstance(msg, str) else f"<binary {len(msg)} bytes>")
            try:
                data = json.loads(msg) if isinstance(msg, str) else {"text": ""}
            except json.JSONDecodeError:
                logger.exception("tone stt non-json message: %r", msg[:1000])
                continue
            text = self._extract_text(data)
            is_final = bool(data.get("final", data.get("is_final", data.get("end", True))))
            logger.info("tone stt message: number=%s final=%s text_chars=%s keys=%s", messages, is_final, len(text), sorted(data.keys()))
            if not text:
                logger.info("tone stt message without text: number=%s payload=%s", messages, json.dumps(data, ensure_ascii=False)[:2000])
            if text:
                await cb(text, is_final)

    def _extract_text(self, data: dict) -> str:
        candidates = [
            data.get("text"),
            data.get("transcript"),
            data.get("utterance"),
            data.get("result", {}).get("text") if isinstance(data.get("result"), dict) else None,
            self._channel_transcript(data),
        ]
        for value in candidates:
            if isinstance(value, str) and value.strip():
                return value.strip()
        alternatives = data.get("alternatives")
        if isinstance(alternatives, list) and alternatives:
            first = alternatives[0]
            if isinstance(first, dict) and isinstance(first.get("text") or first.get("transcript"), str):
                return (first.get("text") or first.get("transcript")).strip()
        return ""

    def _channel_transcript(self, data: dict) -> str:
        channel = data.get("channel")
        if not isinstance(channel, dict):
            return ""
        alternatives = channel.get("alternatives")
        if not isinstance(alternatives, list) or not alternatives:
            return ""
        first = alternatives[0]
        if not isinstance(first, dict):
            return ""
        value = first.get("transcript") or first.get("text")
        return value.strip() if isinstance(value, str) else ""

    async def _log_ffmpeg_stderr(self, ffmpeg):
        assert ffmpeg.stderr
        while line := await ffmpeg.stderr.readline():
            logger.warning("ffmpeg: %s", line.decode(errors="replace").strip())
