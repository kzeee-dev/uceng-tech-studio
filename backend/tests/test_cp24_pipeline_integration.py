"""CP-24: exercise the production workflow through the mounted FastAPI app."""
from fastapi.testclient import TestClient

from app import main


def test_cp24_complete_script_to_muse_assets_and_qa_flow(monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "database_path", str(tmp_path / "cp24-integration.sqlite3"))
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    scenes = [
        {
            "scene_number": 1,
            "duration_seconds": 8,
            "narration": "Buka aplikasi Android dan periksa pengaturan AI.",
            "visual_direction": "Rekam layar aplikasi nyata dan langkah pengaturannya.",
            "on_screen_text": "Pengaturan AI",
        },
        {
            "scene_number": 2,
            "duration_seconds": 8,
            "narration": "Periksa risiko privasi sebelum mengaktifkan fitur.",
            "visual_direction": "Tampilkan bukti pengaturan privasi yang relevan.",
            "on_screen_text": "Periksa privasi",
        },
        {
            "scene_number": 3,
            "duration_seconds": 8,
            "narration": "Pastikan izin aplikasi sesuai kebutuhan sebelum melanjutkan.",
            "visual_direction": "Tampilkan langkah pemeriksaan izin aplikasi secara nyata.",
            "on_screen_text": "Periksa izin aplikasi",
        },
    ]
    monkeypatch.setattr(main, "generate_storyboard", lambda script_text, scene_count, topic="": scenes)

    with TestClient(main.app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["database"] == "ok"

        saved_script = client.post("/api/scripts", json={
            "topic": "Panduan fitur AI dan privasi Android",
            "content_format": "youtube_short",
            "duration_seconds": 30,
            "tone": "informatif dan santai",
            "script": "Kenali fitur AI Android. Periksa pengaturan dan privasi sebelum digunakan.",
        })
        assert saved_script.status_code == 201
        script_id = saved_script.json()["id"]

        storyboard = client.post("/api/ai/storyboard", json={
            "script_id": script_id,
            "title": "Panduan AI Android",
            "script_text": saved_script.json()["script_text"],
            "scene_count": 3,
        })
        assert storyboard.status_code == 201
        assert len(storyboard.json()["scenes"]) == 3
        assert client.get("/api/storyboards").json()["items"][0]["id"] == storyboard.json()["id"]

        identity = client.get("/api/channel-identity")
        assert identity.status_code == 200
        muse_pack = client.post("/api/production/muse-pack", json={
            "title": "Panduan AI Android",
            "topic": "Panduan fitur AI dan privasi Android",
            "content_format": "youtube_short",
            "duration_seconds": 30,
            "narration_only": saved_script.json()["script_text"],
            "narrative_style_id": "narrative.ai_explainer",
            "visual_profile_id": "visual.viral_tech",
            "scenes": storyboard.json()["scenes"],
            "channel_identity": identity.json()["identity"],
        })
        assert muse_pack.status_code == 200
        pack = muse_pack.json()
        assert len(pack["scene_directions"]) == 3
        assert len(pack["visual_asset_plan"]) == 3
        assert "Muse dipakai secara manual" in pack["limitations"][0]

        asset_plan = client.post("/api/production/visual-assets/plans", json={
            "title": pack["title"],
            "topic": pack["topic"],
            "content_format": pack["content_format"],
            "assets": pack["visual_asset_plan"],
        })
        assert asset_plan.status_code == 201
        plan_id = asset_plan.json()["plan"]["id"]
        asset_items = asset_plan.json()["items"]
        assert len(asset_items) == 3

        for item in asset_items:
            verified = client.patch(f"/api/production/visual-assets/items/{item['id']}", json={
                "status": "verified",
                "source_reference": f"local://cp24/scene-{item['scene_number']}",
                "license_notes": "Hak penggunaan telah diperiksa oleh reviewer.",
                "verification_notes": "Kesesuaian isi dan sumber telah diperiksa.",
            })
            assert verified.status_code == 200
            assert verified.json()["status"] == "verified"

        scene_reviews = [{
            "scene_number": item["scene_number"],
            "narration_aligned": True,
            "scene_order_correct": True,
            "subtitles_accurate": True,
            "visual_matches_brief": True,
            "continuity_ok": True,
            "source_rights_cleared": True,
        } for item in asset_items]
        global_review = {
            "audio_clear": True,
            "voice_music_balanced": True,
            "aspect_ratio_correct": True,
            "branding_and_cta_checked": True,
            "full_playback_checked": True,
        }
        qa = client.post("/api/production/qa/reviews", json={
            "plan_id": plan_id,
            "title": "QA final Panduan AI Android",
            "target_platform": "youtube",
            "video_reference": "Muse export final.mp4",
            "scene_reviews": scene_reviews,
            "global_review": global_review,
            "reviewer_attested": True,
        })
        assert qa.status_code == 201
        assert qa.json()["status"] == "ready"
        review_id = qa.json()["id"]

        reopened_plan = client.get(f"/api/production/visual-assets/plans/{plan_id}")
        reopened_review = client.get(f"/api/production/qa/reviews/{review_id}")
        review_history = client.get("/api/production/qa/reviews")
        assert reopened_plan.status_code == 200
        assert all(item["status"] == "verified" for item in reopened_plan.json()["items"])
        assert reopened_review.status_code == 200
        assert reopened_review.json()["evaluation"]["human_attested"] is True
        assert review_history.json()["items"][0]["id"] == review_id


def test_cp24_cors_preflight_allows_asset_tracker_patch(monkeypatch):
    with TestClient(main.app) as client:
        response = client.options(
            "/api/production/visual-assets/items/1",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert response.status_code == 200
    assert "PATCH" in response.headers.get("access-control-allow-methods", "")
