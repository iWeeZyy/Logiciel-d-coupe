"""Section « Secrets GTA 6 » (gta_secrets/) : selection des videos, titre et
legende, voix off ElevenLabs, enchainement -- sans reseau."""
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace as O

import pytest

from gta_secrets import catalogue, produce, titles, voiceover

CONFIG = {"channels": [{"handle": "@postmodeorg", "name": "PostMode"}], "max_duration_s": 90,
          "label": "SECRET GTA 6", "cta": "Abonne-toi 🎮", "hashtags": ["#gta6", "gtavi"],
          "elevenlabs": {"voice_id": "", "model_id": "eleven_multilingual_v2"}}


def _e(vid, title, dur=60, views=100, channel="@postmodeorg"):
    return catalogue.Entry(vid, title, dur, views, channel)


class TestCatalogue:
    def test_seulement_gta6(self):
        assert catalogue.is_gta6("GTA 6 Mandy Third Encounter")
        assert catalogue.is_gta6("Secret in GTA VI") and catalogue.is_gta6("gta6 tips")
        assert not catalogue.is_gta6("GTA 5 Online heist")
        assert not catalogue.is_gta6("Silent Hill 2 Remake")

    def test_entrees_yt_dlp(self):
        raw = [{"id": "a", "title": " GTA 6  x ", "duration": 25, "view_count": 40000},
               {"id": "a", "title": "doublon"}, {"title": "sans id"}, "pas un dict",
               {"id": "b", "title": "GTA 6 y", "duration": None, "view_count": None}]
        entries = catalogue.parse_entries(raw, channel="@c")
        assert [e.video_id for e in entries] == ["a", "b"]
        assert entries[0].title == "GTA 6 x" and entries[0].duration_s == 25.0
        assert entries[1].duration_s is None and entries[1].views is None   # jamais devine

    def test_selection(self):
        entries = [_e("1", "GTA 6 a", 30, 10), _e("2", "GTA 6 b", 200, 999),
                   _e("3", "GTA 6 c", None, 500), _e("4", "Fortnite d", 20, 9999),
                   _e("5", "GTA 6 e", 60, 50), _e("6", "GTA 6 f", 45, 70)]
        got = catalogue.select(entries, max_duration_s=90, done={"6"})
        assert [e.video_id for e in got] == ["5", "1"]          # plus vues d'abord
        assert [e.video_id for e in catalogue.select(entries, max_duration_s=None)] == \
            ["2", "3", "6", "5", "1"]
        assert len(catalogue.select(entries, max_duration_s=None, limit=2)) == 2

    def test_lecture_de_la_chaine(self):
        calls = []

        class FakeYdl:
            def __init__(self, options):
                assert options["extract_flat"] and options["skip_download"]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, url, download):
                calls.append(url)
                assert download is False
                if url.endswith("/shorts"):
                    raise RuntimeError("pas d'onglet")
                return {"entries": [{"id": "x", "title": "GTA 6 z", "duration": 20,
                                     "view_count": 5}]}

        entries = catalogue.fetch_channel("@postmodeorg", ydl_factory=FakeYdl)
        assert calls == ["https://www.youtube.com/@postmodeorg/videos",
                         "https://www.youtube.com/@postmodeorg/shorts"]
        assert entries[0].channel == "@postmodeorg"
        with pytest.raises(catalogue.CatalogueError):
            catalogue.fetch_channel("pas un handle", ydl_factory=FakeYdl)

    def test_config_livree(self):
        config = catalogue.load_config()
        assert {"handle": "@postmodeorg", "name": "PostMode"} in config["channels"]
        assert config["max_duration_s"] == 90 and "#gta6" in config["hashtags"]

    def test_textes_a_l_ecran_sans_carre_vide(self):
        """Seuls les emojis dessines en image s'affichent sur la video ; un 🎮
        dans la phrase du bas donnait un carre vide (premier rendu de test)."""
        from news_story.video_composer import _EMOJI_ICONS

        config = catalogue.load_config()
        for text in (config["label"], config["cta"]):
            assert all(ord(ch) < 0x2000 or ch in _EMOJI_ICONS for ch in text), text


