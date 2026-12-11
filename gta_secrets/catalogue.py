"""Videos GTA 6 d'une chaine YouTube autorisee.

Lecture de la liste publique de la chaine par yt-dlp (« extract_flat » : titres,
durees et vues, sans rien telecharger), puis selection PURE : videos GTA 6,
assez courtes pour un Reel, pas encore faites, les plus vues d'abord.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from core.logging_setup import get_logger
from core.paths import app_base_dir

logger = get_logger()

CONFIG_FILE = app_base_dir() / "config" / "gta_secrets.json"

# « GTA 6 », « GTA VI », « GTA6 », « Grand Theft Auto VI » -- mot entier :
# « GTA 5 » ou « GTA Online » seuls ne passent pas.
_GTA6_RE = re.compile(r"\b(gta\s?(6|vi)|grand theft auto\s(6|vi))\b", re.I)


class CatalogueError(Exception):
    """Message lisible par l'utilisateur."""


@dataclass(frozen=True)
class Entry:
    video_id: str
    title: str
    duration_s: float | None
    views: int | None
    channel: str = ""

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"


def load_config(path: Path | None = None) -> dict:
    try:
        return json.loads(Path(path or CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CatalogueError(f"Configuration Secrets GTA 6 illisible : {error}") from error


def is_gta6(title: str) -> bool:
    return bool(_GTA6_RE.search(title or ""))


def parse_entries(raw_entries, channel: str = "") -> list[Entry]:
    """Entrees « extract_flat » de yt-dlp -> Entry. Fonction pure : ce qui n'a
    pas d'identifiant ou de titre est ignore, une duree/des vues absentes
    restent None (jamais devinees)."""
    out, seen = [], set()
    for raw in raw_entries or ():
        if not isinstance(raw, dict):
            continue
        video_id, title = raw.get("id") or "", " ".join((raw.get("title") or "").split())
        if not video_id or not title or video_id in seen:
            continue
        seen.add(video_id)
        duration = raw.get("duration")
        views = raw.get("view_count")
        out.append(Entry(video_id=video_id, title=title,
                         duration_s=float(duration) if isinstance(duration, (int, float)) else None,
                         views=int(views) if isinstance(views, (int, float)) else None,
                         channel=channel))
    return out


def select(entries, *, max_duration_s: float | None = 90, done: set[str] | frozenset = frozenset(),
           limit: int | None = None) -> list[Entry]:
    """Videos GTA 6, pas encore faites, d'au plus `max_duration_s` (None = sans
    limite ; une duree inconnue est ecartee si une limite existe), les plus
    vues d'abord. Fonction pure."""
    keep = [e for e in entries
            if is_gta6(e.title) and e.video_id not in done
            and (max_duration_s is None
                 or (e.duration_s is not None and e.duration_s <= max_duration_s))]
    keep.sort(key=lambda e: e.views if e.views is not None else -1, reverse=True)
    return keep[:limit] if limit else keep


def fetch_channel(handle: str, *, ydl_factory=None) -> list[Entry]:
    """Videos et Shorts publics de la chaine. Leve CatalogueError."""
    handle = (handle or "").strip()
    if not re.fullmatch(r"@[A-Za-z0-9._-]{3,100}", handle):
        raise CatalogueError(f"Nom de chaîne invalide : {handle!r} (attendu : @nom).")
    if ydl_factory is None:
        try:
            import yt_dlp
        except ImportError as error:
            raise CatalogueError("yt-dlp n'est pas installé : pip install -r requirements.txt") \
                from error
        ydl_factory = yt_dlp.YoutubeDL
    options = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
               "skip_download": True}
    entries: list = []
    for tab in ("videos", "shorts"):
        url = f"https://www.youtube.com/{handle}/{tab}"
        try:
            with ydl_factory(options) as ydl:
                info = ydl.extract_info(url, download=False) or {}
        except Exception as error:  # noqa: BLE001 -- un onglet absent n'est pas fatal
            logger.warning(f"Liste {tab} de {handle} illisible : {error}")
            continue
        entries += list(info.get("entries") or [])
    if not entries:
        raise CatalogueError(f"Aucune vidéo lue sur la chaîne {handle} (connexion ? "
                             "YouTube indisponible ?).")
    return parse_entries(entries, channel=handle)
