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



def test_channel_identity_persists_with_safe_defaults(monkeypatch, tmp_path):
    from app.config import settings
    from app.database import initialize_database
    from app.style_engine import get_channel_identity, save_channel_identity, ChannelIdentityRequest

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "studio.sqlite3"))
    initialize_database()
    first = get_channel_identity()
    assert first["identity"]["channel_name"] == "UCENG TECH"
    payload = ChannelIdentityRequest(
        channel_name="UCENG TECH",
        default_canvas_ratio="4:5",
        locked_fields=["canvas", "palette", "subtitle_rule", "branding"],
    )
    saved = save_channel_identity(payload)
    assert saved["identity"]["default_canvas_ratio"] == "4:5"
    assert get_channel_identity()["identity"]["locked_fields"] == ["canvas", "palette", "subtitle_rule", "branding"]


def test_channel_identity_locks_canvas_subtitle_and_branding_in_muse_pack():
    identity = {
        "channel_name": "UCENG TECH",
        "brand_voice": "jelas dan santai",
        "default_canvas_ratio": "4:5",
        "subtitle_rule": "Putih tebal dengan highlight cyan.",
        "palette": {"primary": "#0B1220", "accent": "#00D9FF"},
        "logo_instruction": "Logo kecil di pojok kanan atas.",
        "watermark_text": "UCENG TECH",
        "typography": "Inter Bold",
        "locked_fields": ["canvas", "subtitle_rule", "branding", "typography", "brand_voice"],
    }
    result = create_muse_pack(_payload(channel_identity=identity))
    assert result["canvas_spec"]["aspect_ratio"] == "4:5"
    assert result["subtitle_spec"]["channel_rule"] == "Putih tebal dengan highlight cyan."
    assert result["subtitle_spec"]["font"] == "Inter Bold"
    assert result["branding_spec"]["watermark_text"] == "UCENG TECH"
    assert "jelas dan santai" in result["global_style_instructions"]


def test_custom_presets_are_saved_listed_and_deleted(monkeypatch, tmp_path):
    from app.config import settings
    from app.database import initialize_database
    from app.style_engine import (
        CustomPresetRequest,
        create_custom_preset,
        list_custom_presets,
        delete_custom_preset,
    )

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "presets.sqlite3"))
    initialize_database()
    payload = CustomPresetRequest(
        name="Tech Explainer",
        description="Preset teknologi ringkas.",
        narrative_style_id="narrative.ai_explainer",
        visual_profile_id="visual.viral_tech",
        overrides={"camera_motion": "slow_push_in"},
    )
    created = create_custom_preset(payload)
    assert created["name"] == "Tech Explainer"
    assert created["overrides"]["camera_motion"] == "slow_push_in"
    assert len(list_custom_presets()["items"]) == 1
    delete_custom_preset(created["id"])
    assert list_custom_presets()["items"] == []


def test_context_recommender_selects_programming_style_for_code_topics():
    from app.style_recommender import StyleRecommendationRequest, recommend_styles

    result = recommend_styles(StyleRecommendationRequest(
        topic="Tutorial Python coding dan debugging API",
        content_format="youtube_long",
        intent="tutorial",
    ))
    assert result["engine"] == "deterministic-rules-v1"
    assert result["recommendations"]
    assert result["recommendations"][0]["narrative_style"]["id"] == "narrative.programming_tutorial"
    assert result["recommendations"][0]["visual_profile"]["id"] == "visual.code_tutorial"
    assert "programming" in result["recommendations"][0]["domain"]


def test_context_recommender_uses_history_profile_for_history_topics():
    from app.style_recommender import StyleRecommendationRequest, recommend_styles

    result = recommend_styles(StyleRecommendationRequest(topic="Sejarah evolusi komputer dan penemuan internet"))
    assert result["recommendations"][0]["narrative_style"]["id"] == "narrative.historical_documentary"
    assert result["recommendations"][0]["visual_profile"]["id"] == "visual.historical_archive"


def test_context_recommender_returns_neutral_fallback_for_unknown_topic():
    from app.style_recommender import StyleRecommendationRequest, recommend_styles

    result = recommend_styles(StyleRecommendationRequest(topic="Topik yang sangat umum tanpa kata kunci spesifik"))
    assert result["recommendations"]
    assert result["recommendations"][0]["domain"] == "general"
    assert "tidak mengubah pilihan" in result["selection_policy"]


def test_cp20_scene_director_adds_shot_composition_and_continuity():
    result = create_muse_pack(_payload())
    first, second = result["scene_directions"]
    assert first["visual_kind"] == "contextual_realistic_b_roll_or_explanatory_graphic"
    assert first["shot_type"] == "medium_contextual_shot"
    assert first["composition"]
    assert first["camera_direction"]
    assert first["continuity"]
    assert "JENIS VISUAL" in result["muse_prompt"]
    assert "KESINAMBUNGAN" in result["muse_prompt"]


