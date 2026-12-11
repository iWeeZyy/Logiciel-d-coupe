"""Section « Secrets GTA 6 » : reprendre les videos d'astuces / secrets d'une
chaine YouTube dont le createur a donne son accord, et les monter en francais
pour Instagram (Reels 9:16).

Rien n'est refait a cote de l'existant : le telechargement, la transcription,
la traduction des repliques et le montage 9:16 sont ceux des bandes-annonces
(news_story/video_export.export_video). Ce paquet ne fait que :
- lister les videos GTA 6 de la chaine (catalogue.py) ;
- traduire leur titre en un titre francais court (titles.py) ;
- ajouter, si demande, une voix off francaise ElevenLabs (voiceover.py) ;
- enchainer le tout et retenir ce qui a deja ete fait (produce.py).

Le telechargement YouTube se fait depuis la connexion de l'utilisateur
(l'application tourne sur son PC) : rien ici ne contourne une protection.
"""
