import json
from pathlib import Path

from app.style_engine import MusePackRequest, create_muse_pack


FIXTURE = Path(__file__).parent / "fixtures" / "muse_six_scene_regression.json"


def test_six_scene_korean_drama_regression_fixture_preserves_screenplay_and_continuity():
    source = json.loads(FIXTURE.read_text(encoding="utf-8"))
    expected_dialogue = [
        (turn["speaker"], turn["line"])
        for scene in source["scenes"]
        for turn in scene["dialogue_turns"]
    ]
    result = create_muse_pack(MusePackRequest(**source))

    assert result["content_mode"] == "fictional_screenplay"
    assert result["storyboard_duration_seconds"] == 600
    assert result["duration_target_seconds"] == 600
    assert result["canvas_spec"]["aspect_ratio"] == "16:9"
    assert len(result["scene_directions"]) == 6
    assert [scene["scene_number"] for scene in result["scene_directions"]] == [1, 2, 3, 4, 5, 6]

    prompt = result["muse_prompt"]
    for speaker, line in expected_dialogue:
        assert f"{speaker}: {line}" in prompt

    # The study-room set and lighting are unchanged between the two consecutive scenes.
    locations = result["location_bible"]
    study = next(item for item in locations if item["name"] == "Ruang Kerja Kuno Hanok")
    assert study["source_scenes"] == [1, 2]
    assert len({detail["set_details"] for detail in [
        scene["location_continuity"] for scene in source["scenes"][:2]
    ]}) == 1
    assert len({detail["lighting"] for detail in [
        scene["location_continuity"] for scene in source["scenes"][:2]
    ]}) == 1

    # Every authored scene shot is exported as its own visual asset.
    for scene in result["scene_directions"]:
        authored_shots = source["scenes"][scene["scene_number"] - 1]["shot_list"]
        scene_assets = scene["asset_briefs"]
        assert len(scene_assets) >= len(authored_shots)
        assert len({asset["asset_id"] for asset in scene_assets}) == len(scene_assets)
        assert all(f"scene-{scene['scene_number']}-shot-" in asset["asset_id"] for asset in scene_assets)
        assert all("Dialog yang dimainkan:" not in asset["generation_or_capture_prompt"] for asset in scene_assets)
        assert all("[{'character_id':" not in asset["generation_or_capture_prompt"] for asset in scene_assets)

    # The final scene is genuinely solo: no absent Ji-hyun listener or two-shot instruction.
    final_scene = result["scene_directions"][-1]
    assert all(item.get("subject") != "JI-HYUN" for item in final_scene["shot_list"])
    assert all("master_two_shot" != item["shot"] for item in final_scene["shot_list"])
    assert all("shot-reverse-shot" not in asset["generation_or_capture_prompt"] for asset in final_scene["asset_briefs"])

    # Wardrobe changes are explicitly documented; no false identity-change warnings.
    warnings = " ".join(result["continuity_warnings"])
    assert "appearance berbeda" not in warnings
    assert "voice_and_performance berbeda" not in warnings
    assert "distinctive_details berbeda" not in warnings
    assert "role berbeda" not in warnings


def test_solo_scene_performance_instruction_never_requests_absent_listener_reaction():
    from app.style_engine import MusePackRequest, create_muse_pack

    payload = MusePackRequest(
        title="Solo Min-jun", topic="naskah film drama fiksi",
        content_format="youtube_long", duration_seconds=85, narration_only="",
        content_mode="fictional_screenplay", narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film",
        scenes=[{
            "scene_number": 1, "duration_seconds": 85, "narration": "",
            "dialogue_turns": [{"speaker": "MIN-JUN", "line": "Selamat tinggal... masa lalu"}],
            "character_actions": "Min-jun berdiri sendirian sambil memegang foto lama.",
            "visual_direction": "EXT. Gerbang hanok — malam setelah hujan.",
            "character_profiles": [{"character_id": "min-jun", "name": "MIN-JUN", "appearance": "Jas gelap dan mantel hitam"}],
        }],
    )
    result = create_muse_pack(payload)
    assert "cakupan solo" in result["muse_prompt"]
    assert "jangan memotong ke pendengar" in result["muse_prompt"]
    assert "Gunakan shot-reverse-shot dan reaksi pendengar setelah giliran dialog." not in result["muse_prompt"]
