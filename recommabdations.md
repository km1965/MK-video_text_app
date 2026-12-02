# Création de l'environnement virtuel
python -m venv venv

# Activation sur Windows :
venv\Scripts\activate

# Activation sur macOS / Linux :
source venv/bin/activate
python video_text_pro.py

Guide pas à pas dans l'interface :
Charger une vidéo :
Cliquez sur Ouvrir une vidéo dans la section 1. Fichiers.
Le chemin de sortie est généré automatiquement (ex : ma_video_pro.mp4), mais vous pouvez le modifier via le bouton ....
Saisir le texte :
Écrivez votre texte dans la zone dédiée (touche Entrée pour aller à la ligne).
Styliser le texte :
Ajustez la Taille et l'Épaisseur du contour avec les curseurs.
Cliquez sur Texte, Contour ou Fond pour ouvrir le sélecteur de couleurs. Le bouton ✕ remet le fond en transparent.
Si besoin, cliquez sur Police pour sélectionner un fichier .ttf ou .otf personnalisé.
Régler la position, la durée et les fondus :
Choisissez l'emplacement dans le menu déroulant.
Indiquez le temps de Début (s) et cochez/décochez Toute la vidéo selon la durée voulue.
Réglez le Fondu d'entrée et le Fondu de sortie pour une apparition et une disparition progressives.
Vérifier l'aperçu :
Déplacez le curseur sous la vidéo à droite pour inspecter différentes images de votre vidéo.
Exporter :
Cliquez sur Générer la vidéo (bouton vert).
Suivez l'avancement sur la barre de progression. Vous pouvez cliquer sur Annuler à tout moment pour stopper l'opération (le fichier incomplet sera supprimé automatiquement).
📁 Formats supportés
Vidéos en entrée : .mp4, .avi, .mov, .mkv, .webm
Vidéos en sortie : .mp4 (recommandé, codec H.264 + audio AAC), .mov
Polices : .ttf, .otf, .ttc
❓ Résolution des problèmes courants (FAQ)
Erreur liée à la police (cannot open resource ou texte absent) :
Certains systèmes n'ont pas les polices par défaut aux emplacements standards. Cliquez sur le bouton Police et sélectionnez manuellement un fichier .ttf présent sur votre ordinateur.
L'exportation prend du temps sur une vidéo 4K / longue durée :
L'encodage vidéo ré-encode chaque image en libx264 sur 4 threads CPU. C'est tout à fait normal pour les vidéos haute définition.
Module tkinter introuvable sous Linux :
Exécutez sudo apt install python3-tk (Ubuntu/Debian) ou sudo dnf install python3-tkinter (Fedora).

mon-projet-video/
│
├── video_text_pro.py   # Code source principal de l'application
└── README.md           # Documentation du projet