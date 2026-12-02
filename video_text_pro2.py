"""VideoText Studio Pro — v5.

Incrustation de texte + animations YouTube (intro / outro avec cloche et
invitation à s'abonner).

Nouveauté de la v5 : le moment d'activation des animations n'est plus figé au
début et à la fin de la vidéo. Pour l'Intro comme pour l'Outro, on choisit :

- « Début »   : au tout début de la vidéo ;
- « Milieu »  : centré au milieu de la vidéo ;
- « Fin »     : collé à la fin de la vidéo ;
- « Personnalisé » : à la seconde exacte saisie par l'utilisateur.

L'aperçu, le résumé de fenêtre (« affiche de 00:03 à 00:07 ») et l'export
utilisent la même fonction de calcul, donc l'aperçu reste fidèle au rendu.
"""

import math
import os
import platform
import queue
import subprocess
import sys
import tempfile
import threading
import traceback

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import customtkinter as ctk
from tkinter import filedialog, messagebox, colorchooser
from proglog import ProgressBarLogger
from moviepy import VideoFileClip, TextClip, ImageClip, CompositeVideoClip, vfx

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

VERSION = "5.0.0"

# Modes d'apparition proposés pour l'Intro et l'Outro.
MODES_APPARITION = ["Début", "Milieu", "Fin", "Personnalisé"]
# Durée minimale utile d'une bannière (en dessous, l'animation n'est plus lisible).
DUREE_MIN_BANNIERE = 0.3


