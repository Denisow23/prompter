from pathlib import Path
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None
try:
    from docx import Document
except ImportError:
    Document = None
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:
    TfidfVectorizer = None
    cosine_similarity = None

class KnowledgeBase:
    def __init__(self, root: str):
        self.root = Path(root)
        self.docs: list[tuple[str, str]] = []
        self.vectorizer = TfidfVectorizer(max_features=4000, ngram_range=(1, 2)) if TfidfVectorizer else None
        self.matrix = None
        self.reload()

    def _read(self, path: Path) -> str:
        if path.suffix.lower() in {".txt", ".md"}:
            return path.read_text(encoding="utf-8", errors="ignore")
        if path.suffix.lower() == ".pdf":
            if PdfReader is None:
                return ""
            return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        if path.suffix.lower() == ".docx":
            if Document is None:
                return ""
            return "\n".join(p.text for p in Document(str(path)).paragraphs)
        return ""

    def reload(self) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        self.docs = []
        for path in self.root.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".txt", ".md", ".pdf", ".docx"}:
                text = self._read(path).strip()
                for i in range(0, len(text), 1400):
                    chunk = text[i:i + 1800].strip()
                    if chunk:
                        self.docs.append((str(path.relative_to(self.root)), chunk))
        self.matrix = self.vectorizer.fit_transform([d[1] for d in self.docs]) if self.vectorizer and self.docs else None
        return len(self.docs)

    def search(self, query: str, k: int = 3) -> list[dict]:
        if not query.strip():
            return []
        if self.matrix is not None and cosine_similarity is not None:
            scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix).ravel()
            ids = scores.argsort()[::-1][:k]
            return [{"source": self.docs[i][0], "text": self.docs[i][1][:900], "score": float(scores[i])} for i in ids if scores[i] > 0]
        terms = {t.lower() for t in query.split() if len(t) > 2}
        ranked = []
        for source, text in self.docs:
            low = text.lower()
            score = sum(1 for t in terms if t in low)
            if score:
                ranked.append((score, source, text))
        ranked.sort(reverse=True)
        return [{"source": s, "text": t[:900], "score": float(score)} for score, s, t in ranked[:k]]
