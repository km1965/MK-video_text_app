# VideoText Studio Pro v5.0.0

## Le moment d'activation des animations est enfin libre

L'Intro et l'Outro ne sont plus figées au début et à la fin de la vidéo. Pour chacune,
choisissez :

- **Début** — au tout début ;
- **Milieu** — centrée au milieu de la vidéo ;
- **Fin** — collée à la fin ;
- **Personnalisé** — à la seconde exacte de votre choix (ex. `42,5`).

Chaque animation a sa propre fenêtre. Le bouton **📍 Curseur** capture la position de
l'aperçu. Le résumé affiché (`Intro 00:03.00 → 00:07.00`) correspond exactement à
l'export : aperçu et rendu final partagent le même calcul.

## Contenu de la release

| Fichier | Description |
|---|---|
| `VideoTextStudioPro.exe` | Application Windows autonome (68,5 Mo, ffmpeg inclus) |
| `icon.ico` | Icône MK Engineering multi-résolutions (16 → 256 px) |
| `logo_mk_engineering.png` | Logo 1024 × 1024 pour la documentation |

L'exécutable peut se vérifier seul :

```powershell
.\VideoTextStudioPro.exe --selftest
Get-Content "$env:TEMP\VideoTextStudioPro_selftest.txt"
```

## Validation

- **62 / 62** vérifications de la suite source, dont un export réel contrôlé image par image.
- **12 / 12** vérifications de l'auto-test de l'exécutable packagé.
- Intro et Outro testées au début, au milieu, à la fin et à une seconde personnalisée.
- Cloche, glissement et fondu vérifiés ; absence de l'Overlay hors fenêtre vérifiée.
- Versions v1 à v4 et `video_text_pro1.py` inchangées.

## Empreintes SHA-256

```
VideoTextStudioPro.exe  90131B7D2034FA920827C18205F41F23D9B5737FE6BA3CDCA52A19C28C08B5B5
video_text_pro2.py      A098E706914312DF5162F5A53F9BAAC0E8B336417CD6CF299D9412540CA4636E
```

## Installation depuis les sources

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe video_text_pro2.py
```

## Licence

MIT — © 2026 Mostafa Karim Soussi (km1965), MK Engineering.
