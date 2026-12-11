"""`gui_main.py --gta-secrets` : la section Secrets GTA 6 sans fenetre.

  --liste              affiche les videos GTA 6 candidates (les plus vues d'abord)
  --video URL          monte cette video (chaine autorisee seulement)
  --nombre N           monte les N videos candidates les plus vues (defaut 1)
  --titre "..."        titre francais impose (sinon traduit par Claude)
  --voix               ajoute la voix off francaise ElevenLabs
  --chaine @nom        chaine autorisee (defaut : la premiere de la config)
  --max-duree S        duree maximale en secondes (0 = sans limite)
  --sortie DOSSIER     dossier des videos (defaut : output/gta_secrets)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core.paths import user_data_dir


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gui_main.py --gta-secrets", add_help=True)
    p.add_argument("--gta-secrets", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--liste", action="store_true")
    p.add_argument("--video", default="")
    p.add_argument("--nombre", type=int, default=1)
    p.add_argument("--titre", default="")
    p.add_argument("--voix", action="store_true")
    p.add_argument("--chaine", default="")
    p.add_argument("--max-duree", type=float, default=None)
    p.add_argument("--sortie", default="")
    return p


def main_cli(argv=None) -> int:
    from gta_secrets import catalogue, produce

    args = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    try:
        config = catalogue.load_config()
        channels = config.get("channels") or []
        if not channels:
            raise catalogue.CatalogueError("Aucune chaîne autorisée dans config/gta_secrets.json.")
        channel = produce.channel_for(args.chaine, config) if args.chaine else channels[0]
        out_dir = Path(args.sortie) if args.sortie else user_data_dir() / "output" / "gta_secrets"
        max_d = config.get("max_duration_s", 90) if args.max_duree is None else args.max_duree
        max_d = None if not max_d else max_d

        if args.video:
            entries = [produce.entry_from_url(args.video, config)]
        else:
            print(f"Lecture de la chaîne {channel['handle']}…")
            entries = catalogue.select(catalogue.fetch_channel(channel["handle"]),
                                       max_duration_s=max_d, done=produce.load_done())
            if args.liste:
                print(f"{len(entries)} vidéo(s) GTA 6 candidate(s) :")
                for e in entries[:50]:
                    dur = f"{e.duration_s:.0f} s" if e.duration_s else "? s"
                    print(f"  {e.views or 0:>7} vues | {dur:>6} | {e.url} | {e.title}")
                return 0
            entries = entries[:max(args.nombre, 1)]
            if not entries:
                print("Résultat : rien — aucune vidéo GTA 6 nouvelle et assez courte.")
                return 0

        for entry in entries:
            print(f"Vidéo : {entry.title} ({entry.url})")
            result = produce.produce(entry, out_dir, title_fr=args.titre if args.video else "",
                                     voiceover=args.voix, config=config, on_status=print)
            print(f"Titre français : {result.title_fr}")
            print(f"Légende : {result.caption_path}")
        print("Résultat : produit")
        return 0
    except Exception as error:  # noqa: BLE001 -- message lisible, code de sortie
        print(f"Résultat : erreur — {error}")
        return 1