def chemin_ressource(nom):
    """Chemin d'une ressource, compatible script et exécutable PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nom)


def resoudre_fenetre(mode, duree, duree_video, debut_personnalise=0.0):
    """Calcule la fenêtre d'affichage (début, durée réelle) d'une bannière.

    Fonction unique utilisée par l'aperçu ET par l'export : c'est elle qui
    garantit que l'animation apparaît exactement au moment choisi.

    - ``Début``          : 0 s ;
    - ``Milieu``         : centrée sur le milieu de la vidéo ;
    - ``Fin``            : collée à la fin de la vidéo ;
    - ``Personnalisé``   : à la seconde demandée (bornée à la vidéo).

    La durée demandée est respectée autant que possible ; elle est raccourcie
    seulement si elle dépasse la fin de la vidéo.
    """
    try:
        duree_video = max(0.0, float(duree_video))
        duree = max(0.0, float(duree))
        debut_personnalise = float(debut_personnalise)
    except (TypeError, ValueError):
        return 0.0, 0.0

    if duree_video <= 0 or duree <= 0:
        return 0.0, 0.0

    duree = min(duree, duree_video)
    if mode == "Fin":
        debut = duree_video - duree
    elif mode == "Milieu":
        debut = (duree_video - duree) / 2.0
    elif mode == "Personnalisé":
        # On respecte la seconde demandée ; on la borne juste à la vidéo.
        debut = min(max(0.0, debut_personnalise), max(0.0, duree_video - 0.05))
    else:  # « Début » et tout mode inconnu
        debut = 0.0

    debut = max(0.0, min(debut, duree_video))
    duree = max(0.0, min(duree, duree_video - debut))
    return round(debut, 3), round(duree, 3)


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
    elif systeme == "Darwin":
        chemins = [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:
        chemins = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
    for c in chemins:
        if os.path.exists(c):
            return c
    return ""


def dessiner_icone_cloche(taille=96, couleur_cloche=(255, 215, 0, 255), avec_ondes=True):
    """Dessine une icône de cloche YouTube nette en RGBA (supersampling x2)."""
    s = taille * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx, cy = s // 2, s // 2
    # Anneau du haut
    r_top = int(s * 0.06)
    draw.ellipse([cx - r_top, int(s * 0.12), cx + r_top, int(s * 0.12) + 2 * r_top], fill=couleur_cloche)

    # Dôme de la cloche
    dome_w = int(s * 0.38)
    dome_top = int(s * 0.19)
    dome_bot = int(s * 0.56)
    draw.pieslice([cx - dome_w // 2, dome_top, cx + dome_w // 2, dome_bot], start=180, end=360, fill=couleur_cloche)

    # Corps de la cloche (trapèze)
    mid_y = (dome_top + dome_bot) // 2
    bot_y = int(s * 0.68)
    flare = int(s * 0.08)
    draw.polygon([
        (cx - dome_w // 2, mid_y),
        (cx + dome_w // 2, mid_y),
        (cx + dome_w // 2 + flare, bot_y),
        (cx - dome_w // 2 - flare, bot_y),
    ], fill=couleur_cloche)

    # Base arrondie de la cloche
    rim_h = int(s * 0.08)
    draw.rounded_rectangle(
        [cx - dome_w // 2 - flare - 4, bot_y - rim_h // 2, cx + dome_w // 2 + flare + 4, bot_y + rim_h // 2],
        radius=rim_h // 2,
        fill=couleur_cloche
    )

    # Battant en bas
    r_clap = int(s * 0.075)
    clap_y = bot_y + rim_h // 2 + int(s * 0.02)
    draw.ellipse([cx - r_clap, clap_y - r_clap // 2, cx + r_clap, clap_y + r_clap], fill=couleur_cloche)

    # Ondes de sonnerie (gauche & droite)
    if avec_ondes:
        stroke_w = max(4, int(s * 0.035))
        draw.arc([int(s * 0.08), int(s * 0.22), int(s * 0.38), int(s * 0.62)], start=135, end=225, fill=couleur_cloche, width=stroke_w)
        draw.arc([int(s * 0.62), int(s * 0.22), int(s * 0.92), int(s * 0.62)], start=315, end=45, fill=couleur_cloche, width=stroke_w)

    return img.resize((taille, taille), Image.LANCZOS)


def creer_banniere_youtube_pil(texte, font_path, font_size=36, bg_hex="#181818", text_hex="#FFFFFF", icon_size=64):
    """Crée la pilule de fond + texte, et laisse la place à gauche pour l'icône de cloche."""
    try:
        font = ImageFont.truetype(font_path, font_size) if font_path and os.path.exists(font_path) else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()

    dummy = Image.new("RGBA", (10, 10))
    d_draw = ImageDraw.Draw(dummy)
    bbox = d_draw.multiline_textbbox((0, 0), texte, font=font, align="left")
    txt_w = bbox[2] - bbox[0]
    txt_h = bbox[3] - bbox[1]

    pad_x = 28
    pad_y = 18
    gap = 18

    total_w = pad_x + icon_size + gap + txt_w + pad_x
    total_h = max(icon_size + pad_y * 2, txt_h + pad_y * 2)

    img = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Couleur de fond avec légère transparence (alpha 230/255)
    r = int(bg_hex[1:3], 16)
    g = int(bg_hex[3:5], 16)
    b = int(bg_hex[5:7], 16)
    draw.rounded_rectangle([0, 0, total_w - 1, total_h - 1], radius=total_h // 2, fill=(r, g, b, 230), outline=(255, 255, 255, 60), width=2)

    # Dessin du texte à droite de l'espace icône
    txt_x = pad_x + icon_size + gap - bbox[0]
    txt_y = (total_h - txt_h) // 2 - bbox[1]
    draw.multiline_text((txt_x, txt_y), texte, font=font, fill=text_hex, align="left")

    icon_offset = (pad_x, (total_h - icon_size) // 2)
    return img, icon_offset


class RenderCancelled(Exception):
    pass


class MoviePyUILogger(ProgressBarLogger):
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
        self.title(f"VideoText Studio Pro — Édition YouTube (v{VERSION})")
        self.geometry("1160x760")
        self.minsize(1020, 680)

        self.clip_preview = None
        self.video_duration = 0.0
        self.video_size = (1280, 720)
        self.preview_after_id = None
        self.preview_ctk_img = None
        self.cancel_requested = False
        self.is_rendering = False

        # Icône de la fenêtre (fonctionne aussi depuis l'exécutable PyInstaller).
        icone = chemin_ressource("icon.ico")
        if os.path.exists(icone):
            try:
                self.iconbitmap(icone)
            except Exception:
                pass

        # --- Variables Fichiers & Texte Principal ---
        self.video_path = ctk.StringVar()
        self.output_path = ctk.StringVar()
        self.font_path = ctk.StringVar(value=trouver_police_par_defaut())
        self.main_enabled = ctk.BooleanVar(value=True)
        self.font_size = ctk.IntVar(value=55)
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

        # --- Variables Intro YouTube ---
        self.intro_enabled = ctk.BooleanVar(value=True)
        self.intro_text = ctk.StringVar(value="Bienvenue ! Active la cloche 🔔")
        self.intro_duration = ctk.DoubleVar(value=4.0)
        self.intro_start_mode = ctk.StringVar(value="Début")
        self.intro_custom_start = ctk.StringVar(value="0.0")
        self.intro_bg_color = "#CC0000"  # Rouge YouTube
        self.intro_bell_enabled = ctk.BooleanVar(value=True)
        self.intro_custom_icon = ctk.StringVar(value="")

        # --- Variables Outro YouTube ---
        self.outro_enabled = ctk.BooleanVar(value=True)
        self.outro_text = ctk.StringVar(value="Abonne-toi pour ne rien rater !")
        self.outro_duration = ctk.DoubleVar(value=5.0)
        self.outro_start_mode = ctk.StringVar(value="Fin")
        self.outro_custom_start = ctk.StringVar(value="0.0")
        self.outro_bg_color = "#181818"  # Sombre moderne
        self.outro_bell_enabled = ctk.BooleanVar(value=True)
        self.outro_custom_icon = ctk.StringVar(value="")

        # Widgets des onglets YouTube : {est_intro: {...}} pour les mises à jour.
        self._widgets_youtube = {}
        # File d'attente UI : les callbacks du thread d'encodage passent par ici.
        self._file_ui = queue.Queue()

        self.preview_time = ctk.DoubleVar(value=0.0)

        self._construire_interface()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._vider_file_ui()

    # ==========================================
    # PASSAGE THREAD D'ENCODAGE → THREAD TK
    # ==========================================
    def _poster(self, fonction, *args):
        """Planifie un appel Tk depuis n'importe quel thread (thread-safe)."""
        self._file_ui.put((fonction, args))

    def _vider_file_ui(self):
        try:
            while True:
                try:
                    fonction, args = self._file_ui.get_nowait()
                except queue.Empty:
                    break
                try:
                    fonction(*args)
                except Exception:
                    pass
        except Exception:
            return
        try:
            self.after(80, self._vider_file_ui)
        except Exception:
            pass

    def _construire_interface(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ==========================================
        # PANNEAU GAUCHE
        # ==========================================
        left_container = ctk.CTkFrame(self, width=445, corner_radius=10)
        left_container.grid(row=0, column=0, sticky="nsew", padx=(15, 8), pady=15)
        left_container.grid_propagate(False)
        left_container.grid_rowconfigure(1, weight=1)
        left_container.grid_columnconfigure(0, weight=1)

        # Bloc Fichiers (toujours visible en haut)
        f_files = ctk.CTkFrame(left_container)
        f_files.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))

        ctk.CTkButton(f_files, text="📂 Ouvrir une vidéo", command=self.choisir_video).pack(fill="x", padx=10, pady=(10, 4))
        self.lbl_video_name = ctk.CTkLabel(f_files, text="Aucune vidéo sélectionnée", text_color="gray", wraplength=380)
        self.lbl_video_name.pack(padx=10, pady=(0, 6))

        row_out = ctk.CTkFrame(f_files, fg_color="transparent")
        row_out.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkEntry(row_out, textvariable=self.output_path, placeholder_text="Chemin de sortie (.mp4)").pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row_out, text="...", width=40, command=self.choisir_sortie).pack(side="right")

        # Onglets
        self.tabview = ctk.CTkTabview(left_container)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

        tab_main = self.tabview.add("Texte Principal")
        tab_intro = self.tabview.add("Intro YouTube")
        tab_outro = self.tabview.add("Outro YouTube")

        self._remplir_onglet_principal(tab_main)
        self._remplir_onglet_youtube(tab_intro, est_intro=True)
        self._remplir_onglet_youtube(tab_outro, est_intro=False)

        # ==========================================
        # PANNEAU DROIT : APERÇU & EXPORT
        # ==========================================
        right_panel = ctk.CTkFrame(self, corner_radius=10)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 15), pady=15)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        # En-tête + boutons de saut rapide
        header_right = ctk.CTkFrame(right_panel, fg_color="transparent")
        header_right.grid(row=0, column=0, sticky="ew", padx=15, pady=(12, 5))
        ctk.CTkLabel(header_right, text="Aperçu en direct", font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")

        ctk.CTkButton(header_right, text="Outro", width=80, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("outro")).pack(side="right", padx=(4, 0))
        ctk.CTkButton(header_right, text="Milieu", width=70, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("milieu")).pack(side="right", padx=4)
        ctk.CTkButton(header_right, text="Intro", width=80, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("intro")).pack(side="right", padx=4)

        self.preview_container = ctk.CTkFrame(right_panel, fg_color="#111111", corner_radius=8)
        self.preview_container.grid(row=1, column=0, sticky="nsew", padx=15, pady=5)
        self.preview_container.grid_propagate(False)

        self.preview_label = ctk.CTkLabel(self.preview_container, text="Chargez une vidéo pour afficher l'aperçu", text_color="gray")
        self.preview_label.place(relx=0.5, rely=0.5, anchor="center")

        f_scrub = ctk.CTkFrame(right_panel, fg_color="transparent")
        f_scrub.grid(row=2, column=0, sticky="ew", padx=15, pady=(5, 10))
        self.lbl_time = ctk.CTkLabel(f_scrub, text="00:00 / 00:00", width=100)
        self.lbl_time.pack(side="left")
        self.time_slider = ctk.CTkSlider(f_scrub, from_=0, to=1, variable=self.preview_time, command=self._on_scrub, state="disabled")
        self.time_slider.pack(side="left", fill="x", expand=True, padx=10)

        f_export = ctk.CTkFrame(right_panel, fg_color="#1E1E1E", corner_radius=8)
        f_export.grid(row=3, column=0, sticky="ew", padx=15, pady=(0, 15))

        btn_row = ctk.CTkFrame(f_export, fg_color="transparent")
        btn_row.pack(fill="x", padx=12, pady=(12, 8))

        self.btn_generer = ctk.CTkButton(btn_row, text="Générer la vidéo", height=42, font=ctk.CTkFont(size=14, weight="bold"), fg_color="#28a745", hover_color="#218838", command=self.lancer_generation)
        self.btn_generer.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_annuler = ctk.CTkButton(btn_row, text="Annuler", height=42, width=100, fg_color="#dc3545", hover_color="#c82333", state="disabled", command=self.annuler_generation)
        self.btn_annuler.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(f_export, height=14)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=12, pady=(0, 6))

        self.status_label = ctk.CTkLabel(f_export, text="Prêt.", text_color="#AAAAAA")
        self.status_label.pack(anchor="w", padx=12, pady=(0, 10))

        # Les deux onglets existent : on peut calculer les fenêtres d'apparition.
        self._maj_toutes_fenetres()

    def _remplir_onglet_principal(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        ctk.CTkCheckBox(scroll, text="Activer le texte principal", variable=self.main_enabled, command=self._planifier_apercu).pack(anchor="w", pady=(4, 8))

        self.text_input = ctk.CTkTextbox(scroll, height=75, font=ctk.CTkFont(size=13))
        self.text_input.insert("1.0", "Votre texte ici...")
        self.text_input.pack(fill="x", pady=(0, 10))
        self.text_input.bind("<KeyRelease>", lambda e: self._planifier_apercu())

        # Police
        row_font = ctk.CTkFrame(scroll, fg_color="transparent")
        row_font.pack(fill="x", pady=(0, 8))
        ctk.CTkEntry(row_font, textvariable=self.font_path, placeholder_text="Police (.ttf/.otf)").pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row_font, text="Police", width=65, command=self.choisir_police).pack(side="right")

        # Taille & Contour
        self.lbl_size = ctk.CTkLabel(scroll, text=f"Taille : {self.font_size.get()} px")
        self.lbl_size.pack(anchor="w")
        ctk.CTkSlider(scroll, from_=15, to=180, variable=self.font_size, command=self._on_size_change).pack(fill="x", pady=(0, 6))

        self.lbl_stroke = ctk.CTkLabel(scroll, text=f"Contour : {self.stroke_width.get()} px")
        self.lbl_stroke.pack(anchor="w")
        ctk.CTkSlider(scroll, from_=0, to=15, number_of_steps=15, variable=self.stroke_width, command=self._on_stroke_change).pack(fill="x", pady=(0, 8))

        # Couleurs
        row_colors = ctk.CTkFrame(scroll, fg_color="transparent")
        row_colors.pack(fill="x", pady=(0, 10))
        self.btn_text_color = ctk.CTkButton(row_colors, text="Texte", width=85, fg_color=self.text_color, text_color="#000", hover_color=self.text_color, command=self.choisir_couleur_texte)
        self.btn_text_color.pack(side="left", padx=(0, 5))
        self.btn_stroke_color = ctk.CTkButton(row_colors, text="Contour", width=85, fg_color=self.stroke_color, text_color="#FFF", hover_color=self.stroke_color, command=self.choisir_couleur_contour)
        self.btn_stroke_color.pack(side="left", padx=(0, 5))
        self.btn_bg_color = ctk.CTkButton(row_colors, text="Fond : Aucun", width=100, fg_color="#3A3A3A", command=self.choisir_couleur_fond)
        self.btn_bg_color.pack(side="left", padx=(0, 4))
        ctk.CTkButton(row_colors, text="✕", width=30, fg_color="#555", command=self.effacer_fond).pack(side="left")

        # Position & Timing
        positions = ["Centre", "Haut (Centré)", "Bas (Centré)", "Haut-Gauche", "Haut-Droite", "Bas-Gauche", "Bas-Droite"]
        ctk.CTkOptionMenu(scroll, variable=self.position_var, values=positions, command=lambda _: self._planifier_apercu()).pack(fill="x", pady=(0, 8))

        row_time = ctk.CTkFrame(scroll, fg_color="transparent")
        row_time.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(row_time, text="Début (s) :").pack(side="left")
        ctk.CTkEntry(row_time, textvariable=self.start_time_var, width=60).pack(side="left", padx=(6, 12))
        ctk.CTkCheckBox(row_time, text="Toute la vidéo", variable=self.full_duration_var, command=self._toggle_duration).pack(side="left")

        row_dur = ctk.CTkFrame(scroll, fg_color="transparent")
        row_dur.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(row_dur, text="Durée perso (s) :").pack(side="left")
        self.entry_duration = ctk.CTkEntry(row_dur, textvariable=self.custom_duration_var, width=65, state="disabled")
        self.entry_duration.pack(side="left", padx=8)

        self.lbl_fade_in = ctk.CTkLabel(scroll, text=f"Fondu entrée : {self.fade_in_var.get():.1f} s")
        self.lbl_fade_in.pack(anchor="w")
        ctk.CTkSlider(scroll, from_=0.0, to=3.0, number_of_steps=30, variable=self.fade_in_var, command=self._on_fade_change).pack(fill="x", pady=(0, 6))

        self.lbl_fade_out = ctk.CTkLabel(scroll, text=f"Fondu sortie : {self.fade_out_var.get():.1f} s")
        self.lbl_fade_out.pack(anchor="w")
        ctk.CTkSlider(scroll, from_=0.0, to=3.0, number_of_steps=30, variable=self.fade_out_var, command=self._on_fade_change).pack(fill="x")

    def _remplir_onglet_youtube(self, parent, est_intro=True):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        var_enable = self.intro_enabled if est_intro else self.outro_enabled
        var_text = self.intro_text if est_intro else self.outro_text
        var_dur = self.intro_duration if est_intro else self.outro_duration
        var_mode = self.intro_start_mode if est_intro else self.outro_start_mode
        var_custom = self.intro_custom_start if est_intro else self.outro_custom_start
        var_bell = self.intro_bell_enabled if est_intro else self.outro_bell_enabled
        var_icon = self.intro_custom_icon if est_intro else self.outro_custom_icon
        titre = "Activer l'animation d'Intro" if est_intro else "Activer l'animation d'Outro"

        ctk.CTkCheckBox(scroll, text=titre, variable=var_enable, font=ctk.CTkFont(weight="bold"), command=self._planifier_apercu).pack(anchor="w", pady=(6, 12))

        ctk.CTkLabel(scroll, text="Texte de la bannière :").pack(anchor="w")
        entry_txt = ctk.CTkEntry(scroll, textvariable=var_text)
        entry_txt.pack(fill="x", pady=(2, 10))
        entry_txt.bind("<KeyRelease>", lambda e: self._planifier_apercu())

        lbl_d = ctk.CTkLabel(scroll, text=f"Durée d'affichage : {var_dur.get():.1f} s")
        lbl_d.pack(anchor="w")

        def on_dur(v, lbl=lbl_d, intro=est_intro):
            lbl.configure(text=f"Durée d'affichage : {float(v):.1f} s")
            self._maj_resume_fenetre(intro)
            self._planifier_apercu()

        ctk.CTkSlider(scroll, from_=1.5, to=10.0, number_of_steps=17, variable=var_dur, command=on_dur).pack(fill="x", pady=(0, 10))

        # --- Moment d'activation : début / milieu / fin / seconde précise ---
        ctk.CTkLabel(scroll, text="Moment d'activation :", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        ctk.CTkOptionMenu(
            scroll, variable=var_mode, values=MODES_APPARITION,
            command=lambda _v: self._on_mode_apparition(est_intro),
        ).pack(fill="x", pady=(2, 6))

        row_debut = ctk.CTkFrame(scroll, fg_color="transparent")
        row_debut.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(row_debut, text="Seconde précise (s) :").pack(side="left")
        entry_debut = ctk.CTkEntry(row_debut, textvariable=var_custom, width=72)
        entry_debut.pack(side="left", padx=(6, 6))
        entry_debut.bind(
            "<KeyRelease>",
            lambda e, intro=est_intro: (self._maj_resume_fenetre(intro), self._planifier_apercu()),
        )
        ctk.CTkButton(
            row_debut, text="📍 Curseur", width=92, height=26, fg_color="#3A3A3A",
            command=lambda intro=est_intro: self._capturer_curseur(intro),
        ).pack(side="left")

        lbl_fenetre = ctk.CTkLabel(scroll, text="Fenêtre : chargez une vidéo", text_color="#4DA6FF",
                                   wraplength=370, justify="left", font=ctk.CTkFont(size=11))
        lbl_fenetre.pack(anchor="w", pady=(0, 10))

        self._widgets_youtube[est_intro] = {
            "entry": entry_debut,
            "resume": lbl_fenetre,
        }
        entry_debut.configure(state="normal" if var_mode.get() == "Personnalisé" else "disabled")

        ctk.CTkCheckBox(scroll, text="Afficher l'icône de cloche animée 🔔", variable=var_bell, command=self._planifier_apercu).pack(anchor="w", pady=(0, 10))

        # Couleur du badge
        bg_init = self.intro_bg_color if est_intro else self.outro_bg_color
        btn_bg = ctk.CTkButton(scroll, text="Couleur du badge YouTube", fg_color=bg_init, hover_color=bg_init)
        btn_bg.configure(command=lambda: self._choisir_couleur_badge(est_intro, btn_bg))
        btn_bg.pack(fill="x", pady=(0, 12))

        # Icône personnalisée optionnelle
        ctk.CTkLabel(scroll, text="Icône PNG personnalisée (optionnel) :", text_color="gray").pack(anchor="w")
        row_ico = ctk.CTkFrame(scroll, fg_color="transparent")
        row_ico.pack(fill="x", pady=(2, 8))
        ctk.CTkEntry(row_ico, textvariable=var_icon, placeholder_text="Par défaut : Cloche intégrée").pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row_ico, text="PNG", width=55, command=lambda: self._choisir_icone_png(var_icon)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row_ico, text="✕", width=32, fg_color="#555", command=lambda: (var_icon.set(""), self._planifier_apercu())).pack(side="left")

        info = ("Choisissez librement quand la bannière apparaît : au début, au milieu, "
                "à la fin, ou à la seconde exacte de votre choix.")
        ctk.CTkLabel(scroll, text=f"💡 {info}", text_color="#AAAAAA", wraplength=360, justify="left").pack(anchor="w", pady=(10, 0))

    # ==========================================
    # CALLBACKS UI
    # ==========================================
    def _sauter_vers(self, moment):
        if not self.clip_preview:
            return
        if moment == "milieu":
            t = self.video_duration * 0.5
        elif moment == "outro":
            debut, duree = self._fenetre_youtube(False)
            t = debut + min(0.4, duree / 2) if duree > 0 else max(0.0, self.video_duration - 2.0)
        else:
            debut, duree = self._fenetre_youtube(True)
            t = debut + min(0.4, duree / 2) if duree > 0 else min(1.0, self.video_duration * 0.1)
        t = max(0.0, min(t, max(0.0, self.video_duration - 0.05)))
        self.preview_time.set(t)
        self.lbl_time.configure(text=f"{self._fmt_time(t)} / {self._fmt_time(self.video_duration)}")
        self._actualiser_apercu()

    # ---------------------------------------------------------------
    # Moment d'activation des animations (Intro / Outro)
    # ---------------------------------------------------------------
    def _var_mode_apparition(self, est_intro):
        return self.intro_start_mode if est_intro else self.outro_start_mode

    def _var_debut_personnalise(self, est_intro):
        return self.intro_custom_start if est_intro else self.outro_custom_start

    def _var_duree_youtube(self, est_intro):
        return self.intro_duration if est_intro else self.outro_duration

    def _lire_debut_personnalise(self, est_intro):
        """Seconde saisie par l'utilisateur (0.0 si vide ou invalide)."""
        brut = self._var_debut_personnalise(est_intro).get().replace(",", ".").strip()
        try:
            return max(0.0, float(brut))
        except (AttributeError, ValueError):
            return 0.0

    def _fenetre_youtube(self, est_intro):
        """Fenêtre (début, durée) de l'Intro/Outro, calculée par la fonction commune."""
        return resoudre_fenetre(
            self._var_mode_apparition(est_intro).get(),
            self._var_duree_youtube(est_intro).get(),
            self.video_duration,
            self._lire_debut_personnalise(est_intro),
        )

    @staticmethod
    def _fmt_time_precis(sec):
        sec = max(0.0, float(sec))
        minutes = int(sec // 60)
        return f"{minutes:02d}:{sec % 60:05.2f}"

    def _maj_resume_fenetre(self, est_intro):
        """Met à jour l'état du champ et le résumé « affiche de … à … »."""
        widgets = self._widgets_youtube.get(est_intro)
        if not widgets:
            return
        mode = self._var_mode_apparition(est_intro).get()
        personnalise = mode == "Personnalisé"
        try:
            widgets["entry"].configure(state="normal" if personnalise else "disabled")
        except Exception:
            pass

        duree_demandee = float(self._var_duree_youtube(est_intro).get())
        if self.video_duration <= 0:
            widgets["resume"].configure(text="Fenêtre : chargez une vidéo pour la calculer.",
                                        text_color="#AAAAAA")
            return

        debut, duree = self._fenetre_youtube(est_intro)
        fin = debut + duree
        texte = (f"Fenêtre : {self._fmt_time_precis(debut)} → {self._fmt_time_precis(fin)} "
                 f"({duree:.1f} s)")
        couleur = "#4DA6FF"
        if duree + 0.01 < duree_demandee:
            couleur = "#FFA500"
            texte += "  ⚠ raccourcie (fin de vidéo atteinte)"
        if personnalise and self._lire_debut_personnalise(est_intro) >= self.video_duration:
            couleur = "#FFA500"
            texte = (f"Fenêtre : la seconde demandée ({self._lire_debut_personnalise(est_intro):.1f} s) "
                     f"dépasse la vidéo ({self.video_duration:.1f} s).")
        widgets["resume"].configure(text=texte, text_color=couleur)

    def _maj_toutes_fenetres(self):
        self._maj_resume_fenetre(True)
        self._maj_resume_fenetre(False)

    def _on_mode_apparition(self, est_intro):
        self._maj_resume_fenetre(est_intro)
        # Retour visuel immédiat : on place l'aperçu au début de la fenêtre.
        debut, duree = self._fenetre_youtube(est_intro)
        if self.clip_preview and duree > 0:
            t = min(debut + min(0.4, duree / 2), max(0.0, self.video_duration - 0.05))
            self.preview_time.set(t)
            self.lbl_time.configure(text=f"{self._fmt_time(t)} / {self._fmt_time(self.video_duration)}")
        self._planifier_apercu()

    def _capturer_curseur(self, est_intro):
        """Reprend la position du curseur d'aperçu comme seconde de départ."""
        self._var_debut_personnalise(est_intro).set(f"{self.preview_time.get():.1f}")
        self._var_mode_apparition(est_intro).set("Personnalisé")
        self._maj_resume_fenetre(est_intro)
        self._planifier_apercu()

    def _choisir_couleur_badge(self, est_intro, btn):
        init = self.intro_bg_color if est_intro else self.outro_bg_color
        c = colorchooser.askcolor(initialcolor=init)[1]
        if c:
            if est_intro:
                self.intro_bg_color = c
            else:
                self.outro_bg_color = c
            btn.configure(fg_color=c, hover_color=c)
            self._planifier_apercu()

    def _choisir_icone_png(self, var_icon):
        p = filedialog.askopenfilename(filetypes=[("Images PNG", "*.png")])
        if p:
            var_icon.set(p)
            self._planifier_apercu()

    def _on_size_change(self, val):
        self.lbl_size.configure(text=f"Taille : {int(val)} px")
        self._planifier_apercu()

    def _on_stroke_change(self, val):
        self.lbl_stroke.configure(text=f"Contour : {int(val)} px")
        self._planifier_apercu()

    def _on_fade_change(self, _=None):
        self.lbl_fade_in.configure(text=f"Fondu entrée : {self.fade_in_var.get():.1f} s")
        self.lbl_fade_out.configure(text=f"Fondu sortie : {self.fade_out_var.get():.1f} s")

    def _on_scrub(self, val):
        self.lbl_time.configure(text=f"{self._fmt_time(val)} / {self._fmt_time(self.video_duration)}")
        self._planifier_apercu(delai=80)

    def _toggle_duration(self):
        self.entry_duration.configure(state="disabled" if self.full_duration_var.get() else "normal")

    def _fmt_time(self, sec):
        sec = max(0, int(sec))
        return f"{sec // 60:02d}:{sec % 60:02d}"

    def choisir_video(self):
        chemin = filedialog.askopenfilename(filetypes=[("Vidéos", "*.mp4 *.avi *.mov *.mkv *.webm"), ("Tous", "*.*")])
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
            self.output_path.set(f"{base}_youtube.mp4")

            self.time_slider.configure(state="normal", to=max(0.1, self.video_duration - 0.1))
            self.preview_time.set(min(1.0, self.video_duration * 0.1))
            self.lbl_time.configure(text=f"{self._fmt_time(self.preview_time.get())} / {self._fmt_time(self.video_duration)}")
            self._maj_toutes_fenetres()
            self._actualiser_apercu()
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de lire la vidéo :\n{e}")

    def choisir_sortie(self):
        c = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4"), ("MOV", "*.mov")])
        if c:
            self.output_path.set(c)

    def choisir_police(self):
        c = filedialog.askopenfilename(filetypes=[("Polices", "*.ttf *.otf *.ttc")])
        if c:
            self.font_path.set(c)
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
    # APERÇU & CONSTRUCTION DES CLIPS YOUTUBE
    # ==========================================
    def _planifier_apercu(self, delai=120):
        if not self.clip_preview:
            return
        if self.preview_after_id:
            self.after_cancel(self.preview_after_id)
        self.preview_after_id = self.after(delai, self._actualiser_apercu)

    def _obtenir_icone_pil(self, custom_path, size):
        if custom_path and os.path.exists(custom_path):
            return Image.open(custom_path).convert("RGBA").resize((size, size), Image.LANCZOS)
        return dessiner_icone_cloche(taille=size)

    def _creer_text_clip_principal(self, texte, reglages=None):
        """Text clip du texte principal.

        ``reglages`` permet à l'export de travailler avec un instantané figé
        (aucun accès Tkinter depuis le thread d'encodage). Sans argument, les
        valeurs courantes de l'interface sont utilisées (aperçu).
        """
        if reglages is None:
            stroke_w = int(self.stroke_width.get())
            reglages = {
                "police": self.font_path.get().strip() or None,
                "taille": int(self.font_size.get()),
                "couleur": self.text_color,
                "contour": self.stroke_color,
                "epaisseur_contour": stroke_w,
                "fond": self.bg_color if self.bg_color else None,
            }
        stroke_w = int(reglages.get("epaisseur_contour", 0))
        stroke_c = reglages.get("contour") if stroke_w > 0 else None
        return TextClip(
            font=reglages.get("police"),
            text=texte,
            font_size=int(reglages.get("taille", 55)),
            color=reglages.get("couleur", "#FFFFFF"),
            bg_color=reglages.get("fond"),
            stroke_color=stroke_c,
            stroke_width=stroke_w,
            text_align="center",
            margin=(20, 20),
        )

    def _calculer_coords(self, vid_w, vid_h, txt_w, txt_h, position=None):
        pos = position or self.position_var.get()
        x, y = (vid_w - txt_w) // 2, (vid_h - txt_h) // 2
        if "Gauche" in pos:
            x = 20
        elif "Droite" in pos:
            x = vid_w - txt_w - 20
        if "Haut" in pos:
            y = 20
        elif "Bas" in pos:
            y = vid_h - txt_h - 20
        return int(x), int(y)

    def _obtenir_position_moviepy(self, position=None):
        mapping = {
            "Centre": ("center", "center"),
            "Haut (Centré)": ("center", "top"),
            "Bas (Centré)": ("center", "bottom"),
            "Haut-Gauche": ("left", "top"),
            "Haut-Droite": ("right", "top"),
            "Bas-Gauche": ("left", "bottom"),
            "Bas-Droite": ("right", "bottom"),
        }
        return mapping.get(position or self.position_var.get(), ("center", "center"))

    def _actualiser_apercu(self):
        if not self.clip_preview:
            return
        try:
            t = min(self.preview_time.get(), max(0.0, self.video_duration - 0.05))
            frame = self.clip_preview.get_frame(t)
            base_img = Image.fromarray(frame).convert("RGBA")
            vid_w, vid_h = base_img.size

            # 1. Texte principal (si actif à cet instant t)
            texte = self.text_input.get("1.0", "end-1c")
            if self.main_enabled.get() and texte.strip():
                try:
                    debut = max(0.0, float(self.start_time_var.get()))
                except ValueError:
                    debut = 0.0
                fin = self.video_duration if self.full_duration_var.get() else debut + float(self.custom_duration_var.get() or 5.0)

                if debut <= t <= fin:
                    txt_clip = self._creer_text_clip_principal(texte)
                    rgb = txt_clip.get_frame(0)
                    if txt_clip.mask is not None:
                        alpha = (txt_clip.mask.get_frame(0) * 255).astype("uint8")
                        txt_pil = Image.fromarray(np.dstack((rgb, alpha)))
                    else:
                        txt_pil = Image.fromarray(rgb).convert("RGBA")
                    x, y = self._calculer_coords(vid_w, vid_h, txt_pil.width, txt_pil.height)
                    base_img.paste(txt_pil, (x, y), txt_pil)
                    txt_clip.close()

            # 2. Intro YouTube : à la fenêtre choisie (début / milieu / fin / seconde)
            if self.intro_enabled.get() and self.intro_text.get().strip():
                debut_i, duree_i = self._fenetre_youtube(True)
                if duree_i > 0 and debut_i <= t <= debut_i + duree_i:
                    self._coller_banniere_apercu(
                        base_img, self.intro_text.get(), self.intro_bg_color,
                        self.intro_bell_enabled.get(), self.intro_custom_icon.get(),
                        t_local=t - debut_i, duree=duree_i,
                    )

            # 3. Outro YouTube : même logique, fenêtre indépendante
            if self.outro_enabled.get() and self.outro_text.get().strip():
                debut_o, duree_o = self._fenetre_youtube(False)
                if duree_o > 0 and debut_o <= t <= debut_o + duree_o:
                    self._coller_banniere_apercu(
                        base_img, self.outro_text.get(), self.outro_bg_color,
                        self.outro_bell_enabled.get(), self.outro_custom_icon.get(),
                        t_local=t - debut_o, duree=duree_o,
                    )

            cw = max(320, self.preview_container.winfo_width() - 20)
            ch = max(200, self.preview_container.winfo_height() - 20)
            ratio = min(cw / vid_w, ch / vid_h)
            new_size = (int(vid_w * ratio), int(vid_h * ratio))

            rgb_preview = base_img.convert("RGB")
            self.preview_ctk_img = ctk.CTkImage(light_image=rgb_preview, dark_image=rgb_preview, size=new_size)
            self.preview_label.configure(image=self.preview_ctk_img, text="")
        except Exception as e:
            self.status_label.configure(text=f"Aperçu : {e}", text_color="#FFA500")

    @staticmethod
    def _appliquer_alpha(image, alpha):
        """Retourne l'image avec son canal alpha multiplié par ``alpha``."""
        if alpha >= 0.999:
            return image
        resultat = image.copy()
        resultat.putalpha(resultat.getchannel("A").point(lambda v: int(v * max(0.0, alpha))))
        return resultat

    def _coller_banniere_apercu(self, base_img, texte, bg_hex, bell_on, custom_icon,
                                t_local=0.0, duree=None, police=None):
        """Incruste la bannière (glissement + vibration + fondu) comme à l'export."""
        vid_w, vid_h = base_img.size
        f_sz = max(20, int(vid_h * 0.036))
        ico_sz = int(f_sz * 1.7)
        banner_pil, (ix, iy) = creer_banniere_youtube_pil(
            texte, self.font_path.get().strip() if police is None else police,
            font_size=f_sz, bg_hex=bg_hex, icon_size=ico_sz if bell_on else 0
        )

        target_x = (vid_w - banner_pil.width) // 2
        target_y = vid_h - banner_pil.height - int(vid_h * 0.08)
        slide_dur = min(0.6, (duree or 1.0) / 3)
        fade_out_dur = min(0.5, (duree or 1.0) / 3)

        if 0 < slide_dur and t_local < slide_dur:
            p = max(0.0, t_local) / slide_dur
            ease = 1 - (1 - p) ** 3
            by = (vid_h - 1) - ((vid_h - 1) - target_y) * ease
        else:
            by = target_y

        alpha = 1.0
        if duree and t_local > duree - fade_out_dur > 0:
            alpha = max(0.0, (duree - t_local) / fade_out_dur)

        banniere = self._appliquer_alpha(banner_pil, alpha)
        base_img.paste(banniere, (target_x, int(by)), banniere)
        if bell_on:
            bell_pil = self._obtenir_icone_pil(custom_icon, ico_sz)
            dx, dy = 0, 0
            if slide_dur <= t_local <= (duree or 0) - fade_out_dur:
                dx = int(math.sin(t_local * 28) * 5)
                dy = int(math.cos(t_local * 28) * 2)
            bx = target_x + ix + dx
            by_bell = min(int(by) + iy + dy, vid_h - 1)
            bell_pil = self._appliquer_alpha(bell_pil, alpha)
            base_img.paste(bell_pil, (bx, by_bell), bell_pil)

    def _construire_clips_youtube(self, vid_w, vid_h, texte, bg_hex, bell_on,
                                  custom_icon, start_t, dur_t, police=None):
        """Construit les clips animés (bannière glissante + cloche qui sonne)."""
        f_sz = max(20, int(vid_h * 0.036))
        ico_sz = int(f_sz * 1.7) if bell_on else 0
        banner_pil, (ix, iy) = creer_banniere_youtube_pil(
            texte, self.font_path.get().strip() if police is None else police,
            font_size=f_sz, bg_hex=bg_hex, icon_size=ico_sz
        )

        target_x = (vid_w - banner_pil.width) // 2
        target_y = vid_h - banner_pil.height - int(vid_h * 0.08)
        start_y = vid_h - 1
        slide_dur = min(0.6, dur_t / 3)
        fade_out_dur = min(0.5, dur_t / 3)

        def pos_banniere(t):
            if t < slide_dur:
                p = t / slide_dur
                ease = 1 - (1 - p) ** 3  # Ease-out cubique
                y = start_y - (start_y - target_y) * ease
                return (target_x, int(y))
            return (target_x, target_y)

        banner_clip = (
            ImageClip(np.array(banner_pil), transparent=True)
            .with_start(start_t)
            .with_duration(dur_t)
            .with_position(pos_banniere)
            .with_effects([vfx.CrossFadeOut(fade_out_dur)])
        )
        clips = [banner_clip]

        if bell_on:
            bell_pil = self._obtenir_icone_pil(custom_icon, ico_sz)

            def pos_cloche(t):
                bx, by = pos_banniere(t)
                # Vibration de sonnerie après l'arrivée
                if slide_dur <= t <= dur_t - fade_out_dur:
                    dx = int(math.sin(t * 28) * 5)
                    dy = int(math.cos(t * 28) * 2)
                else:
                    dx, dy = 0, 0
                return (bx + ix + dx, min(by + iy + dy, vid_h - 1))

            bell_clip = (
                ImageClip(np.array(bell_pil), transparent=True)
                .with_start(start_t)
                .with_duration(dur_t)
                .with_position(pos_cloche)
                .with_effects([vfx.CrossFadeOut(fade_out_dur)])
            )
            clips.append(bell_clip)

        return clips

    # ==========================================
    # EXPORTATION VIDÉO
    # ==========================================
    def _style_principal(self):
        """Instantané des réglages de style du texte principal."""
        stroke_w = int(self.stroke_width.get())
        return {
            "police": self.font_path.get().strip() or None,
            "taille": int(self.font_size.get()),
            "couleur": self.text_color,
            "contour": self.stroke_color,
            "epaisseur_contour": stroke_w,
            "fond": self.bg_color if self.bg_color else None,
        }

    def _lire_config_export(self, texte):
        """Valide les réglages et fige toute la configuration (thread Tk).

        Lève ValueError avec un message lisible si un réglage est incohérent.
        L'aperçu et l'export partagent ``resoudre_fenetre`` : la fenêtre calculée
        ici est exactement celle que montrait l'aperçu.
        """
        config = {
            "texte": texte.strip(),
            "position": self.position_var.get(),
            "police": self.font_path.get().strip() or None,
            "principal": None,
            "intro": None,
            "outro": None,
        }

        if self.main_enabled.get() and texte.strip():
            try:
                debut = max(0.0, float(self.start_time_var.get().replace(",", ".")))
            except (AttributeError, ValueError):
                raise ValueError("Le temps de début du texte principal doit être un nombre de secondes.")
            if self.full_duration_var.get():
                duree = max(0.0, self.video_duration - debut)
            else:
                try:
                    duree = float(self.custom_duration_var.get().replace(",", "."))
                except (AttributeError, ValueError):
                    raise ValueError("La durée personnalisée doit être un nombre de secondes.")
                duree = min(max(0.0, duree), max(0.0, self.video_duration - debut))
            if debut >= self.video_duration:
                raise ValueError("Le début du texte principal dépasse la durée de la vidéo.")
            if duree <= 0:
                raise ValueError("La durée d'affichage du texte principal doit être supérieure à 0.")
            config["principal"] = {
                "debut": debut,
                "duree": duree,
                "style": self._style_principal(),
                "fade_in": float(self.fade_in_var.get()),
                "fade_out": float(self.fade_out_var.get()),
            }

        for cle, est_intro in (("intro", True), ("outro", False)):
            active = self.intro_enabled.get() if est_intro else self.outro_enabled.get()
            contenu = self.intro_text.get() if est_intro else self.outro_text.get()
            if not (active and contenu.strip()):
                continue
            nom = "Intro" if est_intro else "Outro"
            mode = self._var_mode_apparition(est_intro).get()
            duree = float(self._var_duree_youtube(est_intro).get())
            personnalise = self._lire_debut_personnalise(est_intro)

            if mode == "Personnalisé":
                if personnalise >= self.video_duration - DUREE_MIN_BANNIERE:
                    raise ValueError(
                        f"Le moment d'apparition de l'{nom} ({personnalise:.1f} s) est trop proche "
                        f"de la fin de la vidéo ({self.video_duration:.1f} s)."
                    )
            debut, duree_reelle = resoudre_fenetre(mode, duree, self.video_duration, personnalise)
            if duree_reelle < DUREE_MIN_BANNIERE:
                raise ValueError(
                    f"L'{nom} ne peut pas s'afficher : il ne reste que {duree_reelle:.1f} s "
                    f"après la seconde choisie."
                )
            config[cle] = {
                "debut": debut,
                "duree": duree_reelle,
                "texte": contenu,
                "bg": self.intro_bg_color if est_intro else self.outro_bg_color,
                "bell": bool(self.intro_bell_enabled.get() if est_intro else self.outro_bell_enabled.get()),
                "icone": self.intro_custom_icon.get() if est_intro else self.outro_custom_icon.get(),
            }
        return config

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

        has_main = self.main_enabled.get() and bool(texte.strip())
        has_intro = self.intro_enabled.get() and bool(self.intro_text.get().strip())
        has_outro = self.outro_enabled.get() and bool(self.outro_text.get().strip())

        if not (has_main or has_intro or has_outro):
            messagebox.showerror("Erreur", "Activez au moins un texte (Principal, Intro ou Outro).")
            return

        try:
            config = self._lire_config_export(texte)
        except ValueError as e:
            messagebox.showerror("Erreur", str(e))
            return

        self._maj_toutes_fenetres()
        self.cancel_requested = False
        self.is_rendering = True
        self.btn_generer.configure(state="disabled")
        self.btn_annuler.configure(state="normal")
        self.progress_bar.set(0)
        self.status_label.configure(text=self._resume_fenetres(config), text_color="#4DA6FF")

        threading.Thread(
            target=self._traiter_video,
            args=(video_in, video_out, config),
            daemon=True
        ).start()

    @staticmethod
    def _resume_fenetres(config):
        """Phrase de statut rappelant les fenêtres d'apparition validées."""
        morceaux = []
        for cle, nom in (("intro", "Intro"), ("outro", "Outro")):
            if config.get(cle):
                d = config[cle]
                morceaux.append(f"{nom} {d['debut']:.1f}→{d['debut'] + d['duree']:.1f} s")
        if not morceaux:
            return "Préparation de l'encodage..."
        return "Encodage — " + " · ".join(morceaux)

    def annuler_generation(self):
        if self.is_rendering:
            self.cancel_requested = True
            self.btn_annuler.configure(state="disabled")
            self.status_label.configure(text="Annulation en cours...", text_color="#FFA500")

    def _traiter_video(self, video_in, video_out, config):
        try:
            self._rendre_video(video_in, video_out, config)
            self._poster(self._fin_succes, video_out)
        except RenderCancelled:
            self._supprimer_fichier(video_out)
            self._poster(self._fin_annule)
        except Exception as e:
            self._supprimer_fichier(video_out)
            self._poster(self._fin_erreur, str(e))

    def _rendre_video(self, video_in, video_out, config):
        """Rendu effectif (thread d'encodage) ; lève une exception en cas d'échec."""
        clip_video = None
        clip_final = None
        try:
            clip_video = VideoFileClip(video_in)
            vid_w, vid_h = clip_video.size
            layers = [clip_video]

            # 1. Texte Principal
            principal = config.get("principal")
            if principal and principal["debut"] < clip_video.duration:
                duree = min(principal["duree"], clip_video.duration - principal["debut"])
                txt_clip = (
                    self._creer_text_clip_principal(config["texte"], principal["style"])
                    .with_position(self._obtenir_position_moviepy(config["position"]))
                    .with_start(principal["debut"])
                    .with_duration(duree)
                )
                effets = []
                f_in = min(principal["fade_in"], duree / 2)
                f_out = min(principal["fade_out"], duree / 2)
                if f_in > 0:
                    effets.append(vfx.CrossFadeIn(f_in))
                if f_out > 0:
                    effets.append(vfx.CrossFadeOut(f_out))
                if effets:
                    txt_clip = txt_clip.with_effects(effets)
                layers.append(txt_clip)

            # 2. Intro YouTube — à la fenêtre choisie
            intro = config.get("intro")
            if intro:
                layers.extend(self._construire_clips_youtube(
                    vid_w, vid_h, intro["texte"], intro["bg"], intro["bell"], intro["icone"],
                    intro["debut"], intro["duree"], config["police"],
                ))

            # 3. Outro YouTube — à la fenêtre choisie
            outro = config.get("outro")
            if outro:
                layers.extend(self._construire_clips_youtube(
                    vid_w, vid_h, outro["texte"], outro["bg"], outro["bell"], outro["icone"],
                    outro["debut"], outro["duree"], config["police"],
                ))

            clip_final = CompositeVideoClip(layers)
            logger = MoviePyUILogger(self)
            clip_final.write_videofile(video_out, codec="libx264", audio_codec="aac",
                                       threads=4, logger=logger)
        finally:
            if clip_final:
                clip_final.close()
            if clip_video:
                clip_video.close()

    @staticmethod
    def _supprimer_fichier(chemin):
        if os.path.exists(chemin):
            try:
                os.remove(chemin)
            except OSError:
                pass

    def _maj_progression(self, ratio):
        self.progress_bar.set(ratio)
        self.status_label.configure(text=f"Rendu vidéo : {int(ratio * 100)} %", text_color="#4DA6FF")

    def _fin_succes(self, video_out):
        self.is_rendering = False
        self.progress_bar.set(1.0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Exportation terminée avec succès (100 %) !", text_color="#28a745")
        messagebox.showinfo("Succès", f"Vidéo exportée :\n{video_out}")

    def _fin_annule(self):
        self.is_rendering = False
        self.progress_bar.set(0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Exportation annulée.", text_color="#FFA500")

    def _fin_erreur(self, message):
        self.is_rendering = False
        self.progress_bar.set(0)
        self.btn_generer.configure(state="normal")
        self.btn_annuler.configure(state="disabled")
        self.status_label.configure(text="Erreur lors de l'export.", text_color="#dc3545")
        messagebox.showerror("Erreur", f"Une erreur est survenue :\n{message}")

    def _on_close(self):
        if self.clip_preview:
            self.clip_preview.close()
        self.destroy()


def autotest_embarque(chemin_rapport):
    """Auto-test de l'exécutable : icône, ffmpeg et rendu vidéo réel.

    Utilisé par ``VideoTextStudioPro.exe --selftest``. Aucun affichage Tk n'est
    créé : l'exécutable est compilé en mode fenêtre, sans console. Le résultat
    détaillé est écrit dans ``chemin_rapport`` (code de sortie 0 = succès).
    """
    import imageio_ffmpeg

    lignes = []
    echecs = []

    def verifier(nom, condition, detail=""):
        lignes.append(f"[{'OK  ' if condition else 'ECHEC'}] {nom}"
                      + (f"  -> {detail}" if detail and not condition else ""))
        if not condition:
            echecs.append(nom)
        return condition

    def ffmpeg(args):
        return subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe()] + args,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
        )

    lignes.append(f"VideoText Studio Pro v{VERSION} — auto-test de l'exécutable")
    lignes.append(f"Exécutable : {sys.executable}")
    lignes.append(f"Ressources : {chemin_ressource('')}")
    lignes.append("")

    # 1. Fenêtres d'apparition.
    cas = [
        (("Début", 2.0, 8.0, 0.0), (0.0, 2.0)),
        (("Milieu", 2.0, 8.0, 0.0), (3.0, 2.0)),
        (("Fin", 2.0, 8.0, 0.0), (6.0, 2.0)),
        (("Personnalisé", 2.0, 8.0, 5.0), (5.0, 2.0)),
        (("Personnalisé", 2.0, 8.0, 7.5), (7.5, 0.5)),
    ]
    for arguments, attendu in cas:
        obtenu = resoudre_fenetre(*arguments)
        verifier(f"fenêtre {arguments[0]}", all(abs(a - b) <= 0.011 for a, b in zip(obtenu, attendu)),
                 f"attendu {attendu}, obtenu {obtenu}")

    # 2. Icône embarquée.
    chemin_icone = chemin_ressource("icon.ico")
    if verifier("icône embarquée présente", os.path.exists(chemin_icone), chemin_icone):
        try:
            ico = Image.open(chemin_icone)
            tailles = set(ico.ico.sizes())
            verifier("icône multi-résolutions (16→256)",
                     {(t, t) for t in (16, 32, 48, 256)} <= tailles, str(sorted(tailles)))
        except Exception as e:
            verifier("icône lisible", False, str(e))

    # 3. Moteur ffmpeg embarqué.
    try:
        exe_ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        verifier("ffmpeg embarqué présent", os.path.exists(exe_ffmpeg), exe_ffmpeg)
    except Exception as e:
        verifier("ffmpeg embarqué présent", False, str(e))
        exe_ffmpeg = None

    dossier = tempfile.mkdtemp(prefix="vts_executable_")
    source = os.path.join(dossier, "source.mp4")
    sortie = os.path.join(dossier, "sortie.mp4")
    try:
        # 4. Rendu réel : bannière visible uniquement au milieu de la vidéo.
        if exe_ffmpeg:
            resultat = ffmpeg(["-y", "-hide_banner", "-loglevel", "error",
                               "-f", "lavfi", "-i", "color=c=0x123456:s=320x180:d=2:r=25",
                               "-pix_fmt", "yuv420p", source])
            verifier("vidéo de test générée", resultat.returncode == 0 and os.path.exists(source),
                     resultat.stderr[-300:])

        if os.path.exists(source):
            texte = "MK ENGINEERING"
            debut, duree = resoudre_fenetre("Milieu", 0.7, 2.0)
            banniere, zone_icone = creer_banniere_youtube_pil(
                texte, trouver_police_par_defaut(), font_size=20,
                bg_hex="#CC0000", icon_size=34,
            )
            cloche = dessiner_icone_cloche(34)
            banniere.paste(cloche, zone_icone, cloche)
            calque = (ImageClip(np.array(banniere), transparent=True)
                      .with_start(debut).with_duration(duree)
                      .with_position(("center", "bottom")))
            clip = VideoFileClip(source)
            final = CompositeVideoClip([clip, calque])
            try:
                final.write_videofile(sortie, codec="libx264", audio=False,
                                      threads=2, logger=_AutotestLogger())
            finally:
                final.close()
                clip.close()
            verifier("export vidéo réussi", os.path.exists(sortie) and os.path.getsize(sortie) > 1000)

        if os.path.exists(sortie) and exe_ffmpeg:
            def extraire(instant, nom):
                chemin = os.path.join(dossier, nom)
                ffmpeg(["-y", "-hide_banner", "-loglevel", "error", "-i", sortie,
                        "-ss", f"{instant:.3f}", "-frames:v", "1", chemin])
                return np.asarray(Image.open(chemin).convert("RGB"), dtype=np.int16)

            avant = extraire(0.25, "avant.png")
            milieu = extraire(1.0, "milieu.png")
            apres = extraire(1.85, "apres.png")
            ecart_milieu = float(np.abs(milieu - avant).mean())
            ecart_apres = float(np.abs(apres - avant).mean())
            verifier("bannière visible au milieu", ecart_milieu > 2.0, f"écart {ecart_milieu:.2f}")
            verifier("bannière absente à la fin", ecart_apres < 1.0, f"écart {ecart_apres:.2f}")
    except Exception:
        verifier("rendu de bout en bout", False, traceback.format_exc()[-500:])
    finally:
        import shutil
        shutil.rmtree(dossier, ignore_errors=True)

    lignes.append("")
    if echecs:
        lignes.append(f"ÉCHEC : {len(echecs)} vérification(s) en erreur.")
    else:
        lignes.append("SUCCÈS : toutes les vérifications sont passées.")
    try:
        with open(chemin_rapport, "w", encoding="utf-8") as flux:
            flux.write("\n".join(lignes) + "\n")
    except OSError:
        pass
    return not echecs


class _AutotestLogger(ProgressBarLogger):
    """Logger muet : l'exécutable est compilé sans console."""

    def bars_callback(self, bar, attr, value, old_value=None):
        pass


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        # Auto-test de l'exécutable : vérifie l'icône, ffmpeg et un rendu réel.
        # La sortie est écrite dans un fichier (l'exe est sans console Windows).
        rapport = os.path.join(tempfile.gettempdir(), "VideoTextStudioPro_selftest.txt")
        sys.exit(0 if autotest_embarque(rapport) else 1)

    app = VideoTextProApp()
    app.mainloop()