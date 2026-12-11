"""Voix off francaise facultative, par ElevenLabs (API).

Demande explicite de l'utilisateur : une voix francaise quand la video en a
besoin (par exemple une video sans dialogue). Elle annonce le secret au debut
-- le titre francais deja affiche, rien d'invente -- et le son du jeu baisse
pendant qu'elle parle (compression en side-chain), puis revient.

Contrairement aux moteurs de voice_studio/tts.py (100 % locaux, aucune API),
celui-ci envoie le texte de l'annonce a ElevenLabs : il n'est utilise que si
l'utilisateur coche la voix off ET a range sa cle. La cle : variable
d'environnement ELEVENLABS_API_KEY, sinon le coffre de Windows (comme la cle
Claude, publishing/tokens.py). Jamais dans le depot ni dans les journaux.
La voix : choisie dans la liste que renvoie ElevenLabs -- les voix du compte,
plus les voix francaises de la bibliotheque ElevenLabs (marquees « (Voix FR) »,
en tete de liste). Une voix de bibliotheque est ajoutee au compte au moment
ou on la choisit. Jamais un identifiant ecrit au hasard.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from core.logging_setup import get_logger

logger = get_logger()

API = "https://api.elevenlabs.io/v1"
_KEYRING_NAME = "elevenlabs"
TIMEOUT_S = 60
LEAD_IN_S = 0.4          # la voix commence juste apres le premier plan


class VoiceoverError(Exception):
    """Message lisible par l'utilisateur."""


def load_api_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if key:
        return key
    from publishing import tokens

    return tokens.load_token(_KEYRING_NAME).strip()


def save_api_key(key: str) -> bool:
    """Range la cle dans le coffre de Windows (ou l'efface si vide). False si le
    coffre est indisponible : la cle n'est alors ecrite nulle part."""
    from publishing import tokens

    key = (key or "").strip()
    if not key:
        tokens.delete_token(_KEYRING_NAME)
        return True
    return tokens.save_token(_KEYRING_NAME, key)


def _voice_file() -> Path:
    from core.paths import user_data_dir

    return user_data_dir() / "elevenlabs_voice.json"


def load_voice(config_eleven: dict | None = None) -> tuple[str, str]:
    """(voice_id, nom) choisis dans la page Secrets GTA 6, sinon ceux de la
    config ; ("", "") si aucun."""
    import json

    try:
        data = json.loads(_voice_file().read_text(encoding="utf-8"))
        if data.get("voice_id"):
            return data["voice_id"], data.get("name", "")
    except (OSError, ValueError):
        pass
    voice_id = (config_eleven or {}).get("voice_id", "")
    return voice_id, ""


def save_voice(voice_id: str, name: str) -> None:
    import json

    path = _voice_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"voice_id": voice_id, "name": name}, ensure_ascii=False),
                    encoding="utf-8")


def announcement(title_fr: str) -> str:
    """Texte lu : le titre francais deja affiche a l'ecran. Fonction pure."""
    title = " ".join((title_fr or "").split()).rstrip(" .!?")
    return f"Secret GTA 6 : {title}." if title else ""


def build_tts_request(text: str, voice_id: str, model_id: str) -> tuple[str, dict]:
    """(url, corps JSON) de la synthese. Fonction pure."""
    if not voice_id:
        raise VoiceoverError("Choisis d'abord une voix ElevenLabs (bouton « Voix »).")
    if not text:
        raise VoiceoverError("Rien à lire : le titre français est vide.")
    return (f"{API}/text-to-speech/{voice_id}?output_format=mp3_44100_128",
            {"text": text, "model_id": model_id or "eleven_multilingual_v2"})


def _http(method: str, url: str, key: str, **kwargs):
    import requests

    try:
        response = requests.request(method, url, headers={"xi-api-key": key},
                                    timeout=TIMEOUT_S, **kwargs)
    except requests.RequestException as error:
        raise VoiceoverError(f"ElevenLabs injoignable : {error}") from None
    if response.status_code == 401:
        raise VoiceoverError("Clé ElevenLabs refusée : vérifie-la.")
    if response.status_code >= 400:
        raise VoiceoverError(f"ElevenLabs a répondu {response.status_code} : "
                             f"{response.text[:200]}")
    return response


def list_voices(key: str | None = None) -> list[tuple[str, str]]:
    """[(voice_id, nom)] des voix du compte. Leve VoiceoverError."""
    key = load_api_key() if key is None else key
    if not key:
        raise VoiceoverError("Range d'abord ta clé ElevenLabs (bouton « Clé ElevenLabs »).")
    data = _http("GET", f"{API}/voices", key).json()
    return [(v.get("voice_id", ""), v.get("name", "")) for v in data.get("voices") or []
            if v.get("voice_id")]


FR_TAG = "(Voix FR)"
LIBRARY_PAGE_SIZE = 50


@dataclass(frozen=True)
class VoiceChoice:
    """Une voix proposee dans le selecteur. ``owner_id`` non vide : voix de la
    bibliotheque ElevenLabs, a ajouter au compte avant de s'en servir."""
    voice_id: str
    name: str
    french: bool
    owner_id: str = ""

    @property
    def label(self) -> str:
        return f"{FR_TAG} {self.name}" if self.french else self.name


def _is_french(voice: dict) -> bool:
    """Voix du compte dont la langue declaree est le francais. Rien n'est
    deduit du nom : une voix sans langue declaree n'est pas marquee FR."""
    labels = voice.get("labels") or {}
    if str(labels.get("language", "")).lower() in ("fr", "french", "français"):
        return True
    if "french" in str(labels.get("accent", "")).lower():
        return True
    if str((voice.get("fine_tuning") or {}).get("language") or "").lower() == "fr":
        return True
    return any(str(v.get("language", "")).lower() == "fr"
               for v in voice.get("verified_languages") or [] if isinstance(v, dict))


