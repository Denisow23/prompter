import os
try:
    from pydantic_settings import BaseSettings
except ImportError:
    BaseSettings = object

class Settings(BaseSettings):
    stt_provider: str = "mock"
    tone_ws_url: str = ""
    tone_auth_token: str = ""
    tone_extra_headers: str = "{}"
    tone_init_message: str = ""
    rtmp_input_url: str = "rtmp://nginx:1935/live/call"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    prompter_target_latency_ms: int = 1500
    prompter_system_prompt: str = "Ты суфлер оператора. Давай короткую практичную подсказку."
    knowledge_dir: str = "knowledge"
    suggestion_min_interval_sec: float = 1.0
    log_level: str = "INFO"
    ffmpeg_log_level: str = "info"
    ffmpeg_rw_timeout_ms: int = 10000
    audio_sample_rate: int = 16000
    audio_chunk_ms: int = 100
    tone_ws_ping_interval_sec: int = 20
    tone_ws_ping_timeout_sec: int = 20
    cors_origins: str = "*"
    max_sessions: int = 20
    max_transcript_items: int = 300
    diagnostics_timeout_sec: int = 12

    if BaseSettings is object:
        def __init__(self):
            for key, value in self.__class__.__annotations__.items():
                default = getattr(self.__class__, key)
                raw = os.getenv(key.upper())
                if raw is None:
                    setattr(self, key, default)
                elif isinstance(default, int):
                    setattr(self, key, int(raw))
                elif isinstance(default, float):
                    setattr(self, key, float(raw))
                else:
                    setattr(self, key, raw)

settings = Settings()
