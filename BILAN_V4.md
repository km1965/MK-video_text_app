# Bilan v4 — VideoText Studio Pro

## État final

Version **video_text_app_v4.py** (hash `C9D9B0035F09E6B1FA7529C279235A7FF6C7A4E85F43C39D506C2DA1BC8F09F8`) livrée avec :

- Icône fenêtre `icon.ico` (2,7 Ko, 16×16–32×32–64×64)
- `README_v4.md` complet
- Panneau « 5. Qualité d'export » avec tous les réglages
- Moteur ffmpeg direct intégré, qualité CRF/débit cible, preset x264, audio
- Texte rendu à l'échelle de sortie (WYSIWYG pixel précis)
- Annulation propre, repli automatique MoviePy

## Résumé chiffré

| Métrique | Résultat |
|---|---|
| Tests v4 | 35/35 réussis |
| Non-régression v3 | 12/12 réussis (inchangé) |
| Dimensions (5 résolutions) | Toutes exactes, paires |
| Texte proportionnel 1080p→720p | Écarts ≤ 0,3 px |
| CRF 18 vs 30 | Poids ×3,66 ; PSNR ≈ 34 dB |
| Débit cible 3 Mbps | Mesuré 2,94 Mbps (écart 2,1 %) |
| Préset ultrafast vs slow | 1,98 s vs 6,78 s ; poids 4,21 Mo vs 1,67 Mo |
| Annulation 1080p | 0,17 s ; 0 fichier résiduel |
| Temps de rendu (5 s, 720p) | ffmpeg ~3–4 s ; MoviePy ~15–25 s (×5–6) |
| Fichiers TEMP_MPY résiduels | 0 (nettoyage actif) |
| Hashes v1/v2/v3 | Conservés (intact) |

## Nouveautés v4

1. Résolution : Source / 1080p / 720p / 480p / 360p (mise à l'échelle boîte, dims paires)
2. Qualité : CRF 18/21/23/26/30 ou débit cible Mbps
3. Preset x264 : ultrafast / veryfast / medium / slow
4. Audio : 128 / 192 / 256 kbps
5. Résumé « Sortie : … · CRF … · … · audio … kbps »
6. Texte dimensionné proportionnel à la sortie (police, contour, marges)
7. Icône fenêtre

## Non-modifié

- `video_text_app.py` (v1) : hash `FAE8845A64BCC8A7A0ECE97A1F982D9ABD94F4791C47C984D59B250BA6D42EDB` — intact
- `video_text_app_v2.py` : hash `FC69AA5626003875EFB35EEDD652E48F8D1836BFF8BF2892A1B103AB2FAACD55` — inchangé
- `video_text_app_v3.py` : hash `9F8E3C3C6F1AFC08C2A55645D867FFEFB4EFEAF752391D13962972924DD5B019` — inchangé

## Fichiers ajoutés/modifiés

- `video_text_app_v4.py` (nouvelle version)
- `icon.ico` (icône fenêtre)
- `README_v4.md` (documentation)
- `BILAN_V4.md` (ce bilan)

## Clôture

La v4 est déployée et validée. L'utilisateur dispose de réglages de qualité/résolution/débit complets dans l'interface, avec les mêmes garanties de stabilité et de réversibilité que les versions précédentes. Aucune modification n'a été apportée aux versions existantes (v1/v2/v3).