def test_cp20_scene_director_uses_contextual_evidence_for_risk_topics():
    from app.style_engine import _direct_scene
    from app.style_engine import _load_catalog

    profile = next(
        item for item in _load_catalog("visual_profiles.id.json")["profiles"]
        if item["id"] == "visual.dark_investigation"
    )
    directed = _direct_scene({
        "scene_number": 1,
        "duration_seconds": 8,
        "narration": "Risiko penipuan dan keamanan akun harus diperiksa.",
        "visual_direction": "Tampilkan bukti pengaturan keamanan yang relevan.",
        "on_screen_text": "",
        "camera_motion": "controlled_motion",
        "transition_out": "clean_cut",
        "audio_notes": "Voice-over dominan.",
    }, profile, 0, 1)
    assert directed["visual_kind"] == "verifiable_evidence_and_contextual_b_roll"
    assert "hindari visual sensasional" in directed["composition"]



def test_cp21_software_scene_requires_authentic_screen_recording_not_ai_ui():
    result = create_muse_pack(_payload(scenes=[
        MuseScene(scene_number=1, duration_seconds=10,
                  narration="Buka aplikasi Android lalu klik menu pengaturan.",
                  visual_direction="Tunjukkan layar aplikasi dan langkahnya.")
    ]))
    asset = result["visual_asset_plan"][0]
    assert asset["asset_type"] == "screen_recording"
    assert "aplikasi nyata" in asset["generation_or_capture_prompt"]
    assert "UI palsu" in asset["generation_or_capture_prompt"]
    assert "versi aplikasi" in asset["verification_requirements"]


def test_cp21_chart_never_invents_missing_values():
    result = create_muse_pack(_payload(scenes=[
        MuseScene(scene_number=1, duration_seconds=10,
                  narration="Data statistik menunjukkan persentase pertumbuhan.",
                  visual_direction="Tampilkan grafik perbandingan.")
    ]))
    asset = result["visual_asset_plan"][0]
    assert asset["asset_type"] == "chart"
    assert result["scene_directions"][0]["visual_kind"] == "evidence_based_chart_or_infographic"
    assert "jangan mengarang angka" in asset["generation_or_capture_prompt"]
    assert "DATA DIPERLUKAN" in asset["generation_or_capture_prompt"]
    assert "diverifikasi" in asset["verification_requirements"]


def test_cp21_history_requires_archive_reconstruction_label_and_rights_check():
    result = create_muse_pack(_payload(scenes=[
        MuseScene(scene_number=1, duration_seconds=10,
                  narration="Sejarah komputer pada masa awal penemuan.",
                  visual_direction="Tampilkan suasana periode tersebut.")
    ]))
    asset = result["visual_asset_plan"][0]
    assert asset["asset_type"] == "b_roll"
    assert "rekonstruksi" in asset["generation_or_capture_prompt"]
    assert "lisensi" in asset["verification_requirements"]


def test_cp21_risk_scene_prefers_verified_evidence_and_masks_private_data():
    result = create_muse_pack(_payload(scenes=[
        MuseScene(scene_number=1, duration_seconds=10,
                  narration="Risiko penipuan dan kebocoran privasi harus diperiksa.",
                  visual_direction="Tampilkan bukti keamanan akun.")
    ]))
    asset = result["visual_asset_plan"][0]
    assert asset["asset_type"] == "existing_asset"
    assert "samarkan data pribadi" in asset["generation_or_capture_prompt"]
    assert "sumber" in asset["verification_requirements"]


def test_cp21_visual_assets_are_in_scene_and_muse_prompt_with_continuity():
    result = create_muse_pack(_payload())
    first = result["scene_directions"][0]["asset_briefs"][0]
    assert len(result["visual_asset_plan"]) == 2
    assert first["continuity_group"].startswith("continuity:")
    assert first["asset_status"] == "needs_creation_or_sourcing"
    assert "ARAHAN ASET" in result["muse_prompt"]
    assert "STATUS: aset belum dibuat" in result["muse_prompt"]



