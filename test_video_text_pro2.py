"""Tests complets de VideoText Studio Pro v5 (video_text_pro2.py).

Couvre :
1. le calcul des fenêtres d'apparition (début / milieu / fin / seconde précise) ;
2. l'icône MK Engineering (.ico multi-résolutions + logo) ;
3. l'interface : modes, résumé de fenêtre, capture du curseur, validation ;
4. l'aperçu : bannière visible uniquement dans la fenêtre choisie ;
5. l'export réel : une vidéo de test est rendue, puis des images sont
   extraites à des instants clés pour vérifier la présence/absence de
   l'Intro, de l'Outro, de la cloche et du texte principal.

Aucune dépendance à pytest :  python test_video_text_pro2.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback

import numpy as np
from PIL import Image

DOSSIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DOSSIER)

import video_text_pro2 as vt  # noqa: E402


# ---------------------------------------------------------------
# Petit harnais de tests
# ---------------------------------------------------------------
RESULTATS = []


def verifier(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    marque = "OK  " if condition else "ECHEC"
    ligne = f"[{marque}] {nom}"
    if detail and not condition:
        ligne += f"  -> {detail}"
    print(ligne)
    return condition


def executer_test(nom, fonction):
    print(f"\n--- {nom} ---")
    try:
        fonction()
    except Exception:
        RESULTATS.append((nom, False, "exception"))
        print(traceback.format_exc())


# ---------------------------------------------------------------
# 1. Calcul des fenêtres
# ---------------------------------------------------------------
def test_fenetres():
    cas = [
        # (mode, durée, durée vidéo, seconde, attendu)
        ("Début", 4.0, 10.0, 0.0, (0.0, 4.0)),
        ("Milieu", 4.0, 10.0, 0.0, (3.0, 4.0)),
        ("Fin", 4.0, 10.0, 0.0, (6.0, 4.0)),
        ("Personnalisé", 4.0, 10.0, 2.5, (2.5, 4.0)),
        ("Personnalisé", 4.0, 10.0, 0.0, (0.0, 4.0)),
        ("Personnalisé", 4.0, 10.0, 7.5, (7.5, 2.5)),   # raccourcie en fin de vidéo
        ("Personnalisé", 4.0, 10.0, 20.0, (9.95, 0.05)),  # bornée à la vidéo
        ("Milieu", 20.0, 10.0, 0.0, (0.0, 10.0)),        # durée > vidéo
        ("Début", 4.0, 0.0, 0.0, (0.0, 0.0)),
        ("Début", 0.0, 10.0, 0.0, (0.0, 0.0)),
    ]
    for mode, duree, duree_video, seconde, attendu in cas:
        obtenu = vt.resoudre_fenetre(mode, duree, duree_video, seconde)
        ok = all(abs(a - b) <= 0.011 for a, b in zip(obtenu, attendu))
        verifier(f"fenêtre {mode} / {duree}s / vidéo {duree_video}s / {seconde}s",
                 ok, f"attendu {attendu}, obtenu {obtenu}")

    verifier("entrée invalide -> (0, 0)", vt.resoudre_fenetre("Début", "abc", 10) == (0.0, 0.0))
    verifier("durée vidéo négative -> (0, 0)", vt.resoudre_fenetre("Fin", 4, -3) == (0.0, 0.0))


# ---------------------------------------------------------------
# 2. Icône
# ---------------------------------------------------------------
def test_icone():
    chemin = os.path.join(DOSSIER, "icon.ico")
    verifier("icon.ico existe", os.path.exists(chemin))
    if not os.path.exists(chemin):
        return
    ico = Image.open(chemin)
    tailles = sorted(ico.ico.sizes())
    attendues = [(t, t) for t in (16, 24, 32, 48, 64, 128, 256)]
    verifier("icon.ico contient 16→256 px", all(t in tailles for t in attendues), str(tailles))

    for t in (16, 32, 256):
        image = ico.ico.getimage((t, t)).convert("RGBA")
        alpha = image.getchannel("A")
        coins = [alpha.getpixel(p) for p in [(0, 0), (t - 1, 0), (0, t - 1), (t - 1, t - 1)]]
        centre = alpha.getpixel((t // 2, t // 2))
        verifier(f"icône {t}px coins transparents", max(coins) <= 8, str(coins))
        verifier(f"icône {t}px centre opaque", centre >= 200, str(centre))
        couleurs = image.convert("RGB").getcolors(maxcolors=1 << 20)
        verifier(f"icône {t}px non uniforme", couleurs is not None and len(couleurs) > 30,
                 f"{len(couleurs) if couleurs else 0} couleurs")

    logo = os.path.join(DOSSIER, "assets", "logo_mk_engineering.png")
    verifier("logo 1024 px présent", os.path.exists(logo))
    if os.path.exists(logo):
        image = Image.open(logo)
        verifier("logo 1024×1024", image.size == (1024, 1024), str(image.size))

    # Le générateur doit être reproductible.
    module = __import__("generer_icone")
    petite = module.dessiner_icone(64)
    verifier("générateur d'icône 64 px valide", petite.size == (64, 64) and petite.mode == "RGBA")


# ---------------------------------------------------------------
# 3. Interface (instanciation réelle de l'application)
# ---------------------------------------------------------------
def test_interface(app):
    app.video_duration = 10.0
    app.video_size = (320, 180)

    app.intro_duration.set(4.0)
    app.outro_duration.set(4.0)
    app.intro_start_mode.set("Début")
    app.outro_start_mode.set("Fin")
    app._maj_toutes_fenetres()

    verifier("Intro par défaut au début", app._fenetre_youtube(True) == (0.0, 4.0),
             str(app._fenetre_youtube(True)))
    verifier("Outro par défaut à la fin", app._fenetre_youtube(False) == (6.0, 4.0),
             str(app._fenetre_youtube(False)))

    app.intro_start_mode.set("Milieu")
    app._maj_toutes_fenetres()
    verifier("Intro au milieu", app._fenetre_youtube(True) == (3.0, 4.0),
             str(app._fenetre_youtube(True)))
    resume = app._widgets_youtube[True]["resume"].cget("text")
    verifier("résumé de fenêtre affiché", "00:03.00" in resume and "00:07.00" in resume, resume)

    app.outro_start_mode.set("Personnalisé")
    app.outro_custom_start.set("2,5")  # virgule décimale française
    app._maj_toutes_fenetres()
    verifier("Outro à la seconde précise (virgule)", app._fenetre_youtube(False) == (2.5, 4.0),
             str(app._fenetre_youtube(False)))
    verifier("champ seconde actif en mode personnalisé",
             app._widgets_youtube[False]["entry"].cget("state") == "normal")
    app.intro_start_mode.set("Fin")
    app._maj_toutes_fenetres()
    verifier("champ seconde inactif hors mode personnalisé",
             app._widgets_youtube[True]["entry"].cget("state") == "disabled")

    # Capture de la position du curseur.
    app.preview_time.set(4.2)
    app._capturer_curseur(True)
    verifier("capture du curseur -> mode personnalisé",
             app.intro_start_mode.get() == "Personnalisé" and app.intro_custom_start.get() == "4.2",
             app.intro_custom_start.get())
    verifier("capture du curseur -> fenêtre 4.2→8.2",
             app._fenetre_youtube(True) == (4.2, 4.0), str(app._fenetre_youtube(True)))

    # Validation.
    app.intro_start_mode.set("Personnalisé")
    app.intro_custom_start.set("9.9")
    try:
        app._lire_config_export("Texte principal")
        verifier("seconde trop proche de la fin refusée", False, "aucune exception")
    except ValueError as e:
        verifier("seconde trop proche de la fin refusée", "trop proche de la fin" in str(e), str(e))

    app.intro_custom_start.set("2.0")
    config = app._lire_config_export("Texte principal")
    verifier("config Intro figée à 2.0 s / 4.0 s",
             config["intro"]["debut"] == 2.0 and config["intro"]["duree"] == 4.0,
             str(config["intro"]))
    verifier("config contient le texte principal",
             config["principal"] is not None and config["texte"] == "Texte principal")
    verifier("config contient l'Outro à la seconde choisie",
             config["outro"]["debut"] == 2.5, str(config["outro"]))

    # Autre cas : la durée demandée dépasse la fin -> raccourcie et signalée.
    app.intro_custom_start.set("7.5")
    app.intro_duration.set(4.0)
    debut, duree = app._fenetre_youtube(True)
    app._maj_resume_fenetre(True)
    resume = app._widgets_youtube[True]["resume"].cget("text")
    verifier("durée raccourcie en fin de vidéo", (debut, duree) == (7.5, 2.5), f"{debut}, {duree}")
    verifier("avertissement de raccourcissement", "raccourcie" in resume, resume)


# ---------------------------------------------------------------
# 4. Aperçu
# ---------------------------------------------------------------
def test_apercu(app):
    base = Image.new("RGBA", (640, 360), (30, 30, 30, 255))
    police = vt.trouver_police_par_defaut()

    def pixels_banniere(t_local, duree=4.0):
        image = base.copy()
        app._coller_banniere_apercu(image, "Bienvenue !", "#CC0000", True, "",
                                    t_local=t_local, duree=duree, police=police)
        return int((np.asarray(image)[:, :, :3].sum(axis=2) > 150).sum())

    sans = pixels_banniere(0.0, duree=4.0)  # tout en bas : quasi rien
    apres_glissement = pixels_banniere(1.0, duree=4.0)
    pendant_fondu = pixels_banniere(3.9, duree=4.0)
    verifier("bannière visible après le glissement", apres_glissement > 5000, str(apres_glissement))
    verifier("bannière quasi invisible au départ du glissement", sans < apres_glissement // 2,
             f"{sans} vs {apres_glissement}")
    verifier("fondu de sortie atténue la bannière", pendant_fondu < apres_glissement,
             f"{pendant_fondu} vs {apres_glissement}")

    # La cloche intégrée est bien dorée.
    cloche = vt.dessiner_icone_cloche(taille=64)
    tableau = np.asarray(cloche)
    dores = ((tableau[:, :, 0] > 200) & (tableau[:, :, 1] > 170) & (tableau[:, :, 2] < 120)).sum()
    verifier("cloche YouTube dorée dessinée", dores > 100, str(dores))


# ---------------------------------------------------------------
# 5. Export réel
# ---------------------------------------------------------------
def _ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _executer(args):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace")


def _extraire_frame(video, instant, sortie):
    resultat = _executer([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                          "-i", video, "-ss", f"{instant:.3f}", "-frames:v", "1", sortie])
    if resultat.returncode != 0 or not os.path.exists(sortie):
        raise RuntimeError(f"extraction impossible à {instant}s : {resultat.stderr[-400:]}")


def _ecart(video_a, instant_a, video_b, instant_b, dossier):
    fa = os.path.join(dossier, f"a_{instant_a:.2f}.png")
    fb = os.path.join(dossier, f"b_{instant_b:.2f}.png")
    _extraire_frame(video_a, instant_a, fa)
    _extraire_frame(video_b, instant_b, fb)
    a = np.asarray(Image.open(fa).convert("RGB"), dtype=np.int16)
    b = np.asarray(Image.open(fb).convert("RGB"), dtype=np.int16)
    return float(np.abs(a - b).mean())


def test_export(app, dossier):
    source = os.path.join(dossier, "source.mp4")
    sortie = os.path.join(dossier, "sortie.mp4")

    resultat = _executer([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                          "-f", "lavfi", "-i", "color=c=0x123456:s=320x180:d=4:r=30",
                          "-pix_fmt", "yuv420p", source])
    if resultat.returncode != 0:
        verifier("vidéo de test créée", False, resultat.stderr[-400:])
        return
    verifier("vidéo de test créée (4 s, 320×180)", os.path.exists(source))

    # Réglages : texte principal 0.2→1.2 s, Intro au milieu, Outro à 3.0 s.
    app.main_enabled.set(True)
    app.text_input.delete("1.0", "end")
    app.text_input.insert("1.0", "PRINCIPAL")
    app.start_time_var.set("0.2")
    app.full_duration_var.set(False)
    app.custom_duration_var.set("1.0")
    app.fade_in_var.set(0.0)
    app.fade_out_var.set(0.0)
    app.position_var.set("Haut (Centré)")

    app.intro_enabled.set(True)
    app.intro_text.set("BIENVENUE")
    app.intro_duration.set(1.0)
    app.intro_start_mode.set("Milieu")
    app.intro_custom_start.set("0.0")
    app.intro_bell_enabled.set(True)

    app.outro_enabled.set(True)
    app.outro_text.set("ABONNE-TOI")
    app.outro_duration.set(1.0)
    app.outro_start_mode.set("Personnalisé")
    app.outro_custom_start.set("3.0")
    app.outro_bell_enabled.set(False)

    app.video_duration = 4.0
    config = app._lire_config_export("PRINCIPAL")
    verifier("fenêtre Intro export = 1.5→2.5",
             abs(config["intro"]["debut"] - 1.5) < 0.001 and abs(config["intro"]["duree"] - 1.0) < 0.001,
             str(config["intro"]))
    verifier("fenêtre Outro export = 3.0→4.0",
             abs(config["outro"]["debut"] - 3.0) < 0.001 and abs(config["outro"]["duree"] - 1.0) < 0.001,
             str(config["outro"]))

    # Rendu dans un thread, comme en production, en pompant les événements Tk.
    erreurs = []

    def rendre():
        try:
            app._rendre_video(source, sortie, config)
        except Exception as e:  # remonte l'erreur au test
            erreurs.append(e)

    fil = threading.Thread(target=rendre)
    fil.start()
    while fil.is_alive():
        app.update()
        fil.join(0.05)
    fil.join()
    verifier("export sans erreur", not erreurs, str(erreurs[:1]))
    verifier("fichier de sortie créé", os.path.exists(sortie) and os.path.getsize(sortie) > 1000)

    if not os.path.exists(sortie):
        return

    import moviepy
    from moviepy import VideoFileClip
    with VideoFileClip(sortie) as clip:
        duree = float(clip.duration)
        taille = tuple(clip.size)
    verifier("durée export ≈ 4.0 s", abs(duree - 4.0) < 0.25, str(duree))
    verifier("taille export 320×180", taille == (320, 180), str(taille))

    # Écarts par rapport à la source : overlay présent / absent.
    seuil_present, seuil_absent = 3.0, 1.5
    ecart_avant = _ecart(sortie, 0.10, source, 0.10, dossier)
    ecart_texte = _ecart(sortie, 0.60, source, 0.60, dossier)
    ecart_creux = _ecart(sortie, 1.35, source, 1.35, dossier)
    ecart_intro = _ecart(sortie, 2.00, source, 2.00, dossier)
    ecart_apres_intro = _ecart(sortie, 2.80, source, 2.80, dossier)
    ecart_outro = _ecart(sortie, 3.50, source, 3.50, dossier)

    verifier("aucun overlay avant le texte principal", ecart_avant < seuil_absent, f"{ecart_avant:.2f}")
    verifier("texte principal présent à 0.6 s", ecart_texte > seuil_present, f"{ecart_texte:.2f}")
    verifier("aucun overlay à 1.35 s (avant l'Intro)", ecart_creux < seuil_absent, f"{ecart_creux:.2f}")
    verifier("Intro présente à 2.0 s (milieu)", ecart_intro > seuil_present, f"{ecart_intro:.2f}")
    verifier("Intro terminée à 2.8 s", ecart_apres_intro < seuil_absent, f"{ecart_apres_intro:.2f}")
    verifier("Outro présente à 3.5 s (seconde choisie)", ecart_outro > seuil_present, f"{ecart_outro:.2f}")

    # Cloche dorée seulement sur l'Intro (Outro sans cloche).
    frame_intro = os.path.join(dossier, "intro.png")
    frame_outro = os.path.join(dossier, "outro.png")
    _extraire_frame(sortie, 2.0, frame_intro)
    _extraire_frame(sortie, 3.5, frame_outro)
    for nom, chemin, attendu in (("Intro", frame_intro, True), ("Outro", frame_outro, False)):
        tableau = np.asarray(Image.open(chemin).convert("RGB"), dtype=np.int16)
        dores = int(((tableau[:, :, 0] > 190) & (tableau[:, :, 1] > 150) &
                     (tableau[:, :, 2] < 130)).sum())
        if attendu:
            verifier(f"cloche visible sur l'{nom}", dores > 40, f"{dores} px dorés")
        else:
            verifier(f"cloche absente de l'{nom} (case décochée)", dores < 40, f"{dores} px dorés")

    # Un second rendu « tout au début / tout à la fin » doit rester possible.
    app.intro_start_mode.set("Début")
    app.intro_duration.set(1.0)
    app.outro_start_mode.set("Fin")
    app.outro_duration.set(1.0)
    config2 = app._lire_config_export("PRINCIPAL")
    verifier("Intro 'Début' = 0→1", config2["intro"]["debut"] == 0.0, str(config2["intro"]))
    verifier("Outro 'Fin' = 3→4", config2["outro"]["debut"] == 3.0, str(config2["outro"]))


# ---------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------
def main():
    # La console Windows est souvent en cp1252 : on force UTF-8 pour les accents
    # et les flèches utilisés dans les libellés de test.
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    print(f"VideoText Studio Pro — tests v{vt.VERSION}")
    print(f"Python {sys.version.split()[0]} · dossier {DOSSIER}")

    # Les dialogues bloqueraient la suite de tests : on les neutralise.
    vt.messagebox.showinfo = lambda *a, **k: None
    vt.messagebox.showerror = lambda *a, **k: None
    vt.messagebox.showwarning = lambda *a, **k: None

    executer_test("1. Calcul des fenêtres d'apparition", test_fenetres)
    executer_test("2. Icône MK Engineering", test_icone)

    dossier_temp = tempfile.mkdtemp(prefix="vts_tests_")
    app = None
    try:
        try:
            app = vt.VideoTextProApp()
            app.withdraw()
            app.update_idletasks()
        except Exception as e:
            print(f"\n[INFO] Interface Tk indisponible : {e}")
            verifier("application instanciable", False, str(e))
            app = None

        if app is not None:
            executer_test("3. Interface", lambda: test_interface(app))
            executer_test("4. Aperçu", lambda: test_apercu(app))
            executer_test("5. Export réel", lambda: test_export(app, dossier_temp))
    finally:
        if app is not None:
            try:
                if app.clip_preview:
                    app.clip_preview.close()
                app.destroy()
            except Exception:
                pass
        shutil.rmtree(dossier_temp, ignore_errors=True)

    total = len(RESULTATS)
    reussis = sum(1 for _n, ok, _d in RESULTATS if ok)
    print("\n" + "=" * 62)
    print(f"RÉSULTAT : {reussis}/{total} vérifications réussies")
    echecs = [(n, d) for n, ok, d in RESULTATS if not ok]
    if echecs:
        print("\nÉchecs :")
        for nom, detail in echecs:
            print(f"  - {nom}" + (f"  ({detail})" if detail else ""))
        print("=" * 62)
        return 1
    print("Tous les tests sont passés.")
    print("=" * 62)
    return 0


if __name__ == "__main__":
    sys.exit(main())
