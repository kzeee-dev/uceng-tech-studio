from types import SimpleNamespace
import json

from app.content_intent import detect_content_mode, estimate_spoken_duration
from app import ai
from app.style_engine import _direct_scene, _direct_asset_brief, _direct_scene_asset_briefs, MusePackRequest, MuseScene, create_muse_pack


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
        "dialogue_turns": [
            {"speaker": "A", "line": "Kau di sini.", "delivery": "pelan"},
            {"speaker": "B", "line": "Aku datang untuk bicara.", "delivery": "tertahan"},
        ],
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


def test_muse_pack_builds_screenplay_bibles_and_scene_specific_shot_coverage():
    payload = MusePackRequest(
        title="Warisan Luka", topic="bikin naskah film drakor berbahasa indonesia",
        content_format="youtube_long", duration_seconds=120, narration_only="",
        narrative_style_id="narrative.cinematic", visual_profile_id="visual.cinematic_film",
        scenes=[
            MuseScene(
                scene_number=1, duration_seconds=60, narration="",
                dialogue_turns=[
                    {"speaker": "JI-WOO", "line": "Kau tidak seharusnya datang.", "delivery": "menahan takut"},
                    {"speaker": "MIN-HYUK", "line": "Aku tidak akan pergi.", "delivery": "tegas"},
                ],
                character_actions="Ji-Woo meletakkan cangkir; Min-Hyuk mendekat lalu berhenti.",
                visual_direction="INT. GALERI SENI — MALAM. Hujan di balik jendela besar.",
                character_profiles=[
                    {"character_id": "ji-woo", "name": "JI-WOO", "role": "Pemilik galeri", "appearance": "Rambut hitam sebahu, gaun biru gelap", "voice_and_performance": "Lembut tetapi tegas", "distinctive_details": "Anting perak"},
                    {"character_id": "min-hyuk", "name": "MIN-HYUK", "role": "Kekasih Ji-Woo", "appearance": "Rambut hitam pendek, mantel charcoal", "voice_and_performance": "Bariton tertahan", "distinctive_details": "Jam tangan kulit"},
                ],
                location_continuity={"location_id": "gallery-night", "name": "Galeri Seni Ji-Woo", "interior_exterior": "Interior", "time_and_weather": "Malam, hujan deras", "set_details": "Jendela besar, meja kayu, dua cangkir teh", "lighting": "Lampu sorot hangat dengan pantulan biru hujan"},
                costume_props=[{"character": "JI-WOO", "costume": "Gaun biru gelap dan anting perak", "props": "Dua cangkir teh", "continuity_notes": "Cangkir pertama diletakkan di meja pada awal scene"}],
            ),
        ],
    )
    result = create_muse_pack(payload)
    assert result["character_bible"][0]["appearance"] == "Rambut hitam sebahu, gaun biru gelap"
    assert result["location_bible"][0]["name"] == "Galeri Seni Ji-Woo"
    assert result["costume_prop_bible"][0]["props"] == "Dua cangkir teh"
    scene = result["scene_directions"][0]
    assert len(scene["shot_list"]) >= 2
    assert "JI-WOO" in scene["asset_briefs"][0]["generation_or_capture_prompt"]
    assert "Kau tidak seharusnya datang" in result["muse_prompt"]
    assert "Dua cangkir teh" in scene["asset_briefs"][0]["generation_or_capture_prompt"]
    assert "Dialog yang dimainkan:" not in scene["asset_briefs"][0]["generation_or_capture_prompt"]
    assert "CHARACTER BIBLE" in result["muse_prompt"]
    assert "LOCATION BIBLE" in result["muse_prompt"]
    assert "SHOT LIST" in result["muse_prompt"]


def test_muse_pack_normalizes_inner_voice_delivery_to_spoken_dialogue_with_warning():
    payload = MusePackRequest(
        title="Drama", topic="bikin naskah film drakor", content_format="youtube_long",
        duration_seconds=60, narration_only="", narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film", scenes=[MuseScene(
            scene_number=1, duration_seconds=60, narration="",
            dialogue_turns=[{"speaker": "JI-WOO", "line": "Aku mencintaimu.", "delivery": "berbisik dalam hati, suara batin"}],
            visual_direction="EXT. Halaman galeri saat dini hari.",
        )],
    )
    result = create_muse_pack(payload)
    scene = result["scene_directions"][0]
    assert scene["dialogue_turns"][0]["delivery"] == "berbisik pelan dan terdengar langsung oleh lawan bicara"
    assert scene["production_warnings"]
    assert "tidak ada monolog batin" in result["muse_prompt"]


