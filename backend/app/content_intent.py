"""Deterministic editorial intent detection shared by script, storyboard and Muse export."""
import re

FICTION_TERMS = (
    "film drama", "naskah film", "screenplay", "skenario film", "film pendek",
    "drama fiksi", "cerita fiksi", "buat film", "bikin film", "buat cerita drama",
    "bikin cerita drama", "dialog antarkarakter", "dialog antar karakter",
)
ANALYSIS_TERMS = (
    "analisis", "analisa", "bedah", "review", "ulasan", "ringkasan",
    "rangkuman", "recap", "dokumenter", "dokumentasi", "membahas",
)
DRAMA_TERMS = ("drakor", "drama korea", "k-drama", "film korea", "serial korea")


def detect_content_mode(topic: str, script_text: str = "") -> str:
    """Return fictional_screenplay only for explicit creation intent; analysis stays documentary."""
    topic_text = " ".join((topic or "").lower().split())
    combined = " ".join((topic_text, (script_text or "").lower()))
    if any(term in topic_text for term in ANALYSIS_TERMS):
        return "documentary_analysis"
    if any(term in topic_text for term in FICTION_TERMS):
        return "fictional_screenplay"
    if any(term in topic_text for term in DRAMA_TERMS):
        if re.search(r"\\b(buatkan|buat|bikin|tulis|ciptakan|karang)\\b", topic_text) and re.search(
            r"\\b(naskah|cerita|film|drama|skenario)\\b", topic_text
        ):
            return "fictional_screenplay"
    if any(term in combined for term in ANALYSIS_TERMS):
        return "documentary_analysis"
    return "faceless_narrative"


def estimate_spoken_duration(text: str, words_per_minute: int = 135) -> int:
    """Estimate spoken duration with a modest pause allowance."""
    words = len(re.findall(r"\\b[\\w'-]+\\b", text or "", flags=re.UNICODE))
    return max(1, round(words * 60 / max(90, words_per_minute) * 1.12))
