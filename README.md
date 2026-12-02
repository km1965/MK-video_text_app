# VideoText Studio Pro — v5

**Incrustation de texte et animations YouTube (Intro / Outro) à l'instant choisi.**
Application Windows avec interface CustomTkinter, rendu MoviePy / ffmpeg, livrée en
script Python et en exécutable autonome.

<p align="center">
  <img src="assets/logo_mk_engineering.png" alt="MK Engineering" width="240">
</p>

> **Règle du projet :** les versions existantes ne sont jamais modifiées.
> La v5 vit dans `video_text_pro2.py` ; `video_text_pro1.py` et les v1–v4 restent intacts.

## Nouveauté principale : le moment d'activation est libre

Avant, l'Intro était collée au début de la vidéo et l'Outro à la fin. Désormais,
pour **l'Intro comme pour l'Outro**, quatre modes sont disponibles :

| Mode | Effet |
|---|---|
| **Début** | L'animation apparaît à `0 s` |
| **Milieu** | L'animation est centrée sur le milieu de la vidéo |
| **Fin** | L'animation se termine avec la vidéo |
| **Personnalisé** | L'animation démarre à la seconde exacte saisie (ex. `42,5`) |

Chaque animation a **sa propre fenêtre** : on peut par exemple mettre l'Intro au
début, l'Outro à `3 min 12`, ou les deux au milieu. Le bouton **📍 Curseur**
capture la position courante de l'aperçu pour créer un mode personnalisé en un clic.

### Ce que fait la fenêtre choisie

- La bannière **glisse depuis le bas**, la cloche **sonne**, puis un **fondu de sortie** termine l'animation.
- L'aperçu, le résumé (`Intro 00:03.00 → 00:07.00`) et l'export utilisent la **même fonction**
  `resoudre_fenetre()` : le rendu final est fidèle à ce qui est affiché.
- Si la durée demandée dépasse la fin de la vidéo, elle est **raccourcie automatiquement** et
  l'interface l'indique (`raccourcie`).
- Si la seconde choisie est trop proche de la fin (moins de `0,3 s` restante), l'export est
  refusé avec un message clair au lieu de produire une animation invisible.

## Fonctionnalités

- Texte principal : contenu, police (`.ttf` / `.otf`), taille, couleur, contour, fond,
  position, début, durée, fondus d'entrée/sortie.
- Intro et Outro YouTube indépendantes : texte, couleur de bannière, cloche animée,
  icône personnalisée, durée et **moment d'activation**.
- Aperçu vidéo avec curseur, boutons **Intro / Milieu / Outro** pour sauter aux zones utiles.
- Export H.264 + AAC, annulation propre, nettoyage du fichier incomplet.
- Icône **MK Engineering** multi-résolutions (16 → 256 px) et logo 1024 px.
- Exécutable Windows autonome : Python, MoviePy et ffmpeg sont embarqués.

## Lancement

### Exécutable (recommandé pour les utilisateurs)

```powershell
.\dist\VideoTextStudioPro.exe
```

ou double-clic sur `Lancer_VideoTextStudioPro.bat`.

L'exécutable peut vérifier son installation tout seul (icône, ffmpeg embarqué, rendu réel) :

```powershell
.\dist\VideoTextStudioPro.exe --selftest
Get-Content "$env:TEMP\VideoTextStudioPro_selftest.txt"
```

Code de sortie `0` = toutes les vérifications sont passées.

### Depuis les sources

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe video_text_pro2.py
```

ou double-clic sur `Lancer_video_text_pro2.bat`.

## Construire l'exécutable

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

Le script enchaîne : régénération de l'icône → tests complets → PyInstaller
(`--onefile --windowed`, icône et métadonnées Windows). Résultat :
`dist\VideoTextStudioPro.exe` (≈ 69 Mo).

L'icône et le logo sont régénérables à tout moment :

```powershell
.\.venv\Scripts\python.exe generer_icone.py
```

## Tests

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe test_video_text_pro2.py
```

La suite couvre le calcul des fenêtres, l'icône, l'interface réelle, l'aperçu et un
**export vidéo de bout en bout** avec extraction d'images pour vérifier la présence de
l'Intro, de l'Outro, de la cloche et du texte principal aux instants attendus.

| Suite | Résultat |
|---|---|
| Tests source (`test_video_text_pro2.py`) | **62 / 62** vérifications |
| Auto-test de l'exécutable (`--selftest`) | **12 / 12** vérifications |

Détail des campagnes dans [`BILAN_V5.md`](BILAN_V5.md).

## Structure du projet

| Fichier | Rôle |
|---|---|
| `video_text_pro2.py` | Application v5 (source principal) |
| `video_text_pro1.py` | Version pro précédente, intacte |
| `video_text_app.py`, `_v2`, `_v3`, `_v4` | Historique v1–v4, intact |
| `generer_icone.py` | Générateur de l'icône et du logo MK Engineering |
| `icon.ico` | Icône multi-résolutions de l'application et de l'exe |
| `assets/logo_mk_engineering.png` | Logo 1024 px pour la documentation |
| `assets/icone_apercu.png` | Planche de contrôle des tailles 16 → 128 px |
| `test_video_text_pro2.py` | Suite de tests complète |
| `build_exe.ps1`, `version_info.txt` | Build et métadonnées Windows |
| `Lancer_video_text_pro2.bat` | Lancement depuis les sources |
| `Lancer_VideoTextStudioPro.bat` | Lancement de l'exécutable |
| `requirements.txt` / `requirements-build.txt` | Dépendances runtime / build |
| `CHANGELOG.md` | Journal des versions |
| `LICENSE` | Licence MIT |

## Notes techniques

- Le calcul de fenêtre est centralisé dans `resoudre_fenetre(mode, duree, duree_video, seconde)`.
- À l'export, tous les réglages Tk sont **figés dans un dictionnaire** avant le lancement du
  thread d'encodage : aucun accès Tkinter depuis ce thread.
- Les callbacks de progression remontent par une file d'attente consommée par `after()`.
- Le rendu des bannières est fait en Pillow (RGBA), puis composé par MoviePy.
- `chemin_ressource()` gère les ressources aussi bien en script qu'en exécutable PyInstaller.

## Licence

Distribué sous **licence MIT**. Voir [`LICENSE`](LICENSE).

© 2026 Mostafa Karim Soussi (km1965) — MK Engineering.