def test_documentary_muse_pack_does_not_receive_fiction_bibles_or_dialogue_rules():
    payload = MusePackRequest(
        title="Analisis drama", topic="Analisis The Glory dan tema balas dendam",
        content_format="youtube_long", duration_seconds=60, narration_only="Narasi analisis.",
        narrative_style_id="narrative.classic_documentary", visual_profile_id="visual.cinematic_film",
        scenes=[MuseScene(scene_number=1, duration_seconds=60, narration="Narasi analisis.", visual_direction="Seoul malam hari.")],
    )
    result = create_muse_pack(payload)
    assert result["content_mode"] == "documentary_analysis"
    assert result["character_bible"] == []
    assert result["location_bible"] == []
    assert "CHARACTER BIBLE" not in result["muse_prompt"]
    assert "PERFORMA DIALOG" not in result["muse_prompt"]


def test_generate_storyboard_preserves_structured_film_continuity_fields(monkeypatch):
    monkeypatch.setattr(ai.settings, "gemini_api_key", "test-key")
    scene = {
        "scene_number": 1, "duration_seconds": 45, "narration": "",
        "dialogue_turns": [{"speaker": "NARA", "line": "Kau kembali.", "delivery": "lirih"}, {"speaker": "JUN", "line": "Aku berjanji.", "delivery": "tegas"}],
        "character_actions": "Nara berdiri dekat jendela; Jun berhenti di pintu.",
        "visual_direction": "INT. Apartemen Nara — malam.", "on_screen_text": "", "asset_prompt": "Two-shot",
        "character_profiles": [{"character_id": "nara", "name": "NARA", "appearance": "Rambut hitam sebahu"}],
        "location_continuity": {"location_id": "apt-night", "name": "Apartemen Nara", "time_and_weather": "Malam hujan"},
        "costume_props": [{"character": "NARA", "costume": "Blus putih", "props": "Surat biru"}],
        "shot_list": [{"shot": "reverse_close_up", "framing": "close-up", "subject": "NARA", "purpose": "Reaksi setelah janji Jun"}],
    }
    monkeypatch.setattr(ai, "_generate_content", lambda prompt: SimpleNamespace(text=json.dumps([scene])))
    result = ai.generate_storyboard("Screenplay dialog", 1, topic="bikin naskah film drakor")
    assert result[0]["character_profiles"][0]["name"] == "NARA"
    assert result[0]["location_continuity"]["location_id"] == "apt-night"
    assert result[0]["costume_props"][0]["costume"] == "Blus putih"
    assert result[0]["shot_list"][0]["shot"] == "reverse_close_up"


def test_screenplay_pack_flags_unexplained_character_location_and_costume_changes():
    base_profile = {"character_id": "nara", "name": "NARA", "role": "Pelukis", "appearance": "Rambut hitam panjang", "voice_and_performance": "Lembut", "distinctive_details": "Anting perak"}
    payload = MusePackRequest(
        title="Continuity", topic="bikin naskah film drakor", content_format="youtube_long",
        duration_seconds=120, narration_only="", narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film", scenes=[
            MuseScene(scene_number=1, duration_seconds=60, narration="", dialogue_turns=[{"speaker":"NARA","line":"Aku menunggu.","delivery":"lirih"}],
                visual_direction="INT. Galeri — malam.", character_profiles=[base_profile],
                location_continuity={"location_id":"gallery","name":"Galeri","interior_exterior":"Interior","time_and_weather":"Malam","set_details":"Meja kayu","lighting":"Hangat"},
                costume_props=[{"character":"NARA","costume":"Gaun biru","props":"Surat putih"}]),
            MuseScene(scene_number=2, duration_seconds=60, narration="", dialogue_turns=[{"speaker":"NARA","line":"Aku berubah.","delivery":"tegas"}],
                visual_direction="EXT. Taman — dini hari.", character_profiles=[{**base_profile,"appearance":"Rambut pirang pendek"}],
                location_continuity={"location_id":"garden","name":"Taman","interior_exterior":"Eksterior","time_and_weather":"Dini hari","set_details":"Bangku besi","lighting":"Biru"},
                costume_props=[{"character":"NARA","costume":"Jaket merah","props":"Payung hitam"}]),
        ],
    )
    result = create_muse_pack(payload)
    warnings = " ".join(result["continuity_warnings"])
    assert "appearance berbeda" in warnings
    assert "Perpindahan lokasi" in warnings
    assert "Kostum/properti NARA berubah" in warnings


