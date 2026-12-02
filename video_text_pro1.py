import os
import math
import platform
import threading
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import customtkinter as ctk
from tkinter import filedialog, messagebox, colorchooser
from proglog import ProgressBarLogger
from moviepy import VideoFileClip, TextClip, ImageClip, CompositeVideoClip, vfx

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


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
                self.app.after(0, self.app._maj_progression, ratio)


class VideoTextProApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("VideoText Studio Pro — Édition YouTube")
        self.geometry("1160x760")
        self.minsize(1020, 680)

        self.clip_preview = None
        self.video_duration = 0.0
        self.video_size = (1280, 720)
        self.preview_after_id = None
        self.preview_ctk_img = None
        self.cancel_requested = False
        self.is_rendering = False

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
        self.intro_bg_color = "#CC0000"  # Rouge YouTube
        self.intro_bell_enabled = ctk.BooleanVar(value=True)
        self.intro_custom_icon = ctk.StringVar(value="")

        # --- Variables Outro YouTube ---
        self.outro_enabled = ctk.BooleanVar(value=True)
        self.outro_text = ctk.StringVar(value="Abonne-toi pour ne rien rater !")
        self.outro_duration = ctk.DoubleVar(value=5.0)
        self.outro_bg_color = "#181818"  # Sombre moderne
        self.outro_bell_enabled = ctk.BooleanVar(value=True)
        self.outro_custom_icon = ctk.StringVar(value="")

        self.preview_time = ctk.DoubleVar(value=0.0)

        self._construire_interface()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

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

        ctk.CTkButton(header_right, text="Fin (Outro)", width=90, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("outro")).pack(side="right", padx=(4, 0))
        ctk.CTkButton(header_right, text="Milieu", width=70, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("milieu")).pack(side="right", padx=4)
        ctk.CTkButton(header_right, text="Début (Intro)", width=100, height=28, fg_color="#3A3A3A", command=lambda: self._sauter_vers("intro")).pack(side="right", padx=4)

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
        var_bell = self.intro_bell_enabled if est_intro else self.outro_bell_enabled
        var_icon = self.intro_custom_icon if est_intro else self.outro_custom_icon
        titre = "Activer l'animation d'Intro (Début)" if est_intro else "Activer l'animation d'Outro (Fin)"

        ctk.CTkCheckBox(scroll, text=titre, variable=var_enable, font=ctk.CTkFont(weight="bold"), command=self._planifier_apercu).pack(anchor="w", pady=(6, 12))

        ctk.CTkLabel(scroll, text="Texte de la bannière :").pack(anchor="w")
        entry_txt = ctk.CTkEntry(scroll, textvariable=var_text)
        entry_txt.pack(fill="x", pady=(2, 10))
        entry_txt.bind("<KeyRelease>", lambda e: self._planifier_apercu())

        lbl_d = ctk.CTkLabel(scroll, text=f"Durée d'affichage : {var_dur.get():.1f} s")
        lbl_d.pack(anchor="w")

        def on_dur(v, lbl=lbl_d):
            lbl.configure(text=f"Durée d'affichage : {float(v):.1f} s")
            self._planifier_apercu()

        ctk.CTkSlider(scroll, from_=1.5, to=10.0, number_of_steps=17, variable=var_dur, command=on_dur).pack(fill="x", pady=(0, 12))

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

        info = "Apparaît en glissant depuis le bas au début de la vidéo." if est_intro else "Apparaît en glissant depuis le bas à la fin de la vidéo."
        ctk.CTkLabel(scroll, text=f"💡 {info}", text_color="#AAAAAA", wraplength=360, justify="left").pack(anchor="w", pady=(10, 0))

    # ==========================================
    # CALLBACKS UI
    # ==========================================
    def _sauter_vers(self, moment):
        if not self.clip_preview:
            return
        if moment == "intro":
            t = min(1.0, self.video_duration * 0.1)
        elif moment == "milieu":
            t = self.video_duration * 0.5
        else:
            t = max(0.0, self.video_duration - min(2.0, self.outro_duration.get() / 2))
        self.preview_time.set(t)
        self.lbl_time.configure(text=f"{self._fmt_time(t)} / {self._fmt_time(self.video_duration)}")
        self._actualiser_apercu()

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

    def _creer_text_clip_principal(self, texte):
        police = self.font_path.get().strip() or None
        bg = self.bg_color if self.bg_color else None
        stroke_w = int(self.stroke_width.get())
        stroke_c = self.stroke_color if stroke_w > 0 else None
        return TextClip(
            font=police,
            text=texte,
            font_size=int(self.font_size.get()),
            color=self.text_color,
            bg_color=bg,
            stroke_color=stroke_c,
            stroke_width=stroke_w,
            text_align="center",
            margin=(20, 20),
        )

    def _calculer_coords(self, vid_w, vid_h, txt_w, txt_h):
        pos = self.position_var.get()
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

    def _obtenir_position_moviepy(self):
        mapping = {
            "Centre": ("center", "center"),
            "Haut (Centré)": ("center", "top"),
            "Bas (Centré)": ("center", "bottom"),
            "Haut-Gauche": ("left", "top"),
            "Haut-Droite": ("right", "top"),
            "Bas-Gauche": ("left", "bottom"),
            "Bas-Droite": ("right", "bottom"),
        }
        return mapping.get(self.position_var.get(), ("center", "center"))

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

            # 2. Intro YouTube (si t dans [0, intro_duration])
            if self.intro_enabled.get() and self.intro_text.get().strip() and t <= self.intro_duration.get():
                self._coller_banniere_apercu(base_img, self.intro_text.get(), self.intro_bg_color, self.intro_bell_enabled.get(), self.intro_custom_icon.get())

            # 3. Outro YouTube (si t dans [duration - outro_duration, duration])
            outro_d = self.outro_duration.get()
            if self.outro_enabled.get() and self.outro_text.get().strip() and t >= max(0.0, self.video_duration - outro_d):
                self._coller_banniere_apercu(base_img, self.outro_text.get(), self.outro_bg_color, self.outro_bell_enabled.get(), self.outro_custom_icon.get())

            cw = max(320, self.preview_container.winfo_width() - 20)
            ch = max(200, self.preview_container.winfo_height() - 20)
            ratio = min(cw / vid_w, ch / vid_h)
            new_size = (int(vid_w * ratio), int(vid_h * ratio))

            rgb_preview = base_img.convert("RGB")
            self.preview_ctk_img = ctk.CTkImage(light_image=rgb_preview, dark_image=rgb_preview, size=new_size)
            self.preview_label.configure(image=self.preview_ctk_img, text="")
        except Exception as e:
            self.status_label.configure(text=f"Aperçu : {e}", text_color="#FFA500")

    def _coller_banniere_apercu(self, base_img, texte, bg_hex, bell_on, custom_icon):
        vid_w, vid_h = base_img.size
        f_sz = max(20, int(vid_h * 0.036))
        ico_sz = int(f_sz * 1.7)
        banner_pil, (ix, iy) = creer_banniere_youtube_pil(
            texte, self.font_path.get().strip(), font_size=f_sz, bg_hex=bg_hex, icon_size=ico_sz if bell_on else 0
        )
        bx = (vid_w - banner_pil.width) // 2
        by = vid_h - banner_pil.height - int(vid_h * 0.08)
        base_img.paste(banner_pil, (bx, by), banner_pil)
        if bell_on:
            bell_pil = self._obtenir_icone_pil(custom_icon, ico_sz)
            base_img.paste(bell_pil, (bx + ix, by + iy), bell_pil)

    def _construire_clips_youtube(self, vid_w, vid_h, texte, bg_hex, bell_on, custom_icon, start_t, dur_t):
        """Construit les clips animés (bannière glissante + cloche qui sonne)."""
        f_sz = max(20, int(vid_h * 0.036))
        ico_sz = int(f_sz * 1.7) if bell_on else 0
        banner_pil, (ix, iy) = creer_banniere_youtube_pil(
            texte, self.font_path.get().strip(), font_size=f_sz, bg_hex=bg_hex, icon_size=ico_sz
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

        self.cancel_requested = False
        self.is_rendering = True
        self.btn_generer.configure(state="disabled")
        self.btn_annuler.configure(state="normal")
        self.progress_bar.set(0)
        self.status_label.configure(text="Préparation de l'encodage...", text_color="#4DA6FF")

        threading.Thread(
            target=self._traiter_video,
            args=(video_in, video_out, texte),
            daemon=True
        ).start()

    def annuler_generation(self):
        if self.is_rendering:
            self.cancel_requested = True
            self.btn_annuler.configure(state="disabled")
            self.status_label.configure(text="Annulation en cours...", text_color="#FFA500")

    def _traiter_video(self, video_in, video_out, texte):
        clip_video = None
        clip_final = None
        try:
            clip_video = VideoFileClip(video_in)
            vid_w, vid_h = clip_video.size
            layers = [clip_video]

            # 1. Texte Principal
            if self.main_enabled.get() and texte.strip():
                debut = max(0.0, float(self.start_time_var.get()))
                if debut < clip_video.duration:
                    duree = (clip_video.duration - debut) if self.full_duration_var.get() else min(float(self.custom_duration_var.get()), clip_video.duration - debut)
                    txt_clip = self._creer_text_clip_principal(texte).with_position(self._obtenir_position_moviepy()).with_start(debut).with_duration(duree)
                    effets = []
                    f_in = min(self.fade_in_var.get(), duree / 2)
                    f_out = min(self.fade_out_var.get(), duree / 2)
                    if f_in > 0:
                        effets.append(vfx.CrossFadeIn(f_in))
                    if f_out > 0:
                        effets.append(vfx.CrossFadeOut(f_out))
                    if effets:
                        txt_clip = txt_clip.with_effects(effets)
                    layers.append(txt_clip)

            # 2. Intro YouTube
            if self.intro_enabled.get() and self.intro_text.get().strip():
                dur_i = min(self.intro_duration.get(), clip_video.duration)
                layers.extend(self._construire_clips_youtube(
                    vid_w, vid_h, self.intro_text.get(), self.intro_bg_color,
                    self.intro_bell_enabled.get(), self.intro_custom_icon.get(), 0.0, dur_i
                ))

            # 3. Outro YouTube
            if self.outro_enabled.get() and self.outro_text.get().strip():
                dur_o = min(self.outro_duration.get(), clip_video.duration)
                start_o = max(0.0, clip_video.duration - dur_o)
                layers.extend(self._construire_clips_youtube(
                    vid_w, vid_h, self.outro_text.get(), self.outro_bg_color,
                    self.outro_bell_enabled.get(), self.outro_custom_icon.get(), start_o, dur_o
                ))

            clip_final = CompositeVideoClip(layers)
            logger = MoviePyUILogger(self)
            clip_final.write_videofile(video_out, codec="libx264", audio_codec="aac", threads=4, logger=logger)
            self.after(0, self._fin_succes, video_out)

        except RenderCancelled:
            if os.path.exists(video_out):
                try:
                    os.remove(video_out)
                except OSError:
                    pass
            self.after(0, self._fin_annule)
        except Exception as e:
            self.after(0, self._fin_erreur, str(e))
        finally:
            if clip_final:
                clip_final.close()
            if clip_video:
                clip_video.close()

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


if __name__ == "__main__":
    app = VideoTextProApp()
    app.mainloop()