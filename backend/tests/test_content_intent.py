from types import SimpleNamespace
import json

from app.content_intent import detect_content_mode, estimate_spoken_duration
from app import ai
from app.style_engine import _direct_scene, _direct_asset_brief, MusePackRequest, MuseScene, create_muse_pack


def test_content_intent_distinguishes_fiction_from_analysis():
    assert detect_content_mode("bikin naskah film drakor berbahasa indonesia") == "fictional_screenplay"
    assert detect_content_mode("Buatkan film drama Korea romantis") == "fictional_screenplay"
    assert detect_content_mode("Analisis The Glory dan tema balas dendam") == "documentary_analysis"
    assert detect_content_mode("Ringkasan cerita drama Korea") == "documentary_analysis"


def test_estimate_spoken_duration_includes_pause_allowance():
    assert estimate_spoken_duration("satu dua tiga empat lima") >= 2


def test_generate_script_uses_dialogue_led_screenplay_prompt(monkeypatch):
    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}

    def fake_generate(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text="DAFTAR KARAKTER\nSCENE 1\nDONG: Halo.\nMIRA: Hai.")

    monkeypatch.setattr(ai, "_generate_content", fake_generate)
    result = ai.generate_script("bikin naskah film drakor berbahasa indonesia", "youtube_long", 600, "hangat")
    assert "DONG: Halo." in result
    assert "MODE PRODUKSI: FILM DRAMA FIKSI / SCREENPLAY" in captured["prompt"]
    assert "Jangan menulis dokumenter" in captured["prompt"]
    assert "dialog langsung" in captured["prompt"]


def test_generate_storyboard_preserves_dialogue_turns(monkeypatch):
    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    captured = {}
    scenes = [{
        "scene_number": 1,
        "duration_seconds": 45,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "DONG", "line": "Kau datang juga.", "delivery": "tenang"},
            {"speaker": "MIRA", "line": "Aku harus mendengar penjelasanmu.", "delivery": "menahan emosi"},
        ],
        "character_actions": "DONG menatap MIRA; MIRA menahan air mata.",
        "visual_direction": "Dua karakter berhadapan di ruang tamu saat malam.",
        "on_screen_text": "",
        "asset_prompt": "Cinematic two-shot",
    }]

    def fake_generate(prompt):
        captured["prompt"] = prompt
        return SimpleNamespace(text=json.dumps(scenes))

    monkeypatch.setattr(ai, "_generate_content", fake_generate)
    result = ai.generate_storyboard("Screenplay scene", 1, topic="bikin naskah film drakor")
    assert "MODE SCREENPLAY FIKSI" in captured["prompt"]
    assert len(result[0]["dialogue_turns"]) == 2
    assert result[0]["dialogue_turns"][1]["speaker"] == "MIRA"
    assert result[0]["narration"] == ""


def test_screenplay_visual_director_never_selects_ui_or_archive():
    scene = {
        "scene_number": 1,
        "narration": "",
        "dialogue_turns": [{"speaker": "A", "line": "Kau di sini.", "delivery": "pelan"}],
        "character_actions": "Dua karakter berbicara di lorong sekolah.",
        "visual_direction": "Adegan dialog di sekolah pada malam hari.",
    }
    directed = _direct_scene(scene, {}, 0, 1, "fictional_screenplay")
    asset = _direct_asset_brief(directed, 0, "fictional_screenplay")
    assert directed["visual_kind"] == "original_cinematic_fictional_scene"
    assert directed["shot_type"] == "cinematic_master_shot_and_dialogue_coverage"
    assert asset["asset_type"] == "ai_image"
    assert "two-shot" in asset["generation_or_capture_prompt"]
    assert "screen_recording" not in asset["asset_type"]



def test_drama_analysis_visuals_do_not_become_screen_recording_or_archive():
    scene = {
        "scene_number": 1,
        "narration": "Layar gelap gulita membuka analisis drama Korea The Glory.",
        "visual_direction": "Seoul malam hari dengan tone biru tua.",
        "character_actions": "",
    }
    directed = _direct_scene(scene, {}, 0, 1, "documentary_analysis", "Analisis The Glory")
    asset = _direct_asset_brief(directed, 0, "documentary_analysis", "Analisis The Glory")
    assert directed["visual_kind"] == "cinematic_film_or_licensed_drama_footage"
    assert asset["asset_type"] == "licensed_footage_or_labeled_reenactment"



def test_muse_pack_exports_screenplay_mode_and_dialogue():
    payload = MusePackRequest(
        title="Drama orisinal",
        topic="bikin naskah film drakor berbahasa indonesia",
        content_format="youtube_long",
        duration_seconds=60,
        narration_only="",
        narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film",
        scenes=[
            MuseScene(
                scene_number=1,
                duration_seconds=60,
                narration="",
                dialogue_turns=[
                    {"speaker": "NARA", "line": "Kenapa kau kembali?", "delivery": "menahan marah"},
                    {"speaker": "JUN", "line": "Karena ada yang belum selesai.", "delivery": "pelan"},
                ],
                character_actions="NARA berdiri dekat jendela; JUN masuk dan berhenti di ambang pintu.",
                visual_direction="Dua karakter berhadapan di apartemen saat malam.",
            )
        ],
    )
    result = create_muse_pack(payload)
    assert result["content_mode"] == "fictional_screenplay"
    assert result["schema_version"] == 2
    assert "NARA: Kenapa kau kembali?" in result["muse_prompt"]
    assert "JUN: Karena ada yang belum selesai." in result["muse_prompt"]
    assert "Produksi film drama fiksi" in result["muse_prompt"]
    assert result["scene_directions"][0]["visual_kind"] == "original_cinematic_fictional_scene"
    assert result["visual_asset_plan"][0]["asset_type"] == "ai_image"
