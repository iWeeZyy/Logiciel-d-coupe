"""Une video de secret GTA 6 montee en francais, de bout en bout.

URL YouTube -> telechargement (connexion de l'utilisateur), sous-titres
francais des dialogues (Whisper + Claude), titre francais en haut, format 9:16
(news_story/video_export.export_video : le meme montage que les
bandes-annonces), voix off ElevenLabs si demandee, legende avec le credit du
createur. Ce qui a ete fait est retenu (gta_publiees.json) pour ne jamais
remonter deux fois la meme video.
"""
from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from core.logging_setup import get_logger
from core.paths import user_data_dir

from gta_secrets import catalogue, titles

logger = get_logger()

MEMORY_FILE = user_data_dir() / "gta_publiees.json"


@dataclass
class Result:
    video: Path
    caption_path: Path
    caption: str
    title_fr: str
    voiceover: bool


def load_done(path: Path | None = None) -> set[str]:
    try:
        data = json.loads(Path(path or MEMORY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {e["video_id"] for e in data.get("done", []) if isinstance(e, dict) and e.get("video_id")}


def mark_done(entry: catalogue.Entry, title_fr: str, path: Path | None = None,
              today: date | None = None) -> None:
    path = Path(path or MEMORY_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    done = [e for e in data.get("done", []) if isinstance(e, dict)
            and e.get("video_id") != entry.video_id]
    done.append({"video_id": entry.video_id, "title": entry.title, "title_fr": title_fr,
                 "channel": entry.channel, "date": (today or date.today()).isoformat()})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"done": done}, ensure_ascii=False, indent=2), encoding="utf-8")


def channel_for(handle: str, config: dict) -> dict:
    """La chaine dans la liste des chaines autorisees, ou CatalogueError : aucune
    video n'est reprise d'une chaine absente de cette liste."""
    for channel in config.get("channels") or []:
        if (channel.get("handle") or "").lower() == (handle or "").lower():
            return channel
    raise catalogue.CatalogueError(
        f"La chaîne {handle or '(inconnue)'} n'est pas dans la liste des chaînes autorisées "
        "(config/gta_secrets.json) : ajoute-la seulement si son créateur a donné son accord.")


def produce(entry: catalogue.Entry, out_dir: Path, *, title_fr: str = "",
            voiceover: bool = False, config: dict | None = None,
            export=None, on_status=logger.info, cancel_token=None) -> Result:
    """Monte la video. `title_fr` vide : traduit par Claude. `export` : remplace
    news_story.video_export.export_video (tests). Leve TitleError,
    VostUnavailable, VoiceoverError, YouTubeDownloadError, FfmpegError."""
    from radar.top_compilation import safe_name

    config = config if config is not None else catalogue.load_config()
    channel = channel_for(entry.channel, config)
    if export is None:
        from news_story.video_export import export_video as export
    if not title_fr.strip():
        on_status("Titre français (Claude)…")
        title_fr = titles.french_title(entry.title)
    title_fr = " ".join(title_fr.split())

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = safe_name(f"GTA6 {title_fr}")[:90]
    final = out_dir / f"{stem}.mp4"
    with tempfile.TemporaryDirectory(prefix="clipfarming_gta_") as workdir:
        target = Path(workdir) / "sans_voix.mp4" if voiceover else final
        export(entry.url, str(target), title=title_fr, label=config.get("label", "SECRET GTA 6"),
               logo_path=None, text_opacity=1.0, title_scale=1.0, subtitle="",
               cta=config.get("cta", ""), french_subtitles=True, intro=False,
               on_status=on_status, cancel_token=cancel_token, min_height=0)
        if voiceover:
            from gta_secrets import voiceover as vo

            eleven = config.get("elevenlabs") or {}
            voice_id, _name = vo.load_voice(eleven)
            on_status("Voix off française (ElevenLabs)…")
            vo.add_voiceover(target, final, title_fr, voice_id=voice_id,
                             model_id=eleven.get("model_id", ""), cancel_token=cancel_token)
    text = titles.caption(title_fr, channel.get("name") or entry.channel, channel.get("handle", ""),
                          config.get("hashtags") or [])
    caption_path = final.with_suffix(".txt")
    caption_path.write_text(text, encoding="utf-8")
    mark_done(entry, title_fr)
    on_status(f"Vidéo prête : {final}")
    return Result(final, caption_path, text, title_fr, voiceover)


def entry_from_info(video_id: str, info: dict, config: dict) -> catalogue.Entry:
    """Entry d'une video donnee a la main, a condition qu'elle vienne d'une
    chaine autorisee (identifiant @ de la chaine, ou a defaut son nom). Leve
    CatalogueError sinon. Fonction pure."""
    handle = info.get("uploader_id") or info.get("channel_handle") or ""
    names = {(info.get("channel") or "").lower(), (info.get("uploader") or "").lower()} - {""}
    for channel in config.get("channels") or []:
        if (handle and handle.lower() == (channel.get("handle") or "").lower()) or \
                (channel.get("name") or "").lower() in names:
            duration = info.get("duration")
            return catalogue.Entry(video_id=video_id, title=info.get("title") or "",
                                   duration_s=float(duration) if duration else None,
                                   views=info.get("view_count"), channel=channel["handle"])
    raise catalogue.CatalogueError(
        f"Cette vidéo vient de « {info.get('channel') or handle or 'chaîne inconnue'} », "
        "qui n'est pas dans la liste des chaînes autorisées (config/gta_secrets.json).")


def entry_from_url(url: str, config: dict | None = None, *, ydl_factory=None) -> catalogue.Entry:
    """Une video donnee a la main (URL d'une chaine autorisee)."""
    from voice_studio.youtube_source import parse_video_id, watch_url

    config = config if config is not None else catalogue.load_config()
    video_id = parse_video_id(url)
    if ydl_factory is None:
        import yt_dlp

        ydl_factory = yt_dlp.YoutubeDL
    try:
        with ydl_factory({"quiet": True, "no_warnings": True, "skip_download": True,
                          "noplaylist": True}) as ydl:
            info = ydl.extract_info(watch_url(video_id), download=False) or {}
    except Exception as error:  # noqa: BLE001 -- message relaye tel quel
        raise catalogue.CatalogueError(f"Vidéo illisible : {error}") from None
    return entry_from_info(video_id, info, config)
