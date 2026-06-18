from app.llm import _extract_json, _normalize, available_scenarios


def test_available_scenarios_contains_support():
    assert any(item["id"] == "support" for item in available_scenarios())


def test_normalize_fills_structured_suggestion():
    parsed = _extract_json('{"summary":"Клиент злится","intent":"жалоба"}')
    result = _normalize(parsed)
    assert result["summary"] == "Клиент злится"
    assert result["intent"] == "жалоба"
    assert result["next_question"]
    assert result["operator_phrase"]