def test_single_character_screenplay_uses_solo_coverage_without_invented_listener():
    scene = {
        "scene_number": 6, "narration": "",
        "dialogue_turns": [{"speaker": "MIN-JUN", "line": "Selamat tinggal, masa lalu.", "delivery": "lirih"}],
        "character_actions": "Min-jun berdiri sendirian di bawah hujan sambil menatap foto lama.",
        "visual_direction": "EXT. Halaman hanok — malam.",
        "character_profiles": [{"character_id": "min-jun", "name": "Min-jun", "appearance": "Rambut hitam pendek"}],
    }
    directed = _direct_scene(scene, {}, 0, 1, "fictional_screenplay")
    asset = _direct_asset_brief(directed, 0, "fictional_screenplay")
    assert all(item["shot"] != "master_two_shot" for item in directed["shot_list"])
    assert all(item.get("subject") != "lawan bicara" for item in directed["shot_list"])
    assert "single-character framing" in asset["generation_or_capture_prompt"]
    assert "shot-reverse-shot" not in asset["generation_or_capture_prompt"]


def test_location_lighting_and_weather_changes_do_not_create_false_set_warning():
    from app.style_engine import _screenplay_bibles
    scenes = [
        {"scene_number": 1, "location_continuity": {
            "location_id": "hanok-study", "name": "Ruang kerja hanok",
            "interior_exterior": "Interior", "time_and_weather": "Sore",
            "set_details": "Meja kayu, rak buku, jendela kertas",
            "lighting": "Cahaya sore hangat"}},
        {"scene_number": 2, "location_continuity": {
            "location_id": "hanok-study", "name": "Ruang kerja hanok",
            "interior_exterior": "Interior", "time_and_weather": "Malam",
            "set_details": "Meja kayu, rak buku, jendela kertas",
            "lighting": "Lampu meja hangat dengan bayangan lebih dalam"}},
    ]
    result = _screenplay_bibles(scenes)
    assert not any("Kontinuitas lokasi" in warning for warning in result["continuity_warnings"])


def test_omitted_prop_field_does_not_mean_prop_disappeared():
    from app.style_engine import _screenplay_bibles
    scenes = [
        {"scene_number": 1, "costume_props": [
            {"character": "MIN-JUN", "costume": "Kemeja putih", "props": "Map cokelat"}]},
        {"scene_number": 2, "costume_props": [
            {"character": "MIN-JUN", "costume": "Kemeja putih", "props": ""}]},
    ]
    result = _screenplay_bibles(scenes)
    assert not any("Kostum/properti MIN-JUN berubah" in warning for warning in result["continuity_warnings"])



def test_character_bible_merges_id_and_name_aliases_without_duplicate_profiles():
    from app.style_engine import _screenplay_bibles
    scenes = [
        {"scene_number": 1, "character_profiles": [{
            "character_id": "min-jun", "name": "Min-jun", "role": "Pengacara",
            "appearance": "Rambut hitam pendek, jas gelap",
            "voice_and_performance": "Bariton tenang", "distinctive_details": "Jam tangan kulit",
        }], "location_continuity": {"location_id": "office", "name": "Kantor"}},
        {"scene_number": 2, "character_profiles": [{
            "name": "MIN-JUN", "role": "Pengacara",
            "appearance": "", "voice_and_performance": "", "distinctive_details": "",
        }], "location_continuity": {"location_id": "office", "name": "Kantor"},
            "dialogue_turns": [{"speaker": "Min-jun", "line": "Aku kembali."}]},
    ]
    result = _screenplay_bibles(scenes)
    assert len(result["character_bible"]) == 1
    character = result["character_bible"][0]
    assert character["appearance"] == "Rambut hitam pendek, jas gelap"
    assert character["source_scenes"] == [1, 2]
    assert result["continuity_warnings"] == []


