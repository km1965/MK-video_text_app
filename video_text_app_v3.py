"""VideoText Studio Pro — v3.

Nouveautés de la v3 : moteur d'export ffmpeg direct (≈5 à 8x plus rapide).

- Le texte est rendu une seule fois en PNG (RGBA) via MoviePy, puis incrusté par
  ffmpeg (`overlay` + `fade alpha`) pendant que ffmpeg décode et encode la vidéo.
  On évite ainsi le compositing `PIL.alpha_composite` de MoviePy, qui coûtait
  ~21 s pour 5 s de 720p et représentait 70 % du temps d'export.
- Progression lue sur `-progress pipe:1`, annulation par terminaison du process.
- La barre de progression ne recule jamais (les mesures MoviePy ne sont pas monotones).
- Export borné par `-t <durée>` : `-shortest` seul ne terminait jamais sur une
  source sans piste audio (l'image de texte bouclée est infinie), et un chien de
  garde coupe ffmpeg s'il s'enlise.
- En cas de pépin (binaire ffmpeg absent, code retour ≠ 0), repli automatique sur
  le moteur MoviePy de la v2 : l'export aboutit quoi qu'il arrive.
- Case à cocher « Encodage rapide (ffmpeg direct) » pour forcer l'ancien moteur.

Mesures sur cette machine (5 s de 720p, audio conservé) : 29,8 à 34,8 s avec le
moteur MoviePy, 5,0 à 6,9 s avec le moteur ffmpeg. Sur 10 s de 1080p avec fondus :
153 s → 21 s. La v2 reste inchangée et utilisable telle quelle.
"""
import glob
import os
import platform
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import customtkinter as ctk
from tkinter import filedialog, messagebox, colorchooser
from proglog import ProgressBarLogger
from moviepy import VideoFileClip, TextClip, CompositeVideoClip, vfx

# Configuration du thème CustomTkinter
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Marge (px) entre le bloc de texte et les bords de la vidéo.
# Utilisée à l'identique par l'aperçu et par l'export.
MARGE_BORDS = 20
# Marge interne ajoutée autour du texte par MoviePy (paramètre `margin`).
MARGE_INTERNE = 20
# Taille de police minimale lors de l'ajustement automatique.
TAILLE_MIN = 8


def trouver_ffmpeg():
    """Chemin du binaire ffmpeg fourni par imageio-ffmpeg."""
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()



