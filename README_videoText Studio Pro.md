# 🎬 VideoText Studio Pro

**VideoText Studio Pro** est une application de bureau en Python permettant d'ajouter facilement du texte personnalisé, stylisé et animé sur vos vidéos, avec un **aperçu en direct** avant exportation.

---

## ✨ Fonctionnalités principales

- **Interface moderne (Mode Sombre)** : Conçue avec `CustomTkinter` pour une ergonomie claire et agréable.
- **Aperçu en direct (WYSIWYG)** : Visualisez instantanément le rendu exact du texte (taille, police, couleurs, contour, position) sur votre vidéo avant de lancer l'encodage.
- **Curseur temporel** : Naviguez image par image à travers la vidéo pour vérifier la lisibilité du texte sur chaque scène.
- **Personnalisation complète du texte** :
  - Texte multiligne.
  - Choix de la police (`.ttf`, `.otf`, `.ttc`) avec détection automatique d'une police système par défaut (Windows, macOS, Linux).
  - Taille du texte réglable (15 px à 180 px).
  - Couleur du texte, couleur de contour (épaisseur réglable de 0 à 15 px) et couleur de fond optionnelle.
- **Positionnement et Timing** :
  - 7 positions prédéfinies (*Centre, Haut, Bas, Haut-Gauche, Haut-Droite, Bas-Gauche, Bas-Droite*).
  - Choix du moment d'apparition (en secondes) et de la durée d'affichage (personnalisée ou sur toute la vidéo).
- **Animations de fondu** : Ajout fluide d'un fondu d'entrée (*Fade In*) et d'un fondu de sortie (*Fade Out*) réglables de `0.0` à `3.0` secondes.
- **Suivi de rendu en temps réel** :
  - Barre de progression avec pourcentage exact (`0 %` à `100 %`).
  - Traitement en arrière-plan (*multithreading*) pour ne pas figer l'interface.
  - Bouton **Annuler** permettant d'interrompre proprement l'exportation à tout moment.

---

## 🛠️ Technologies utilisées

- **Python 3.9+**
- **[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)** — Interface graphique moderne
- **[MoviePy (v2.x)](https://zulko.github.io/moviepy/)** — Montage, composition et encodage vidéo (`libx264` / `aac`)
- **[Pillow (PIL)](https://python-pillow.org/)** & **NumPy** — Traitement d'image pour l'aperçu en direct
- **[Proglog](https://github.com/Edinburgh-Genome-Foundry/proglog)** — Suivi de progression de l'encodage

---

## 📋 Prérequis

1. **Python 3.9 ou supérieur** installé sur votre machine.
2. **FFmpeg** : Généralement téléchargé et géré automatiquement par `imageio-ffmpeg` lors de l'installation de MoviePy.
3. *(Linux uniquement)* : Assurez-vous que `tkinter` est installé :
   ```bash
   sudo apt update && sudo apt install python3-tk