def test_structured_prop_ledger_tracks_owner_custody_placement_and_handoff():
    from app.style_engine import _screenplay_bibles
    scenes = [
        {"scene_number": 1, "costume_props": [{
            "character": "MIN-JUN", "costume": "Jas hitam",
            "prop_items": [{
                "prop_id": "brown-folder", "name": "Map cokelat",
                "owner": "MIN-JUN", "custody": "MIN-JUN",
                "placement": "Di atas meja", "state": "Tertutup",
                "action": "Meletakkan map di meja",
            }],
        }]},
        {"scene_number": 2, "costume_props": [{
            "character": "JI-HYUN", "costume": "Mantel krem",
            "prop_items": [{
                "prop_id": "brown-folder", "name": "Map cokelat",
                "owner": "MIN-JUN", "custody": "JI-HYUN",
                "placement": "Di tangan JI-HYUN", "state": "Terbuka",
                "action": "Membuka map setelah mengambilnya dari meja",
                "continuity_notes": "Serah-terima terlihat: JI-HYUN mengambil map yang ditinggalkan MIN-JUN.",
            }],
        }]},
    ]
    result = _screenplay_bibles(scenes)
    ledger = result["prop_continuity_ledger"]
    assert len(ledger) == 1
    assert ledger[0]["owner"] == "MIN-JUN"
    assert [detail["custody"] for detail in ledger[0]["scene_details"]] == ["MIN-JUN", "JI-HYUN"]
    assert ledger[0]["scene_details"][1]["placement"] == "Di tangan JI-HYUN"
    assert not any("Penguasaan properti" in warning for warning in result["continuity_warnings"])


def test_shared_set_prop_text_is_not_assigned_as_character_custody():
    from app.style_engine import _screenplay_bibles
    scenes = [
        {"scene_number": 1, "costume_props": [{
            "character": "NARA", "costume": "Gaun biru", "props": "Dua cangkir teh di meja",
        }]},
        {"scene_number": 2, "costume_props": [{
            "character": "JUN", "costume": "Jas abu-abu", "props": "Dua cangkir teh masih di meja",
        }]},
    ]
    result = _screenplay_bibles(scenes)
    assert result["prop_continuity_ledger"] == []
    assert not any("Penguasaan properti" in warning for warning in result["continuity_warnings"])


def test_screenplay_export_uses_real_newlines_and_complete_dialogue_coverage():
    payload = MusePackRequest(
        title="Uji coverage", topic="naskah film drama fiksi",
        content_format="youtube_long", duration_seconds=90, narration_only="",
        content_mode="fictional_screenplay", narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film", scenes=[MuseScene(
            scene_number=1, duration_seconds=90, narration="",
            dialogue_turns=[
                {"speaker":"MIN-JUN","line":"Kau terlambat.","delivery":"dingin"},
                {"speaker":"JI-HYUN","line":"Aku datang.","delivery":"gugup"},
                {"speaker":"MIN-JUN","line":"Duduklah.","delivery":"tegas"},
            ],
            character_actions="Min-jun berdiri di pintu; Ji-hyun duduk di kursi.",
            visual_direction="INT. Hanok — siang.",
            shot_list=[{"shot":"wide_master","framing":"wide","subject":"keduanya","purpose":"Establish ruangan"}],
        )],
    )
    result = create_muse_pack(payload)
    block = result["muse_prompt"]
    scene = result["scene_directions"][0]
    assert "\\nSCENE 1" not in block
    assert "\\nSHOT LIST:" not in block
    assert "SHOT LIST:\n-" in block
    assert sum(1 for item in scene["shot_list"] if item["shot"] == "listener_reaction") == 3
    assert any(item.get("subject") == "JI-HYUN" and item["shot"] == "listener_reaction" for item in scene["shot_list"])
    assert any(item.get("subject") == "MIN-JUN" and item["shot"] == "listener_reaction" for item in scene["shot_list"])


