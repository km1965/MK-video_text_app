"""Génère l'icône « MK Engineering » de VideoText Studio Pro.

Produit :
- ``icon.ico``                  : icône multi-résolutions (16 → 256 px) ;
- ``assets/logo_mk_engineering.png`` : logo 1024 px pour le README ;
- ``assets/icone_apercu.png``   : planche de contrôle des petites tailles.

Chaque taille du .ico est dessinée indépendamment (supersampling ×4) : les
détails (wordmark « ENGINEERING », liseré) disparaissent proprement sous 48 px
au lieu d'être illisibles.

Usage :  python generer_icone.py
"""

import os

from PIL import Image, ImageDraw, ImageFont

RACINE = os.path.dirname(os.path.abspath(__file__))
DOSSIER_ASSETS = os.path.join(RACINE, "assets")

# Palette « blueprint » de MK Engineering.
NAVY_HAUT = (14, 42, 71)       # #0E2A47
NAVY_BAS = (6, 22, 38)         # #061626
AMBRE = (240, 180, 41)         # #F0B429
AMBRE_CLAIR = (255, 208, 92)
BLANC = (255, 255, 255)
CYAN_RIM = (46, 124, 184)

TAILLES_ICO = [16, 24, 32, 48, 64, 128, 256]
SUPERSAMPLE = 4


