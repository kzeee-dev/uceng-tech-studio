"""Deterministic, explainable topic-to-style recommendations (no AI/API call)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(tags=["style-recommendations"])
CATALOG = Path(__file__).resolve().parent / "style_catalog"

# Rules are intentionally explicit and inspectable. They suggest, never override locks.
DOMAIN_RULES = {
    "programming": {
        "keywords": ["coding", "code", "program", "programming", "python", "javascript", "typescript", "kotlin", "java", "bug", "debug", "api", "database", "algoritma", "pemrograman", "kode", "coding", "terminal", "linux", "git", "github"],
        "narrative": ["narrative.programming_tutorial", "narrative.code_walkthrough", "narrative.developer_deep_dive"],
        "visual": ["visual.code_tutorial", "visual.screen_tutorial", "visual.minimalist"],
        "reason": "Topik mengandung istilah implementasi atau pemrograman; langkah yang dapat diuji dan tampilan software lebih membantu daripada visual dekoratif."
    },
    "ai_technology": {
        "keywords": ["ai", "artificial intelligence", "kecerdasan buatan", "machine learning", "llm", "gemini", "chatgpt", "model bahasa", "robot", "neural", "otomatisasi", "teknologi", "android", "aplikasi", "smartphone", "gadget"],
        "narrative": ["narrative.ai_explainer", "narrative.tech_documentary", "narrative.future_tech"],
        "visual": ["visual.ai_tech_cinematic", "visual.viral_tech", "visual.futuristic_hud"],
        "reason": "Topik teknologi/AI cocok dijelaskan bertahap dengan contoh konkret, lalu divisualkan melalui antarmuka dan konsep teknologi."
    },
    "investigation": {
        "keywords": ["benarkah", "fakta", "mitos", "scam", "penipuan", "keamanan", "security", "privasi", "hack", "kebocoran", "investigasi", "uji", "menguji", "review", "perbandingan", "klaim"],
        "narrative": ["narrative.tech_investigation", "narrative.tech_myth", "narrative.fact_check"],
        "visual": ["visual.dark_investigation", "visual.newsroom", "visual.minimalist"],
        "reason": "Topik berisi klaim atau risiko perlu struktur pemeriksaan bukti, metode, batasan, dan kesimpulan yang proporsional."
    },
    "film_drama": {
        "keywords": ["drakor", "k-drama", "korean drama", "drama korea", "film", "movie", "serial", "series", "sinetron", "romansa", "romantis", "romance", "melodrama", "karakter", "tokoh fiksi", "adegan", "alur cerita"],
        "narrative": ["narrative.cinematic", "narrative.character_arc", "narrative.emotional"],
        "visual": ["visual.cinematic_film", "visual.warm_emotional", "visual.mystery_noir"],
        "reason": "Topik film atau drama fiksi membutuhkan penceritaan sinematik, fokus karakter, blocking adegan, kontinuitas kostum/lokasi, dan komposisi layar lebar; bukan infografik teknologi."
    },
    "horror_fiction": {
        "keywords": ["horor", "horror", "cerita hantu", "rumah angker", "misteri gaib", "supranatural", "thriller", "suspense"],
        "narrative": ["narrative.horror", "narrative.suspense", "narrative.slow_burn"],
        "visual": ["visual.mystery_noir", "visual.cinematic_film", "visual.dark_investigation"],
        "reason": "Cerita horor dan thriller membutuhkan atmosfer, ketegangan bertahap, pencahayaan terarah, dan komposisi sinematik."
    },
    "culinary": {
        "keywords": ["kuliner", "masakan", "resep", "memasak", "makanan", "minuman", "chef", "restoran", "street food", "bahan makanan"],
        "narrative": ["narrative.cinematic", "narrative.conversational", "narrative.step_by_step"],
        "visual": ["visual.warm_emotional", "visual.minimalist", "visual.newsroom"],
        "reason": "Konten kuliner lebih kuat dengan close-up bahan dan proses, detail tekstur, urutan memasak, serta pencahayaan yang menggugah selera."
    },
    "documentary_history": {
        "keywords": ["sejarah", "sejarahnya", "dulu", "masa lalu", "penemuan", "penemu", "evolusi", "asal usul", "perjalanan", "biografi", "dokumenter"],
        "narrative": ["narrative.historical_documentary", "narrative.tech_documentary", "narrative.classic_documentary"],
        "visual": ["visual.historical_archive", "visual.retro_vintage", "visual.minimalist"],
        "reason": "Topik sejarah lebih kuat dengan kronologi, konteks, sebab-akibat, dan visual arsip yang sesuai periode."
    },
    "science": {
        "keywords": ["sains", "ilmiah", "fisika", "kimia", "biologi", "eksperimen", "riset", "penelitian", "ruang angkasa", "planet", "sistem tubuh"],
        "narrative": ["narrative.scientific_documentary", "narrative.eli5", "narrative.experiment"],
        "visual": ["visual.science_infographic", "visual.ai_tech_cinematic", "visual.minimalist"],
        "reason": "Materi sains membutuhkan penjelasan sebab-akibat, analogi yang akurat, dan diagram/visualisasi yang mudah dibaca."
    },
    "business": {
        "keywords": ["bisnis", "usaha", "startup", "ekonomi", "keuangan", "investasi", "pasar", "saham", "harga", "perusahaan", "marketing", "pemasaran"],
        "narrative": ["narrative.case_analysis", "narrative.business_doc", "narrative.financial"],
        "visual": ["visual.business_premium", "visual.newsroom", "visual.minimalist"],
        "reason": "Topik bisnis perlu studi kasus, konteks angka yang bersumber, dan visual data yang bersih."
    },
}
FORMAT_HINTS = {
    "youtube_short": "Format pendek: utamakan satu gagasan utama, hook yang relevan, dan perpindahan informasi yang ringkas.",
    "facebook_reel": "Reels: gunakan konteks yang cepat dipahami tanpa mengorbankan akurasi atau keterbacaan.",
    "youtube_long": "Video panjang: beri ruang untuk konteks, contoh, pembuktian, dan transisi antarbab."
}


def _catalog(filename: str, key: str) -> dict[str, dict]:
    data = json.loads((CATALOG / filename).read_text(encoding="utf-8"))
    return {item["id"]: item for item in data[key]}


class StyleRecommendationRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    audience: str = Field(default="penonton Indonesia", min_length=3, max_length=200)
    content_format: Literal["youtube_short", "facebook_reel", "youtube_long"] = "youtube_short"
    intent: Literal["explain", "tutorial", "investigate", "story", "screenplay"] = "explain"
    limit: int = Field(default=3, ge=1, le=5)


@router.post("/api/styles/recommend")
def recommend_styles(payload: StyleRecommendationRequest):
    topic = re.sub(r"\s+", " ", payload.topic.lower()).strip()
    narratives = _catalog("narrative_styles.id.json", "styles")
    visuals = _catalog("visual_profiles.id.json", "profiles")
    scored = []
    for domain, rule in DOMAIN_RULES.items():
        hits = [word for word in rule["keywords"] if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", topic)]
        if hits:
            scored.append((len(hits), domain, hits, rule))
    if scored:
        scored.sort(key=lambda row: (-row[0], row[1]))
        selected = scored[:2]
    else:
        rule = DOMAIN_RULES["general"] if "general" in DOMAIN_RULES else DOMAIN_RULES["ai_technology"]
        selected = [(0, "general", [], {
            **rule,
            "narrative": ["narrative.classic_documentary", "narrative.parallel_story", "narrative.eli5"],
            "visual": ["visual.minimalist", "visual.minimalist", "visual.newsroom"],
            "reason": "Tidak ada kata kunci domain yang kuat; rekomendasi memakai pendekatan kreatif umum yang netral dan mudah disesuaikan."
        })]
    recommendations = []
    seen = set()
    for score, domain, hits, rule in selected:
        narrative_ids = list(rule["narrative"])
        preferred = None
        if payload.intent == "tutorial" and domain == "programming":
            preferred = "narrative.programming_tutorial"
        elif payload.intent == "investigate" and domain == "investigation":
            preferred = "narrative.tech_investigation"
        elif payload.intent == "story" and domain == "documentary_history":
            preferred = "narrative.historical_documentary"
        elif payload.intent in {"story", "screenplay"} and domain == "film_drama":
            preferred = "narrative.cinematic"
        if preferred in narrative_ids:
            narrative_ids.remove(preferred)
            narrative_ids.insert(0, preferred)
        for index, narrative_id in enumerate(narrative_ids):
            if narrative_id in seen or narrative_id not in narratives:
                continue
            visual_id = rule["visual"][min(index, len(rule["visual"]) - 1)]
            if visual_id not in visuals:
                continue
            seen.add(narrative_id)
            recommendations.append({
                "narrative_style": {"id": narrative_id, "name": narratives[narrative_id]["name"], "category": narratives[narrative_id]["category"]},
                "visual_profile": {"id": visual_id, "name": visuals[visual_id]["name"], "aspect_ratio": visuals[visual_id]["canvas"]["aspect_ratio"]},
                "domain": domain,
                "matched_terms": hits,
                "reason": rule["reason"],
                "format_guidance": FORMAT_HINTS[payload.content_format],
                "audience_fit": f"Gunakan istilah dan contoh yang akrab bagi {payload.audience.strip()}.",
                "rank": len(recommendations) + 1,
            })
            if len(recommendations) >= payload.limit:
                break
        if len(recommendations) >= payload.limit:
            break
    return {
        "engine": "deterministic-rules-v1",
        "topic": payload.topic.strip(),
        "content_format": payload.content_format,
        "intent": payload.intent,
        "recommendations": recommendations,
        "selection_policy": "Saran tidak mengubah pilihan pengguna atau field identitas kanal yang dikunci.",
        "limitations": ["Rekomendasi berbasis kata kunci dan aturan transparan, bukan analisis semantik mendalam.", "Tinjau kecocokan manual; rekomendasi tidak menjamin performa atau viralitas.", "Kunci identitas kanal tetap harus diterapkan saat menyusun production pack."],
    }