def test_screenplay_asset_prompt_renders_structured_blocking_as_prose():
    scene = _direct_scene({
        "scene_number": 1, "narration": "",
        "dialogue_turns": [{"speaker":"MIN-JUN","line":"Duduklah."},{"speaker":"JI-HYUN","line":"Baik."}],
        "character_actions": "[{'character_id': 'JI-HYUN', 'blocking': 'Meremas tali tas kain', 'expression': 'Gugup', 'reaction': 'Menatap Min-jun'}, {'character_id': 'MIN-JUN', 'blocking': 'Melempar map ke meja', 'expression': 'Dingin'}]",
        "visual_direction": "INT. Ruang kerja Hanok — siang.",
        "character_profiles": [{"name":"MIN-JUN","appearance":"Jas abu-abu"},{"name":"JI-HYUN","appearance":"Mantel krem"}],
    }, {}, 0, 1, "fictional_screenplay")
    asset = _direct_asset_brief(scene, 0, "fictional_screenplay")
    prompt = asset["generation_or_capture_prompt"]
    assert "character_id" not in prompt
    assert "blocking':" not in prompt
    assert "Meremas tali tas kain" in prompt
    assert "Melempar map ke meja" in prompt
    assert "bukan pengganti rangkaian shot" in prompt


def test_fictional_screenplay_canvas_uses_selected_cinematic_film_profile():
    payload = MusePackRequest(
        title="Film 16:9", topic="naskah film drama fiksi",
        content_format="youtube_long", duration_seconds=60, narration_only="",
        content_mode="fictional_screenplay", narrative_style_id="narrative.cinematic",
        visual_profile_id="visual.cinematic_film",
        channel_identity={"locked_fields":["canvas"],"default_canvas_ratio":"9:16"},
        scenes=[MuseScene(scene_number=1,duration_seconds=60,narration="",
            dialogue_turns=[{"speaker":"A","line":"Halo."}],
            visual_direction="INT. Ruang — malam.")],
    )
    result = create_muse_pack(payload)
    assert result["canvas_spec"]["aspect_ratio"] == "16:9"


def test_screenplay_asset_plan_creates_one_distinct_asset_per_shot():
    scene = {
        "scene_number": 2, "narration": "",
        "dialogue_turns": [
            {"speaker":"MIN-JUN","line":"Kau datang."},
            {"speaker":"JI-HYUN","line":"Aku harus bicara."},
        ],
        "character_actions": "Min-jun berdiri dekat jendela; Ji-hyun duduk.",
        "visual_direction": "INT. Hanok — siang.",
        "character_profiles": [
            {"name":"MIN-JUN","appearance":"Rambut hitam, jas abu-abu"},
            {"name":"JI-HYUN","appearance":"Rambut panjang, mantel krem"},
        ],
        "shot_list": [
            {"shot":"master_two_shot","framing":"wide two-shot","subject":"keduanya","purpose":"Menetapkan jarak dan posisi"},
            {"shot":"speaker_close_up","framing":"close-up","subject":"MIN-JUN","purpose":"Dialog Min-jun"},
            {"shot":"listener_reaction","framing":"reaction close-up","subject":"JI-HYUN","purpose":"Reaksi Ji-hyun"},
        ],
    }
    assets = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")
    assert len(assets) == 3
    assert [asset["asset_id"] for asset in assets] == [
        "scene-2-shot-01", "scene-2-shot-02", "scene-2-shot-03"
    ]
    assert [asset["shot_type"] for asset in assets] == [
        "master_two_shot", "speaker_close_up", "listener_reaction"
    ]
    assert all("satu shot saja" in asset["generation_or_capture_prompt"] for asset in assets)
    assert "MIN-JUN" in assets[1]["subject_brief"]
    assert "JI-HYUN" in assets[2]["subject_brief"]


