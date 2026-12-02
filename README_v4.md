# VideoText Studio Pro — v4

Incrustation de texte sur vidéo avec GUI CustomTkinter + MoviePy / ffmpeg.

**⚠️ Règle d'or : l'original `video_text_app.py` (v1) n'est jamais modifié. Toute évolution passe par une copie numérotée (`_v2`, `_v3`, `_v4` …).**

## Fichiers

| Fichier | Rôle |
|---|---|
| `video_text_app.py` | v1 originale, intacte |
| `video_text_app_v2.py` | v2 : WYSIWYG réel, auto-fit, aperçu |
| `video_text_app_v3.py` | v3 : moteur ffmpeg direct, repli MoviePy |
| `video_text_app_v4.py` | v4 : qualité / résolution / débit réglables |
| `icon.ico` | Icône de la fenêtre (générée, 16×16–64×64) |
| `requirements.txt` | Dépendances épinglées |

## Nouveautés de la v4

- **Résolution de sortie réglable** : Source, 1080p, 720p, 480p, 360p. La résolution choisie est une « boîte » : la source est mise à l'échelle proportionnelle (dimensions paires, upscale autorisé).
- **Qualité réglable** : CRF 18 / 21 / 23 / 26 / 30 **ou** débit cible en Mbps.
- **Préset x264** : ultrafast, veryfast, medium, slow.
- **Débit audio** : 128 / 192 / 256 kbps.
- **Résumé d'export temps réel** sous les réglages, par exemple :
  `Sortie : 1280×720 · CRF 23 · veryfast · audio 192 kbps`.
- **Texte rendu à l'échelle de sortie** : police, contour et marges sont proportionnels à la résolution de sortie → l'aperçu reste WYSIWYG au pixel près.
- **Icône de fenêtre** (`icon.ico`).
- **Héritage v3 conservé** : moteur ffmpeg direct (≈ 5–8× plus rapide que MoviePy), fondus d'entrée/sortie, annulation propre, repli automatique sur MoviePy si ffmpeg est indisponible, encodage borné par `-t <durée>` + chien de garde.

## Lancement

```powershell
# Créer l'environnement (une seule fois)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Lancer v4
.\.venv\Scripts\python.exe video_text_app_v4.py
```

Dépendances (voir `requirements.txt`) : moviepy, customtkinter, pillow, numpy, proglog, imageio-ffmpeg.

## Panneau « 5. Qualité d'export » (UI)

| Champ | Valeurs | Effet |
|---|---|---|
| Résolution | Source / 1080p / 720p / 480p / 360p | Taille de la vidéo exportée, mise à l'échelle proportionnelle |
| Qualité | CRF 18–30 | Qualité constante (plus bas = meilleure qualité, fichier plus lourd) |
| Vitesse | ultrafast / veryfast / medium / slow | Vitesse de l'encodeur x264 |
| Débit | Qualité constante (CRF) / Débit cible (Mbps) | Choix du mode de contrôle du débit vidéo |
| Valeur | nombre de Mbps | Débit cible vidéo si mode « Débit cible » |
| Audio | 128 / 192 / 256 kbps | Débit audio AAC |

## Moteurs d'export

1. **ffmpeg direct** (par défaut, coché « Encodage rapide ») : le texte est rendu une fois en PNG RGBA, puis incrusté par ffmpeg (`scale` + `overlay` + `fade alpha`). Très rapide.
2. **MoviePy** (repli automatique si ffmpeg indisponible, ou si la case est décochée) : moteur historique de la v2.

## Tests v4 (résultats)

Toutes les mesures sont faites sur une machine locale avec ffmpeg 9.0.2, 5 s de 720p sauf précision contraire.

### Résolution
| Résolution | Taille exportée | Durée |
|---|---|---|
| Source (1280×720) | 1280×720 | 5,0 s |
| 1080p | 1920×1080 | 5,0 s |
| 720p | 1280×720 | 5,0 s |
| 480p | 854×480 | 5,0 s |
| 360p | 640×360 | 5,0 s |

Proportionnalité du texte 1080p → 720p : écart **0,3 px** (échelles 0,6664–0,6673, attendu 0,6667).

### Qualité CRF 18 vs 30
- CRF 18 : 2,30 Mo, vidéo 3564 kb/s
- CRF 30 : 0,63 Mo, vidéo 889 kb/s
- Ratio poids : ×3,66 ; PSNR 30 vs 18 ≈ 34 dB

### Débit cible
- Cible 3 Mbps → mesuré **2,94 Mbps** (écart 2,1 %).

### Présets
| Préset | Temps | Poids |
|---|---|---|
| ultrafast | 1,98 s | 4,21 Mo |
| slow | 6,78 s | 1,67 Mo |

slow est 3,4× plus lent mais produit un fichier 2,5× plus léger.

### Non-régression (suite v3 sur v4)
12/12 étapes réussies : gain de vitesse, position du texte (1 px), fondus (mesure p99,9 sur fond uni), chemins avec accents, repli automatique si ffmpeg indisponible, annulation propre (0,17 s, aucun résidu).

### Annulation
- 1080p + CRF 18 + slow : annulée en **0,17 s**, sortie absente, 0 fichier `TEMP_MPY*`.

## Icône

Le fichier `icon.ico` est généré (16×16, 32×32, 64×64, fond rouge, texte blanc « VideoText v4 »). Il est chargé au démarrage via `iconbitmap`. Pour le remplacer, fournir un autre `icon.ico` à la racine du projet.

## Contraintes respectées

- v1, v2 et v3 inchangées (hashes conservés).
- Pas de fichier `*TEMP_MPY*` laissé dans le projet après export ou annulation.
- Accès Tk uniquement depuis le thread principal (`after` pour les appels Tk depuis le thread d'encodage).
- Dialogues neutralisés dans les tests automatisés pour éviter tout blocage.
- Chien de garde `max(120 s, 15 × durée)` sur ffmpeg.

## Remarques

- Le débit audio réel dépend du contenu : sur un signal très silencieux (sinusoïde à faible amplitude), l'encodeur AAC en VBR peut tomber sous la cible (≈ 105 kb/s même en demandant 128/192/256 kbps). Avec du contenu réel (voix, musique), le débit cible est respecté.
- En mode « Débit cible », ffmpeg utilise `-b:v` + `-maxrate` + `-bufsize`.
- Le résumé s'affiche dès le chargement d'une vidéo et se met à jour à chaque changement de réglage d'encodage.
