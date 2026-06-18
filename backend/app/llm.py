import httpx
from .config import settings

async def suggest(transcript: list[dict], knowledge: list[dict]) -> str:
    recent = "\n".join(f"{m['speaker']}: {m['text']}" for m in transcript[-20:])
    kb = "\n\n".join(f"Источник: {x['source']}\n{x['text']}" for x in knowledge)
    messages = [
        {"role": "system", "content": settings.prompter_system_prompt},
        {"role": "user", "content": f"Диалог:\n{recent}\n\nБаза знаний:\n{kb}\n\nСформируй подсказку оператору. Если данных мало — задай уточняющий вопрос."},
    ]
    if not settings.openai_api_key or settings.openai_api_key == "change-me":
        return "Демо-подсказка: уточните потребность клиента, подтвердите понимание и предложите следующий конкретный шаг."
    timeout = max(settings.prompter_target_latency_ms / 1000, 0.8)
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            f"{settings.openai_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": settings.openai_model, "messages": messages, "temperature": 0.2, "max_tokens": 180},
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