class TestTitre:
    def test_accroche(self):
        assert titles.hook("GTA 6 Mandy Third Encounter — Return to Mandy's House in Chapter 2 "
                           "After Her Text (Secret Scene)") == "Mandy Third Encounter"
        assert titles.hook("GTA 6 Gas Mask Location — Free Half Respirator Mask") == \
            "Gas Mask Location"
        assert titles.hook("GTA 6 You Can Pick Up & Carry an American Flag") == \
            "You Can Pick Up & Carry an American Flag"
        assert titles.hook("GTA VI: Secret Room (Little Friend)") == "Secret Room"

    def test_reponse_claude(self):
        msg = O(stop_reason="end_turn", content=[O(type="text", text='{"titre": " « Le masque » "}')])
        assert titles.parse_response(msg) == "Le masque"
        with pytest.raises(titles.TitleError):
            titles.parse_response(O(stop_reason="refusal", content=[]))
        with pytest.raises(titles.TitleError):
            titles.parse_response(O(stop_reason="end_turn", content=[O(type="text", text="{}")]))

    def test_requete_sans_invention(self):
        req = titles.build_request("Mandy Third Encounter", "m")
        assert "n'ajoute aucune information" in req["system"]
        assert req["messages"][0]["content"].endswith("Mandy Third Encounter")

    def test_sans_cle(self, monkeypatch):
        from news_story import ai_summary

        monkeypatch.setattr(ai_summary, "load_api_key", lambda: "")
        with pytest.raises(titles.TitleError, match="clé API Claude"):
            titles.french_title("GTA 6 x")

    def test_legende_avec_credit(self):
        text = titles.caption("Troisième rencontre avec Mandy", "PostMode", "@postmodeorg",
                              ["#gta6", "gtavi"])
        assert text.startswith("🎮 Troisième rencontre avec Mandy")
        assert "🎥 Vidéo : PostMode (youtube.com/@postmodeorg)" in text
        assert text.rstrip().endswith("#gta6 #gtavi")


