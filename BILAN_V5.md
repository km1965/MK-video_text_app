# Bilan v5 — VideoText Studio Pro

## État final

Version **5.0.0**, livrée sous forme de :

- source `video_text_pro2.py` ;
- exécutable Windows autonome `dist/VideoTextStudioPro.exe` (68,5 Mo / 71 832 929 octets) ;
- icône MK Engineering multi-résolutions et logo 1024 px ;
- documentation (`README_v5.md`, `CHANGELOG.md`, ce bilan) et licence MIT ;
- suite de tests complète et auto-test intégré à l'exécutable.

## Objectif

Permettre de choisir **le moment d'activation** des animations Intro et Outro
(auparavant figées au début et à la fin), avec un rendu d'aperçu identique à l'export.

## Résumé chiffré

| Métrique | Résultat |
|---|---|
| Tests source | **62 / 62** vérifications réussies |
| Auto-test de l'exécutable | **12 / 12** vérifications réussies |
| Modes d'activation | 4 (Début, Milieu, Fin, Personnalisé) |
| Fenêtres Intro / Outro | indépendantes |
| Tailles d'icône | 16, 24, 32, 48, 64, 128, 256 px |
| Logo de documentation | 1024 × 1024 px |
| Export de contrôle | 4,0 s, 320 × 180, H.264 |
| Taille de l'exécutable | 68,5 Mo |
| Code de sortie `--selftest` | 0 |

## Vérifications fonctionnelles

### Calcul des fenêtres

Cas testés : `Début`, `Milieu`, `Fin`, `Personnalisé`, seconde à `0`, seconde au-delà
de la vidéo, durée supérieure à la vidéo, durée nulle, entrée invalide, durée vidéo
négative. Les fenêtres sont exactes à `0,011 s` près.

### Interface

- Intro au début et Outro à la fin par défaut.
- Intro au milieu : fenêtre `3 → 7 s` pour une vidéo de 10 s et une durée de 4 s.
- Seconde personnalisée avec virgule française (`2,5`) correctement interprétée.
- Champ « Seconde précise » actif uniquement en mode `Personnalisé`.
- Capture du curseur (`📍`) : position `4,2 s` → mode `Personnalisé` → fenêtre `4,2 → 8,2 s`.
- Résumé de fenêtre affiché avec les horodatages formatés.
- Refus explicite d'une seconde à `9,9 s` sur une vidéo de 10 s (moins de `0,3 s` restante).
- Raccourcissement automatique signalé quand la durée dépasse la fin.

### Aperçu

- Bannière visible après le glissement.
- Bannière quasi invisible au départ (animation depuis le bas).
- Fondu de sortie atténuant la bannière.
- Cloche YouTube dorée dessinée par le code (aucune ressource externe requise).

### Export réel, contrôlé image par image

Configuration du test :

| Élément | Réglage |
|---|---|
| Source | 4 s, 320 × 180, couleur unie |
| Texte principal | `0,2 → 1,2 s`, position haut centré |
| Intro | `Milieu`, durée `1,0 s`, cloche activée |
| Outro | `Personnalisé` à `3,0 s`, durée `1,0 s`, cloche désactivée |

Résultats mesurés par différence moyenne avec la source :

| Instant | Attendu | Résultat |
|---|---|---|
| `0,10 s` | aucun overlay | conforme |
| `0,60 s` | texte principal présent | conforme |
| `1,35 s` | aucun overlay (avant l'Intro) | conforme |
| `2,00 s` | Intro présente | conforme |
| `2,80 s` | Intro terminée | conforme |
| `3,50 s` | Outro présente | conforme |

Contrôles complémentaires :

- durée exportée ≈ `4,0 s`, taille `320 × 180` ;
- cloche dorée présente sur l'Intro ;
- cloche absente de l'Outro quand la case est décochée ;
- variante `Début` = `0 → 1 s` et `Fin` = `3 → 4 s` validée.

## Auto-test de l'exécutable

L'exécutable embarque un mode de vérification autonome :

```powershell
.\dist\VideoTextStudioPro.exe --selftest
```

Il vérifie sans interface graphique :

1. les cinq cas de fenêtres ;
2. la présence et la validité de l'icône embarquée ;
3. la présence du binaire ffmpeg embarqué ;
4. la génération d'une vidéo de test ;
5. un export MoviePy réel avec bannière ;
6. la présence de la bannière au milieu et son absence à la fin.

Les 12 vérifications passent avec le code de sortie `0`. Le rapport est écrit dans
`%TEMP%\VideoTextStudioPro_selftest.txt`.

## Environnement de validation

| Élément | Version |
|---|---|
| Windows | 10.0.19045 |
| Python | 3.13.7 |
| MoviePy | 2.2.1 |
| NumPy | 2.5.4 |
| Pillow | 11.3.0 |
| CustomTkinter | 6.0.0 |
| imageio-ffmpeg | 0.8.1 |
| PyInstaller | 6.19.0 |

## Empreintes SHA-256

| Fichier | SHA-256 |
|---|---|
| `video_text_pro2.py` | `A098E706914312DF5162F5A53F9BAAC0E8B336417CD6CF299D9412540CA4636E` |
| `dist/VideoTextStudioPro.exe` | `90131B7D2034FA920827C18205F41F23D9B5737FE6BA3CDCA52A19C28C08B5B5` |

## Non-régression

Les versions antérieures n'ont pas été touchées :

| Fichier | SHA-256 |
|---|---|
| `video_text_app.py` (v1) | `FAE8845A64BCC8A7A0ECE97A1F982D9ABD94F4791C47C984D59B250BA6D42EDB` |
| `video_text_app_v2.py` | `FC69AA5626003875EFB35EEDD652E48F8D1836BFF8BF2892A1B103AB2FAACD55` |
| `video_text_app_v3.py` | `9F8E3C3C6F1AFC08C2A55645D867FFEFB4EFEAF752391D13962972924DD5B019` |
| `video_text_app_v4.py` | `374B2D5C20A36AC9BCE12104673C3BA103CB68199CEF98913321F8586B208886` |
| `video_text_pro1.py` | `04B13CF177D87B9BC7E22E70E34E8E3C203472EE9BB39FB5255E7D96086F11A0` |

## Limites connues

- Le rendu reste ré-encodé par MoviePy : les longues vidéos 4K prennent du temps.
- L'exécutable n'est pas signé numériquement ; Windows peut afficher un avertissement
  SmartScreen au premier lancement.
- La cloche est une animation graphique (vibration et ondes), sans piste audio dédiée.

## Clôture

La v5 remplit l'objectif : Intro et Outro peuvent être déclenchées au début, au milieu,
à la fin ou à une seconde exacte, avec un aperçu fidèle et un export contrôlé par tests.
Les versions v1 à v4 et `video_text_pro1.py` restent intactes.
