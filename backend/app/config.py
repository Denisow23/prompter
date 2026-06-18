from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    stt_provider: str = "mock"
    tone_ws_url: str = ""
    tone_auth_token: str = ""
    tone_extra_headers: str = "{}"
    rtmp_input_url: str = "rtmp://nginx:1935/live/call"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    prompter_target_latency_ms: int = 1500
    prompter_system_prompt: str = "Ты суфлер оператора. Давай короткую практичную подсказку."
    knowledge_dir: str = "knowledge"
    suggestion_min_interval_sec: float = 1.0

settings = Settings()