class TestVoixOff:
    def test_annonce_et_requete(self):
        assert voiceover.announcement("Le masque à gaz !") == "Secret GTA 6 : Le masque à gaz."
        url, body = voiceover.build_tts_request("Bonjour", "VOIX123", "")
        assert url.endswith("/text-to-speech/VOIX123?output_format=mp3_44100_128")
        assert body == {"text": "Bonjour", "model_id": "eleven_multilingual_v2"}
        with pytest.raises(voiceover.VoiceoverError, match="voix"):
            voiceover.build_tts_request("Bonjour", "", "m")

    def test_cle_absente(self, monkeypatch):
        monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
        from publishing import tokens

        monkeypatch.setattr(tokens, "load_token", lambda name: "")
        with pytest.raises(voiceover.VoiceoverError, match="clé ElevenLabs"):
            voiceover.synthesize("x", Path("y.mp3"), voice_id="v", model_id="m")

    def test_cle_par_variable_d_environnement(self, monkeypatch):
        monkeypatch.setenv("ELEVENLABS_API_KEY", " sk_test ")
        assert voiceover.load_api_key() == "sk_test"

    def test_voix_memorisee(self, tmp_path, monkeypatch):
        monkeypatch.setattr(voiceover, "_voice_file", lambda: tmp_path / "v.json")
        assert voiceover.load_voice({"voice_id": "cfg"}) == ("cfg", "")
        voiceover.save_voice("abc", "Léa")
        assert voiceover.load_voice({"voice_id": "cfg"}) == ("abc", "Léa")

    def test_voix_fr_en_tete_et_marquees(self):
        account = [
            {"voice_id": "en1", "name": "Rachel", "labels": {"accent": "american"}},
            {"voice_id": "fr1", "name": "Léa", "labels": {"language": "fr"}},
            {"voice_id": "fr2", "name": "Paul", "verified_languages": [{"language": "fr"}]},
            {"voice_id": "add1", "name": "Nicolas", "labels": {"accent": "parisian french"},
             "sharing": {"original_voice_id": "libA"}},
            {"voice_id": ""},
        ]
        library = [
            {"voice_id": "libA", "public_owner_id": "o1", "name": "Nicolas", "language": "fr"},
            {"voice_id": "libB", "public_owner_id": "o2", "name": "Camille", "language": "fr"},
            {"voice_id": "libC", "public_owner_id": "o3", "name": "John", "language": "en"},
            {"voice_id": "libD", "name": "Sans proprietaire", "language": "fr"},
            {"voice_id": "libE", "public_owner_id": "o5", "name": "léa"},   # meme nom qu'une du compte
        ]
        choices = voiceover.parse_choices(account, library)
        assert [c.label for c in choices] == ["(Voix FR) Léa", "(Voix FR) Paul",
                                              "(Voix FR) Nicolas", "(Voix FR) Camille", "Rachel"]
        assert [c.owner_id for c in choices] == ["", "", "", "o2", ""]

    def test_liste_avec_bibliotheque(self, monkeypatch):
        calls = []

        def fake_http(method, url, key, **kw):
            calls.append((method, url, kw))
            if url.endswith("/shared-voices"):
                return O(json=lambda: {"voices": [{"voice_id": "libB", "public_owner_id": "o2",
                                                   "name": "Camille", "language": "fr"}]})
            return O(json=lambda: {"voices": [{"voice_id": "en1", "name": "Rachel"}]})

        monkeypatch.setattr(voiceover, "_http", fake_http)
        choices = voiceover.voice_choices(key="k")
        assert [c.label for c in choices] == ["(Voix FR) Camille", "Rachel"]
        assert calls[1][2]["params"]["language"] == "fr"

    def test_bibliotheque_indisponible_garde_le_compte(self, monkeypatch):
        def fake_http(method, url, key, **kw):
            if url.endswith("/shared-voices"):
                raise voiceover.VoiceoverError("ElevenLabs a répondu 403")
            return O(json=lambda: {"voices": [{"voice_id": "fr1", "name": "Léa",
                                               "labels": {"language": "fr"}}]})

        monkeypatch.setattr(voiceover, "_http", fake_http)
        assert [c.label for c in voiceover.voice_choices(key="k")] == ["(Voix FR) Léa"]

    def test_voix_de_bibliotheque_ajoutee_au_compte(self, monkeypatch):
        calls = []

        def fake_http(method, url, key, **kw):
            calls.append((method, url, kw.get("json")))
            return O(json=lambda: {"voice_id": "NOUVEAU"})

        monkeypatch.setattr(voiceover, "_http", fake_http)
        own = voiceover.VoiceChoice("fr1", "Léa", True)
        assert voiceover.ensure_usable(own, key="k") == "fr1" and calls == []
        shared = voiceover.VoiceChoice("libB", "Camille", True, "o2")
        assert voiceover.ensure_usable(shared, key="k") == "NOUVEAU"
        assert calls == [("POST", f"{voiceover.API}/voices/add/o2/libB", {"new_name": "Camille"})]

    def test_arguments_de_mixage(self):
        with_audio = voiceover.mix_args("v.mp4", "voix.mp3", "out.mp4", video_has_audio=True,
                                        duration_s=25)
        graph = with_audio[with_audio.index("-filter_complex") + 1]
        assert "sidechaincompress" in graph and "amix=inputs=2:duration=first" in graph
        assert with_audio[with_audio.index("-c:v") + 1] == "copy"
        silent = voiceover.mix_args("v.mp4", "voix.mp3", "out.mp4", video_has_audio=False,
                                    duration_s=12.5)
        assert "apad=whole_dur=12.500" in silent[silent.index("-filter_complex") + 1]

    @pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                        reason="ffmpeg absent")
    def test_vrai_mixage(self, tmp_path):
        video, voice, out = tmp_path / "v.mp4", tmp_path / "voix.mp3", tmp_path / "out.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc=size=320x568:rate=25:duration=3", "-f", "lavfi", "-i",
                        "sine=frequency=220:duration=3", "-shortest", "-c:v", "libx264",
                        "-c:a", "aac", str(video)], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "sine=frequency=880:duration=1", str(voice)], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error",
                        *voiceover.mix_args(str(video), str(voice), str(out),
                                            video_has_audio=True, duration_s=3.0)], check=True)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                "stream=codec_type:format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True, check=True).stdout
        assert "video" in probe and "audio" in probe
        assert abs(float(probe.strip().splitlines()[-1]) - 3.0) < 0.2
        # Le son du jeu continue APRES la voix (1 s) : premier rendu de test,
        # tout l'audio s'arretait avec elle.
        tail = subprocess.run(["ffmpeg", "-nostats", "-ss", "2.0", "-t", "0.8", "-i", str(out),
                               "-vn", "-af", "volumedetect", "-f", "null", "-"],
                              capture_output=True, text=True).stderr
        assert "mean_volume" in tail and "-91" not in tail
        layout = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                                 "-show_entries", "stream=channels", "-of", "csv=p=0", str(out)],
                                capture_output=True, text=True, check=True).stdout.strip()
        assert layout == "2"                     # stereo conserve (voix mono)


