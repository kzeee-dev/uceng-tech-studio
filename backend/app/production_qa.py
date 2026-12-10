"""CP-23: human-attested production QA for manually-created Muse videos."""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from sqlalchemy import text

from .database import core_database_connection

router = APIRouter(prefix="/api/production/qa", tags=["production-qa"])


class SceneReview(BaseModel):
    scene_number: int = Field(ge=1, le=30)
    narration_aligned: bool = False
    scene_order_correct: bool = False
    subtitles_accurate: bool = False
    visual_matches_brief: bool = False
    continuity_ok: bool = False
    source_rights_cleared: bool = False
    notes: str = Field(default="", max_length=3000)


class GlobalReview(BaseModel):
    audio_clear: bool = False
    voice_music_balanced: bool = False
    aspect_ratio_correct: bool = False
    branding_and_cta_checked: bool = False
    full_playback_checked: bool = False
    notes: str = Field(default="", max_length=5000)


class QAReviewCreate(BaseModel):
    plan_id: int = Field(ge=1)
    title: str = Field(min_length=3, max_length=180)
    target_platform: Literal["youtube", "facebook"]
    video_reference: str = Field(min_length=1, max_length=2000)
    duration_seconds: int | None = Field(default=None, ge=1, le=86400)
    scene_reviews: list[SceneReview] = Field(min_length=1, max_length=30)
    global_review: GlobalReview = Field(default_factory=GlobalReview)
    reviewer_attested: bool = False


def _evaluate(plan_items: list[dict], scenes: list[SceneReview], global_review: GlobalReview, attested: bool) -> dict:
    expected = sorted({int(item["scene_number"]) for item in plan_items})
    submitted = [item.scene_number for item in scenes]
    duplicate = len(submitted) != len(set(submitted))
    missing_scenes = sorted(set(expected) - set(submitted))
    extra_scenes = sorted(set(submitted) - set(expected))
    uncleared_assets = [
        int(item["id"]) for item in plan_items
        if item.get("status") != "verified"
        or not str(item.get("source_reference") or "").strip()
        or not str(item.get("license_notes") or "").strip()
        or not str(item.get("verification_notes") or "").strip()
    ]
    scene_checks = (
        "narration_aligned", "scene_order_correct", "subtitles_accurate",
        "visual_matches_brief", "continuity_ok", "source_rights_cleared",
    )
    incomplete_scenes = [
        scene.scene_number for scene in scenes
        if not all(getattr(scene, field) for field in scene_checks)
    ]
    global_checks = (
        "audio_clear", "voice_music_balanced", "aspect_ratio_correct",
        "branding_and_cta_checked", "full_playback_checked",
    )
    incomplete_global = [field for field in global_checks if not getattr(global_review, field)]
    blockers = []
    if uncleared_assets:
        blockers.append("Ada aset yang belum berstatus verified atau belum memiliki referensi, catatan lisensi, dan catatan verifikasi.")
    if duplicate or missing_scenes or extra_scenes:
        blockers.append("Daftar adegan QA harus cocok satu-per-satu dengan adegan pada rencana aset.")
    if blockers:
        status = "blocked"
    elif incomplete_scenes or incomplete_global or not attested:
        status = "needs_review"
    else:
        status = "ready"
    return {
        "status": status,
        "blockers": blockers,
        "missing_scenes": missing_scenes,
        "extra_scenes": extra_scenes,
        "duplicate_scene_numbers": duplicate,
        "incomplete_scenes": sorted(set(incomplete_scenes)),
        "incomplete_global_checks": incomplete_global,
        "human_attested": bool(attested),
        "notice": "READY berarti seluruh checklist telah ditandai oleh reviewer manusia; bukan sertifikasi otomatis atas kualitas atau kebenaran video."
        if status == "ready" else "Pemeriksaan belum lengkap. Status ini bukan penilaian otomatis terhadap kualitas visual video.",
    }


def _review_dict(row):
    result = dict(row)
    result["scene_reviews"] = json.loads(result.pop("scene_reviews_json"))
    result["global_review"] = json.loads(result.pop("global_review_json"))
    result["evaluation"] = json.loads(result.pop("evaluation_json"))
    return result


@router.post("/reviews", status_code=201)
def create_qa_review(payload: QAReviewCreate):
    with core_database_connection() as conn:
        plan = conn.execute(text("SELECT * FROM visual_asset_plans WHERE id = :plan_id"), {"plan_id": payload.plan_id}).mappings().first()
        if plan is None:
            raise HTTPException(status_code=404, detail="Rencana aset tidak ditemukan.")
        items = conn.execute(
            text("SELECT * FROM visual_asset_items WHERE plan_id = :plan_id ORDER BY scene_number, id"),
            {"plan_id": payload.plan_id},
        ).mappings().all()
        if not items:
            raise HTTPException(status_code=422, detail="Rencana aset tidak memiliki adegan untuk diperiksa.")
        item_dicts = [dict(item) for item in items]
        evaluation = _evaluate(item_dicts, payload.scene_reviews, payload.global_review, payload.reviewer_attested)
        row = conn.execute(
            text("""INSERT INTO production_qa_reviews
            (plan_id, title, target_platform, video_reference, duration_seconds,
             scene_reviews_json, global_review_json, reviewer_attested, status, evaluation_json)
            VALUES (:plan_id, :title, :target_platform, :video_reference, :duration_seconds,
                    :scene_reviews_json, :global_review_json, :reviewer_attested, :status, :evaluation_json)
            RETURNING *"""),
            {
                "plan_id": payload.plan_id, "title": payload.title.strip(),
                "target_platform": payload.target_platform, "video_reference": payload.video_reference.strip(),
                "duration_seconds": payload.duration_seconds,
                "scene_reviews_json": json.dumps([scene.model_dump() for scene in payload.scene_reviews], ensure_ascii=False),
                "global_review_json": json.dumps(payload.global_review.model_dump(), ensure_ascii=False),
                "reviewer_attested": int(payload.reviewer_attested), "status": evaluation["status"],
                "evaluation_json": json.dumps(evaluation, ensure_ascii=False),
            },
        ).mappings().one()
    result = _review_dict(row)
    result["evaluation"] = evaluation
    return result


@router.get("/reviews")
def list_qa_reviews():
    with core_database_connection() as conn:
        rows = conn.execute(
            text("""SELECT q.*, p.title AS asset_plan_title FROM production_qa_reviews q
            JOIN visual_asset_plans p ON p.id = q.plan_id ORDER BY q.id DESC LIMIT 100""")
        ).mappings().all()
    return {"items": [_review_dict(row) for row in rows]}


@router.get("/reviews/{review_id}")
def get_qa_review(review_id: int):
    with core_database_connection() as conn:
        row = conn.execute(
            text("""SELECT q.*, p.title AS asset_plan_title FROM production_qa_reviews q
            JOIN visual_asset_plans p ON p.id = q.plan_id WHERE q.id = :review_id"""),
            {"review_id": review_id},
        ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Review QA tidak ditemukan.")
    return _review_dict(row)
