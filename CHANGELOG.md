# Journal des versions — VideoText Studio Pro

## v5.0.0 — 2026-12-02

### Ajouté

- **Moment d'activation libre pour l'Intro et l'Outro** : `Début`, `Milieu`, `Fin`,
  `Personnalisé` (seconde exacte, virgule ou point acceptés).
- Fenêtres indépendantes pour l'Intro et l'Outro.
- Bouton **📍 Curseur** : capture la position de l'aperçu comme seconde personnalisée.
- Résumé de fenêtre en direct (`Intro 00:03.00 → 00:07.00`) avec avertissement quand la
  durée est raccourcie par la fin de la vidéo.
- Boutons de navigation **Intro / Milieu / Outro** adaptés aux fenêtres réelles.
- Validation à l'export : seconde trop proche de la fin et durée restante insuffisante
  (moins de `0,3 s`) refusées avec un message explicite.
- Icône **MK Engineering** multi-résolutions (16, 24, 32, 48, 64, 128, 256 px) + logo 1024 px.
- Générateur reproductible `generer_icone.py` et planche de contrôle des petites tailles.
- Exécutable Windows `VideoTextStudioPro.exe` (onefile, fenêtré, ffmpeg embarqué).
- Auto-test intégré de l'exécutable : `VideoTextStudioPro.exe --selftest`.
- Suite de tests complète : 62 vérifications, dont un export réel contrôlé image par image.
- Licence MIT, README v5, bilan de tests, scripts de build et de lancement.

### Modifié

- L'aperçu et l'export partagent désormais `resoudre_fenetre()` (WYSIWYG garanti).
- Les réglages sont figés dans un instantané avant l'encodage : plus aucun accès Tkinter
  depuis le thread de rendu.
- La progression passe par une file d'attente UI thread-safe.
- Le rendu de bannière accepte une police et une fenêtre explicites (aperçu et export).
- Le nettoyage des fichiers incomplets est centralisé.

### Inchangé

- `video_text_app.py` (v1), `video_text_app_v2.py`, `video_text_app_v3.py`,
  `video_text_app_v4.py` et `video_text_pro1.py` : aucun octet modifié.

## v4

- Résolution, qualité CRF/débit, preset x264 et débit audio réglables.
- Texte rendu à l'échelle de sortie.

## v3

- Moteur ffmpeg direct et repli automatique MoviePy.

## v2

- Aperçu WYSIWYG et auto-ajustement du texte.

## v1

- Version originale : incrustation de texte, position, durée, fondus.