class TestMontage:
    def test_chaine_non_autorisee_refusee(self, tmp_path):
        with pytest.raises(catalogue.CatalogueError, match="chaînes autorisées"):
            produce.produce(_e("1", "GTA 6 x", channel="@inconnu"), tmp_path, title_fr="T",
                            config=CONFIG, export=lambda *a, **k: None)

    def test_video_donnee_a_la_main(self):
        info = {"title": "GTA 6 x", "uploader_id": "@PostModeOrg", "duration": 30}
        assert produce.entry_from_info("abc", info, CONFIG).channel == "@postmodeorg"
        assert produce.entry_from_info("abc", {"title": "t", "channel": "PostMode"},
                                       CONFIG).video_id == "abc"
        with pytest.raises(catalogue.CatalogueError, match="chaînes autorisées"):
            produce.entry_from_info("abc", {"title": "t", "channel": "Autre",
                                            "uploader_id": "@autre"}, CONFIG)

    def test_enchainement(self, tmp_path, monkeypatch):
        monkeypatch.setattr(produce, "MEMORY_FILE", tmp_path / "gta_publiees.json")
        calls = {}

        def fake_export(url, out, **kwargs):
            calls.update(url=url, out=out, **kwargs)
            Path(out).write_bytes(b"mp4")
            return out

        result = produce.produce(_e("vid1", "GTA 6 Gas Mask Location — Free"), tmp_path / "out",
                                 title_fr="Où trouver le masque à gaz", config=CONFIG,
                                 export=fake_export, on_status=lambda m: None)
        assert calls["url"] == "https://www.youtube.com/watch?v=vid1"
        assert calls["title"] == "Où trouver le masque à gaz" and calls["label"] == "SECRET GTA 6"
        assert calls["french_subtitles"] is True and calls["intro"] is False
        assert calls["cta"] == "Abonne-toi 🎮" and calls["logo_path"] is None
        assert result.video.exists() and result.video.parent == tmp_path / "out"
        assert "PostMode (youtube.com/@postmodeorg)" in result.caption_path.read_text("utf-8")
        assert produce.load_done(tmp_path / "gta_publiees.json") == {"vid1"}

    def test_titre_traduit_si_absent(self, tmp_path, monkeypatch):
        monkeypatch.setattr(produce, "MEMORY_FILE", tmp_path / "m.json")
        monkeypatch.setattr(titles, "french_title", lambda t: "Titre traduit")
        result = produce.produce(_e("v", "GTA 6 x"), tmp_path,
                                 config=CONFIG, on_status=lambda m: None,
                                 export=lambda url, out, **k: Path(out).write_bytes(b"x"))
        assert result.title_fr == "Titre traduit"

    def test_avec_voix_off(self, tmp_path, monkeypatch):
        monkeypatch.setattr(produce, "MEMORY_FILE", tmp_path / "m.json")
        monkeypatch.setattr(voiceover, "load_voice", lambda cfg: ("VOIX", "Léa"))
        seen = {}

        def fake_voice(src, final, title_fr, *, voice_id, model_id, cancel_token=None):
            seen.update(src=Path(src), voice_id=voice_id, model_id=model_id, title=title_fr)
            Path(final).write_bytes(Path(src).read_bytes() + b"+voix")
            return Path(final)

        monkeypatch.setattr(voiceover, "add_voiceover", fake_voice)
        result = produce.produce(_e("v", "GTA 6 x"), tmp_path, title_fr="Titre", voiceover=True,
                                 config=CONFIG, on_status=lambda m: None,
                                 export=lambda url, out, **k: Path(out).write_bytes(b"x"))
        assert seen["voice_id"] == "VOIX" and seen["model_id"] == "eleven_multilingual_v2"
        assert seen["src"].name == "sans_voix.mp4"
        assert result.video.read_bytes() == b"x+voix" and result.voiceover


def test_ligne_de_commande_liste(monkeypatch, capsys, tmp_path):
    from gta_secrets import cli

    monkeypatch.setattr(produce, "MEMORY_FILE", tmp_path / "m.json")
    monkeypatch.setattr(catalogue, "fetch_channel",
                        lambda handle: [_e("a", "GTA 6 court", 30, 9), _e("b", "GTA 6 long", 300, 99)])
    assert cli.main_cli(["--gta-secrets", "--liste"]) == 0
    out = capsys.readouterr().out
    assert "1 vidéo(s) GTA 6 candidate(s)" in out and "watch?v=a" in out and "watch?v=b" not in out
