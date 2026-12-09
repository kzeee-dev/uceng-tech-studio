import pytest
from fastapi import HTTPException

from app.style_engine import (
    create_muse_pack,
    get_complete_presets,
    get_style_catalog,
    get_visual_profiles,
    MusePackRequest,
    MuseScene,
)


def _payload(**overrides):
    values = {
        "title": "AI di Android",
        "topic": "Cara AI membantu pengguna Android",
        "content_format": "youtube_short",
        "duration_seconds": 60,
        "narration_only": "AI di Android kini dapat membantu beberapa pekerjaan harian dengan lebih cepat.",
        "narrative_style_id": "narrative.ai_explainer",
        "visual_profile_id": "visual.viral_tech",
        "scenes": [
            MuseScene(
                scene_number=1,
                duration_seconds=12,
                narration="AI dapat membantu pekerjaan harian.",
                visual_direction="Tampilkan ponsel dan antarmuka AI generik.",
                on_screen_text="AI di Android",
            ),
            MuseScene(
                scene_number=2,
                duration_seconds=15,
                narration="Namun hasilnya tetap perlu diperiksa.",
                visual_direction="Tampilkan proses verifikasi informasi.",
            ),
        ],
    }
    values.update(overrides)
    return MusePackRequest(**values)


def test_catalogs_are_consistent_and_have_one_hundred_narrative_styles():
    narrative = get_style_catalog()
    visual = get_visual_profiles()
    presets = get_complete_presets()

    assert narrative["count"] == 100
    assert len(narrative["styles"]) == 100
    assert len({item["id"] for item in narrative["styles"]}) == 100
    assert visual["count"] == len(visual["profiles"])
    assert presets["count"] == len(presets["presets"])
    narrative_ids = {item["id"] for item in narrative["styles"]}
    visual_ids = {item["id"] for item in visual["profiles"]}
    for preset in presets["presets"]:
        assert preset["narrative_style_id"] in narrative_ids
        assert preset["visual_profile_id"] in visual_ids


def test_category_filter_returns_only_requested_category():
    result = get_style_catalog(category="technology")
    assert result["count"] > 0
    assert all(item["category"] == "technology" for item in result["styles"])


def test_muse_pack_contains_clean_narration_and_scene_instructions():
    result = create_muse_pack(_payload())
    assert result["narration_only"].startswith("AI di Android")
    assert len(result["scene_directions"]) == 2
    assert "ARAHAN GLOBAL" in result["muse_prompt"]
    assert "SUBTITLE:" in result["muse_prompt"]
    assert "Muse dipakai secara manual" in result["limitations"][0]


def test_channel_identity_locked_palette_overrides_visual_suggestion():
    identity = {
        "palette": {
            "primary": "#0B1220",
            "secondary": "#15243A",
            "accent": "#00D9FF",
            "text": "#F4F7FB",
        },
        "locked_fields": ["palette"],
    }
    result = create_muse_pack(_payload(channel_identity=identity))
    assert result["canvas_spec"]["aspect_ratio"] == "9:16"
    assert result["color_spec"]["palette"]["accent"] == "#00D9FF"


def test_unknown_style_is_rejected():
    with pytest.raises(HTTPException) as error:
        create_muse_pack(_payload(narrative_style_id="narrative.does_not_exist"))
    assert error.value.status_code == 422


def test_duplicate_scene_numbers_are_rejected():
    duplicate = MuseScene(
        scene_number=1,
        duration_seconds=10,
        narration="Narasi adegan kedua.",
        visual_direction="Visual adegan kedua.",
    )
    with pytest.raises(HTTPException) as error:
        create_muse_pack(_payload(scenes=[_payload().scenes[0], duplicate]))
    assert error.value.status_code == 422
