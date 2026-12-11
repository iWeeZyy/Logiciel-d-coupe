#!/usr/bin/env python3
"""Point d'entree de l'interface graphique ClipFarming.

main.py (CLI) reste inchange et pleinement fonctionnel -- ceci est une
DEUXIEME facon de lancer le meme moteur, pas un remplacement.

Toute exception (y compris a l'import, ex: DLL Qt manquante) est capturee ici
et ecrite dans un fichier a cote de l'executable, PLUS affichee avec une
pause avant de rendre la main -- lance en .exe par un double-clic, la
fenetre de console se ferme normalement des que le process se termine, ce
qui rend un plantage invisible (juste "une fenetre s'ouvre puis se ferme")
si on ne force pas explicitement une pause ici.
"""
from __future__ import annotations

import sys
import traceback


def _write_crash_log(exc: BaseException) -> str:
    from core.paths import user_data_dir

    log_path = user_data_dir() / "crash_log.txt"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("ClipFarming a rencontre une erreur au demarrage.\n\n")
            traceback.print_exception(type(exc), exc, exc.__traceback__, file=f)
        return str(log_path)
    except OSError:
        return ""


def main() -> int:
    # Lance par le Planificateur de taches : Top news cine du jour, sans
    # fenetre (news_story/auto_top.py).
    if "--daily-top" in sys.argv[1:]:
        from news_story.auto_top import main_cli

        return main_cli()
    # Compilation des clips Twitch les plus vus de la semaine, sans fenetre
    # (radar/weekly_top.py) -- lancee par GitHub Actions, sur un serveur sans
    # ecran : aucun module Qt n'est importe sur ce chemin.
    if "--weekly-top" in sys.argv[1:]:
        from radar.weekly_top import main_cli as weekly_top

        return weekly_top()
    # Clip du jour (radar/daily_clip.py), meme chemin sans Qt.
    if "--daily-clip" in sys.argv[1:]:
        from radar.daily_clip import main_cli as daily_clip

        return daily_clip()
    # Bande-annonce ActuaFilms automatique (news_story/auto_trailer.py) : la
    # fenetre « Créer un visuel » y est ouverte sans ecran (Qt offscreen).
    if "--auto-trailer" in sys.argv[1:]:
        from news_story.auto_trailer import main_cli as auto_trailer

        return auto_trailer()
    # Secrets GTA 6 (gta_secrets/cli.py) : meme chemin sans Qt.
    if "--gta-secrets" in sys.argv[1:]:
        from gta_secrets.cli import main_cli as gta_secrets

        return gta_secrets()
    try:
        from gui.app import main as run_gui

        return run_gui()
    except BaseException as exc:  # noqa: BLE001 -- dernier filet avant que la fenetre ne se ferme
        print("\nClipFarming a rencontre une erreur au demarrage :\n", file=sys.stderr)
        traceback.print_exc()
        log_path = _write_crash_log(exc)
        if log_path:
            print(f"\nDetail enregistre dans : {log_path}", file=sys.stderr)
        print("\nAppuie sur Entree pour fermer cette fenetre...", file=sys.stderr)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
