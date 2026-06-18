import json
import logging
import re
import time
from typing import Any
from .config import settings

logger = logging.getLogger(__name__)

SCENARIOS: dict[str, dict[str, str]] = {
    "support": {"title": "Техподдержка", "focus": "диагностируй проблему, уточняй симптомы и предлагай безопасный следующий шаг"},
    "sales": {"title": "Продажа", "focus": "выявляй потребность, ценность, возражения и помогай двигаться к следующему шагу"},
    "complaint": {"title": "Жалоба/возврат", "focus": "сними напряжение, признай проблему, уточни детали и предложи компенсационный или процессный шаг"},
    "retention": {"title": "Удержание", "focus": "найди риск ухода, подчеркни ценность, предложи альтернативу или эскалацию"},
    "lead": {"title": "Квалификация лида", "focus": "уточняй бюджет, сроки, полномочия, боль и критерии успеха"},
    "onboarding": {"title": "Онбординг", "focus": "веди клиента пошагово, проверяй понимание и фиксируй блокеры"},
}

DEFAULT_SUGGESTION = {
    "summary": "Клиент описывает ситуацию; данных пока мало для точного решения.",
    "next_question": "Правильно ли я понимаю основную задачу? Уточните, пожалуйста, что для вас сейчас самое важное.",
    "operator_phrase": "Понимаю вас. Давайте быстро уточним детали и выберем следующий конкретный шаг.",
    "operator_tip": "Подтвердите понимание, задайте один уточняющий вопрос и зафиксируйте следующий шаг.",
    "intent": "уточнение",
    "emotion": "нейтрально",
    "risk": "низкий",
}


def available_scenarios() -> list[dict[str, str]]:
    return [{"id": key, **value} for key, value in SCENARIOS.items()]


def _extract_json(text: str) -> dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    data = DEFAULT_SUGGESTION.copy()
    data["operator_tip"] = text.strip() or data["operator_tip"]
    return data


def _normalize(data: dict[str, Any]) -> dict[str, str]:
    result = DEFAULT_SUGGESTION.copy()
    for key in result:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()
    return result


async def suggest(transcript: list[dict], knowledge: list[dict], scenario: str = "support") -> dict[str, str]:
    scenario_data = SCENARIOS.get(scenario, SCENARIOS["support"])
    recent = "\n".join(f"{m['speaker']}: {m['text']}" for m in transcript[-20:])
    kb = "\n\n".join(f"Источник: {x['source']}\n{x['text']}" for x in knowledge)
    system = (
        f"{settings.prompter_system_prompt}\n"
        f"Сценарий: {scenario_data['title']}. Фокус: {scenario_data['focus']}.\n"
        "Отвечай строго JSON без markdown с полями: summary, next_question, operator_phrase, "
        "operator_tip, intent, emotion, risk. Все поля — короткие строки на русском."
    )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Диалог:\n{recent}\n\nБаза знаний:\n{kb}\n\nСформируй realtime-подсказку оператору."},
    ]
    if not settings.openai_api_key or settings.openai_api_key == "change-me":
        logger.warning("llm skipped: OPENAI_API_KEY is empty or change-me; returning demo suggestion")
        demo = DEFAULT_SUGGESTION.copy()
        demo["summary"] = f"Демо-режим: сценарий «{scenario_data['title']}», последние реплики учтены."
        demo["intent"] = "демо / уточнение"
        return demo
    timeout = max(settings.prompter_target_latency_ms / 1000, 0.8)
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    logger.info("llm request: url=%s model=%s timeout=%s transcript_items=%s knowledge_items=%s scenario=%s", url, settings.openai_model, timeout, len(transcript), len(knowledge), scenario)
    started = time.perf_counter()
    import httpx
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": settings.openai_model, "messages": messages, "temperature": 0.2, "max_tokens": 260},
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info("llm response: status=%s elapsed_ms=%s", r.status_code, elapsed_ms)
        if r.status_code >= 400:
            logger.error("llm error body: %s", r.text[:2000])
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        logger.debug("llm raw content: %s", content[:2000])
        return _normalize(_extract_json(content))
