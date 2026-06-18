from app.knowledge import KnowledgeBase

def test_knowledge_search(tmp_path):
    (tmp_path / "faq.md").write_text("Возврат товара возможен в течение 14 дней.", encoding="utf-8")
    kb = KnowledgeBase(str(tmp_path))
    res = kb.search("как оформить возврат товара")
    assert res and res[0]["source"] == "faq.md"