def test_cp22_visual_asset_plan_persists_and_lists_items(monkeypatch, tmp_path):
    from app.config import settings
    from app.database import initialize_database
    from app.style_engine import (
        VisualAssetPlanSaveRequest,
        VisualAssetItemInput,
        save_visual_asset_plan,
        list_visual_asset_plans,
        get_visual_asset_plan,
    )

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "asset-tracker.sqlite3"))
    initialize_database()
    payload = VisualAssetPlanSaveRequest(
        title="AI Android",
        topic="Tutorial AI di Android",
        content_format="youtube_short",
        assets=[VisualAssetItemInput(
            asset_id="scene-1-asset-1",
            scene_number=1,
            asset_type="screen_recording",
            priority="high",
            reason="Perlu UI asli.",
            subject_brief="Rekam pengaturan aplikasi.",
            generation_or_capture_prompt="Rekam aplikasi nyata.",
            continuity_group="continuity:screen_recording",
            continuity_requirements="Pertahankan versi aplikasi.",
            verification_requirements="Periksa alur menu pada perangkat.",
        )],
    )
    saved = save_visual_asset_plan(payload)
    assert saved["plan"]["title"] == "AI Android"
    assert saved["items"][0]["status"] == "planned"
    listing = list_visual_asset_plans()
    assert listing["items"][0]["asset_count"] == 1
    detail = get_visual_asset_plan(saved["plan"]["id"])
    assert detail["items"][0]["asset_id"] == "scene-1-asset-1"


def test_cp22_verified_asset_requires_source_and_verification_notes(monkeypatch, tmp_path):
    from fastapi import HTTPException
    from app.config import settings
    from app.database import initialize_database
    from app.style_engine import (
        VisualAssetPlanSaveRequest,
        VisualAssetItemInput,
        VisualAssetItemUpdate,
        save_visual_asset_plan,
        update_visual_asset_item,
    )

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "asset-verify.sqlite3"))
    initialize_database()
    saved = save_visual_asset_plan(VisualAssetPlanSaveRequest(
        title="Dokumenter AI",
        topic="Sejarah AI",
        content_format="youtube_long",
        assets=[VisualAssetItemInput(
            asset_id="scene-1-asset-1", scene_number=1, asset_type="b_roll",
            reason="Konteks historis.", subject_brief="Footage dokumenter.",
            generation_or_capture_prompt="Cari arsip berlisensi.",
            continuity_group="continuity:b_roll",
            continuity_requirements="Pertahankan periode.",
            verification_requirements="Verifikasi lisensi dan tanggal.",
        )],
    ))
    item_id = saved["items"][0]["id"]
    with pytest.raises(HTTPException) as error:
        update_visual_asset_item(item_id, VisualAssetItemUpdate(status="verified"))
    assert error.value.status_code == 422
    updated = update_visual_asset_item(item_id, VisualAssetItemUpdate(
        status="verified",
        source_reference="https://example.org/archive-item",
        license_notes="CC BY 4.0; atribusi wajib.",
        verification_notes="Tanggal, lokasi, dan lisensi sudah diperiksa.",
    ))
    assert updated["status"] == "verified"
    assert updated["source_reference"].startswith("https://")


def test_channel_identity_defaults_are_not_technology_locked():
    from app.style_engine import IDENTITY_DEFAULTS, ChannelIdentityRequest

    assert IDENTITY_DEFAULTS["target_audience"] == "penonton Indonesia"
    assert IDENTITY_DEFAULTS["topic_categories"] == []
    assert IDENTITY_DEFAULTS["default_narrative_style_id"] == "narrative.classic_documentary"
    assert IDENTITY_DEFAULTS["default_visual_profile_id"] == "visual.minimalist"
    request = ChannelIdentityRequest()
    assert request.target_audience == "penonton Indonesia"


def test_context_recommender_detects_korean_drama_and_selects_cinematic_widescreen():
    from app.style_recommender import StyleRecommendationRequest, recommend_styles

    result = recommend_styles(StyleRecommendationRequest(
        topic="Buatkan naskah film drakor berbahasa Indonesia",
        content_format="youtube_long",
        intent="story",
    ))
    best = result["recommendations"][0]
    assert best["domain"] == "film_drama"
    assert best["narrative_style"]["id"] == "narrative.cinematic"
    assert best["visual_profile"]["id"] == "visual.cinematic_film"
    assert best["visual_profile"]["aspect_ratio"] == "16:9"


def test_context_recommender_detects_horror_and_culinary_topics():
    from app.style_recommender import StyleRecommendationRequest, recommend_styles

    horror = recommend_styles(StyleRecommendationRequest(topic="Cerita horor rumah angker", intent="story"))
    food = recommend_styles(StyleRecommendationRequest(topic="Resep masakan rendang dan teknik memasak"))
    assert horror["recommendations"][0]["domain"] == "horror_fiction"
    assert horror["recommendations"][0]["visual_profile"]["id"] == "visual.mystery_noir"
    assert food["recommendations"][0]["domain"] == "culinary"
    assert food["recommendations"][0]["visual_profile"]["id"] == "visual.warm_emotional"


