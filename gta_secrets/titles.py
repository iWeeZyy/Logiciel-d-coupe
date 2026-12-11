"""Titre francais court et legende Instagram d'un secret GTA 6.

Le titre YouTube anglais est long et descriptif (« GTA 6 Mandy Third Encounter
— Return to Mandy's House in Chapter 2 After Her Text (Secret Scene) ») : on
garde l'accroche (avant le tiret, sans « GTA 6 », que l'etiquette affiche deja)
et Claude la traduit, sans rien inventer, les noms propres conserves. La meme
cle API que les sous-titres (news_story/ai_summary.py).
"""
from __future__ import annotations

import json
import re

_PREFIX_RE = re.compile(r"^\s*(gta\s?(6|vi)|grand theft auto\s(6|vi))\s*[:\-–—|]?\s*", re.I)
_SPLIT_RE = re.compile(r"\s+[—–|]\s+|\s+-\s+|\s*\(")
MAX_TITLE_CHARS = 60

_SYSTEM = (
    "Tu traduis en français le titre d'une vidéo d'astuce ou de secret du jeu GTA 6, "
    "pour une vidéo Instagram. Titre court et accrocheur (60 caractères au plus), "
    "fidèle au sens : n'ajoute aucune information absente du titre. Garde tels quels "
    "les noms propres du jeu (personnages, lieux, véhicules, marques : Jason, Lucia, "
    "Mandy, Vice City, Leonida…). Pas de guillemets, pas d'emoji, pas de « GTA 6 »."
)


class TitleError(Exception):
    """Message lisible par l'utilisateur."""


def hook(title: str) -> str:
    """Accroche du titre anglais : sans le prefixe « GTA 6 », coupee au premier
    tiret long ou parenthese. Fonction pure."""
    text = " ".join((title or "").split())
    text = _PREFIX_RE.sub("", text)
    text = _SPLIT_RE.split(text, maxsplit=1)[0].strip(" -–—|:")
    return text or " ".join((title or "").split())


def build_request(english: str, model: str) -> dict:
    return {
        "model": model,
        "max_tokens": 300,
        "system": _SYSTEM,
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": {
            "type": "object",
            "properties": {"titre": {"type": "string"}},
            "required": ["titre"], "additionalProperties": False}}},
        "messages": [{"role": "user", "content": f"Titre : {english}"}],
    }


def parse_response(message) -> str:
    if getattr(message, "stop_reason", None) == "refusal":
        raise TitleError("Claude a refusé de traduire ce titre.")
    for block in getattr(message, "content", None) or []:
        if getattr(block, "type", "") == "text":
            try:
                title = json.loads(block.text).get("titre")
            except (ValueError, AttributeError):
                break
            title = " ".join(str(title or "").split()).strip(" «»\"'")
            if title:
                return title[:MAX_TITLE_CHARS].rstrip()
            break
    raise TitleError("Traduction du titre inattendue : réessaie.")


def french_title(english_title: str) -> str:
    """Titre francais court. Leve TitleError (pas de cle, API en erreur)."""
    from news_story import ai_summary

    key = ai_summary.load_api_key()
    if not key:
        raise TitleError("Le titre français demande une clé API Claude "
                         "(bouton « 🔑 IA Claude » de l'onglet News), "
                         "ou tape le titre toi-même.")
    try:
        message = ai_summary.call_api(build_request(hook(english_title), ai_summary.load_model()),
                                      key, timeout_s=60)
    except ai_summary.AiSummaryError as error:
        raise TitleError(str(error)) from None
    return parse_response(message)


def caption(title_fr: str, channel_name: str, handle: str, hashtags) -> str:
    """Legende Instagram : titre, credit du createur (obligatoire : c'est son
    travail, repris avec son accord), hashtags. Fonction pure."""
    tags = " ".join(t if t.startswith("#") else f"#{t}" for t in hashtags or ())
    credit = f"🎥 Vidéo : {channel_name} (youtube.com/{handle})" if handle else \
        f"🎥 Vidéo : {channel_name}"
    return f"🎮 {title_fr}\n\n{credit}\n\n{tags}".strip() + "\n"
