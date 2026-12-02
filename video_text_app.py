import os
import platform
import threading
import numpy as np
from PIL import Image
import customtkinter as ctk
from tkinter import filedialog, messagebox, colorchooser
from proglog import ProgressBarLogger
from moviepy import VideoFileClip, TextClip, CompositeVideoClip, vfx

# Configuration du thème CustomTkinter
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
                self.app.after(0, self.app._maj_progression, ratio)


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
        self.text_input.pack(fill="x", pady=(0, 12))
        self.text_input.bind("<KeyRelease>", lambda e: self._planifier_apercu())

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

    def _creer_text_clip(self, texte):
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
        x = (vid_w - txt_w) // 2
        y = (vid_h - txt_h) // 2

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

            texte = self.text_input.get("1.0", "end-1c")
            if texte.strip():
                txt_clip = self._creer_text_clip(texte)
                rgb = txt_clip.get_frame(0)
                if txt_clip.mask is not None:
                    alpha = (txt_clip.mask.get_frame(0) * 255).astype("uint8")
                    txt_pil = Image.fromarray(np.dstack((rgb, alpha)), mode="RGBA")
                else:
                    txt_pil = Image.fromarray(rgb, mode="RGB").convert("RGBA")

                x, y = self._calculer_coords(base_img.width, base_img.height, txt_pil.width, txt_pil.height)
                base_img.paste(txt_pil, (x, y), txt_pil)
                txt_clip.close()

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
            debut = max(0.0, float(self.start_time_var.get()))
            if debut >= clip_video.duration:
                raise ValueError("Le temps de début dépasse la durée de la vidéo.")

            if self.full_duration_var.get():
                duree = clip_video.duration - debut
            else:
                duree = min(float(self.custom_duration_var.get()), clip_video.duration - debut)

            txt_clip = self._creer_text_clip(texte)
            txt_clip = (
                txt_clip
                .with_position(self._obtenir_position_moviepy())
                .with_start(debut)
                .with_duration(duree)
            )

            # Ajout des animations de fondu (Fade In / Fade Out)
            effets = []
            f_in = min(self.fade_in_var.get(), duree / 2)
            f_out = min(self.fade_out_var.get(), duree / 2)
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
                logger=logger
            )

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