def _police(taille, gras=True):
    """Police TrueType du système, avec repli robuste."""
    candidats = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ] if gras else [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for chemin in candidats:
        if os.path.exists(chemin):
            try:
                return ImageFont.truetype(chemin, taille)
            except OSError:
                continue
    try:
        return ImageFont.load_default(taille)
    except TypeError:
        return ImageFont.load_default()


def _texte_largeur(draw, texte, police, tracking=0.0):
    largeur = 0.0
    for caractere in texte:
        largeur += draw.textlength(caractere, font=police) + tracking
    return max(0.0, largeur - tracking)


def _texte_espace(draw, position, texte, police, remplissage, tracking=0.0, ancrage="ls"):
    """Écrit du texte avec un interlignage (tracking) en pixels."""
    x, y = position
    if ancrage == "ms":
        x -= _texte_largeur(draw, texte, police, tracking) / 2
    for caractere in texte:
        draw.text((x, y), caractere, font=police, fill=remplissage, anchor="ls")
        x += draw.textlength(caractere, font=police) + tracking


def _masque_arrondi(taille, rayon):
    masque = Image.new("L", (taille, taille), 0)
    ImageDraw.Draw(masque).rounded_rectangle([0, 0, taille - 1, taille - 1], radius=rayon, fill=255)
    return masque


def _degrade_vertical(taille, haut, bas):
    colonne = Image.new("RGB", (1, taille))
    pixels = colonne.load()
    for y in range(taille):
        t = y / max(1, taille - 1)
        # Léger biais : le haut reste lumineux plus longtemps.
        t = t ** 1.15
        pixels[0, y] = tuple(int(haut[i] + (bas[i] - haut[i]) * t) for i in range(3))
    return colonne.resize((taille, taille), Image.BILINEAR)


def dessiner_icone(taille):
    """Dessine l'icône à la taille demandée (RGBA, coins transparents)."""
    s = taille * SUPERSAMPLE
    rayon = int(s * 0.22)

    # 1. Fond dégradé + masque arrondi.
    fond = _degrade_vertical(s, NAVY_HAUT, NAVY_BAS).convert("RGBA")
    fond.putalpha(_masque_arrondi(s, rayon))

    # 2. Grille « plan d'ingénieur », discrète, limitée au masque.
    grille = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dg = ImageDraw.Draw(grille)
    pas = max(6, s // 11)
    for i in range(pas, s, pas):
        dg.line([(i, 0), (i, s)], fill=(120, 180, 235, 16), width=max(1, s // 420))
        dg.line([(0, i), (s, i)], fill=(120, 180, 235, 16), width=max(1, s // 420))
    # Deux arcs de construction, clin d'œil « bureau d'études ».
    dg.arc([int(-s * 0.28), int(-s * 0.28), int(s * 0.52), int(s * 0.52)],
           start=0, end=90, fill=(120, 180, 235, 34), width=max(1, s // 260))
    dg.arc([int(s * 0.62), int(s * 0.62), int(s * 1.3), int(s * 1.3)],
           start=180, end=270, fill=(120, 180, 235, 34), width=max(1, s // 260))
    grille.putalpha(Image.composite(grille.getchannel("A"), Image.new("L", (s, s), 0),
                                    _masque_arrondi(s, rayon)))
    fond = Image.alpha_composite(fond, grille)

    # 3. Filet lumineux en haut + liseré (calque dédié : on ne perce jamais
    #    l'opacité du fond en dessinant une couleur semi-transparente dessus).
    calque = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dc = ImageDraw.Draw(calque)
    dc.rounded_rectangle(
        [int(s * 0.012), int(s * 0.012), s - int(s * 0.012), s - int(s * 0.012)],
        radius=int(rayon * 0.95), outline=CYAN_RIM + (90,), width=max(1, int(s * 0.006)),
    )
    dc.line([(int(s * 0.2), int(s * 0.03)), (int(s * 0.8), int(s * 0.03))],
            fill=(150, 205, 255, 55), width=max(1, int(s * 0.004)))

    # 4. Bandeau ambré diagonal, très discret, derrière le monogramme.
    dc.polygon([(0, int(s * 0.78)), (s, int(s * 0.52)), (s, int(s * 0.66)), (0, int(s * 0.92))],
               fill=AMBRE + (20,))
    fond = Image.alpha_composite(fond, calque)
    dessin = ImageDraw.Draw(fond)

    # 5. Monogramme « MK » + lockup, sur un calque dédié.
    calque_texte = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dt = ImageDraw.Draw(calque_texte)
    grande = taille >= 128
    texte = "MK"
    taille_police = int(s * 0.52)
    police = _police(taille_police)
    largeur = _texte_largeur(dt, texte, police, tracking=-s * 0.008)
    # Réduction si nécessaire (police système plus large que prévu).
    while largeur > s * 0.64 and taille_police > 8:
        taille_police -= max(1, int(s * 0.01))
        police = _police(taille_police)
        largeur = _texte_largeur(dt, texte, police, tracking=-s * 0.008)

    baseline = int(s * (0.560 if grande else 0.590))
    # Ombre portée douce.
    _texte_espace(dt, (s / 2 + max(1, s * 0.006), baseline + max(1, s * 0.008)),
                  texte, police, (0, 0, 0, 90), tracking=-s * 0.008, ancrage="ms")
    _texte_espace(dt, (s / 2, baseline), texte, police, BLANC + (255,),
                  tracking=-s * 0.008, ancrage="ms")

    if grande:
        # Filet ambré + wordmark « ENGINEERING » ajusté à la largeur du tile.
        y_filet = int(s * 0.660)
        demi = int(s * 0.185)
        dt.rounded_rectangle(
            [s // 2 - demi, y_filet, s // 2 + demi, y_filet + max(2, int(s * 0.013))],
            radius=max(1, int(s * 0.007)), fill=AMBRE + (255,),
        )
        police_petite = _police(max(7, int(s * 0.060)))
        tracking = s * 0.030
        while _texte_largeur(dt, "ENGINEERING", police_petite, tracking) > s * 0.70 and tracking > 0:
            tracking *= 0.92
        while (_texte_largeur(dt, "ENGINEERING", police_petite, tracking) > s * 0.70
               and police_petite.size > 6):
            police_petite = _police(max(6, police_petite.size - 1))
        _texte_espace(dt, (s / 2, int(s * 0.762)), "ENGINEERING",
                      police_petite, AMBRE_CLAIR + (255,), tracking=tracking, ancrage="ms")
    else:
        # Tailles moyennes et petites : un simple trait ambré, lisible à 16 px.
        y = int(s * 0.735)
        demi = int(s * 0.20)
        dt.rounded_rectangle(
            [s // 2 - demi, y, s // 2 + demi, y + max(2, int(s * 0.055))],
            radius=max(1, int(s * 0.027)), fill=AMBRE + (255,),
        )
    fond = Image.alpha_composite(fond, calque_texte)

    # 6. Ré-application du masque (sécurité bords) puis réduction.
    fond.putalpha(Image.composite(fond.getchannel("A"), Image.new("L", (s, s), 0),
                                  _masque_arrondi(s, rayon)))
    return fond.resize((taille, taille), Image.LANCZOS)


def generer():
    os.makedirs(DOSSIER_ASSETS, exist_ok=True)

    # .ico multi-résolutions : chaque taille est dessinée puis fournie à Pillow
    # via `append_images` (sinon Pillow redimensionnerait une seule image).
    images = [dessiner_icone(t) for t in TAILLES_ICO]
    chemin_ico = os.path.join(RACINE, "icon.ico")
    images[-1].save(chemin_ico, format="ICO", sizes=[(t, t) for t in TAILLES_ICO],
                    append_images=images[:-1])
    print(f"icon.ico écrit ({os.path.getsize(chemin_ico)} octets, "
          f"{', '.join(str(t) for t in TAILLES_ICO)} px)")

    # Logo haute résolution pour la documentation.
    logo = dessiner_icone(1024)
    chemin_logo = os.path.join(DOSSIER_ASSETS, "logo_mk_engineering.png")
    logo.save(chemin_logo)
    print(f"assets/logo_mk_engineering.png écrit ({os.path.getsize(chemin_logo)} octets)")
    return chemin_ico, chemin_logo


def planche_apercu():
    """Planche de contrôle : rendu sur fond clair et sombre, tailles réelles."""
    tailles = [16, 24, 32, 48, 64, 128]
    marge, ecart = 28, 26
    largeur = marge * 2 + sum(tailles) + ecart * (len(tailles) - 1)
    hauteur = 2 * (marge * 2 + 128)
    planche = Image.new("RGB", (largeur, hauteur), (245, 247, 250))
    dessin = ImageDraw.Draw(planche)
    dessin.rectangle([0, hauteur // 2, largeur, hauteur], fill=(18, 22, 28))

    for bande, fond in ((0, (245, 247, 250)), (1, (18, 22, 28))):
        y_base = bande * hauteur // 2 + marge * 2 + 128
        x = marge
        for t in tailles:
            image = dessiner_icone(t)
            planche.paste(image, (x, y_base - t), image)
            etiquette = str(t)
            couleur = (60, 60, 60) if bande == 0 else (200, 200, 200)
            dessin.text((x, y_base + 10), etiquette, font=_police(13, gras=False),
                        fill=couleur, anchor="ls")
            x += t + ecart
    chemin = os.path.join(DOSSIER_ASSETS, "icone_apercu.png")
    planche.save(chemin)
    print(f"assets/icone_apercu.png écrit ({os.path.getsize(chemin)} octets)")


if __name__ == "__main__":
    generer()
    planche_apercu()
