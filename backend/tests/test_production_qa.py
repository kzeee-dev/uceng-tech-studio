import pytest
from fastapi import HTTPException

from app.config import settings
from app.database import database_connection, initialize_database
from app.production_qa import (
    GlobalReview, QAReviewCreate, SceneReview, create_qa_review,
    get_qa_review, list_qa_reviews,
)
from app.style_engine import VisualAssetItemInput, VisualAssetPlanSaveRequest, save_visual_asset_plan


def _make_plan():
    return save_visual_asset_plan(VisualAssetPlanSaveRequest(
        title="Video AI Android",
        topic="Tutorial AI di Android",
        content_format="youtube_short",
        assets=[
            VisualAssetItemInput(
                asset_id="scene-1", scene_number=1, asset_type="screen_recording",
                priority="high", reason="UI asli", subject_brief="Rekam aplikasi",
                generation_or_capture_prompt="Rekam alur aplikasi nyata",
                continuity_group="phone-ui", continuity_requirements="Gunakan versi aplikasi sama",
                verification_requirements="Cek versi dan alur",
            ),
            VisualAssetItemInput(
                asset_id="scene-2", scene_number=2, asset_type="b_roll",
                priority="medium", reason="Konteks", subject_brief="Visual pendukung",
                generation_or_capture_prompt="Gunakan footage berlisensi",
                continuity_group="phone-ui", continuity_requirements="Jaga palet",
                verification_requirements="Cek lisensi dan konteks",
            ),
        ],
    ))


def _complete_scenes():
    return [
        SceneReview(
            scene_number=n, narration_aligned=True, scene_order_correct=True,
            subtitles_accurate=True, visual_matches_brief=True, continuity_ok=True,
            source_rights_cleared=True,
        ) for n in (1, 2)
    ]


def _complete_global():
    return GlobalReview(
        audio_clear=True, voice_music_balanced=True, aspect_ratio_correct=True,
        branding_and_cta_checked=True, full_playback_checked=True,
    )


def _verify_assets(plan_id):
    with database_connection() as conn:
        conn.execute(
            """UPDATE visual_asset_items SET status='verified',
            source_reference='local://asset-reviewed', license_notes='Hak penggunaan diperiksa',
            verification_notes='Sumber, isi, dan hak penggunaan diperiksa'
            WHERE plan_id=?""", (plan_id,)
        )


def test_cp23_blocks_review_when_assets_are_not_verified(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "qa-blocked.sqlite3"))
    initialize_database()
    plan = _make_plan()
    result = create_qa_review(QAReviewCreate(
        plan_id=plan["plan"]["id"], title="Review video AI", target_platform="youtube",
        video_reference="Muse export final.mp4", scene_reviews=_complete_scenes(),
        global_review=_complete_global(), reviewer_attested=True,
    ))
    assert result["status"] == "blocked"
    assert result["evaluation"]["blockers"]
    assert "belum" in result["evaluation"]["blockers"][0]


def test_cp23_needs_review_until_human_checks_are_complete(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "qa-review.sqlite3"))
    initialize_database()
    plan = _make_plan()
    _verify_assets(plan["plan"]["id"])
    result = create_qa_review(QAReviewCreate(
        plan_id=plan["plan"]["id"], title="Review video AI", target_platform="facebook",
        video_reference="Muse export final.mp4", scene_reviews=_complete_scenes(),
        global_review=GlobalReview(), reviewer_attested=False,
    ))
    assert result["status"] == "needs_review"
    assert len(result["evaluation"]["incomplete_global_checks"]) == 5
    assert result["evaluation"]["human_attested"] is False


def test_cp23_ready_requires_all_scene_global_checks_and_attestation(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "qa-ready.sqlite3"))
    initialize_database()
    plan = _make_plan()
    _verify_assets(plan["plan"]["id"])
    result = create_qa_review(QAReviewCreate(
        plan_id=plan["plan"]["id"], title="Review video AI", target_platform="youtube",
        video_reference="Muse export final.mp4", duration_seconds=58,
        scene_reviews=_complete_scenes(), global_review=_complete_global(),
        reviewer_attested=True,
    ))
    assert result["status"] == "ready"
    assert "bukan sertifikasi otomatis" in result["evaluation"]["notice"]
    assert get_qa_review(result["id"])["status"] == "ready"
    assert list_qa_reviews()["items"][0]["id"] == result["id"]


def test_cp23_rejects_scene_set_that_does_not_match_asset_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "qa-scenes.sqlite3"))
    initialize_database()
    plan = _make_plan()
    _verify_assets(plan["plan"]["id"])
    result = create_qa_review(QAReviewCreate(
        plan_id=plan["plan"]["id"], title="Review video AI", target_platform="youtube",
        video_reference="Muse export final.mp4",
        scene_reviews=[_complete_scenes()[0]], global_review=_complete_global(),
        reviewer_attested=True,
    ))
    assert result["status"] == "blocked"
    assert result["evaluation"]["missing_scenes"] == [2]


def test_cp23_unknown_review_returns_404(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "qa-missing.sqlite3"))
    initialize_database()
    with pytest.raises(HTTPException) as error:
        get_qa_review(999999)
    assert error.value.status_code == 404