def parse_choices(account: list, library: list) -> list[VoiceChoice]:
    """Voix FR d'abord (compte, puis bibliotheque), puis les autres voix du
    compte. Une voix de bibliotheque deja ajoutee au compte n'apparait qu'une
    fois. Fonction pure."""
    mine = [v for v in account if isinstance(v, dict) and v.get("voice_id")]
    added = {str((v.get("sharing") or {}).get("original_voice_id") or "") for v in mine}
    names = {str(v.get("name", "")).strip().lower() for v in mine}
    own = [VoiceChoice(v["voice_id"], v.get("name", ""), _is_french(v)) for v in mine]
    shared = [VoiceChoice(v["voice_id"], v.get("name", ""), True, v["public_owner_id"])
              for v in library
              if isinstance(v, dict) and v.get("voice_id") and v.get("public_owner_id")
              and str(v.get("language") or "fr").lower() == "fr"
              and v["voice_id"] not in added
              and str(v.get("name", "")).strip().lower() not in names]
    return ([c for c in own if c.french] + shared + [c for c in own if not c.french])


def voice_choices(key: str | None = None) -> list[VoiceChoice]:
    """Voix du compte + voix francaises de la bibliotheque ElevenLabs. Leve
    VoiceoverError si le compte ne repond pas ; une bibliotheque injoignable
    laisse seulement les voix du compte."""
    key = load_api_key() if key is None else key
    if not key:
        raise VoiceoverError("Range d'abord ta clé ElevenLabs (bouton « Clé ElevenLabs »).")
    account = _http("GET", f"{API}/voices", key).json().get("voices") or []
    try:
        library = _http("GET", f"{API}/shared-voices", key,
                        params={"language": "fr", "page_size": LIBRARY_PAGE_SIZE,
                                "sort": "usage_character_count_1y"}).json().get("voices") or []
    except (VoiceoverError, ValueError) as error:
        logger.warning("Bibliotheque ElevenLabs indisponible : %s", error)
        library = []
    return parse_choices(account, library)


def ensure_usable(choice: VoiceChoice, key: str | None = None) -> str:
    """voice_id utilisable en synthese : une voix de bibliotheque est d'abord
    ajoutee au compte. Leve VoiceoverError."""
    if not choice.owner_id:
        return choice.voice_id
    key = load_api_key() if key is None else key
    if not key:
        raise VoiceoverError("Range d'abord ta clé ElevenLabs (bouton « Clé ElevenLabs »).")
    data = _http("POST", f"{API}/voices/add/{choice.owner_id}/{choice.voice_id}", key,
                 json={"new_name": choice.name or "Voix FR"}).json()
    voice_id = data.get("voice_id") if isinstance(data, dict) else None
    if not voice_id:
        raise VoiceoverError("ElevenLabs n'a pas ajouté la voix au compte.")
    return voice_id


def synthesize(text: str, out_path: Path, *, voice_id: str, model_id: str,
               key: str | None = None) -> Path:
    """Ecrit l'annonce en MP3. Leve VoiceoverError."""
    key = load_api_key() if key is None else key
    if not key:
        raise VoiceoverError("Range d'abord ta clé ElevenLabs (bouton « Clé ElevenLabs »).")
    url, body = build_tts_request(text, voice_id, model_id)
    audio = _http("POST", url, key, json=body).content
    if not audio:
        raise VoiceoverError("ElevenLabs a renvoyé un son vide.")
    out_path = Path(out_path)
    out_path.write_bytes(audio)
    return out_path


def mix_args(video_path: str, voice_path: str, out_path: str, *, video_has_audio: bool,
             duration_s: float) -> list[str]:
    """Arguments ffmpeg (sans le binaire) : la voix posee au debut, le son du jeu
    baisse sous la voix puis revient ; image copiee telle quelle. Fonction pure."""
    delay = int(LEAD_IN_S * 1000)
    # Stereo force des deux cotes : la voix ElevenLabs est mono, et amix
    # rendait alors tout le melange en mono (premier rendu de test).
    stereo = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    voice = f"[1:a]{stereo},adelay={delay}|{delay}"
    if video_has_audio:
        # apad sur la commande : sidechaincompress s'arrete avec la plus courte
        # de ses deux entrees -- sans lui, tout le son du jeu disparaissait des
        # que la voix se taisait (constate sur le premier rendu de test).
        graph = (f"{voice},asplit=2[sc][vo];"
                 "[sc]apad[scp];"
                 f"[0:a]{stereo}[game];"
                 "[game][scp]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck];"
                 "[duck][vo]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        graph = f"{voice},apad=whole_dur={max(duration_s, 0.1):.3f}[a]"
    return ["-i", video_path, "-i", voice_path, "-filter_complex", graph,
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            "-t", f"{max(duration_s, 0.1):.3f}", "-movflags", "+faststart", out_path]


def add_voiceover(video_path: Path, out_path: Path, title_fr: str, *, voice_id: str,
                  model_id: str, cancel_token=None) -> Path:
    """Video finale avec la voix off. Leve VoiceoverError / FfmpegError."""
    import tempfile

    from video.ffmpeg_utils import has_audio_stream, run_ffmpeg, video_duration

    with tempfile.TemporaryDirectory(prefix="clipfarming_gta_voice_") as workdir:
        voice = synthesize(announcement(title_fr), Path(workdir) / "voix.mp3",
                           voice_id=voice_id, model_id=model_id)
        run_ffmpeg(mix_args(str(video_path), str(voice), str(out_path),
                            video_has_audio=has_audio_stream(str(video_path)),
                            duration_s=video_duration(str(video_path))),
                   "voix off française", cancel_token=cancel_token)
    return Path(out_path)