def test_cp20_film_scenes_use_original_cinematic_direction():
    from app.style_engine import _direct_scene, _direct_asset_brief, _load_catalog

    profile = next(
        item for item in _load_catalog("visual_profiles.id.json")["profiles"]
        if item["id"] == "visual.cinematic_film"
    )
    scene = {
        "scene_number": 1,
        "duration_seconds": 12,
        "narration": "Dua tokoh bertemu kembali setelah perpisahan.",
        "visual_direction": "Adegan drama romantis di stasiun pada malam hari.",
        "on_screen_text": "",
        "camera_motion": "controlled_motion",
        "transition_out": "clean_cut",
        "audio_notes": "Musik film lembut di bawah narasi.",
    }
    directed = _direct_scene(scene, profile, 0, 1)
    asset = _direct_asset_brief(directed, 0)
    assert directed["visual_kind"] == "original_cinematic_fictional_scene"
    assert directed["shot_type"] == "cinematic_wide_to_character_closeup"
    assert asset["asset_type"] == "ai_image"
    assert "karakter rekaan" in asset["generation_or_capture_prompt"]
    assert "kontinuitas wajah" in asset["generation_or_capture_prompt"]


def _fiction_scene(number, appearance, line):
    return MuseScene(
        scene_number=number, duration_seconds=20, narration="",
        visual_direction="Dua mantan kekasih berbicara di ruang kerja hanok.",
        character_actions="Min-jun berdiri di depan meja; Ji-hyun duduk lalu menatapnya.",
        dialogue_turns=[
            {"speaker":"Min-jun","line":line,"delivery":"tegas dan tertahan"},
            {"speaker":"Ji-hyun","line":"Aku akan menjelaskan semuanya.","delivery":"pelan dan gugup"},
        ],
        character_profiles=[
            {"character_id":"min-jun","name":"Min-jun","role":"Mantan kekasih Ji-hyun / Arsitek",
             "appearance":appearance,"voice_and_performance":"Suara bariton rendah","distinctive_details":"Tangan masuk saku saat tegang"},
            {"character_id":"ji-hyun","name":"Ji-hyun","role":"Mantan kekasih Min-jun / Ilustrator",
             "appearance":"Usia 29 tahun, rambut cokelat sebahu, mantel krem","voice_and_performance":"Suara lembut","distinctive_details":"Membawa tas kanvas"},
        ],
        location_continuity={"location_id":"hanok-office","name":"Ruang Kerja Hanok",
            "interior_exterior":"INTERIOR","time_and_weather":"HARI - Mendung",
            "set_details":"Meja kayu dan rak buku","lighting":"Cahaya alami dari jendela"},
        costume_props=[
            {"character":"Min-jun","costume":"Jas abu-abu gelap","props":"Map cokelat","continuity_notes":"Kostum tetap"},
            {"character":"Ji-hyun","costume":"Mantel krem","props":"Tas kanvas","continuity_notes":"Kostum tetap"},
        ],
    )


def test_screenplay_pack_creates_moving_video_coverage_and_preserves_full_dialogue():
    long_line = "Aku ingin kau mendengar kebenaran ini sampai selesai, " + ("karena aku tidak pernah berhenti mengingat hari itu. " * 5)
    result = create_muse_pack(_payload(
        title="Reuni di Hanok",
        topic="Buat naskah film drama Korea tentang dua mantan kekasih",
        content_mode="fictional_screenplay",
        content_format="youtube_long",
        duration_seconds=180,
        narration_only="",
        narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film",
        channel_identity={"default_canvas_ratio":"9:16","locked_fields":["canvas"]},
        scenes=[
            _fiction_scene(1,"Usia 30 tahun, rambut hitam rapi belah tengah, jas abu-abu",long_line),
            _fiction_scene(2,"Usia 30 tahun, rambut hitam, jas abu-abu", "Kenapa kau baru mengatakan ini sekarang?"),
        ],
    ))
    assets = result["visual_asset_plan"]
    assert result["canvas_spec"]["aspect_ratio"] == "16:9"
    assert len(assets) >= 10
    assert all(item["asset_type"] == "ai_video" for item in assets)
    assert all("MOVING CINEMATIC VIDEO CLIP" in item["generation_or_capture_prompt"] for item in assets)
    assert any(long_line in item["generation_or_capture_prompt"] for item in assets)
    assert "shot-reverse-shot" in result["muse_prompt"]
    assert result["production_gate"]["blocked"] is False
    assert "SCENE 1 (20s)\\nNARASI" in result["muse_prompt"]


def test_screenplay_pack_blocks_explicit_character_identity_conflict():
    result = create_muse_pack(_payload(
        topic="Buat film drama Korea fiksi",
        content_mode="fictional_screenplay",
        content_format="youtube_long",
        duration_seconds=180,
        narration_only="",
        narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film",
        scenes=[
            _fiction_scene(1,"Usia 30 tahun, rambut hitam, jas abu-abu","Aku datang."),
            _fiction_scene(2,"Usia 30 tahun, rambut pirang, jas abu-abu","Aku tahu."),
        ],
    ))
    assert result["production_gate"]["blocked"] is True
    assert any("appearance" in warning for warning in result["production_gate"]["reasons"])