def test_solo_screenplay_asset_plan_does_not_invent_listener_shots():
    scene = _direct_scene({
        "scene_number": 6, "narration": "",
        "dialogue_turns": [{"speaker":"MIN-JUN","line":"Selamat tinggal... masa lalu"}],
        "character_actions": "Min-jun menggenggam foto Polaroid.",
        "visual_direction": "EXT. Gerbang Hanok — malam.",
        "character_profiles": [{"name":"MIN-JUN","appearance":"Jas dan mantel hitam"}],
    }, {}, 0, 1, "fictional_screenplay")
    assets = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")
    shot_types = [asset["shot_type"] for asset in assets]
    assert "listener_reaction" not in shot_types
    assert all("MIN-JUN" in asset["subject_brief"] for asset in assets)



def test_per_shot_closeup_prompt_only_carries_the_focused_character():
    scene = {
        "scene_number": 2,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "MIN-JUN", "line": "Aku sudah kembali.", "delivery": "pelan"},
            {"speaker": "JI-HYUN", "line": "Terlambat.", "delivery": "dingin"},
        ],
        "character_actions": "Min-jun berdiri di dekat jendela; Ji-hyun duduk di sofa.",
        "visual_direction": "INT. Ruang keluarga hanok — sore.",
        "character_profiles": [
            {"name": "MIN-JUN", "appearance": "Rambut hitam pendek, setelan abu-abu"},
            {"name": "JI-HYUN", "appearance": "Rambut hitam panjang, gaun rajut abu-abu"},
        ],
        "costume_props": [
            {"character": "MIN-JUN", "costume": "Setelan abu-abu"},
            {"character": "JI-HYUN", "costume": "Gaun rajut abu-abu"},
        ],
        "shot_list": [
            {"shot": "speaker_close_up", "framing": "close-up", "subject": "MIN-JUN", "purpose": "Tangkap dialog MIN-JUN."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "MIN-JUN: Rambut hitam pendek, setelan abu-abu" in prompt
    assert "JI-HYUN: Rambut hitam panjang" not in prompt
    assert "MIN-JUN memakai Setelan abu-abu" in prompt
    assert "JI-HYUN memakai Gaun rajut abu-abu" not in prompt


def test_per_shot_master_prompt_keeps_all_present_characters():
    scene = {
        "scene_number": 1,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "MIN-JUN", "line": "Dengar aku.", "delivery": "tegas"},
            {"speaker": "JI-HYUN", "line": "Aku mendengar.", "delivery": "pelan"},
        ],
        "visual_direction": "INT. Ruang belajar hanok — siang.",
        "character_profiles": [
            {"name": "MIN-JUN", "appearance": "Setelan abu-abu"},
            {"name": "JI-HYUN", "appearance": "Mantel krem"},
        ],
        "shot_list": [
            {"shot": "master_two_shot", "framing": "wide two-shot", "purpose": "Tampilkan keduanya."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "MIN-JUN: Setelan abu-abu" in prompt
    assert "JI-HYUN: Mantel krem" in prompt



def test_single_character_asset_explicitly_limits_visible_cast_to_shot_subject():
    scene = {
        "scene_number": 3,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "MIN-JUN", "line": "Aku menunggumu.", "delivery": "pelan"},
            {"speaker": "JI-HYUN", "line": "Aku tahu.", "delivery": "lirih"},
        ],
        "character_actions": "Min-jun berdiri dekat jendela; Ji-hyun duduk di sofa dan menunduk.",
        "visual_direction": "INT. Ruang keluarga — sore.",
        "character_profiles": [
            {"name": "MIN-JUN", "appearance": "Setelan abu-abu"},
            {"name": "JI-HYUN", "appearance": "Gaun rajut abu-abu"},
        ],
        "shot_list": [
            {"shot": "speaker_close_up", "framing": "close-up", "subject": "MIN-JUN", "purpose": "Tangkap ekspresi Min-jun."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "tampilkan hanya subjek yang disebut untuk shot ini" in prompt
    assert "Jangan tampilkan karakter lain" in prompt


def test_single_character_asset_filters_other_character_props_but_keeps_shared_set_props():
    scene = {
        "scene_number": 4,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "MIN-JUN", "line": "Tehnya sudah dingin."},
            {"speaker": "JI-HYUN", "line": "Aku tahu."},
        ],
        "visual_direction": "INT. Ruang tamu Hanok — sore.",
        "character_profiles": [
            {"name": "MIN-JUN", "appearance": "Jas abu-abu"},
            {"name": "JI-HYUN", "appearance": "Dress rajut abu-abu"},
        ],
        "costume_props": [
            {"character": "MIN-JUN", "costume": "Jas abu-abu", "props": "Cangkir teh keramik"},
            {"character": "JI-HYUN", "costume": "Dress rajut", "props": "Tas kain kanvas"},
            {"character": "JI-HYUN", "costume": "Dress rajut", "props": "",
             "prop_items": [
                 {"name": "Meja teh", "owner": "shared", "placement": "tengah ruangan"},
                 {"name": "Surat pribadi", "owner": "JI-HYUN", "custody": "JI-HYUN"},
             ]},
        ],
        "shot_list": [
            {"shot": "speaker_close_up", "framing": "close-up", "subject": "MIN-JUN",
             "purpose": "Close-up Min-jun saat menatap cangkir."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "Cangkir teh keramik" in prompt
    assert "Tas kain kanvas" not in prompt
    assert "Meja teh" in prompt
    assert "Surat pribadi" not in prompt


def test_object_detail_asset_excludes_unrelated_cast_and_props_but_keeps_target_object():
    scene = {
        "scene_number": 2,
        "narration": "",
        "dialogue_turns": [
            {"speaker": "JI-HYUN", "line": "Karena ini."},
            {"speaker": "MIN-JUN", "line": "Itu tidak masuk akal."},
        ],
        "visual_direction": "INT. Ruang kerja Hanok.",
        "character_profiles": [
            {"name": "MIN-JUN", "appearance": "Jas abu-abu gelap"},
            {"name": "JI-HYUN", "appearance": "Mantel krem"},
        ],
        "costume_props": [
            {"character": "MIN-JUN", "costume": "Jas abu-abu", "props": "Map cokelat"},
            {"character": "JI-HYUN", "costume": "Mantel krem", "props": "Map cokelat dan surat perjanjian usang berpita hitam",
             "prop_items": [
                 {"name": "Surat perjanjian usang", "owner": "JI-HYUN", "custody": "JI-HYUN"},
                 {"name": "Meja tulis", "owner": "shared", "placement": "tengah ruangan"},
                 {"name": "Tas kain kanvas", "owner": "JI-HYUN", "custody": "JI-HYUN"},
             ]},
        ],
        "shot_list": [
            {"shot": "agreement_insert", "framing": "extreme close-up", "subject": "Surat perjanjian usang",
             "purpose": "Menekankan bukti krusial dalam plot."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "Surat perjanjian usang" in prompt
    assert "Meja tulis" in prompt
    assert "MIN-JUN memakai" not in prompt
    assert "JI-HYUN memakai" not in prompt
    assert "Tas kain kanvas" not in prompt


def test_object_insert_matches_target_prop_when_subject_includes_hand_and_action():
    scene = {
        "scene_number": 6,
        "narration": "",
        "dialogue_turns": [{"speaker": "MIN-JUN", "line": "Selamat tinggal... masa lalu."}],
        "visual_direction": "EXT. Gerbang Hanok — malam.",
        "character_profiles": [{"name": "MIN-JUN", "appearance": "Jas abu-abu dan mantel hitam"}],
        "costume_props": [
            {"character": "MIN-JUN", "costume": "Jas abu-abu dan mantel hitam",
             "props": "Foto polaroid lama berukuran kecil",
             "prop_items": [{"name": "Foto polaroid lama berukuran kecil", "owner": "MIN-JUN"}]},
        ],
        "shot_list": [
            {"shot": "polaroid_insert", "framing": "close-up",
             "subject": "Tangan Min-jun memegang foto polaroid lama",
             "purpose": "Detail simbol kenangan yang dilepaskan."},
        ],
    }
    asset = _direct_scene_asset_briefs(scene, 0, "fictional_screenplay")[0]
    prompt = asset["generation_or_capture_prompt"]
    assert "Foto polaroid lama berukuran kecil" in prompt