def trouver_police_par_defaut():
    """Cherche une police TrueType valide selon le système d'exploitation."""
    systeme = platform.system()
    chemins = []
    if systeme == "Windows":
        chemins = [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
    elif systeme == "Darwin":  # macOS
        chemins = [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:  # Linux
        chemins = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
    for c in chemins:
        if os.path.exists(c):
            return c
    return ""


class RenderCancelled(Exception):
    """Exception levée lorsque l'utilisateur annule l'export."""
    pass


@dataclass
class ParametresTexte:
    """Instantané des réglages de texte, indépendant de Tkinter.

    Construit sur le thread principal puis transmis tel quel au thread d'encodage.
    """
    texte: str
    police: str | None
    taille: int
    taille_demandee: int
    couleur: str
    couleur_contour: str
    epaisseur_contour: int
    couleur_fond: str | None


class MoviePyUILogger(ProgressBarLogger):
    """Logger personnalisé pour récupérer le pourcentage exact d'encodage."""
    def __init__(self, app):
        super().__init__()
        self.app = app

    def bars_callback(self, bar, attr, value, old_value=None):
        if self.app.cancel_requested:
            raise RenderCancelled("Exportation annulée par l'utilisateur.")

        if bar in ("frame_index", "t"):
            total = self.bars[bar].get("total", 0)
            if total > 0:
                ratio = min(1.0, max(0.0, value / total))
                self.app._poster(self.app._maj_progression, ratio)


class VideoTextProApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("VideoText Studio Pro")
        self.geometry("1120x720")
        self.minsize(980, 650)

        # État interne
        self.clip_preview = None
        self.video_duration = 0.0
        self.video_size = (1280, 720)
        self.preview_after_id = None
        self.preview_ctk_img = None
        self.cancel_requested = False
        self.is_rendering = False
        self._fermeture_demandee = False
        # Progression déjà affichée : sert à ne jamais faire reculer la barre
        # (les logger MoviePy peuvent renvoyer des valeurs non monotones).
        self._progression_affichee = 0.0

        # Variables de configuration
        self.video_path = ctk.StringVar()
        self.output_path = ctk.StringVar()
        self.font_path = ctk.StringVar(value=trouver_police_par_defaut())
        self.font_size = ctk.IntVar(value=60)
        self.stroke_width = ctk.IntVar(value=3)
        self.text_color = "#FFFFFF"
        self.stroke_color = "#000000"
        self.bg_color = ""
        self.position_var = ctk.StringVar(value="Bas (Centré)")
        self.start_time_var = ctk.StringVar(value="0.0")
        self.full_duration_var = ctk.BooleanVar(value=True)
        self.custom_duration_var = ctk.StringVar(value="5.0")
        self.fade_in_var = ctk.DoubleVar(value=0.5)
        self.fade_out_var = ctk.DoubleVar(value=0.5)
        self.preview_time = ctk.DoubleVar(value=0.0)

        self._construire_interface()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _construire_interface(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ==========================================
        # PANNEAU GAUCHE : PARAMÈTRES (Scrollable)
        # ==========================================
        left_panel = ctk.CTkScrollableFrame(self, width=420, corner_radius=10)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(15, 8), pady=15)

        # 1. Fichiers
        ctk.CTkLabel(left_panel, text="1. Fichiers", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", pady=(5, 5))

        f_files = ctk.CTkFrame(left_panel)
        f_files.pack(fill="x", pady=(0, 12))

        ctk.CTkButton(f_files, text="Ouvrir une vidéo", command=self.choisir_video).pack(fill="x", padx=10, pady=(10, 4))
        self.lbl_video_name = ctk.CTkLabel(f_files, text="Aucune vidéo sélectionnée", text_color="gray", wraplength=360)
        self.lbl_video_name.pack(padx=10, pady=(0, 8))

        row_out = ctk.CTkFrame(f_files, fg_color="transparent")
        row_out.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkEntry(row_out, textvariable=self.output_path, placeholder_text="Chemin de sortie (.mp4)").pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row_out, text="...", width=40, command=self.choisir_sortie).pack(side="right")

        # 2. Texte
        ctk.CTkLabel(left_panel, text="2. Texte", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", pady=(5, 5))
        self.text_input = ctk.CTkTextbox(left_panel, height=85, font=ctk.CTkFont(size=13))
        self.text_input.insert("1.0", "Votre titre ici")
        self.text_input.pack(fill="x", pady=(0, 4))
        self.text_input.bind("<KeyRelease>", lambda e: self._planifier_apercu())

        self.lbl_ajustement = ctk.CTkLabel(left_panel, text="", text_color="#FFA500",
                                           font=ctk.CTkFont(size=11), wraplength=380,
                                           justify="left")
        self.lbl_ajustement.pack(anchor="w", pady=(0, 8))

        # 3. Style & Apparence
        ctk.CTkLabel(left_panel, text="3. Style & Couleurs", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", pady=(5, 5))
        f_style = ctk.CTkFrame(left_panel)
        f_style.pack(fill="x", pady=(0, 12))

        # Police
        row_font = ctk.CTkFrame(f_style, fg_color="transparent")
        row_font.pack(fill="x", padx=10, pady=(10, 6))
        ctk.CTkEntry(row_font, textvariable=self.font_path, placeholder_text="Police (.ttf/.otf)").pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row_font, text="Police", width=70, command=self.choisir_police).pack(side="right")

        # Taille
        self.lbl_size = ctk.CTkLabel(f_style, text=f"Taille : {self.font_size.get()} px")
        self.lbl_size.pack(anchor="w", padx=10)
        ctk.CTkSlider(f_style, from_=15, to=180, variable=self.font_size, command=self._on_size_change).pack(fill="x", padx=10, pady=(0, 6))

        # Contour
        self.lbl_stroke = ctk.CTkLabel(f_style, text=f"Épaisseur contour : {self.stroke_width.get()} px")
        self.lbl_stroke.pack(anchor="w", padx=10)
        ctk.CTkSlider(f_style, from_=0, to=15, number_of_steps=15, variable=self.stroke_width, command=self._on_stroke_change).pack(fill="x", padx=10, pady=(0, 10))

        # Couleurs
        row_colors = ctk.CTkFrame(f_style, fg_color="transparent")
        row_colors.pack(fill="x", padx=10, pady=(0, 10))
        self.btn_text_color = ctk.CTkButton(row_colors, text="Texte", width=95, fg_color=self.text_color, text_color="#000000", hover_color=self.text_color, command=self.choisir_couleur_texte)
        self.btn_text_color.pack(side="left", padx=(0, 6))

        self.btn_stroke_color = ctk.CTkButton(row_colors, text="Contour", width=95, fg_color=self.stroke_color, text_color="#FFFFFF", hover_color=self.stroke_color, command=self.choisir_couleur_contour)
        self.btn_stroke_color.pack(side="left", padx=(0, 6))

        self.btn_bg_color = ctk.CTkButton(row_colors, text="Fond : Aucun", width=110, fg_color="#3A3A3A", command=self.choisir_couleur_fond)
        self.btn_bg_color.pack(side="left", padx=(0, 4))

        ctk.CTkButton(row_colors, text="✕", width=32, fg_color="#555555", command=self.effacer_fond).pack(side="left")

        # 4. Position, Timing & Animations
        ctk.CTkLabel(left_panel, text="4. Position, Timing & Animations", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", pady=(5, 5))
        f_pos = ctk.CTkFrame(left_panel)
        f_pos.pack(fill="x", pady=(0, 10))

        positions = ["Centre", "Haut (Centré)", "Bas (Centré)", "Haut-Gauche", "Haut-Droite", "Bas-Gauche", "Bas-Droite"]
        ctk.CTkOptionMenu(f_pos, variable=self.position_var, values=positions, command=lambda _: self._planifier_apercu()).pack(fill="x", padx=10, pady=(10, 8))

        row_time = ctk.CTkFrame(f_pos, fg_color="transparent")
        row_time.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkLabel(row_time, text="Début (s) :").pack(side="left")
        ctk.CTkEntry(row_time, textvariable=self.start_time_var, width=65).pack(side="left", padx=(6, 15))
        ctk.CTkCheckBox(row_time, text="Toute la vidéo", variable=self.full_duration_var, command=self._toggle_duration).pack(side="left")

        row_dur = ctk.CTkFrame(f_pos, fg_color="transparent")
        row_dur.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(row_dur, text="Durée personnalisée (s) :").pack(side="left")
        self.entry_duration = ctk.CTkEntry(row_dur, textvariable=self.custom_duration_var, width=70, state="disabled")
        self.entry_duration.pack(side="left", padx=8)

        # Fades
        self.lbl_fade_in = ctk.CTkLabel(f_pos, text=f"Fondu d'entrée : {self.fade_in_var.get():.1f} s")
        self.lbl_fade_in.pack(anchor="w", padx=10)
        ctk.CTkSlider(f_pos, from_=0.0, to=3.0, number_of_steps=30, variable=self.fade_in_var, command=self._on_fade_change).pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_fade_out = ctk.CTkLabel(f_pos, text=f"Fondu de sortie : {self.fade_out_var.get():.1f} s")
        self.lbl_fade_out.pack(anchor="w", padx=10)
        ctk.CTkSlider(f_pos, from_=0.0, to=3.0, number_of_steps=30, variable=self.fade_out_var, command=self._on_fade_change).pack(fill="x", padx=10, pady=(0, 10))

        # ==========================================
        # PANNEAU DROIT : APERÇU & EXPORT
        # ==========================================
        right_panel = ctk.CTkFrame(self, corner_radius=10)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 15), pady=15)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        # En-tête aperçu
        ctk.CTkLabel(right_panel, text="Aperçu en direct", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, sticky="w", padx=15, pady=(12, 5))

        # Cadre d'affichage de l'image
        self.preview_container = ctk.CTkFrame(right_panel, fg_color="#111111", corner_radius=8)
        self.preview_container.grid(row=1, column=0, sticky="nsew", padx=15, pady=5)
        self.preview_container.grid_propagate(False)

        self.preview_label = ctk.CTkLabel(self.preview_container, text="Chargez une vidéo pour afficher l'aperçu", text_color="gray")
        self.preview_label.place(relx=0.5, rely=0.5, anchor="center")

        # Curseur temporel
        f_scrub = ctk.CTkFrame(right_panel, fg_color="transparent")
        f_scrub.grid(row=2, column=0, sticky="ew", padx=15, pady=(5, 10))
        self.lbl_time = ctk.CTkLabel(f_scrub, text="00:00 / 00:00", width=100)
        self.lbl_time.pack(side="left")
        self.time_slider = ctk.CTkSlider(f_scrub, from_=0, to=1, variable=self.preview_time, command=self._on_scrub, state="disabled")
        self.time_slider.pack(side="left", fill="x", expand=True, padx=10)

        # Zone Export & Progression
        f_export = ctk.CTkFrame(right_panel, fg_color="#1E1E1E", corner_radius=8)
        f_export.grid(row=3, column=0, sticky="ew", padx=15, pady=(0, 15))

        options_row = ctk.CTkFrame(f_export, fg_color="transparent")
        options_row.pack(fill="x", padx=12, pady=(12, 2))
        self.encodage_rapide_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            options_row, text="Encodage rapide (ffmpeg direct)",
            variable=self.encodage_rapide_var,
            font=ctk.CTkFont(size=12),
        ).pack(side="left")

        btn_row = ctk.CTkFrame(f_export, fg_color="transparent")
        btn_row.pack(fill="x", padx=12, pady=(6, 8))

        self.btn_generer = ctk.CTkButton(btn_row, text="Générer la vidéo", height=42, font=ctk.CTkFont(size=14, weight="bold"), fg_color="#28a745", hover_color="#218838", command=self.lancer_generation)
        self.btn_generer.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_annuler = ctk.CTkButton(btn_row, text="Annuler", height=42, width=100, fg_color="#dc3545", hover_color="#c82333", state="disabled", command=self.annuler_generation)
        self.btn_annuler.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(f_export, height=14)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=12, pady=(0, 6))

        self.status_label = ctk.CTkLabel(f_export, text="Prêt.", text_color="#AAAAAA")
        self.status_label.pack(anchor="w", padx=12, pady=(0, 10))

    # ==========================================
    # CALLBACKS UI
    # ==========================================
    def _on_size_change(self, val):
        self.lbl_size.configure(text=f"Taille : {int(val)} px")
        self._planifier_apercu()

    def _on_stroke_change(self, val):
        self.lbl_stroke.configure(text=f"Épaisseur contour : {int(val)} px")
        self._planifier_apercu()

    def _on_fade_change(self, _=None):
        self.lbl_fade_in.configure(text=f"Fondu d'entrée : {self.fade_in_var.get():.1f} s")
        self.lbl_fade_out.configure(text=f"Fondu de sortie : {self.fade_out_var.get():.1f} s")

    def _on_scrub(self, val):
        self.lbl_time.configure(text=f"{self._fmt_time(val)} / {self._fmt_time(self.video_duration)}")
        self._planifier_apercu(delai=80)

    def _toggle_duration(self):
        state = "disabled" if self.full_duration_var.get() else "normal"
        self.entry_duration.configure(state=state)

    def _fmt_time(self, sec):
        sec = max(0, int(sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def choisir_video(self):
        chemin = filedialog.askopenfilename(
            title="Sélectionner une vidéo",
            filetypes=[("Vidéos", "*.mp4 *.avi *.mov *.mkv *.webm"), ("Tous", "*.*")]
        )
        if not chemin:
            return

        if self.clip_preview:
            self.clip_preview.close()

        try:
            self.clip_preview = VideoFileClip(chemin)
            self.video_duration = float(self.clip_preview.duration)
            self.video_size = self.clip_preview.size
            self.video_path.set(chemin)
            self.lbl_video_name.configure(text=os.path.basename(chemin), text_color="#FFFFFF")

            base, _ = os.path.splitext(chemin)
            self.output_path.set(f"{base}_pro.mp4")

            self.time_slider.configure(state="normal", to=max(0.1, self.video_duration - 0.1))
            self.preview_time.set(0.0)
            self.lbl_time.configure(text=f"00:00 / {self._fmt_time(self.video_duration)}")
            self._actualiser_apercu()
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de lire la vidéo :\n{e}")

    def choisir_sortie(self):
        chemin = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4"), ("MOV", "*.mov")])
        if chemin:
            self.output_path.set(chemin)

    def choisir_police(self):
        chemin = filedialog.askopenfilename(filetypes=[("Polices", "*.ttf *.otf *.ttc")])
        if chemin:
            self.font_path.set(chemin)
            self._planifier_apercu()

    def choisir_couleur_texte(self):
        c = colorchooser.askcolor(initialcolor=self.text_color)[1]
        if c:
            self.text_color = c
            self.btn_text_color.configure(fg_color=c, hover_color=c)
            self._planifier_apercu()

    def choisir_couleur_contour(self):
        c = colorchooser.askcolor(initialcolor=self.stroke_color)[1]
        if c:
            self.stroke_color = c
            self.btn_stroke_color.configure(fg_color=c, hover_color=c)
            self._planifier_apercu()

    def choisir_couleur_fond(self):
        c = colorchooser.askcolor()[1]
        if c:
            self.bg_color = c
            self.btn_bg_color.configure(fg_color=c, text="Fond : Couleur")
            self._planifier_apercu()

    def effacer_fond(self):
        self.bg_color = ""
        self.btn_bg_color.configure(fg_color="#3A3A3A", text="Fond : Aucun")
        self._planifier_apercu()

    # ==========================================
    # MOTEUR D'APERÇU EN DIRECT
    # ==========================================
    def _planifier_apercu(self, delai=120):
        if not self.clip_preview:
            return
        if self.preview_after_id:
            self.after_cancel(self.preview_after_id)
        self.preview_after_id = self.after(delai, self._actualiser_apercu)

    def _creer_text_clip(self, params, duree=None):
        """Construit le TextClip à partir d'un instantané de réglages."""
        return TextClip(
            font=params.police,
            text=params.texte,
            font_size=params.taille,
            color=params.couleur,
            bg_color=params.couleur_fond,
            stroke_color=params.couleur_contour if params.epaisseur_contour > 0 else None,
            stroke_width=params.epaisseur_contour,
            text_align="center",
            margin=(MARGE_INTERNE, MARGE_INTERNE),
            duration=duree,
        )

    def _calculer_coords(self, vid_w, vid_h, txt_w, txt_h, position=None):
        """Position (x, y) du bloc de texte.

        Unique source de vérité pour l'aperçu ET pour l'export : c'est ce qui
        garantit un aperçu réellement WYSIWYG.
        """
        pos = position or self.position_var.get()
        x = (vid_w - txt_w) // 2
        y = (vid_h - txt_h) // 2

        if "Gauche" in pos:
            x = MARGE_BORDS
        elif "Droite" in pos:
            x = vid_w - txt_w - MARGE_BORDS

        if "Haut" in pos:
            y = MARGE_BORDS
        elif "Bas" in pos:
            y = vid_h - txt_h - MARGE_BORDS

        return int(x), int(y)

    # ---------------------------------------------------------------
    # Ajustement automatique du texte (identique aperçu / export)
    # ---------------------------------------------------------------
    @staticmethod
    def _police_pil(police, taille):
        try:
            if police:
                return ImageFont.truetype(police, taille)
        except Exception:
            pass
        try:
            return ImageFont.load_default(taille)
        except TypeError:  # Pillow < 10.1
            return ImageFont.load_default()

    def _decouper_lignes(self, texte, police, taille, largeur_max):
        """Coupe les lignes trop longues aux espaces, en gardant les retours manuels."""
        police_pil = self._police_pil(police, taille)
        mesure = ImageDraw.Draw(Image.new("L", (1, 1)))
        lignes = []
        for paragraphe in texte.split("\n"):
            if not paragraphe.strip():
                lignes.append("")
                continue
            courante = ""
            for mot in paragraphe.split(" "):
                essai = mot if not courante else f"{courante} {mot}"
                if courante and mesure.textlength(essai, font=police_pil) > largeur_max:
                    lignes.append(courante)
                    courante = mot
                else:
                    courante = essai
            lignes.append(courante)
        return "\n".join(lignes)

    def _estimer_texte(self, texte, police, taille, epaisseur=0):
        """Largeur/hauteur estimées du bloc de texte (même formule que MoviePy)."""
        police_pil = self._police_pil(police, taille)
        mesure = ImageDraw.Draw(Image.new("L", (1, 1)))
        lignes = texte.split("\n")
        largeur = max((mesure.textlength(l, font=police_pil) for l in lignes), default=0.0)
        ascent, descent = police_pil.getmetrics()
        interligne = 4
        hauteur = (ascent + descent) + (len(lignes) - 1) * (ascent + descent + interligne)
        return largeur + 2 * epaisseur, hauteur + 2 * epaisseur

    def _lire_parametres_texte(self, texte, largeur_video, hauteur_video=None):
        """Instantané des réglages + ajustement pour tenir dans la vidéo.

        Les lignes trop longues sont coupées aux espaces puis, si le bloc reste
        trop large ou trop haut, la taille de police est réduite par paliers.
        """
        police = self.font_path.get().strip() or None
        taille_demandee = max(1, int(self.font_size.get()))
        taille = taille_demandee
        epaisseur = int(self.stroke_width.get())
        hauteur_video = hauteur_video or largeur_video

        # Espace utile : vidéo - marges de bord - marges internes - contour.
        dispo_l = max(32, largeur_video - 2 * MARGE_BORDS - 2 * MARGE_INTERNE - 2 * epaisseur)
        dispo_h = max(32, hauteur_video - 2 * MARGE_BORDS - 2 * MARGE_INTERNE - 2 * epaisseur)

        texte_ajuste = self._decouper_lignes(texte, police, taille, dispo_l)
        for _ in range(10):
            largeur, hauteur = self._estimer_texte(texte_ajuste, police, taille, epaisseur)
            ratio_l = dispo_l / largeur if largeur > dispo_l else 1.0
            ratio_h = dispo_h / hauteur if hauteur > dispo_h else 1.0
            ratio = min(ratio_l, ratio_h)
            if ratio >= 1.0 or taille <= TAILLE_MIN:
                break
            nouvelle = max(TAILLE_MIN, min(taille - 1, int(taille * ratio)))
            if nouvelle >= taille:
                nouvelle = taille - 1
            taille = nouvelle
            texte_ajuste = self._decouper_lignes(texte, police, taille, dispo_l)

        return ParametresTexte(
            texte=texte_ajuste,
            police=police,
            taille=taille,
            taille_demandee=taille_demandee,
            couleur=self.text_color,
            couleur_contour=self.stroke_color,
            epaisseur_contour=epaisseur,
            couleur_fond=self.bg_color if self.bg_color else None,
        )

    def _afficher_taille_effective(self, params=None):
        if params is not None and params.taille < params.taille_demandee:
            self.lbl_ajustement.configure(
                text=f"Ajustement auto : {params.taille_demandee} → {params.taille} px "
                     f"(le texte ne tient pas dans la vidéo).",
                text_color="#FFA500",
            )
        else:
            self.lbl_ajustement.configure(text="", text_color="#FFA500")

    # ---------------------------------------------------------------
    # Timing
    # ---------------------------------------------------------------
    def _lire_timing(self):
        """Début et durée d'affichage d'après les champs (valeurs tolérantes)."""
        try:
            debut = max(0.0, float(self.start_time_var.get().replace(",", ".")))
        except (AttributeError, ValueError):
            debut = 0.0
        try:
            if self.full_duration_var.get():
                duree = max(0.0, self.video_duration - debut)
            else:
                duree = float(self.custom_duration_var.get().replace(",", "."))
                duree = min(max(0.0, duree), max(0.0, self.video_duration - debut))
        except (AttributeError, ValueError):
            duree = max(0.0, self.video_duration - debut)
        return debut, max(0.0, duree)

    def _alpha_au_temps(self, temps):
        """Opacité du texte à l'instant donné : l'aperçu montre aussi les fondus."""
        debut, duree = self._lire_timing()
        if duree <= 0 or temps < debut or temps > debut + duree:
            return 0.0
        facteur = 1.0
        f_in = min(self.fade_in_var.get(), duree / 2)
        f_out = min(self.fade_out_var.get(), duree / 2)
        if f_in > 0:
            facteur = min(facteur, (temps - debut) / f_in)
        if f_out > 0:
            facteur = min(facteur, (debut + duree - temps) / f_out)
        return max(0.0, min(1.0, facteur))

    def _actualiser_apercu(self):
        if not self.clip_preview:
            return
        try:
            t = min(self.preview_time.get(), max(0.0, self.video_duration - 0.05))
            frame = self.clip_preview.get_frame(t)
            base_img = Image.fromarray(frame).convert("RGBA")

            texte = self.text_input.get("1.0", "end-1c")
            alpha = self._alpha_au_temps(t)
            if texte.strip() and alpha > 0:
                params = self._lire_parametres_texte(texte, base_img.width, base_img.height)
                self._afficher_taille_effective(params)

                txt_clip = self._creer_text_clip(params)
                try:
                    rgb = txt_clip.get_frame(0)
                    if txt_clip.mask is not None:
                        couche = (txt_clip.mask.get_frame(0) * 255 * alpha).astype("uint8")
                        txt_pil = Image.fromarray(np.dstack((rgb, couche)))
                    else:
                        txt_pil = Image.fromarray(rgb).convert("RGBA")
                        if alpha < 1.0:
                            txt_pil.putalpha(
                                txt_pil.getchannel("A").point(lambda v: int(v * alpha))
                            )
                finally:
                    txt_clip.close()

                x, y = self._calculer_coords(base_img.width, base_img.height,
                                             txt_pil.width, txt_pil.height)
                base_img.paste(txt_pil, (x, y), txt_pil)
            elif not texte.strip():
                self._afficher_taille_effective(None)

            # Redimensionnement proportionnel pour l'interface
            cw = max(320, self.preview_container.winfo_width() - 20)
            ch = max(200, self.preview_container.winfo_height() - 20)
            ratio = min(cw / base_img.width, ch / base_img.height)
            new_size = (int(base_img.width * ratio), int(base_img.height * ratio))

            rgb_preview = base_img.convert("RGB")
            self.preview_ctk_img = ctk.CTkImage(light_image=rgb_preview, dark_image=rgb_preview, size=new_size)
            self.preview_label.configure(image=self.preview_ctk_img, text="")
        except Exception as e:
            self.status_label.configure(text=f"Aperçu : {e}", text_color="#FFA500")

    # ==========================================
    # EXPORTATION VIDÉO
    # ==========================================
    def lancer_generation(self):
        video_in = self.video_path.get().strip()
        video_out = self.output_path.get().strip()
        texte = self.text_input.get("1.0", "end-1c")

        if not video_in or not os.path.exists(video_in):
            messagebox.showerror("Erreur", "Veuillez sélectionner une vidéo valide.")
            return
        if not video_out:
            messagebox.showerror("Erreur", "Veuillez choisir un fichier de sortie.")
            return
        if not texte.strip():
            messagebox.showerror("Erreur", "Veuillez saisir un texte.")
            return

        # Tout est validé et figé ici, sur le thread Tk : le thread d'encodage
        # ne touchera plus jamais aux variables Tkinter.
        try:
            debut = max(0.0, float(self.start_time_var.get().replace(",", ".")))
        except ValueError:
            messagebox.showerror("Erreur", "Le temps de début doit être un nombre de secondes.")
            return
        if self.full_duration_var.get():
            duree = max(0.0, self.video_duration - debut)
        else:
            try:
                duree = float(self.custom_duration_var.get().replace(",", "."))
            except ValueError:
                messagebox.showerror("Erreur", "La durée doit être un nombre de secondes.")
                return
            duree = min(max(0.0, duree), max(0.0, self.video_duration - debut))
        if self.video_duration > 0 and debut >= self.video_duration:
            messagebox.showerror("Erreur", "Le temps de début dépasse la durée de la vidéo.")
            return
        if duree <= 0:
            messagebox.showerror("Erreur", "La durée d'affichage doit être supérieure à 0.")
            return

        largeur, hauteur = (self.video_size[0], self.video_size[1]) if self.video_size else (1920, 1080)
        params = self._lire_parametres_texte(texte, largeur, hauteur)
        self._afficher_taille_effective(params)

        config = {
            "params": params,
            "position": self.position_var.get(),
            "debut": debut,
            "duree": duree,
            "fade_in": float(self.fade_in_var.get()),
            "fade_out": float(self.fade_out_var.get()),
            "rapide": bool(self.encodage_rapide_var.get()),
        }

        self.cancel_requested = False
        self._fermeture_demandee = False
        self._progression_affichee = 0.0
        self.is_rendering = True
        self.btn_generer.configure(state="disabled")
        self.btn_annuler.configure(state="normal")
        self.progress_bar.set(0)
        self.status_label.configure(text="Préparation de l'encodage...", text_color="#4DA6FF")

        threading.Thread(
            target=self._traiter_video,
            args=(video_in, video_out, config),
            daemon=True
        ).start()

    def annuler_generation(self):
        if self.is_rendering:
            self.cancel_requested = True
            self.btn_annuler.configure(state="disabled")
            self.status_label.configure(text="Annulation en cours...", text_color="#FFA500")

    def _traiter_video(self, video_in, video_out, config):
        try:
            if config.get("rapide"):
                try:
                    self._exporter_ffmpeg(video_in, video_out, config)
                except RenderCancelled:
                    raise
                except Exception as e:
                    # Repli automatique : l'export doit aboutir malgré tout.
                    self._poster(self._signaler_repli, str(e))
                    self._exporter_moviepy(video_in, video_out, config)
            else:
                self._exporter_moviepy(video_in, video_out, config)

            self._poster(self._fin_succes, video_out)

        except RenderCancelled:
            self._nettoyer_sortie(video_out)
            self._poster(self._fin_annule)
        except Exception as e:
            # Ne jamais laisser un fichier tronqué ni les temporaires MoviePy derrière soi.
            self._nettoyer_sortie(video_out)
            self._poster(self._fin_erreur, str(e))

    @staticmethod
    def _nettoyer_sortie(video_out):
        """Supprime la sortie partielle et les fichiers temporaires de MoviePy.

        MoviePy écrit l'audio dans `<dossier>/<sortie sans extension>TEMP_MPY_wvf_snd.<ext>`
        et ne le supprime pas quand le rendu est interrompu. On regarde le dossier de
        sortie (grâce à `temp_audiofile_path`) et, par sécurité, le dossier courant.
        """
        nom = os.path.splitext(os.path.basename(video_out))[0]
        dossiers = {os.path.dirname(os.path.abspath(video_out)), os.getcwd()}
        for dossier in dossiers:
            for chemin in glob.glob(os.path.join(dossier, nom + "TEMP_MPY*")):
                try:
                    os.remove(chemin)
                except OSError:
                    pass
        if os.path.exists(video_out):
            try:
                os.remove(video_out)
            except OSError:
                pass

    def _signaler_repli(self, message):
        self.status_label.configure(
            text=f"ffmpeg indisponible ({message.splitlines()[0][:80]}) — repli sur MoviePy…",
            text_color="#FFA500",
        )

    # ---------------------------------------------------------------
    # Moteur rapide : rendu du texte en PNG + incrustation ffmpeg
    # ---------------------------------------------------------------
    def _ecrire_png_texte(self, params):
        """Rend le texte (avec marges, contour, fond) dans un PNG RGBA temporaire."""
        txt_clip = self._creer_text_clip(params)
        try:
            rgb = txt_clip.get_frame(0)
            if txt_clip.mask is not None:
                alpha = (txt_clip.mask.get_frame(0) * 255).astype("uint8")
                image = Image.fromarray(np.dstack((rgb, alpha)))
            else:
                image = Image.fromarray(rgb).convert("RGBA")
            descripteur, chemin = tempfile.mkstemp(prefix="vts_texte_", suffix=".png")
            os.close(descripteur)
            image.save(chemin)
            return chemin
        finally:
            txt_clip.close()

    @staticmethod
    def _drapeaux_sans_console():
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            return {"creationflags": subprocess.CREATE_NO_WINDOW}
        return {}

    def _exporter_ffmpeg(self, video_in, video_out, config):
        """Décode, incruste le texte et encode en une seule passe ffmpeg.

        Beaucoup plus rapide que CompositeVideoClip : ~21 s de compositing PIL
        économisées sur 5 s de 720p. Lève RenderCancelled si l'utilisateur annule.
        """
        ffmpeg = trouver_ffmpeg()
        png = self._ecrire_png_texte(config["params"])
        processus = None
        try:
            with VideoFileClip(video_in) as clip:
                fps = float(clip.fps or 0.0)
                duree_video = float(clip.duration or 0.0)
                largeur, hauteur = int(clip.w), int(clip.h)
            if fps <= 0 or duree_video <= 0:
                raise ValueError("métadonnées de la vidéo illisibles")

            debut = max(0.0, min(config["debut"], duree_video))
            duree = min(config["duree"], duree_video - debut)
            if duree <= 0:
                raise ValueError("durée d'affichage nulle")

            with Image.open(png) as image:
                x, y = self._calculer_coords(largeur, hauteur, image.width, image.height,
                                             config["position"])

            f_in = min(config["fade_in"], duree / 2)
            f_out = min(config["fade_out"], duree / 2)
            fin = debut + duree

            filtres = ["format=rgba"]
            if f_in > 0:
                filtres.append(f"fade=t=in:st={debut:.3f}:d={f_in:.3f}:alpha=1")
            if f_out > 0:
                filtres.append(f"fade=t=out:st={fin - f_out:.3f}:d={f_out:.3f}:alpha=1")
            graphe = (
                f"[1:v]{','.join(filtres)}[txt];"
                f"[0:v][txt]overlay=x={x}:y={y}:enable='between(t,{debut:.3f},{fin:.3f})'[v];"
                f"[v]format=yuv420p[out]"
            )

            commande = [
                ffmpeg, "-y", "-hide_banner", "-nostdin", "-nostats",
                "-loglevel", "error", "-stats_period", "0.2",
                "-progress", "pipe:1",
                "-i", video_in,
                "-loop", "1", "-framerate", f"{fps:.6f}", "-i", png,
                "-filter_complex", graphe,
                "-map", "[out]", "-map", "0:a:0?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                # `-shortest` ne borne rien quand la source n'a pas de piste audio
                # (l'image bouclée est infinie) : on fixe explicitement la durée.
                "-t", f"{duree_video:.6f}",
                "-shortest", video_out,
            ]

            processus = subprocess.Popen(
                commande,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **self._drapeaux_sans_console(),
            )

            erreurs = []

            def lire_erreurs():
                for ligne in processus.stderr:
                    erreurs.append(ligne.rstrip())
                    if len(erreurs) > 40:
                        del erreurs[0]

            fil_erreurs = threading.Thread(target=lire_erreurs, daemon=True)
            fil_erreurs.start()

            total_images = max(1, int(round(duree_video * fps)))
            annule = False
            # Chien de garde : si ffmpeg s'enlise (filtre infini, disque lent…),
            # on coupe au lieu de laisser la fenêtre bloquée à 100 %.
            delai_max = max(120.0, duree_video * 15.0)
            depart = time.monotonic()
            for ligne in processus.stdout:
                if self.cancel_requested:
                    annule = True
                    processus.terminate()
                    break
                if time.monotonic() - depart > delai_max:
                    processus.kill()
                    raise RuntimeError(
                        f"encodage interrompu après {delai_max:.0f}s sans fin (ffmpeg bloqué)"
                    )
                ligne = ligne.strip()
                if ligne.startswith("frame="):
                    try:
                        numero = int(ligne.split("=", 1)[1])
                    except ValueError:
                        continue
                    self._poster(self._maj_progression, min(1.0, numero / total_images))

            try:
                processus.wait(timeout=60)
            except subprocess.TimeoutExpired:
                processus.kill()
                processus.wait()
            fil_erreurs.join(timeout=3)

            if annule or self.cancel_requested:
                raise RenderCancelled("Exportation annulée par l'utilisateur.")
            if processus.returncode != 0:
                detail = "\n".join(erreurs[-5:]) or f"code retour {processus.returncode}"
                raise RuntimeError(detail)
            if not os.path.exists(video_out) or os.path.getsize(video_out) == 0:
                raise RuntimeError("ffmpeg n'a produit aucun fichier exploitable")
        finally:
            if processus is not None and processus.poll() is None:
                processus.kill()
            try:
                os.remove(png)
            except OSError:
                pass

    def _exporter_moviepy(self, video_in, video_out, config):
        """Moteur historique (MoviePy), utilisé en repli ou si l'option est décochée."""
        clip_video = None
        clip_final = None
        try:
            clip_video = VideoFileClip(video_in)
            debut = max(0.0, min(config["debut"], clip_video.duration))
            if debut >= clip_video.duration:
                raise ValueError("Le temps de début dépasse la durée de la vidéo.")
            duree = min(config["duree"], clip_video.duration - debut)
            if duree <= 0:
                raise ValueError("La durée d'affichage est nulle.")

            txt_clip = self._creer_text_clip(config["params"])
            x, y = self._calculer_coords(clip_video.w, clip_video.h,
                                         txt_clip.w, txt_clip.h, config["position"])
            txt_clip = (
                txt_clip
                .with_position((x, y))
                .with_start(debut)
                .with_duration(duree)
            )

            # Ajout des animations de fondu (Fade In / Fade Out)
            effets = []
            f_in = min(config["fade_in"], duree / 2)
            f_out = min(config["fade_out"], duree / 2)
            if f_in > 0:
                effets.append(vfx.CrossFadeIn(f_in))
            if f_out > 0:
                effets.append(vfx.CrossFadeOut(f_out))
            if effets:
                txt_clip = txt_clip.with_effects(effets)

            clip_final = CompositeVideoClip([clip_video, txt_clip])
            logger = MoviePyUILogger(self)

            clip_final.write_videofile(
                video_out,
                codec="libx264",
                audio_codec="aac",
                threads=4,
                logger=logger,
                # Sans ça, l'audio temporaire de MoviePy est écrit dans le dossier
                # courant et y reste si le rendu est annulé.
                temp_audiofile_path=os.path.dirname(os.path.abspath(video_out)),
            )
        finally:
            if clip_final:
                clip_final.close()
            if clip_video:
                clip_video.close()

    def _poster(self, fonction, *args):
        """Planifie un appel sur le thread Tk, sans erreur si la fenêtre a disparu."""
        try:
            self.after(0, fonction, *args)
        except RuntimeError:
            pass

    def _maj_progression(self, ratio):
        try:
            ratio = max(0.0, min(1.0, float(ratio)))
            # La barre ne recule jamais, quelle que soit la source des mesures.
            if ratio < self._progression_affichee:
                ratio = self._progression_affichee
            self._progression_affichee = ratio
            self.progress_bar.set(ratio)
            self.status_label.configure(text=f"Rendu vidéo : {int(ratio * 100)} %", text_color="#4DA6FF")
        except Exception:
            pass

    def _fin_succes(self, video_out):
        self.is_rendering = False
        self.progress_bar.set(1.0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Exportation terminée avec succès (100 %) !", text_color="#28a745")
        if self._fermeture_demandee:
            self._fermer()
            return
        messagebox.showinfo("Succès", f"Vidéo exportée :\n{video_out}")

    def _fin_annule(self):
        self.is_rendering = False
        self.progress_bar.set(0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Exportation annulée.", text_color="#FFA500")
        if self._fermeture_demandee:
            self._fermer()

    def _fin_erreur(self, message):
        self.is_rendering = False
        self.progress_bar.set(0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Erreur lors de l'export.", text_color="#dc3545")
        if self._fermeture_demandee:
            self._fermer()
            return
        messagebox.showerror("Erreur", f"Une erreur est survenue :\n{message}")

    def _on_close(self):
        if self.is_rendering:
            if not messagebox.askyesno(
                "Export en cours",
                "Un export est en cours.\nL'annuler et quitter maintenant ?",
            ):
                return
            self._fermeture_demandee = True
            self.annuler_generation()
            self.after(150, self._verifier_fermeture)
            return
        self._fermer()

    def _verifier_fermeture(self):
        if self.is_rendering:
            self.after(150, self._verifier_fermeture)
        else:
            self._fermer()

    def _fermer(self):
        if self.clip_preview:
            try:
                self.clip_preview.close()
            except Exception:
                pass
            self.clip_preview = None
        self.destroy()


if __name__ == "__main__":
    app = VideoTextProApp()
    app.mainloop()