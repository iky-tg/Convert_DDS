#!/usr/bin/env python3
# Convertisseur PNG <-> DDS pour les textures de livrées MSFS 2020 et 2024 (Linux et Windows).
# Auteur : iky_tg - licence MIT (voir le fichier LICENSE)
# Lancer avec : python3 convertisseur_dds.py
import base64
import io
import json
import os
import queue
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile

import numpy as np
from PIL import Image, ImageDraw

# Système : Windows ou Linux ; FIGE = programme transformé en .exe par PyInstaller
WINDOWS = os.name == "nt"
FIGE = getattr(sys, "frozen", False)
# Sous Windows, lancer les outils sans ouvrir de fenêtre noire de console
SANS_CONSOLE = {"creationflags": 0x08000000} if WINDOWS else {}


def cible_programme():
    # Ce que les raccourcis doivent lancer : le .exe, ou ce script
    return sys.executable if FIGE else os.path.abspath(__file__)


def dossier_programme():
    return os.path.dirname(cible_programme())


def meme_chemin(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


# ----------------------------------------------------------------------
# Langue : français si le système est en français, anglais sinon.
# Forcer une langue : python3 convertisseur_dds.py --fr  (ou --en)
# ----------------------------------------------------------------------
def langue_systeme():
    for choix in ("fr", "en"):
        if "--" + choix in sys.argv:
            return choix
    if WINDOWS:
        try:
            import ctypes
            # Langue de l'interface de Windows : 0x0C = français
            return "fr" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x0C else "en"
        except Exception:
            return "en"
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        valeur = os.environ.get(variable, "")
        if valeur:
            return "fr" if valeur.split(":")[0].lower().startswith("fr") else "en"
    return "en"


LANGUE = langue_systeme()

# Textes anglais (la clé est le texte français d'origine)
ANGLAIS = {
    # Formats et choix
    "norm (BC5 signé)": "norm (signed BC5)",
    "png (depuis un DDS)": "png (from a DDS)",
    "oui": "yes",
    "non": "no",
    # Conversions
    "ce fichier n'est pas un DDS": "this file is not a DDS",
    "fichier DDS produit invalide": "invalid DDS file produced",
    "en-tête DX10 inattendu pour du ": "unexpected DX10 header for ",
    "en-tête BC7 inattendu (pas de DX10)": "unexpected BC7 header (no DX10)",
    "Compressonator introuvable : ": "Compressonator not found: ",
    "Compressonator n'a pas produit de fichier : ": "Compressonator produced no file: ",
    "  Ignoré : ": "  Skipped: ",
    " existe déjà (cocher « Écraser »).": " already exists (tick “Overwrite”).",
    "  Attention : la transparence est ignorée avec le BC1.": "  Warning: transparency is ignored with BC1.",
    "  OK : ": "  OK: ",
    "pas de manifest.json ici ; la racine de la livrée semble être : ":
        "no manifest.json here; the livery root seems to be: ",
    "pas de manifest.json dans ce dossier : ce n'est pas la racine d'une livrée":
        "no manifest.json in this folder: this is not the root of a livery",
    "layout.json régénéré : ": "layout.json regenerated: ",
    " fichiers listés.": " files listed.",
    "  Ignoré : ce n'est pas un DDS.": "  Skipped: not a DDS.",
    "  Ignoré : ce n'est pas un PNG.": "  Skipped: not a PNG.",
    "  ERREUR : ": "  ERROR: ",
    "Terminé (": "Done (",
    " fichier(s) traité(s)).": " file(s) processed).",
    "ERREUR layout.json : ": "layout.json ERROR: ",
    "ERREUR : ": "ERROR: ",
    # Lanceur
    "Ce chemin contient un caractère non géré, déplace le script dans un dossier plus simple :":
        "This path contains an unsupported character, move the script to a simpler folder:",
    "Lanceur installé : ": "Launcher installed: ",
    "Il pointe vers : ": "It points to: ",
    "Ne déplace plus ce script ensuite, sinon recrée le lanceur depuis son nouvel emplacement.":
        "Do not move this script afterwards, or create the launcher again from its new location.",
    "Supprimé : ": "Removed: ",
    "Lanceur retiré.": "Launcher removed.",
    "Convertisseur DDS": "DDS Converter",
    "Convertir des textures PNG et DDS pour MSFS 2020 et 2024": "Convert PNG and DDS textures for MSFS 2020 and 2024",
    # Dépendances
    "Bibliothèques OpenEXR 2.5 (pour Compressonator)": "OpenEXR 2.5 libraries (for Compressonator)",
    "  Trouvé : ": "  Found: ",
    "  Téléchargement : ": "  Downloading: ",
    "  Échec (": "  Failed (",
    "impossible d'obtenir ": "unable to get ",
    ". Télécharge-le à la main dans ton dossier Téléchargements, puis relance l'installation.":
        ". Download it manually into your Downloads folder, then run the installation again.",
    "Tout est déjà installé.": "Everything is already installed.",
    "ERREUR : pkexec est introuvable, impossible de demander les droits administrateur.":
        "ERROR: pkexec not found, unable to ask for administrator rights.",
    "Paquets manquants : ": "Missing packages: ",
    "Compressonator CLI :": "Compressonator CLI:",
    "Bibliothèques OpenEXR :": "OpenEXR libraries:",
    "Une fenêtre va demander ton mot de passe (droits administrateur)…":
        "A window will ask for your password (administrator rights)…",
    "Installation annulée (mot de passe refusé ou fenêtre fermée).":
        "Installation cancelled (password refused or window closed).",
    "ERREUR : l'installation a échoué (code ": "ERROR: the installation failed (code ",
    "Installation terminée.": "Installation complete.",
    # Sélecteurs de fichiers
    "--title=Choisir des fichiers": "--title=Choose files",
    "--file-filter=Textures (png, dds) | *.png *.PNG *.dds *.DDS":
        "--file-filter=Textures (png, dds) | *.png *.PNG *.dds *.DDS",
    "--file-filter=Tous les fichiers | *": "--file-filter=All files | *",
    "--title=Choisir le dossier de sortie": "--title=Choose the output folder",
    "--title=Choisir le dossier racine de la livrée": "--title=Choose the livery root folder",
    "Choisir des fichiers": "Choose files",
    "Tous les fichiers": "All files",
    "Choisir le dossier de sortie": "Choose the output folder",
    "Choisir le dossier racine de la livrée": "Choose the livery root folder",
    "Annuler": "Cancel",
    "Ouvrir": "Open",
    "Choisir": "Select",
    # Fenêtre
    "Convertisseur PNG <-> DDS (MSFS 2020 / 2024)": "PNG <-> DDS Converter (MSFS 2020 / 2024)",
    "<span size='x-large' weight='bold'>Convertisseur PNG ⇄ DDS</span>\n"
    "<span alpha='70%'>Textures de livrées pour MSFS 2020 et 2024 · par iky_tg</span>":
        "<span size='x-large' weight='bold'>PNG ⇄ DDS Converter</span>\n"
        "<span alpha='70%'>Livery textures for MSFS 2020 and 2024 · by iky_tg</span>",
    "Paramètres": "Settings",
    "Fichiers à convertir (PNG ou DDS) :": "Files to convert (PNG or DDS):",
    "Fichiers à convertir (PNG ou DDS)": "Files to convert (PNG or DDS)",
    "Ajouter des fichiers…": "Add files…",
    "Retirer la sélection": "Remove selection",
    "Vider la liste": "Clear list",
    "Format de sortie :": "Output format:",
    "Créer aussi le fichier .PNG.DDS.json": "Also create the .PNG.DDS.json file",
    "Albedo transparent (json) :": "Transparent albedo (json):",
    "Écraser les fichiers existants": "Overwrite existing files",
    "Dossier de sortie (vide = dossier d'origine) :": "Output folder (empty = source folder):",
    "Norm : mipmaps comme les originaux (moyenne simple)": "Norm: mipmaps like the originals (simple average)",
    "Coché : mipmaps calculées comme celles des norm d'origine des avions.\n"
    "Décoché : normales renormalisées à chaque réduction (relief fin plus marqué de loin).":
        "Ticked: mipmaps computed like those of the aircraft's original norm maps.\n"
        "Unticked: normals renormalised at each reduction (fine relief more visible from afar).",
    "Livrée (layout.json)": "Livery (layout.json)",
    "Dossier racine de la livrée (celui qui contient manifest.json) :":
        "Livery root folder (the one containing manifest.json):",
    "Régénérer le layout.json après la conversion": "Regenerate layout.json after conversion",
    "Régénérer le layout.json maintenant": "Regenerate layout.json now",
    "Parcourir…": "Browse…",
    "Vider": "Clear",
    "Convertir": "Convert",
    "Journal": "Log",
    "Ajoute d'abord des fichiers.": "Add some files first.",
    "Indique le dossier racine de la livrée, ou décoche la régénération du layout.json.":
        "Enter the livery root folder, or untick the layout.json regeneration.",
    "Indique d'abord le dossier racine de la livrée.": "Enter the livery root folder first.",
    "Attention : Compressonator est introuvable (": "Warning: Compressonator not found (",
    "Seul le format norm et la conversion DDS vers PNG fonctionneront.":
        "Only the norm format and DDS to PNG conversion will work.",
    "Onglet Paramètres : bouton « Installer ce qui manque ».": "Settings tab: “Install what is missing” button.",
    "GTK est indisponible : utilisation de l'interface Tk.": "GTK is unavailable: using the Tk interface.",
    # Onglet Paramètres
    "Dépendances": "Dependencies",
    "Vérifier": "Check",
    "Installer ce qui manque": "Install what is missing",
    "<span alpha='70%'>Ton mot de passe sera demandé. Les fichiers .deb déjà présents dans "
    "Téléchargements sont réutilisés, sinon ils sont téléchargés.</span>":
        "<span alpha='70%'>Your password will be asked. The .deb files already in your "
        "Downloads folder are reused, otherwise they are downloaded.</span>",
    "Ton mot de passe sera demandé. Les fichiers .deb déjà présents dans "
    "Téléchargements sont réutilisés, sinon ils sont téléchargés.":
        "Your password will be asked. The .deb files already in your "
        "Downloads folder are reused, otherwise they are downloaded.",
    "Lanceur dans le menu des applications": "Launcher in the applications menu",
    "Créer le lanceur": "Create launcher",
    "Supprimer le lanceur": "Remove launcher",
    " (manquant)": " (missing)",
    "Aucun lanceur dans le menu.": "No launcher in the menu.",
    "✔  Lanceur présent dans le menu (chercher « Convertisseur »).":
        "✔  Launcher present in the menu (search for “Converter”).",
    "Attention : le lanceur pointe vers un autre emplacement :\n":
        "Warning: the launcher points to another location:\n",
    "\nClique sur « Créer le lanceur » pour le mettre à jour.": "\nClick “Create launcher” to update it.",
    "ERREUR lanceur : ": "Launcher ERROR: ",
    "Créer un raccourci sur le bureau": "Create a desktop shortcut",
    "Supprimer le raccourci du bureau": "Remove the desktop shortcut",
    "Raccourci supprimé du bureau : ": "Desktop shortcut removed: ",
    "Aucun raccourci du programme sur le bureau.": "No shortcut of this program on the desktop.",
    "À propos": "About",
    "Convertisseur PNG ⇄ DDS": "PNG ⇄ DDS Converter",
    "Textures de livrées pour MSFS 2020 et 2024.": "Livery textures for MSFS 2020 and 2024.",
    "Créé par iky_tg. Code écrit avec l'aide de Claude (Anthropic).":
        "Created by iky_tg. Code written with the help of Claude (Anthropic).",
    "Licence MIT : tu peux utiliser, modifier et partager ce programme librement, "
    "à condition de garder la mention de l'auteur et de la licence.":
        "MIT licence: you may use, modify and share this program freely, as long as you "
        "keep the author and licence notice.",
    "Moteur de compression BC1, BC3 et BC7 : Compressonator d'AMD (licence MIT).":
        "BC1, BC3 and BC7 compression engine: AMD Compressonator (MIT licence).",
    # Version Windows
    "Raccourci dans le menu Démarrer": "Shortcut in the Start menu",
    "Créer le raccourci": "Create shortcut",
    "Supprimer le raccourci": "Remove shortcut",
    "Aucun raccourci dans le menu Démarrer.": "No shortcut in the Start menu.",
    "✔  Raccourci présent dans le menu Démarrer (chercher « Convertisseur »).":
        "✔  Shortcut present in the Start menu (search for “Converter”).",
    "Attention : le raccourci pointe vers un autre emplacement :\n":
        "Warning: the shortcut points to another location:\n",
    "\nClique sur « Créer le raccourci » pour le mettre à jour.": "\nClick “Create shortcut” to update it.",
    "Raccourci créé dans le menu Démarrer : ": "Shortcut created in the Start menu: ",
    "Ne déplace plus ce programme ensuite, sinon recrée le raccourci depuis son nouvel emplacement.":
        "Do not move this program afterwards, or create the shortcut again from its new location.",
    "Compressonator (environ 76 Mo) est téléchargé depuis GitHub et installé dans ton "
    "dossier utilisateur, sans droits administrateur. Un zip déjà présent dans "
    "Téléchargements est réutilisé.":
        "Compressonator (about 76 MB) is downloaded from GitHub and installed in your user "
        "folder, without administrator rights. A zip already in Downloads is reused.",
    "Téléchargement de Compressonator (environ 76 Mo)…": "Downloading Compressonator (about 76 MB)…",
    "Extraction dans ": "Extracting to ",
    "compressonatorcli.exe absent du zip": "compressonatorcli.exe missing from the zip",
    "Tu peux aussi télécharger le zip à la main dans ton dossier Téléchargements : ":
        "You can also download the zip manually into your Downloads folder: ",
    "Dossier du bureau introuvable.": "Desktop folder not found.",
    "Raccourci créé sur le bureau : ": "Desktop shortcut created: ",
    # Explications des formats et onglet Aide
    "Aide": "Help",
    "Couleurs de la livrée, sans transparence (ou tout ou rien). Fichier léger. "
    "Suffisant pour la plupart des livrées.":
        "Livery colours, no transparency (or all-or-nothing). Small file. "
        "Enough for most liveries.",
    "Couleurs avec transparence progressive (vitres teintées, bords adoucis). "
    "Fichier deux fois plus lourd que BC1.":
        "Colours with smooth transparency (tinted windows, soft edges). "
        "File twice as large as BC1.",
    "Couleurs en haute qualité, avec ou sans transparence : dégradés et petits "
    "textes plus nets. Même poids que BC3, conversion plus lente.":
        "High-quality colours, with or without transparency: sharper gradients and "
        "small text. Same size as BC3, slower conversion.",
    "Carte de normales : le relief (rivets, tôles, joints). "
    "Format BC5 signé attendu par MSFS.":
        "Normal map: surface relief (rivets, panels, seams). "
        "Signed BC5 format expected by MSFS.",
    "Carte « comp » : occlusion, rugosité et métal réunis dans une seule image. "
    "Fichier léger.":
        "“comp” map: occlusion, roughness and metal packed into one image. Small file.",
    "Carte « comp » en haute qualité : passages plus propres entre zones mates "
    "et brillantes.":
        "High-quality “comp” map: cleaner transitions between matte and glossy areas.",
    "Zones qui brillent la nuit (fenêtres, logos éclairés). Fichier léger.":
        "Areas that glow at night (windows, lit logos). Small file.",
    "Zones lumineuses en haute qualité : halos et dégradés sans paliers.":
        "High-quality glowing areas: halos and gradients without banding.",
    "Transforme un DDS en PNG pour le retoucher (GIMP…). "
    "Les norm sont décodées correctement.":
        "Turns a DDS into a PNG for editing (GIMP…). Normal maps are decoded correctly.",
    "Les types de textures d'une livrée": "Texture types in a livery",
    "Le nom du fichier indique son rôle : albd (couleurs), norm (relief), comp (aspect "
    "de la surface) et emis (lumières). Chaque type a son propre format DDS.":
        "The file name tells its role: albd (colours), norm (relief), comp (surface "
        "look) and emis (lights). Each type has its own DDS format.",
    "albd : les couleurs (albedo)": "albd: colours (albedo)",
    "C'est la peinture de l'avion.\n"
    "• BC1 : léger, sans transparence progressive (un pixel est soit visible, soit "
    "invisible). Suffisant pour la plupart des livrées.\n"
    "• BC3 : pour une transparence progressive (vitres teintées, bords adoucis).\n"
    "• BC7 : meilleure qualité (dégradés, petits textes, logos fins), avec ou sans "
    "transparence. Fichier deux fois plus lourd que BC1.\n"
    "Le json indique « HasTransp » si l'image est transparente (réglage « auto »).":
        "This is the aircraft's paint.\n"
        "• BC1: small, no smooth transparency (a pixel is either visible or "
        "invisible). Enough for most liveries.\n"
        "• BC3: for smooth transparency (tinted windows, soft edges).\n"
        "• BC7: best quality (gradients, small text, fine logos), with or without "
        "transparency. File twice as large as BC1.\n"
        "The json gets “HasTransp” if the image is transparent (“auto” setting).",
    "norm : le relief (normal map)": "norm: relief (normal map)",
    "Image bleu-violet qui simule les petits reliefs : rivets, jointures des tôles, "
    "trappes. MSFS attend un format particulier, le BC5 signé, que paint.net et GIMP "
    "lisent ou écrivent mal (norm trop claires, effet baveux). Le programme l'encode "
    "et le décode lui-même.":
        "Blue-purple image that fakes small details: rivets, panel seams, hatches. "
        "MSFS expects a special format, signed BC5, which paint.net and GIMP read or "
        "write badly (maps too light, smeared look). This program encodes and decodes "
        "it itself.",
    "comp : l'aspect de la surface": "comp: surface look",
    "Trois informations rangées dans les canaux de couleur d'une seule image :\n"
    "• rouge = occlusion (ombres dans les creux),\n"
    "• vert = rugosité (noir = brillant, blanc = mat),\n"
    "• bleu = métal (noir = peinture, blanc = métal nu).\n"
    "Elle est enregistrée sans correction gamma. BC1 suffit en général ; BC7 évite les "
    "taches sur les dégradés de brillance.":
        "Three pieces of information stored in the colour channels of one image:\n"
        "• red = occlusion (shadows in recesses),\n"
        "• green = roughness (black = glossy, white = matte),\n"
        "• blue = metal (black = paint, white = bare metal).\n"
        "It is saved without gamma correction. BC1 is usually enough; BC7 avoids "
        "blotches on glossiness gradients.",
    "emis : les lumières": "emis: lights",
    "Les parties qui brillent d'elles-mêmes la nuit (fenêtres de cabine, logo éclairé). "
    "Noir = pas de lumière. BC1 suffit en général ; BC7 pour des halos plus doux.":
        "Parts that glow by themselves at night (cabin windows, lit logo). "
        "Black = no light. BC1 is usually enough; BC7 for softer halos.",
    "png : revenir à une image modifiable": "png: back to an editable image",
    "Convertit un DDS (n'importe lequel ci-dessus) en PNG, pour le retoucher dans GIMP "
    "ou Blender, puis le reconvertir en DDS.":
        "Converts a DDS (any of the above) to PNG, to edit it in GIMP or Blender, "
        "then convert it back to DDS.",
    "Lequel choisir ?": "Which one to choose?",
    "• Garder le même format que la texture d'origine que tu remplaces : c'est le plus sûr.\n"
    "• Peinture simple : albd1. Peinture avec beaucoup de détails fins : albd7.\n"
    "• Transparence progressive : albd3 ou albd7.\n"
    "• Relief : toujours norm.\n"
    "• comp et emis : BC1, sauf si des paliers ou des taches apparaissent.":
        "• Keep the same format as the original texture you replace: the safest choice.\n"
        "• Simple paint: albd1. Paint with lots of fine detail: albd7.\n"
        "• Smooth transparency: albd3 or albd7.\n"
        "• Relief: always norm.\n"
        "• comp and emis: BC1, unless banding or blotches appear.",
    "Le fichier .PNG.DDS.json": "The .PNG.DDS.json file",
    "MSFS en a besoin à côté de chaque texture, sinon elle apparaît en damier rose. "
    "Le programme le crée avec les bons indicateurs selon le type.":
        "MSFS needs it next to each texture, otherwise it shows as a pink checkerboard. "
        "The program writes it with the right flags for each type.",
    "Versions de plus en plus petites de la texture, utilisées quand l'avion est vu de "
    "loin. Elles sont toujours générées.":
        "Smaller and smaller versions of the texture, used when the aircraft is seen "
        "from afar. They are always generated.",
}


def _(texte):
    return texte if LANGUE == "fr" else ANGLAIS.get(texte, texte)


# Emplacement de Compressonator CLI
if WINDOWS:
    # Dossier du programme dans le profil de l'utilisateur (pas besoin de droits administrateur)
    DOSSIER_APPLI = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                                 "ConvertDDS")
    NOM_CMP_WIN = "compressonatorcli-4.6.0-win64"
    ZIP_CMP_WIN = ("https://github.com/GPUOpen-Tools/compressonator/releases/download/V4.6.0/"
                   + NOM_CMP_WIN + ".zip")
    # Cherché d'abord à côté du programme, sinon dans le dossier du programme de l'utilisateur
    COMPRESSONATOR = os.path.join(DOSSIER_APPLI, NOM_CMP_WIN, "compressonatorcli.exe")
    _a_cote = os.path.join(dossier_programme(), NOM_CMP_WIN, "compressonatorcli.exe")
    if os.path.exists(_a_cote):
        COMPRESSONATOR = _a_cote
    DOSSIER_COMPRESSONATOR = os.path.dirname(COMPRESSONATOR)
else:
    # Installé avec le paquet .deb
    DOSSIER_COMPRESSONATOR = "/usr/local/compressonator"
    COMPRESSONATOR = DOSSIER_COMPRESSONATOR + "/compressonatorcli"

# Nom affiché -> (type de texture, codage)
FORMATS = {
    "albd1 (BC1)": ("albd", "BC1"),
    "albd3 (BC3)": ("albd", "BC3"),
    "albd7 (BC7)": ("albd", "BC7S"),
    "norm (BC5 signé)": ("norm", "BC5S"),
    "comp (BC1)": ("comp", "BC1"),
    "comp (BC7)": ("comp", "BC7L"),
    "emis (BC1)": ("emis", "BC1"),
    "emis (BC7)": ("emis", "BC7S"),
    "png (depuis un DDS)": ("png", None),
}

# Courte explication affichée sous la liste des formats (onglet Conversion)
EXPLICATIONS = {
    "albd1 (BC1)": "Couleurs de la livrée, sans transparence (ou tout ou rien). Fichier léger. "
                   "Suffisant pour la plupart des livrées.",
    "albd3 (BC3)": "Couleurs avec transparence progressive (vitres teintées, bords adoucis). "
                   "Fichier deux fois plus lourd que BC1.",
    "albd7 (BC7)": "Couleurs en haute qualité, avec ou sans transparence : dégradés et petits "
                   "textes plus nets. Même poids que BC3, conversion plus lente.",
    "norm (BC5 signé)": "Carte de normales : le relief (rivets, tôles, joints). "
                        "Format BC5 signé attendu par MSFS.",
    "comp (BC1)": "Carte « comp » : occlusion, rugosité et métal réunis dans une seule image. "
                  "Fichier léger.",
    "comp (BC7)": "Carte « comp » en haute qualité : passages plus propres entre zones mates "
                  "et brillantes.",
    "emis (BC1)": "Zones qui brillent la nuit (fenêtres, logos éclairés). Fichier léger.",
    "emis (BC7)": "Zones lumineuses en haute qualité : halos et dégradés sans paliers.",
    "png (depuis un DDS)": "Transforme un DDS en PNG pour le retoucher (GIMP…). "
                           "Les norm sont décodées correctement.",
}

# Contenu de l'onglet Aide : (titre, texte)
AIDE = [
    ("Les types de textures d'une livrée",
     "Le nom du fichier indique son rôle : albd (couleurs), norm (relief), comp (aspect "
     "de la surface) et emis (lumières). Chaque type a son propre format DDS."),
    ("albd : les couleurs (albedo)",
     "C'est la peinture de l'avion.\n"
     "• BC1 : léger, sans transparence progressive (un pixel est soit visible, soit "
     "invisible). Suffisant pour la plupart des livrées.\n"
     "• BC3 : pour une transparence progressive (vitres teintées, bords adoucis).\n"
     "• BC7 : meilleure qualité (dégradés, petits textes, logos fins), avec ou sans "
     "transparence. Fichier deux fois plus lourd que BC1.\n"
     "Le json indique « HasTransp » si l'image est transparente (réglage « auto »)."),
    ("norm : le relief (normal map)",
     "Image bleu-violet qui simule les petits reliefs : rivets, jointures des tôles, "
     "trappes. MSFS attend un format particulier, le BC5 signé, que paint.net et GIMP "
     "lisent ou écrivent mal (norm trop claires, effet baveux). Le programme l'encode "
     "et le décode lui-même."),
    ("comp : l'aspect de la surface",
     "Trois informations rangées dans les canaux de couleur d'une seule image :\n"
     "• rouge = occlusion (ombres dans les creux),\n"
     "• vert = rugosité (noir = brillant, blanc = mat),\n"
     "• bleu = métal (noir = peinture, blanc = métal nu).\n"
     "Elle est enregistrée sans correction gamma. BC1 suffit en général ; BC7 évite les "
     "taches sur les dégradés de brillance."),
    ("emis : les lumières",
     "Les parties qui brillent d'elles-mêmes la nuit (fenêtres de cabine, logo éclairé). "
     "Noir = pas de lumière. BC1 suffit en général ; BC7 pour des halos plus doux."),
    ("png : revenir à une image modifiable",
     "Convertit un DDS (n'importe lequel ci-dessus) en PNG, pour le retoucher dans GIMP "
     "ou Blender, puis le reconvertir en DDS."),
    ("Lequel choisir ?",
     "• Garder le même format que la texture d'origine que tu remplaces : c'est le plus sûr.\n"
     "• Peinture simple : albd1. Peinture avec beaucoup de détails fins : albd7.\n"
     "• Transparence progressive : albd3 ou albd7.\n"
     "• Relief : toujours norm.\n"
     "• comp et emis : BC1, sauf si des paliers ou des taches apparaissent."),
    ("Le fichier .PNG.DDS.json",
     "MSFS en a besoin à côté de chaque texture, sinon elle apparaît en damier rose. "
     "Le programme le crée avec les bons indicateurs selon le type."),
    ("Mipmaps",
     "Versions de plus en plus petites de la texture, utilisées quand l'avion est vu de "
     "loin. Elles sont toujours générées."),
]

# Indicateurs du fichier .json selon le type de texture
FLAGS_BASE = ["FL_BITMAP_COMPRESSION", "FL_BITMAP_MIPMAP"]
FLAGS_COMP = FLAGS_BASE + ["FL_BITMAP_NO_GAMMA_CORRECTION", "FL_BITMAP_METAL_ROUGH_AO_DATA"]
FLAGS_NORM = FLAGS_BASE + ["FL_BITMAP_TANGENT_DXT5N", "FL_BITMAP_NO_GAMMA_CORRECTION"]

# Réglage des mipmaps des norm : True = moyenne simple (comme les norm d'origine du Quasar),
# False = normales renormalisées à chaque réduction (relief fin plus marqué de loin).
REGLAGES = {"mips_norm_simples": True}

# Code DXGI écrit dans l'en-tête des BC7 (99 = sRGB, 98 = linéaire)
DXGI_BC7_SRGB = 99
DXGI_BC7_LINEAIRE = 98


# ----------------------------------------------------------------------
# Noms de fichiers
# ----------------------------------------------------------------------
def dossier_de_sortie(src, dossier):
    # Dossier choisi, ou à défaut celui du fichier d'origine
    return dossier if dossier else os.path.dirname(os.path.abspath(src))


def nom_sortie_dds(src, dossier=""):
    nom = os.path.splitext(os.path.basename(src))[0] + ".PNG.DDS"
    return os.path.join(dossier_de_sortie(src, dossier), nom)


def nom_sortie_png(src, dossier=""):
    nom = os.path.basename(src)
    if nom.upper().endswith(".PNG.DDS"):
        nom = nom[:-8] + ".png"
    else:
        nom = os.path.splitext(nom)[0] + ".png"
    return os.path.join(dossier_de_sortie(src, dossier), nom)


# ----------------------------------------------------------------------
# BC5 (normales) : lecture
# ----------------------------------------------------------------------
def lire_dds_bc5(chemin):
    # Renvoie (largeur, hauteur, signe, donnees) si le DDS est du BC5, sinon None.
    with open(chemin, "rb") as f:
        data = f.read()
    if data[:4] != b"DDS ":
        raise ValueError(_("ce fichier n'est pas un DDS"))
    hauteur, largeur = struct.unpack_from("<II", data, 12)
    fourcc = data[84:88]
    debut = 128
    signe = None
    if fourcc == b"BC5S":
        signe = True
    elif fourcc in (b"BC5U", b"ATI2"):
        signe = False
    elif fourcc == b"DX10":
        dxgi = struct.unpack_from("<I", data, 128)[0]
        debut = 148
        if dxgi == 84:
            signe = True
        elif dxgi == 83:
            signe = False
    if signe is None:
        return None
    return largeur, hauteur, signe, data[debut:]


def decoder_bc4(blocs, signe):
    n = blocs.shape[0]
    if signe:
        e0 = np.maximum(blocs[:, 0].astype(np.int8).astype(np.float32), -127)
        e1 = np.maximum(blocs[:, 1].astype(np.int8).astype(np.float32), -127)
        bas, haut = -127.0, 127.0
    else:
        e0 = blocs[:, 0].astype(np.float32)
        e1 = blocs[:, 1].astype(np.float32)
        bas, haut = 0.0, 255.0
    palette = np.zeros((n, 8), np.float32)
    palette[:, 0] = e0
    palette[:, 1] = e1
    mode8 = e0 > e1
    for i in range(2, 8):
        p8 = ((8 - i) * e0 + (i - 1) * e1) / 7.0
        if i <= 5:
            p6 = ((6 - i) * e0 + (i - 1) * e1) / 5.0
        else:
            p6 = np.full(n, bas if i == 6 else haut, np.float32)
        palette[:, i] = np.where(mode8, p8, p6)
    octets = blocs[:, 2:8].astype(np.uint64)
    bits = np.zeros(n, np.uint64)
    for k in range(6):
        bits |= octets[:, k] << np.uint64(8 * k)
    indices = np.zeros((n, 16), np.int64)
    for t in range(16):
        indices[:, t] = ((bits >> np.uint64(3 * t)) & np.uint64(7)).astype(np.int64)
    valeurs = np.take_along_axis(palette, indices, axis=1)
    if signe:
        return valeurs / 127.0
    return valeurs / 255.0 * 2.0 - 1.0


def blocs_vers_image(vals, bw, bh):
    return vals.reshape(bh, bw, 4, 4).transpose(0, 2, 1, 3).reshape(bh * 4, bw * 4)


def dds_bc5_vers_image(largeur, hauteur, signe, donnees):
    bw, bh = (largeur + 3) // 4, (hauteur + 3) // 4
    nb = bw * bh
    arr = np.frombuffer(donnees[: nb * 16], np.uint8).reshape(nb, 16)
    x = blocs_vers_image(decoder_bc4(arr[:, 0:8], signe), bw, bh)[:hauteur, :largeur]
    y = blocs_vers_image(decoder_bc4(arr[:, 8:16], signe), bw, bh)[:hauteur, :largeur]
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, 1.0))
    rgb = np.stack([x, y, z], axis=-1)
    png = np.clip(np.round((rgb * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(png, "RGB")


# ----------------------------------------------------------------------
# BC5 signé (normales) : écriture
# ----------------------------------------------------------------------
def normales_depuis_image(img):
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    x = a[:, :, 0] * 2.0 - 1.0
    y = a[:, :, 1] * 2.0 - 1.0
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, 1.0))
    return np.stack([x, y, z], axis=-1)


def reduire(a):
    h, w, _ = a.shape
    if h > 1:
        a = (a[0:h // 2 * 2:2] + a[1:h // 2 * 2:2]) / 2.0
    if w > 1:
        a = (a[:, 0:w // 2 * 2:2] + a[:, 1:w // 2 * 2:2]) / 2.0
    if REGLAGES["mips_norm_simples"]:
        return a  # moyenne simple, comme les mipmaps des norm d'origine
    longueur = np.sqrt((a * a).sum(axis=-1, keepdims=True))
    return a / np.maximum(longueur, 1e-6)


def en_blocs(canal):
    h, w = canal.shape
    bh, bw = (h + 3) // 4, (w + 3) // 4
    canal = np.pad(canal, ((0, bh * 4 - h), (0, bw * 4 - w)), mode="edge")
    return canal.reshape(bh, 4, bw, 4).transpose(0, 2, 1, 3).reshape(bh * bw, 16)


def encoder_bc4_signe(vals):
    n = vals.shape[0]
    v = np.clip(np.round(vals * 127.0), -127, 127).astype(np.int16)
    e0 = v.max(axis=1)
    e1 = v.min(axis=1)
    palette = np.zeros((n, 8), np.float32)
    palette[:, 0] = e0
    palette[:, 1] = e1
    for i in range(2, 8):
        palette[:, i] = ((8 - i) * e0 + (i - 1) * e1) / 7.0
    ecart = np.abs(v[:, :, None].astype(np.float32) - palette[:, None, :])
    idx = ecart.argmin(axis=2).astype(np.uint64)
    bits = np.zeros(n, np.uint64)
    for t in range(16):
        bits |= idx[:, t] << np.uint64(3 * t)
    sortie = np.zeros((n, 8), np.uint8)
    sortie[:, 0] = e0.astype(np.int8).view(np.uint8)
    sortie[:, 1] = e1.astype(np.int8).view(np.uint8)
    for k in range(6):
        sortie[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(255)).astype(np.uint8)
    return sortie


def encoder_niveau_bc5s(x, y):
    bx, by = en_blocs(x), en_blocs(y)
    morceaux = []
    pas = 32768
    for d in range(0, bx.shape[0], pas):
        r = encoder_bc4_signe(bx[d:d + pas])
        g = encoder_bc4_signe(by[d:d + pas])
        morceaux.append(np.concatenate([r, g], axis=1))
    return np.concatenate(morceaux, axis=0).tobytes()


def entete_bc5s(largeur, hauteur, nb_mips):
    h = bytearray(128)
    h[0:4] = b"DDS "
    struct.pack_into("<I", h, 4, 124)
    struct.pack_into("<I", h, 8, 0x000A1007)
    struct.pack_into("<II", h, 12, hauteur, largeur)
    struct.pack_into("<I", h, 20, ((largeur + 3) // 4) * ((hauteur + 3) // 4) * 16)
    struct.pack_into("<I", h, 24, 1)
    struct.pack_into("<I", h, 28, nb_mips)
    struct.pack_into("<I", h, 76, 32)
    struct.pack_into("<I", h, 80, 4)
    h[84:88] = b"BC5S"
    struct.pack_into("<I", h, 108, 0x00401008)
    return bytes(h)


def ecrire_norm_bc5s(img, dest):
    vec = normales_depuis_image(img)
    hauteur, largeur, _ = vec.shape
    nb_mips = int(np.floor(np.log2(max(hauteur, largeur)))) + 1
    with open(dest, "wb") as f:
        f.write(entete_bc5s(largeur, hauteur, nb_mips))
        for niveau in range(nb_mips):
            f.write(encoder_niveau_bc5s(vec[:, :, 0], vec[:, :, 1]))
            if niveau < nb_mips - 1:
                vec = reduire(vec)


# ----------------------------------------------------------------------
# BC1 / BC3 / BC7 via Compressonator
# ----------------------------------------------------------------------
def corriger_entete(chemin, codage):
    # Met l'en-tête du DDS au format attendu par MSFS.
    with open(chemin, "r+b") as f:
        h = bytearray(f.read(148))
        if h[:4] != b"DDS ":
            raise ValueError(_("fichier DDS produit invalide"))
        # Indicateurs standards (identiques à ceux des DDS qui fonctionnent dans MSFS)
        largeur, hauteur = struct.unpack_from("<II", h, 16)[0], struct.unpack_from("<I", h, 12)[0]
        octets_bloc = 8 if codage == "BC1" else 16
        taille_niveau_0 = ((largeur + 3) // 4) * ((hauteur + 3) // 4) * octets_bloc
        f.seek(8)
        f.write(struct.pack("<I", 0x000A1007))
        f.seek(20)
        f.write(struct.pack("<I", taille_niveau_0))
        f.seek(24)
        f.write(struct.pack("<I", 1))
        f.seek(108)
        f.write(struct.pack("<I", 0x00401008))
        fourcc = bytes(h[84:88])
        if codage in ("BC1", "BC3"):
            attendu = b"DXT1" if codage == "BC1" else b"DXT5"
            if fourcc == b"DX10":
                raise ValueError(_("en-tête DX10 inattendu pour du ") + codage)
            if fourcc != attendu:
                f.seek(84)
                f.write(attendu)
        else:
            if fourcc != b"DX10":
                raise ValueError(_("en-tête BC7 inattendu (pas de DX10)"))
            dxgi = DXGI_BC7_SRGB if codage == "BC7S" else DXGI_BC7_LINEAIRE
            f.seek(128)
            f.write(struct.pack("<I", dxgi))


def encoder_avec_compressonator(img, codage, dest):
    if not os.path.exists(COMPRESSONATOR):
        raise RuntimeError(_("Compressonator introuvable : ") + COMPRESSONATOR)
    fmt = {"BC1": "BC1", "BC3": "BC3", "BC7S": "BC7", "BC7L": "BC7"}[codage]
    with tempfile.TemporaryDirectory() as tmp:
        entree = os.path.join(tmp, "source.png")
        sortie = os.path.join(tmp, "resultat.dds")
        if codage == "BC1":
            img.convert("RGB").save(entree)
        else:
            img.convert("RGBA").save(entree)
        # Sous Linux, compressonatorcli est un script : il faut le lancer avec bash
        commande = [] if WINDOWS else ["/bin/bash"]
        res = subprocess.run(
            commande + [COMPRESSONATOR, "-fd", fmt, "-miplevels", "20", entree, sortie],
            capture_output=True, text=True, errors="replace", **SANS_CONSOLE,
        )
        if not os.path.exists(sortie) or os.path.getsize(sortie) < 148:
            raise RuntimeError(_("Compressonator n'a pas produit de fichier : ")
                               + (res.stdout + res.stderr).strip()[-300:])
        corriger_entete(sortie, codage)
        shutil.copyfile(sortie, dest)


# ----------------------------------------------------------------------
# Fichier .json
# ----------------------------------------------------------------------
def date_fichier(chemin):
    # Date du fichier source au format Windows (centaines de nanosecondes depuis 1601)
    return int(os.path.getmtime(chemin)) * 10_000_000 + 116444736000000000


def ecrire_json(src, dest_dds, type_tex, transparent):
    if type_tex == "comp":
        flags = FLAGS_COMP
    elif type_tex == "norm":
        flags = FLAGS_NORM
    else:
        flags = FLAGS_BASE
    contenu = {"Version": 2, "SourceFileDate": date_fichier(src), "Flags": flags}
    if type_tex == "albd" and transparent:
        contenu["HasTransp"] = True
    with open(dest_dds + ".json", "w", encoding="utf-8") as f:
        f.write(json.dumps(contenu, separators=(",", ":")))


# ----------------------------------------------------------------------
# Conversions de fichiers
# ----------------------------------------------------------------------
def a_de_la_transparence(img):
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        alpha = img.convert("RGBA").getchannel("A")
        return alpha.getextrema()[0] < 255
    return False


def png_vers_dds(src, type_tex, codage, ecraser, avec_json, transparence, dossier, log):
    dest = nom_sortie_dds(src, dossier)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and not ecraser:
        log(_("  Ignoré : ") + os.path.basename(dest) + _(" existe déjà (cocher « Écraser »)."))
        return
    img = Image.open(src)
    img.load()
    transp = a_de_la_transparence(img)
    if codage == "BC5S":
        ecrire_norm_bc5s(img, dest)
    else:
        if codage == "BC1" and transp:
            log(_("  Attention : la transparence est ignorée avec le BC1."))
        encoder_avec_compressonator(img, codage, dest)
    if avec_json:
        if transparence == "oui":
            transp = True
        elif transparence == "non":
            transp = False
        ecrire_json(src, dest, type_tex, transp)
    log(_("  OK : ") + os.path.basename(dest) + (" + .json" if avec_json else ""))


def dds_vers_png(src, ecraser, dossier, log):
    dest = nom_sortie_png(src, dossier)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and not ecraser:
        log(_("  Ignoré : ") + os.path.basename(dest) + _(" existe déjà (cocher « Écraser »)."))
        return
    bc5 = lire_dds_bc5(src)
    if bc5 is not None:
        img = dds_bc5_vers_image(*bc5)
    else:
        with Image.open(src) as im:
            im.load()
            img = im.convert("RGBA")
        if img.getchannel("A").getextrema()[0] == 255:
            img = img.convert("RGB")
    img.save(dest)
    log(_("  OK : ") + os.path.basename(dest))


# ----------------------------------------------------------------------
# layout.json d'une livrée
# ----------------------------------------------------------------------
def trouver_racine_livree(chemin):
    # Remonte depuis ce dossier jusqu'au premier dossier qui contient manifest.json.
    dossier = os.path.abspath(chemin)
    for _ in range(12):
        if os.path.isfile(os.path.join(dossier, "manifest.json")):
            return dossier
        parent = os.path.dirname(dossier)
        if parent == dossier:
            break
        dossier = parent
    return None


def regenerer_layout(racine, log):
    # Recrée le layout.json à la racine d'une livrée (liste des fichiers, tailles et dates).
    racine = os.path.abspath(racine)
    if not os.path.isfile(os.path.join(racine, "manifest.json")):
        trouve = trouver_racine_livree(racine)
        if trouve:
            raise ValueError(_("pas de manifest.json ici ; la racine de la livrée semble être : ") + trouve)
        raise ValueError(_("pas de manifest.json dans ce dossier : ce n'est pas la racine d'une livrée"))
    chemin_layout = os.path.join(racine, "layout.json")
    # On imite l'ancien layout.json : manifest.json y figurait-il ?
    inclure_manifest = False
    if os.path.isfile(chemin_layout):
        try:
            with open(chemin_layout, encoding="utf-8-sig") as f:
                ancien = json.load(f)
            inclure_manifest = any(
                str(e.get("path", "")).lower().endswith("manifest.json")
                for e in ancien.get("content", [])
            )
        except (OSError, ValueError, AttributeError):
            pass
    entrees = []
    for dossier, sous_dossiers, fichiers in os.walk(racine):
        sous_dossiers[:] = sorted(d for d in sous_dossiers if d != "_CVT_")
        for nom in sorted(fichiers):
            if nom.startswith("."):
                continue
            if dossier == racine and nom.lower() == "layout.json":
                continue
            if dossier == racine and nom.lower() == "manifest.json" and not inclure_manifest:
                continue
            chemin = os.path.join(dossier, nom)
            st = os.stat(chemin)
            entrees.append({
                "path": os.path.relpath(chemin, racine).replace(os.sep, "/"),
                "size": st.st_size,
                "date": st.st_mtime_ns // 100 + 116444736000000000,
            })
    temporaire = chemin_layout + ".tmp"
    try:
        with open(temporaire, "w", encoding="utf-8") as f:
            json.dump({"content": entrees}, f, indent=2, ensure_ascii=False)
        os.replace(temporaire, chemin_layout)
    finally:
        if os.path.exists(temporaire):
            os.remove(temporaire)
    log(_("layout.json régénéré : ") + str(len(entrees)) + _(" fichiers listés."))


# ----------------------------------------------------------------------
# Onglet À propos : auteur, licence, adresse du projet, avatar (PNG 144 px en base64)
# ----------------------------------------------------------------------
AUTEUR = "iky_tg"
URL_GITHUB = "https://github.com/iky-tg/Convert_DDS"
A_PROPOS_PROGRAMME = "Textures de livrées pour MSFS 2020 et 2024."
A_PROPOS = [
    "Créé par iky_tg. Code écrit avec l'aide de Claude (Anthropic).",
    "Licence MIT : tu peux utiliser, modifier et partager ce programme librement, "
    "à condition de garder la mention de l'auteur et de la licence.",
    "Moteur de compression BC1, BC3 et BC7 : Compressonator d'AMD (licence MIT).",
]
AVATAR_PNG = (
    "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"
    "r26kHP8VY/0f1Ug8Jgoi7u4AAAAASUVORK5CYII="
)


# ----------------------------------------------------------------------
# Icône de la fenêtre (dessinée par le programme, aucun fichier à ajouter)
# ----------------------------------------------------------------------
def creer_icone(taille=256):
    # Une grille de blocs 4x4 aux couleurs d'une normale, et un badge avec deux flèches opposées.
    s = 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fond = (38, 32, 84, 255)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=190, fill=fond)
    marge, ecart, case = 150, 28, 160
    for i in range(4):
        for j in range(4):
            x = marge + i * (case + ecart)
            y = marge + j * (case + ecart)
            couleur = (int(128 + (i - 1.5) * 36), int(128 + (j - 1.5) * 36), 250, 255)
            d.rounded_rectangle((x, y, x + case, y + case), radius=26, fill=couleur)
    cx, cy = 770, 770
    d.ellipse((cx - 216, cy - 216, cx + 216, cy + 216), fill=fond)
    d.ellipse((cx - 190, cy - 190, cx + 190, cy + 190), fill=(245, 245, 255, 255))
    fleche = (60, 50, 150, 255)
    d.rectangle((670, 703, 790, 737), fill=fleche)
    d.polygon([(785, 670), (785, 770), (860, 720)], fill=fleche)
    d.rectangle((750, 803, 870, 837), fill=fleche)
    d.polygon([(755, 770), (755, 870), (680, 820)], fill=fleche)
    return img.resize((taille, taille), Image.LANCZOS)


# ----------------------------------------------------------------------
# Lanceur dans le menu des applications (à installer une seule fois)
# ----------------------------------------------------------------------
NOM_LANCEUR = "convertisseur-dds"
CLASSE_FENETRE = "Convertisseur_dds"


def powershell(script, **variables):
    # Lance un petit script PowerShell ; les valeurs passent par des variables d'environnement
    env = dict(os.environ, **variables)
    res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, env=env, errors="replace", **SANS_CONSOLE)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip()[-300:])
    return res.stdout.strip()


def chemins_lanceur():
    if WINDOWS:
        menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                            "Start Menu", "Programs")
        return (os.path.join(menu, _("Convertisseur DDS") + ".lnk"),
                os.path.join(DOSSIER_APPLI, "icone.ico"))
    base = os.path.expanduser("~/.local/share")
    return (os.path.join(base, "applications", NOM_LANCEUR + ".desktop"),
            os.path.join(base, "icons", NOM_LANCEUR + ".png"))


def lanceur_installe():
    # Renvoie le chemin du script vers lequel pointe le lanceur, ou None s'il n'existe pas.
    fichier_desktop = chemins_lanceur()[0]
    if not os.path.exists(fichier_desktop):
        return None
    if WINDOWS:
        try:
            texte = powershell(
                "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CDDS_LNK);"
                "$s.TargetPath + '|' + $s.Arguments", CDDS_LNK=fichier_desktop)
            cible, _sep, arguments = texte.partition("|")
        except Exception:
            return ""
        arguments = arguments.strip().strip('"')
        return arguments if arguments else cible
    try:
        with open(fichier_desktop, encoding="utf-8") as f:
            for ligne in f:
                if ligne.startswith("Exec="):
                    morceaux = shlex.split(ligne[5:].strip().replace("%%", "%"))
                    return morceaux[1] if len(morceaux) > 1 else ""
    except (OSError, ValueError):
        pass
    return ""


def installer_lanceur_windows(log=print):
    # Raccourci .lnk dans le menu Démarrer, avec l'icône du programme
    fichier_lnk, fichier_icone = chemins_lanceur()
    os.makedirs(os.path.dirname(fichier_lnk), exist_ok=True)
    os.makedirs(os.path.dirname(fichier_icone), exist_ok=True)
    creer_icone(256).save(fichier_icone, sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                                                (64, 64), (128, 128), (256, 256)])
    if FIGE:
        cible, arguments = sys.executable, ""
    else:
        # pythonw.exe lance le script sans fenêtre de console
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        cible = pythonw if os.path.exists(pythonw) else sys.executable
        arguments = '"' + os.path.abspath(__file__) + '"'
    powershell(
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CDDS_LNK);"
        "$s.TargetPath=$env:CDDS_CIBLE; $s.Arguments=$env:CDDS_ARGS;"
        "$s.WorkingDirectory=$env:CDDS_DOSSIER; $s.IconLocation=$env:CDDS_ICONE;"
        "$s.Description=$env:CDDS_DESCRIPTION; $s.Save()",
        CDDS_LNK=fichier_lnk, CDDS_CIBLE=cible, CDDS_ARGS=arguments,
        CDDS_DOSSIER=dossier_programme(), CDDS_ICONE=fichier_icone,
        CDDS_DESCRIPTION=_("Convertir des textures PNG et DDS pour MSFS 2020 et 2024"))
    log(_("Raccourci créé dans le menu Démarrer : ") + fichier_lnk)
    log(_("Il pointe vers : ") + cible_programme())
    log(_("Ne déplace plus ce programme ensuite, sinon recrée le raccourci depuis son nouvel emplacement."))
    return True


def installer_lanceur(log=print, tk=False):
    if WINDOWS:
        return installer_lanceur_windows(log)
    script = os.path.abspath(__file__)
    for chemin in (script, sys.executable):
        if any(c in chemin for c in '"`$\\'):
            log(_("Ce chemin contient un caractère non géré, déplace le script dans un dossier plus simple :"))
            log(chemin)
            return False
    fichier_desktop, fichier_icone = chemins_lanceur()
    os.makedirs(os.path.dirname(fichier_desktop), exist_ok=True)
    os.makedirs(os.path.dirname(fichier_icone), exist_ok=True)
    creer_icone(256).save(fichier_icone)
    exec_cmd = '"{}" "{}"'.format(sys.executable.replace("%", "%%"), script.replace("%", "%%"))
    if tk:
        exec_cmd += " --tk"  # lanceur qui ouvre l'ancienne interface Tk
    contenu = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=" + _("Convertisseur DDS") + "\n"
        "Comment=" + _("Convertir des textures PNG et DDS pour MSFS 2020 et 2024") + "\n"
        "Exec=" + exec_cmd + "\n"
        "Icon=" + fichier_icone + "\n"
        "Terminal=false\n"
        "Categories=Graphics;\n"
        "StartupWMClass=" + CLASSE_FENETRE + "\n"
    )
    with open(fichier_desktop, "w", encoding="utf-8") as f:
        f.write(contenu)
    os.chmod(fichier_desktop, 0o755)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", os.path.dirname(fichier_desktop)],
                       capture_output=True)
    log(_("Lanceur installé : ") + fichier_desktop)
    log(_("Il pointe vers : ") + script)
    log(_("Ne déplace plus ce script ensuite, sinon recrée le lanceur depuis son nouvel emplacement."))
    return True


def dossier_bureau():
    # Dossier du bureau (« Bureau » sur un système en français)
    if WINDOWS:
        try:  # le vrai bureau, même s'il est déplacé dans OneDrive
            return powershell("[Environment]::GetFolderPath('Desktop')") or None
        except Exception:
            chemin = os.path.join(os.path.expanduser("~"), "Desktop")
            return chemin if os.path.isdir(chemin) else None
    try:
        r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True)
        chemin = r.stdout.strip()
        if r.returncode == 0 and chemin and chemin != os.path.expanduser("~"):
            return chemin
    except OSError:
        pass
    for nom in ("Bureau", "Desktop"):
        chemin = os.path.expanduser("~/" + nom)
        if os.path.isdir(chemin):
            return chemin
    return None


def installer_raccourci_bureau(log=print):
    # Copie le lanceur du menu sur le bureau (le crée d'abord s'il manque ou est périmé)
    if not meme_chemin(lanceur_installe(), cible_programme()):
        if not installer_lanceur(log):
            return False
    bureau = dossier_bureau()
    if not bureau:
        log(_("Dossier du bureau introuvable."))
        return False
    os.makedirs(bureau, exist_ok=True)
    cible = os.path.join(bureau, os.path.basename(chemins_lanceur()[0]))
    shutil.copyfile(chemins_lanceur()[0], cible)
    if not WINDOWS:
        os.chmod(cible, 0o755)
    if not WINDOWS and shutil.which("gio"):  # marquer le raccourci comme « de confiance » pour pouvoir le lancer
        subprocess.run(["gio", "set", "-t", "string", cible, "metadata::trusted", "true"],
                       capture_output=True)
    log(_("Raccourci créé sur le bureau : ") + cible)
    return True


def retirer_raccourci_bureau(log=print):
    bureau = dossier_bureau()
    cible = os.path.join(bureau, os.path.basename(chemins_lanceur()[0])) if bureau else ""
    if cible and os.path.exists(cible):
        os.remove(cible)
        log(_("Raccourci supprimé du bureau : ") + cible)
    else:
        log(_("Aucun raccourci du programme sur le bureau."))


def retirer_lanceur(log=print):
    for chemin in chemins_lanceur():
        if os.path.exists(chemin):
            os.remove(chemin)
            log(_("Supprimé : ") + chemin)
    log(_("Lanceur retiré."))


# ----------------------------------------------------------------------
# Dépendances : vérification et installation (onglet Paramètres)
# ----------------------------------------------------------------------
PAQUETS_APT = ["python3-numpy", "python3-pil", "python3-gi", "gir1.2-gtk-3.0",
               "python3-tk", "zenity"]
DEB_COMPRESSONATOR = ("compressonatorcli_linux_x86_64_4.6.0.deb", [
    "https://github.com/GPUOpen-Tools/compressonator/releases/download/V4.6.0/"
    "compressonatorcli_linux_x86_64_4.6.0.deb"])
# Bibliothèques OpenEXR 2.5 d'Ubuntu 22.04, absentes de Mint 22 mais demandées par Compressonator
DEB_EXR = [
    ("libopenexr25_2.5.7-1_amd64.deb", [
        "http://archive.ubuntu.com/ubuntu/pool/main/o/openexr/libopenexr25_2.5.7-1_amd64.deb",
        "http://archive.ubuntu.com/ubuntu/pool/universe/o/openexr/libopenexr25_2.5.7-1_amd64.deb"]),
    ("libilmbase25_2.5.7-2_amd64.deb", [
        "http://archive.ubuntu.com/ubuntu/pool/main/i/ilmbase/libilmbase25_2.5.7-2_amd64.deb",
        "http://archive.ubuntu.com/ubuntu/pool/universe/i/ilmbase/libilmbase25_2.5.7-2_amd64.deb"]),
]
DOSSIER_PKGLIBS = DOSSIER_COMPRESSONATOR + "/pkglibs"


def paquet_installe(nom):
    try:
        res = subprocess.run(["dpkg-query", "-W", "-f=${Status}", nom],
                             capture_output=True, text=True)
    except OSError:
        return False
    return res.stdout.strip() == "install ok installed"


def bibliotheques_exr_ok():
    binaire = DOSSIER_COMPRESSONATOR + "/compressonatorcli-bin"
    if not os.path.exists(binaire):
        return False
    env = dict(os.environ, LD_LIBRARY_PATH=DOSSIER_PKGLIBS)
    try:
        res = subprocess.run(["ldd", binaire], capture_output=True, text=True, env=env)
    except OSError:
        return False
    return res.returncode == 0 and "not found" not in res.stdout


def etat_dependances():
    # Liste de (nom affiché, installé ?)
    if WINDOWS:  # sous Windows, le .exe contient déjà Python et ses modules
        return [("Compressonator CLI 4.6.0", os.path.exists(COMPRESSONATOR))]
    etat = [(p, paquet_installe(p)) for p in PAQUETS_APT]
    etat.append(("Compressonator CLI 4.6.0", os.path.exists(COMPRESSONATOR)))
    etat.append((_("Bibliothèques OpenEXR 2.5 (pour Compressonator)"), bibliotheques_exr_ok()))
    return etat


def dossiers_telechargements():
    dossiers = []
    if not WINDOWS:
        try:
            res = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                dossiers.append(res.stdout.strip())
        except OSError:
            pass
    for nom in ("~/Téléchargements", "~/Downloads"):
        dossiers.append(os.path.expanduser(nom))
    return [d for i, d in enumerate(dossiers) if os.path.isdir(d) and d not in dossiers[:i]]


def obtenir_deb(nom, adresses, dossier_tmp, log):
    # Utilise le .deb déjà présent dans Téléchargements, sinon le télécharge.
    for dossier in dossiers_telechargements():
        chemin = os.path.join(dossier, nom)
        if os.path.isfile(chemin):
            log(_("  Trouvé : ") + chemin)
            return chemin
    dest = os.path.join(dossier_tmp, nom)
    for adresse in adresses:
        log(_("  Téléchargement : ") + adresse)
        try:
            with urllib.request.urlopen(adresse, timeout=60) as rep, open(dest, "wb") as f:
                shutil.copyfileobj(rep, f)
            return dest
        except Exception as e:
            log(_("  Échec (") + str(e) + ")")
    raise RuntimeError(_("impossible d'obtenir ") + nom + _(". Télécharge-le à la main dans "
                       "ton dossier Téléchargements, puis relance l'installation."))


def installer_compressonator_windows(log):
    # Télécharge le zip de Compressonator (environ 76 Mo) et l'extrait dans le dossier du programme
    global COMPRESSONATOR, DOSSIER_COMPRESSONATOR
    if os.path.exists(COMPRESSONATOR):
        log(_("Tout est déjà installé."))
        return
    nom_zip = NOM_CMP_WIN + ".zip"
    os.makedirs(DOSSIER_APPLI, exist_ok=True)
    dossier_tmp = tempfile.mkdtemp(prefix="convert_dds_")
    try:
        zip_cmp = None
        for dossier in dossiers_telechargements():
            if os.path.isfile(os.path.join(dossier, nom_zip)):
                zip_cmp = os.path.join(dossier, nom_zip)
                log(_("  Trouvé : ") + zip_cmp)
                break
        if zip_cmp is None:
            zip_cmp = os.path.join(dossier_tmp, nom_zip)
            log(_("Téléchargement de Compressonator (environ 76 Mo)…"))
            with urllib.request.urlopen(ZIP_CMP_WIN, timeout=60) as rep, open(zip_cmp, "wb") as f:
                total, palier = 0, 0
                while True:
                    morceau = rep.read(1 << 20)
                    if not morceau:
                        break
                    f.write(morceau)
                    total += len(morceau)
                    if total >= palier + (10 << 20):
                        palier = total
                        log("  " + str(total >> 20) + " Mo")
        log(_("Extraction dans ") + DOSSIER_APPLI + "…")
        with zipfile.ZipFile(zip_cmp) as z:
            z.extractall(DOSSIER_APPLI)
        COMPRESSONATOR = os.path.join(DOSSIER_APPLI, NOM_CMP_WIN, "compressonatorcli.exe")
        DOSSIER_COMPRESSONATOR = os.path.dirname(COMPRESSONATOR)
        if not os.path.exists(COMPRESSONATOR):
            raise RuntimeError(_("compressonatorcli.exe absent du zip"))
        log(_("Installation terminée."))
    except Exception as e:
        log(_("ERREUR : ") + str(e))
        log(_("Tu peux aussi télécharger le zip à la main dans ton dossier Téléchargements : ")
            + ZIP_CMP_WIN)
    finally:
        shutil.rmtree(dossier_tmp, ignore_errors=True)


def installer_dependances(log):
    if WINDOWS:
        return installer_compressonator_windows(log)
    manquants = [p for p in PAQUETS_APT if not paquet_installe(p)]
    besoin_cmp = not os.path.exists(COMPRESSONATOR)
    besoin_exr = besoin_cmp or not bibliotheques_exr_ok()
    if not (manquants or besoin_cmp or besoin_exr):
        log(_("Tout est déjà installé."))
        return
    if shutil.which("pkexec") is None:
        log(_("ERREUR : pkexec est introuvable, impossible de demander les droits administrateur."))
        return
    dossier_tmp = tempfile.mkdtemp(prefix="convert_dds_")
    os.chmod(dossier_tmp, 0o755)  # apt doit pouvoir lire le .deb
    try:
        lignes = ["set -e", "export DEBIAN_FRONTEND=noninteractive"]
        a_installer = list(manquants)
        if manquants:
            log(_("Paquets manquants : ") + ", ".join(manquants))
            lignes.append("apt-get update")
        if besoin_cmp:
            log(_("Compressonator CLI :"))
            a_installer.append(obtenir_deb(*DEB_COMPRESSONATOR, dossier_tmp, log))
        if a_installer:
            lignes.append("apt-get install -y " + " ".join(shlex.quote(p) for p in a_installer))
        if besoin_exr:
            log(_("Bibliothèques OpenEXR :"))
            extrait = os.path.join(dossier_tmp, "extrait_exr")
            for nom, adresses in DEB_EXR:
                deb = obtenir_deb(nom, adresses, dossier_tmp, log)
                subprocess.run(["dpkg-deb", "-x", deb, extrait], check=True)
            libs = os.path.join(extrait, "usr", "lib", "x86_64-linux-gnu")
            lignes.append("mkdir -p " + shlex.quote(DOSSIER_PKGLIBS))
            lignes.append("cp -a " + shlex.quote(libs + "/.") + " "
                          + shlex.quote(DOSSIER_PKGLIBS + "/"))
        script = os.path.join(dossier_tmp, "installation.sh")
        with open(script, "w", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
        log(_("Une fenêtre va demander ton mot de passe (droits administrateur)…"))
        res = subprocess.run(["pkexec", "/bin/bash", script], capture_output=True, text=True)
        if res.returncode in (126, 127):
            log(_("Installation annulée (mot de passe refusé ou fenêtre fermée)."))
            return
        sortie = (res.stdout + res.stderr).strip().splitlines()
        for ligne in sortie[-12:]:
            log("  " + ligne)
        if res.returncode != 0:
            log(_("ERREUR : l'installation a échoué (code ") + str(res.returncode) + ").")
            return
        log(_("Installation terminée."))
    except Exception as e:
        log(_("ERREUR : ") + str(e))
    finally:
        shutil.rmtree(dossier_tmp, ignore_errors=True)


# ----------------------------------------------------------------------
# Sélecteur de fichiers du système (celui de Linux Mint, via zenity)
# ----------------------------------------------------------------------
def selection_systeme(args, depart):
    # Renvoie la liste des chemins choisis, [] si l'utilisateur annule,
    # ou None si zenity n'est pas utilisable (on utilisera alors le sélecteur de Tk).
    if WINDOWS or shutil.which("zenity") is None:
        return None
    cmd = ["zenity", "--file-selection"] + args
    if depart and os.path.isdir(depart):
        cmd.append("--filename=" + depart.rstrip("/") + "/")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    except OSError:
        return None
    if res.returncode == 1:
        return []
    if res.returncode != 0:
        return None
    return [ligne for ligne in res.stdout.split("\n") if ligne]


ARGS_FICHIERS = [
    "--multiple",
    "--separator=\n",
    _("--title=Choisir des fichiers"),
    _("--file-filter=Textures (png, dds) | *.png *.PNG *.dds *.DDS"),
    _("--file-filter=Tous les fichiers | *"),
]
ARGS_DOSSIER = ["--directory", _("--title=Choisir le dossier de sortie")]
ARGS_RACINE = ["--directory", _("--title=Choisir le dossier racine de la livrée")]


# ----------------------------------------------------------------------
# Travail commun aux deux interfaces
# ----------------------------------------------------------------------
def executer_conversions(liste_fichiers, nom_format, json_on, transp, ecr, dossier, racine, log):
    type_tex, codage = FORMATS[nom_format]
    ok = 0
    for chemin in liste_fichiers:
        log("• " + os.path.basename(chemin))
        ext = chemin.lower()
        try:
            if type_tex == "png":
                if not ext.endswith(".dds"):
                    log(_("  Ignoré : ce n'est pas un DDS."))
                    continue
                dds_vers_png(chemin, ecr, dossier, log)
            else:
                if not ext.endswith(".png"):
                    log(_("  Ignoré : ce n'est pas un PNG."))
                    continue
                png_vers_dds(chemin, type_tex, codage, ecr, json_on, transp, dossier, log)
            ok += 1
        except Exception as e:
            log(_("  ERREUR : ") + str(e))
    log(_("Terminé (") + str(ok) + _(" fichier(s) traité(s))."))
    if racine:
        try:
            regenerer_layout(racine, log)
        except Exception as e:
            log(_("ERREUR layout.json : ") + str(e))


# ----------------------------------------------------------------------
# Fenêtre Tk (ancienne interface, utilisée avec --tk ou si GTK est absent)
# ----------------------------------------------------------------------
def mode_sombre_windows():
    # Réglage « Choisir votre mode d'application » de Windows : sombre ou clair
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as cle:
            return winreg.QueryValueEx(cle, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def appliquer_theme_tk(fenetre):
    # Thème « Sun Valley » (style Windows 11), clair ou sombre comme Windows.
    # Forcer : --sombre ou --clair. Renvoie les couleurs à utiliser pour les widgets tk simples.
    if "--sombre" in sys.argv:
        sombre = True
    elif "--clair" in sys.argv:
        sombre = False
    elif WINDOWS:
        sombre = mode_sombre_windows()
    else:
        return None  # sous Linux, l'interface Tk garde son aspect habituel
    try:
        import sv_ttk
        sv_ttk.set_theme("dark" if sombre else "light")
    except Exception:
        return None  # module absent : aspect par défaut
    if WINDOWS and sombre:
        try:  # barre de titre sombre (Windows 10 récent et Windows 11)
            import ctypes
            fenetre.update()
            hwnd = ctypes.windll.user32.GetParent(fenetre.winfo_id())
            valeur = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(valeur),
                                                       ctypes.sizeof(valeur))
        except Exception:
            pass
    if sombre:
        return {"fond": "#1c1c1c", "champ": "#2a2a2a", "texte": "#fafafa",
                "gris": "#a0a0a0", "vert": "#6ccb5f", "rouge": "#ff7b72", "selection": "#2f6fab"}
    return {"fond": "#fafafa", "champ": "#ffffff", "texte": "#1c1c1c",
            "gris": "#666666", "vert": "#2a8a2a", "rouge": "#cc2222", "selection": "#a8cef5"}


def lancer_fenetre_tk():
    import tkinter as tk
    from tkinter import filedialog, ttk

    if WINDOWS:
        try:
            import ctypes
            # Texte net sur les écrans agrandis (125 %, 150 %…)
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            # Icône du programme dans la barre des tâches (au lieu de celle de Python)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("iky_tg.ConvertDDS")
        except Exception:
            pass
    fenetre = tk.Tk(className=CLASSE_FENETRE)
    fenetre.title(_("Convertisseur PNG <-> DDS (MSFS 2020 / 2024)"))
    try:
        icones = []
        for taille in (256, 64, 32):
            tampon = io.BytesIO()
            creer_icone(taille).save(tampon, "PNG")
            icones.append(tk.PhotoImage(data=base64.b64encode(tampon.getvalue())))
        fenetre.iconphoto(True, *icones)
        fenetre.icones = icones  # garder une référence pour que l'image ne disparaisse pas
    except Exception:
        pass  # l'icône est purement décorative
    if not WINDOWS:
        fenetre.geometry("780x820")  # sous Windows, la fenêtre prend la taille de son contenu
    couleurs = appliquer_theme_tk(fenetre)

    def colorer(widget, champ=True):
        # Les widgets tk simples (liste, zones de texte) ne suivent pas le thème : on les colore
        if couleurs:
            widget.config(background=couleurs["champ" if champ else "fond"],
                          foreground=couleurs["texte"], highlightthickness=0,
                          selectbackground=couleurs["selection"], selectforeground=couleurs["texte"])
            if isinstance(widget, tk.Text):
                widget.config(insertbackground=couleurs["texte"])

    fichiers = []
    messages = queue.Queue()
    dernier = {"dossier": ""}  # dernier dossier utilisé, pour y rouvrir le sélecteur

    cadre = ttk.Frame(fenetre, padding=10)
    cadre.pack(fill="both", expand=True)

    # Deux onglets : Conversion et Paramètres ; le journal reste en dessous, commun aux deux
    onglets = ttk.Notebook(cadre)
    onglets.pack(fill="both", expand=True)
    page_conv = ttk.Frame(onglets, padding=8)
    page_param = ttk.Frame(onglets, padding=8)
    onglets.add(page_conv, text="Conversion")
    onglets.add(page_param, text=_("Paramètres"))
    page_aide = ttk.Frame(onglets, padding=8)
    onglets.add(page_aide, text=_("Aide"))
    texte_aide = tk.Text(page_aide, wrap="word", relief="flat", padx=8, pady=6,
                         background=fenetre.cget("background"))
    barre_aide = ttk.Scrollbar(page_aide, command=texte_aide.yview)
    texte_aide.config(yscrollcommand=barre_aide.set)
    colorer(texte_aide, champ=False)
    from tkinter import font as tkfont
    police_titre = tkfont.nametofont("TkDefaultFont").copy()
    police_titre.configure(weight="bold")
    texte_aide.tag_configure("titre", font=police_titre)
    for titre, contenu in AIDE:
        texte_aide.insert("end", _(titre) + "\n", "titre")
        texte_aide.insert("end", _(contenu) + "\n\n")
    texte_aide.config(state="disabled")
    texte_aide.pack(side="left", fill="both", expand=True)
    barre_aide.pack(side="right", fill="y")

    page_propos = ttk.Frame(onglets, padding=16)
    onglets.add(page_propos, text=_("À propos"))
    # D'abord le programme : son icône en grand, son nom, sa fonction
    try:
        tampon = io.BytesIO()
        creer_icone(128).save(tampon, "PNG")
        fenetre.icone_grande = tk.PhotoImage(data=base64.b64encode(tampon.getvalue()))
        ttk.Label(page_propos, image=fenetre.icone_grande).pack(pady=(0, 8))
    except Exception:
        pass
    police_grand = tkfont.nametofont("TkDefaultFont").copy()
    police_grand.configure(weight="bold", size=police_grand.cget("size") + 4)
    ttk.Label(page_propos, text=_("Convertisseur PNG ⇄ DDS"), font=police_grand).pack(pady=(0, 4))
    ttk.Label(page_propos, text=_(A_PROPOS_PROGRAMME)).pack()
    # Puis l'auteur : son avatar (réduit de 144 à 96 px) au-dessus de « Créé par… »
    try:
        fenetre.avatar = tk.PhotoImage(data="".join(AVATAR_PNG)).zoom(2).subsample(3)
        ttk.Label(page_propos, image=fenetre.avatar).pack(pady=(16, 4))
    except Exception:
        pass  # l'avatar est purement décoratif
    for texte in A_PROPOS:
        ttk.Label(page_propos, text=_(texte), wraplength=560, justify="center").pack(pady=3)
    lien = ttk.Label(page_propos, text=URL_GITHUB, cursor="hand2",
                     foreground="#4ea8ff" if couleurs and couleurs["fond"] == "#1c1c1c" else "#1a5fb4")
    lien.pack(pady=(8, 0))
    lien.bind("<Button-1>", lambda _e: __import__("webbrowser").open(URL_GITHUB))

    ttk.Label(page_conv, text=_("Fichiers à convertir (PNG ou DDS) :")).pack(anchor="w")
    zone_liste = ttk.Frame(page_conv)
    zone_liste.pack(fill="both", expand=True, pady=4)
    liste = tk.Listbox(zone_liste, selectmode="extended", height=6)
    colorer(liste)
    barre = ttk.Scrollbar(zone_liste, command=liste.yview)
    liste.config(yscrollcommand=barre.set)
    liste.pack(side="left", fill="both", expand=True)
    barre.pack(side="right", fill="y")

    def ajouter():
        choix = selection_systeme(ARGS_FICHIERS, dernier["dossier"])
        if choix is None:  # zenity indisponible : sélecteur de secours
            choix = filedialog.askopenfilenames(
                initialdir=dernier["dossier"] or None,
                title=_("Choisir des fichiers"),
                filetypes=[("Textures", "*.png *.PNG *.dds *.DDS"), (_("Tous les fichiers"), "*")],
            )
        for c in choix:
            if c not in fichiers:
                fichiers.append(c)
                liste.insert("end", c)
        if choix:
            dernier["dossier"] = os.path.dirname(choix[0])

    def retirer():
        for i in reversed(liste.curselection()):
            liste.delete(i)
            del fichiers[i]

    def vider():
        liste.delete(0, "end")
        fichiers.clear()

    boutons = ttk.Frame(page_conv)
    boutons.pack(fill="x")
    ttk.Button(boutons, text=_("Ajouter des fichiers…"), command=ajouter).pack(side="left")
    ttk.Button(boutons, text=_("Retirer la sélection"), command=retirer).pack(side="left", padx=6)
    ttk.Button(boutons, text=_("Vider la liste"), command=vider).pack(side="left")

    options = ttk.LabelFrame(page_conv, text="Conversion", padding=8)
    options.pack(fill="x", pady=8)

    ttk.Label(options, text=_("Format de sortie :")).grid(row=0, column=0, sticky="w")
    noms_formats = {_(nom): nom for nom in FORMATS}  # nom affiché -> nom interne
    choix_format = tk.StringVar(value=_("albd7 (BC7)"))
    ttk.Combobox(options, textvariable=choix_format, values=list(noms_formats),
                 state="readonly", width=24).grid(row=0, column=1, sticky="w", padx=6)
    explication = ttk.Label(options, wraplength=600, justify="left",
                            foreground=couleurs["gris"] if couleurs else "#666666")
    explication.grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 4))

    avec_json = tk.BooleanVar(value=True)
    case_json = ttk.Checkbutton(options, text=_("Créer aussi le fichier .PNG.DDS.json"),
                                variable=avec_json)
    case_json.grid(row=2, column=0, columnspan=2, sticky="w", pady=2)

    ttk.Label(options, text=_("Albedo transparent (json) :")).grid(row=3, column=0, sticky="w")
    noms_transp = {_(v): v for v in ("auto", "oui", "non")}
    choix_transp = tk.StringVar(value=_("auto"))
    liste_transp = ttk.Combobox(options, textvariable=choix_transp, values=list(noms_transp),
                                state="readonly", width=8)
    liste_transp.grid(row=3, column=1, sticky="w", padx=6)

    def maj_options(*_args):
        nom = noms_formats[choix_format.get()]
        type_tex = FORMATS[nom][0]
        explication.config(text=_(EXPLICATIONS[nom]))
        # Pas de json pour une conversion vers PNG ; la transparence ne concerne que les albedo
        case_json.config(state="disabled" if type_tex == "png" else "normal")
        liste_transp.config(state="readonly" if type_tex == "albd" else "disabled")

    choix_format.trace_add("write", maj_options)
    maj_options()

    ecraser = tk.BooleanVar(value=False)
    ttk.Checkbutton(options, text=_("Écraser les fichiers existants"),
                    variable=ecraser).grid(row=4, column=0, columnspan=2, sticky="w", pady=2)

    ttk.Label(options, text=_("Dossier de sortie (vide = dossier d'origine) :")).grid(
        row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
    dossier_sortie = tk.StringVar(value="")
    ligne_dossier = ttk.Frame(options)
    ligne_dossier.grid(row=6, column=0, columnspan=3, sticky="we")
    ttk.Entry(ligne_dossier, textvariable=dossier_sortie, width=60).pack(
        side="left", fill="x", expand=True)

    def choisir_dossier():
        choix = selection_systeme(ARGS_DOSSIER, dossier_sortie.get() or dernier["dossier"])
        if choix is None:  # zenity indisponible : sélecteur de secours
            d = filedialog.askdirectory(title=_("Choisir le dossier de sortie"),
                                        initialdir=dossier_sortie.get() or dernier["dossier"] or None)
            choix = [d] if d else []
        if choix:
            dossier_sortie.set(choix[0])
            dernier["dossier"] = choix[0]

    ttk.Button(ligne_dossier, text=_("Parcourir…"), command=choisir_dossier).pack(side="left", padx=4)
    ttk.Button(ligne_dossier, text=_("Vider"), command=lambda: dossier_sortie.set("")).pack(side="left")

    livree = ttk.LabelFrame(page_conv, text=_("Livrée (layout.json)"), padding=8)
    livree.pack(fill="x", pady=(0, 8))
    ttk.Label(livree, text=_("Dossier racine de la livrée (celui qui contient manifest.json) :")).pack(anchor="w")
    racine_livree = tk.StringVar(value="")
    ligne_racine = ttk.Frame(livree)
    ligne_racine.pack(fill="x")
    ttk.Entry(ligne_racine, textvariable=racine_livree, width=60).pack(
        side="left", fill="x", expand=True)

    def choisir_racine():
        choix = selection_systeme(ARGS_RACINE, racine_livree.get() or dernier["dossier"])
        if choix is None:  # zenity indisponible : sélecteur de secours
            d = filedialog.askdirectory(title=_("Choisir le dossier racine de la livrée"),
                                        initialdir=racine_livree.get() or dernier["dossier"] or None)
            choix = [d] if d else []
        if choix:
            racine_livree.set(choix[0])
            dernier["dossier"] = choix[0]

    ttk.Button(ligne_racine, text=_("Parcourir…"), command=choisir_racine).pack(side="left", padx=4)
    ttk.Button(ligne_racine, text=_("Vider"), command=lambda: racine_livree.set("")).pack(side="left")
    layout_apres = tk.BooleanVar(value=False)
    ttk.Checkbutton(livree, text=_("Régénérer le layout.json après la conversion"),
                    variable=layout_apres).pack(anchor="w", pady=2)
    bouton_layout = ttk.Button(livree, text=_("Régénérer le layout.json maintenant"))
    bouton_layout.pack(anchor="w")

    bouton_go = ttk.Button(page_conv, text=_("Convertir"),
                           style="Accent.TButton" if couleurs else "TButton")
    bouton_go.pack(pady=4)

    # Onglet Paramètres : dépendances
    cadre_dep = ttk.LabelFrame(page_param, text=_("Dépendances"), padding=8)
    cadre_dep.pack(fill="x")
    zone_etat = ttk.Frame(cadre_dep)
    zone_etat.pack(fill="x")
    boutons_dep = ttk.Frame(cadre_dep)
    boutons_dep.pack(fill="x", pady=(6, 0))
    ttk.Label(cadre_dep, wraplength=680, text=_(
        "Compressonator (environ 76 Mo) est téléchargé depuis GitHub et installé dans ton "
        "dossier utilisateur, sans droits administrateur. Un zip déjà présent dans "
        "Téléchargements est réutilisé.") if WINDOWS else _(
        "Ton mot de passe sera demandé. Les fichiers .deb déjà présents dans "
        "Téléchargements sont réutilisés, sinon ils sont téléchargés.")).pack(anchor="w", pady=(6, 0))

    # Onglet Paramètres : lanceur
    cadre_lanceur = ttk.LabelFrame(page_param, text=_("Raccourci dans le menu Démarrer") if WINDOWS
                                   else _("Lanceur dans le menu des applications"),
                                   padding=8)
    cadre_lanceur.pack(fill="x", pady=(10, 0))
    etat_lanceur = ttk.Label(cadre_lanceur, wraplength=680, justify="left")
    etat_lanceur.pack(anchor="w")
    boutons_lanceur = ttk.Frame(cadre_lanceur)
    boutons_lanceur.pack(fill="x", pady=(6, 0))

    def maj_parametres():
        for enfant in zone_etat.winfo_children():
            enfant.destroy()
        for nom, ok in etat_dependances():
            texte = ("✔  " + nom) if ok else ("✘  " + nom + _(" (manquant)"))
            ttk.Label(zone_etat, text=texte, anchor="w",
                      foreground=(couleurs or {}).get("vert" if ok else "rouge",
                                                      "#2a8a2a" if ok else "#cc2222")).pack(anchor="w")
        cible = lanceur_installe()
        if cible is None:
            texte = _("Aucun raccourci dans le menu Démarrer.") if WINDOWS \
                else _("Aucun lanceur dans le menu.")
        elif meme_chemin(cible, cible_programme()):
            texte = _("✔  Raccourci présent dans le menu Démarrer (chercher « Convertisseur »).") \
                if WINDOWS else _("✔  Lanceur présent dans le menu (chercher « Convertisseur »).")
        elif WINDOWS:
            texte = (_("Attention : le raccourci pointe vers un autre emplacement :\n") + cible
                     + _("\nClique sur « Créer le raccourci » pour le mettre à jour."))
        else:
            texte = (_("Attention : le lanceur pointe vers un autre emplacement :\n") + cible
                     + _("\nClique sur « Créer le lanceur » pour le mettre à jour."))
        etat_lanceur.config(text=texte)

    def lancer_installation():
        for b in (bouton_go, bouton_layout, bouton_installer):
            b.config(state="disabled")

        def tache():
            try:
                installer_dependances(messages.put)
            finally:
                messages.put(None)

        threading.Thread(target=tache, daemon=True).start()

    def action_lanceur(fonction):
        try:
            fonction(ecrire_journal)
        except Exception as e:
            ecrire_journal(_("ERREUR lanceur : ") + str(e))
        maj_parametres()

    ttk.Button(boutons_dep, text=_("Vérifier"), command=lambda: maj_parametres()).pack(side="left")
    bouton_installer = ttk.Button(boutons_dep, text=_("Installer ce qui manque"),
                                  command=lambda: lancer_installation())
    bouton_installer.pack(side="left", padx=6)
    ttk.Button(boutons_lanceur, text=_("Créer le raccourci") if WINDOWS else _("Créer le lanceur"),
               command=lambda: action_lanceur(installer_lanceur)).pack(side="left")
    ttk.Button(boutons_lanceur,
               text=_("Supprimer le raccourci") if WINDOWS else _("Supprimer le lanceur"),
               command=lambda: action_lanceur(retirer_lanceur)).pack(side="left", padx=6)
    boutons_bureau = ttk.Frame(cadre_lanceur)
    boutons_bureau.pack(fill="x", pady=(6, 0))
    ttk.Button(boutons_bureau, text=_("Créer un raccourci sur le bureau"),
               command=lambda: action_lanceur(installer_raccourci_bureau)).pack(side="left")
    ttk.Button(boutons_bureau, text=_("Supprimer le raccourci du bureau"),
               command=lambda: action_lanceur(retirer_raccourci_bureau)).pack(side="left", padx=6)

    zone_log = ttk.Frame(cadre)
    zone_log.pack(fill="both", expand=True, pady=(8, 0))
    journal = tk.Text(zone_log, height=10, state="disabled")
    colorer(journal)
    barre2 = ttk.Scrollbar(zone_log, command=journal.yview)
    journal.config(yscrollcommand=barre2.set)
    journal.pack(side="left", fill="both", expand=True)
    barre2.pack(side="right", fill="y")

    def ecrire_journal(texte):
        journal.config(state="normal")
        journal.insert("end", texte + "\n")
        journal.see("end")
        journal.config(state="disabled")

    def lire_messages():
        try:
            while True:
                m = messages.get_nowait()
                if m is None:
                    for b in (bouton_go, bouton_layout, bouton_installer):
                        b.config(state="normal")
                    maj_parametres()
                else:
                    ecrire_journal(m)
        except queue.Empty:
            pass
        fenetre.after(100, lire_messages)

    def travail(liste_fichiers, nom_format, json_on, transp, ecr, dossier, racine):
        executer_conversions(liste_fichiers, nom_format, json_on, transp, ecr,
                             dossier, racine, messages.put)
        messages.put(None)

    def lancer():
        if not fichiers:
            ecrire_journal(_("Ajoute d'abord des fichiers."))
            return
        racine = racine_livree.get().strip() if layout_apres.get() else ""
        if layout_apres.get() and not racine:
            ecrire_journal(_("Indique le dossier racine de la livrée, ou décoche la régénération du layout.json."))
            return
        for b in (bouton_go, bouton_layout, bouton_installer):
            b.config(state="disabled")
        threading.Thread(
            target=travail,
            args=(list(fichiers), noms_formats[choix_format.get()], avec_json.get(),
                  noms_transp[choix_transp.get()], ecraser.get(), dossier_sortie.get().strip(), racine),
            daemon=True,
        ).start()

    def lancer_layout():
        racine = racine_livree.get().strip()
        if not racine:
            ecrire_journal(_("Indique d'abord le dossier racine de la livrée."))
            return
        for b in (bouton_go, bouton_layout, bouton_installer):
            b.config(state="disabled")

        def tache():
            try:
                regenerer_layout(racine, messages.put)
            except Exception as e:
                messages.put(_("ERREUR layout.json : ") + str(e))
            messages.put(None)

        threading.Thread(target=tache, daemon=True).start()

    bouton_go.config(command=lancer)
    bouton_layout.config(command=lancer_layout)
    if not os.path.exists(COMPRESSONATOR):
        ecrire_journal(_("Attention : Compressonator est introuvable (") + COMPRESSONATOR + ").")
        ecrire_journal(_("Seul le format norm et la conversion DDS vers PNG fonctionneront."))
        ecrire_journal(_("Onglet Paramètres : bouton « Installer ce qui manque »."))
    maj_parametres()
    lire_messages()
    fenetre.mainloop()


# ----------------------------------------------------------------------
# Fenêtre GTK (reprend automatiquement le thème de Linux Mint)
# ----------------------------------------------------------------------
def lancer_fenetre_gtk():
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

    GLib.set_prgname(NOM_LANCEUR)
    GLib.set_application_name(_("Convertisseur DDS"))
    Gdk.set_program_class(CLASSE_FENETRE)

    def pixbuf_icone(taille):
        tampon = io.BytesIO()
        creer_icone(taille).save(tampon, "PNG")
        chargeur = GdkPixbuf.PixbufLoader.new_with_type("png")
        chargeur.write(tampon.getvalue())
        chargeur.close()
        return chargeur.get_pixbuf()

    class Fenetre(Gtk.Window):
        def __init__(self):
            super().__init__(title=_("Convertisseur PNG <-> DDS (MSFS 2020 / 2024)"))
            try:
                affichage = Gdk.Display.get_default()
                ecran = affichage.get_primary_monitor() or affichage.get_monitor(0)
                hauteur = min(820, max(520, ecran.get_workarea().height - 80))
            except Exception:
                hauteur = 760
            self.set_default_size(920, hauteur)
            self.dernier = ""
            try:
                Gtk.Window.set_default_icon_list([pixbuf_icone(t) for t in (256, 64, 32)])
            except Exception:
                pass  # l'icône est purement décorative

            principal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            principal.set_border_width(14)
            defilement = Gtk.ScrolledWindow()
            defilement.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            defilement.add(principal)
            self.add(defilement)

            # En-tête : icône et titre
            entete = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            try:
                entete.pack_start(Gtk.Image.new_from_pixbuf(pixbuf_icone(56)), False, False, 0)
            except Exception:
                pass
            titre = Gtk.Label(xalign=0)
            titre.set_markup(
                _("<span size='x-large' weight='bold'>Convertisseur PNG ⇄ DDS</span>\n"
                "<span alpha='70%'>Textures de livrées pour MSFS 2020 et 2024 · par iky_tg</span>"))
            entete.pack_start(titre, True, True, 0)
            principal.pack_start(entete, False, False, 0)

            # Deux onglets : Conversion et Paramètres ; le journal reste en dessous, commun aux deux
            onglets = Gtk.Notebook()
            page_conv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            page_conv.set_border_width(10)
            onglets.append_page(page_conv, Gtk.Label(label="Conversion"))
            onglets.append_page(self.creer_page_parametres(), Gtk.Label(label=_("Paramètres")))
            onglets.append_page(self.creer_page_aide(), Gtk.Label(label=_("Aide")))
            onglets.append_page(self.creer_page_a_propos(), Gtk.Label(label=_("À propos")))
            principal.pack_start(onglets, True, True, 0)

            # Liste des fichiers
            boite_fichiers = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.magasin = Gtk.ListStore(str)
            self.vue = Gtk.TreeView(model=self.magasin)
            self.vue.set_headers_visible(False)
            rendu = Gtk.CellRendererText()
            rendu.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            self.vue.append_column(Gtk.TreeViewColumn("Fichier", rendu, text=0))
            self.vue.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
            defil = Gtk.ScrolledWindow()
            defil.set_shadow_type(Gtk.ShadowType.IN)
            defil.set_min_content_height(100)
            defil.add(self.vue)
            boite_fichiers.pack_start(defil, True, True, 0)
            boutons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for texte, action in ((_("Ajouter des fichiers…"), self.ajouter),
                                  (_("Retirer la sélection"), self.retirer),
                                  (_("Vider la liste"), self.vider)):
                b = Gtk.Button(label=texte)
                b.connect("clicked", action)
                boutons.pack_start(b, False, False, 0)
            boite_fichiers.pack_start(boutons, False, False, 0)
            page_conv.pack_start(
                self.cadre(_("Fichiers à convertir (PNG ou DDS)"), boite_fichiers), True, True, 0)

            # Conversion (à gauche) et livrée (à droite) côte à côte pour gagner de la hauteur
            rangee = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

            # Options de conversion
            grille = Gtk.Grid(column_spacing=10, row_spacing=8)
            grille.attach(Gtk.Label(label=_("Format de sortie :"), xalign=0), 0, 0, 1, 1)
            self.format = Gtk.ComboBoxText()
            for nom in FORMATS:
                self.format.append_text(_(nom))
            self.format.set_active(list(FORMATS).index("albd7 (BC7)"))
            self.format.set_halign(Gtk.Align.START)
            grille.attach(self.format, 1, 0, 1, 1)
            # Courte explication du format choisi
            self.explication = Gtk.Label(xalign=0)
            self.explication.set_line_wrap(True)
            self.explication.set_max_width_chars(50)
            grille.attach(self.explication, 0, 1, 2, 1)
            self.case_json = Gtk.CheckButton(label=_("Créer aussi le fichier .PNG.DDS.json"))
            self.case_json.set_active(True)
            grille.attach(self.case_json, 0, 2, 2, 1)
            grille.attach(Gtk.Label(label=_("Albedo transparent (json) :"), xalign=0), 0, 3, 1, 1)
            self.transp = Gtk.ComboBoxText()
            for valeur in ("auto", "oui", "non"):
                self.transp.append_text(_(valeur))
            self.transp.set_active(0)
            self.transp.set_halign(Gtk.Align.START)
            grille.attach(self.transp, 1, 3, 1, 1)
            self.ecraser = Gtk.CheckButton(label=_("Écraser les fichiers existants"))
            grille.attach(self.ecraser, 0, 4, 2, 1)
            grille.attach(Gtk.Label(
                label=_("Dossier de sortie (vide = dossier d'origine) :"), xalign=0), 0, 5, 2, 1)
            ligne, self.dossier = self.ligne_dossier(_("Choisir le dossier de sortie"))
            grille.attach(ligne, 0, 6, 2, 1)
            self.case_mips = Gtk.CheckButton(
                label=_("Norm : mipmaps comme les originaux (moyenne simple)"))
            self.case_mips.set_active(REGLAGES["mips_norm_simples"])
            self.case_mips.set_tooltip_text(
                _("Coché : mipmaps calculées comme celles des norm d'origine des avions.\n"
                "Décoché : normales renormalisées à chaque réduction (relief fin plus marqué de loin)."))
            self.case_mips.connect(
                "toggled", lambda b: REGLAGES.__setitem__("mips_norm_simples", b.get_active()))
            grille.attach(self.case_mips, 0, 7, 2, 1)
            rangee.pack_start(self.cadre("Conversion", grille), True, True, 0)
            self.format.connect("changed", self.maj_options)

            # Livrée (layout.json)
            boite_livree = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            etiquette_racine = Gtk.Label(
                label=_("Dossier racine de la livrée (celui qui contient manifest.json) :"),
                xalign=0)
            etiquette_racine.set_line_wrap(True)
            boite_livree.pack_start(etiquette_racine, False, False, 0)
            ligne2, self.racine = self.ligne_dossier(_("Choisir le dossier racine de la livrée"))
            boite_livree.pack_start(ligne2, False, False, 0)
            self.layout_apres = Gtk.CheckButton(
                label=_("Régénérer le layout.json après la conversion"))
            boite_livree.pack_start(self.layout_apres, False, False, 0)
            self.bouton_layout = Gtk.Button(label=_("Régénérer le layout.json maintenant"))
            self.bouton_layout.set_halign(Gtk.Align.START)
            self.bouton_layout.connect("clicked", self.lancer_layout)
            boite_livree.pack_start(self.bouton_layout, False, False, 0)
            rangee.pack_start(self.cadre(_("Livrée (layout.json)"), boite_livree), True, True, 0)
            page_conv.pack_start(rangee, False, False, 0)

            # Bouton principal
            ligne_go = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            ligne_go.set_halign(Gtk.Align.CENTER)
            self.bouton_go = Gtk.Button(label=_("Convertir"))
            self.bouton_go.get_style_context().add_class("suggested-action")
            self.bouton_go.set_size_request(180, -1)
            self.bouton_go.connect("clicked", self.lancer)
            self.spinner = Gtk.Spinner()
            ligne_go.pack_start(self.bouton_go, False, False, 0)
            ligne_go.pack_start(self.spinner, False, False, 0)
            page_conv.pack_start(ligne_go, False, False, 0)

            # Journal
            self.journal = Gtk.TextView()
            self.journal.set_editable(False)
            self.journal.set_cursor_visible(False)
            self.journal.set_monospace(True)
            self.journal.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.journal.set_left_margin(6)
            self.journal.set_right_margin(6)
            defil2 = Gtk.ScrolledWindow()
            defil2.set_shadow_type(Gtk.ShadowType.IN)
            defil2.set_min_content_height(120)
            defil2.add(self.journal)
            principal.pack_start(self.cadre(_("Journal"), defil2), True, True, 0)

            self.maj_options()
            self.maj_parametres()
            if not os.path.exists(COMPRESSONATOR):
                self.ecrire_journal(_("Attention : Compressonator est introuvable (")
                                    + COMPRESSONATOR + ").")
                self.ecrire_journal(_("Seul le format norm et la conversion DDS vers PNG fonctionneront."))
                self.ecrire_journal(_("Onglet Paramètres : bouton « Installer ce qui manque »."))

        # --- Onglet À propos -------------------------------------------
        @staticmethod
        def creer_page_a_propos():
            boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            boite.set_border_width(20)
            boite.set_halign(Gtk.Align.CENTER)
            # D'abord le programme : son icône en grand, son nom, sa fonction
            try:
                boite.pack_start(Gtk.Image.new_from_pixbuf(pixbuf_icone(128)), False, False, 0)
            except Exception:
                pass
            titre = Gtk.Label()
            titre.set_markup("<span size='x-large' weight='bold'>"
                             + GLib.markup_escape_text(_("Convertisseur PNG ⇄ DDS")) + "</span>")
            boite.pack_start(titre, False, False, 0)
            boite.pack_start(Gtk.Label(label=_(A_PROPOS_PROGRAMME)), False, False, 0)
            # Puis l'auteur : son avatar au-dessus de « Créé par… »
            try:
                chargeur = GdkPixbuf.PixbufLoader.new_with_type("png")
                chargeur.write(base64.b64decode("".join(AVATAR_PNG)))
                chargeur.close()
                avatar = chargeur.get_pixbuf().scale_simple(96, 96, GdkPixbuf.InterpType.BILINEAR)
                image = Gtk.Image.new_from_pixbuf(avatar)
                image.set_margin_top(14)
                boite.pack_start(image, False, False, 0)
            except Exception:
                pass  # l'avatar est purement décoratif
            for texte in A_PROPOS:
                etiquette = Gtk.Label(label=_(texte), justify=Gtk.Justification.CENTER)
                etiquette.set_line_wrap(True)
                etiquette.set_max_width_chars(70)
                boite.pack_start(etiquette, False, False, 0)
            lien = Gtk.LinkButton(uri=URL_GITHUB, label=URL_GITHUB)
            boite.pack_start(lien, False, False, 0)
            return boite

        # --- Onglet Aide ------------------------------------------------
        @staticmethod
        def creer_page_aide():
            boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            boite.set_border_width(14)
            for titre, texte in AIDE:
                etiquette = Gtk.Label(xalign=0)
                etiquette.set_line_wrap(True)
                etiquette.set_selectable(True)
                etiquette.set_markup("<b>" + GLib.markup_escape_text(_(titre)) + "</b>\n"
                                     + GLib.markup_escape_text(_(texte)) + "\n")
                boite.pack_start(etiquette, False, False, 0)
            defil = Gtk.ScrolledWindow()
            defil.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            defil.set_min_content_height(300)
            defil.add(boite)
            return defil

        # --- Onglet Paramètres -----------------------------------------
        def creer_page_parametres(self):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            page.set_border_width(10)

            # Dépendances
            boite_dep = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.etat_dep = Gtk.Label(xalign=0)
            self.etat_dep.set_line_wrap(True)
            boite_dep.pack_start(self.etat_dep, False, False, 0)
            boutons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            verifier = Gtk.Button(label=_("Vérifier"))
            verifier.connect("clicked", lambda _b: self.maj_parametres())
            self.bouton_installer = Gtk.Button(label=_("Installer ce qui manque"))
            self.bouton_installer.get_style_context().add_class("suggested-action")
            self.bouton_installer.connect("clicked", self.lancer_installation)
            boutons.pack_start(verifier, False, False, 0)
            boutons.pack_start(self.bouton_installer, False, False, 0)
            boite_dep.pack_start(boutons, False, False, 0)
            note = Gtk.Label(xalign=0)
            note.set_line_wrap(True)
            note.set_markup(_("<span alpha='70%'>Ton mot de passe sera demandé. Les fichiers .deb "
                            "déjà présents dans Téléchargements sont réutilisés, sinon ils "
                            "sont téléchargés.</span>"))
            boite_dep.pack_start(note, False, False, 0)
            page.pack_start(self.cadre(_("Dépendances"), boite_dep), False, False, 0)

            # Lanceur du menu
            boite_lanceur = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.etat_lanceur = Gtk.Label(xalign=0)
            self.etat_lanceur.set_line_wrap(True)
            boite_lanceur.pack_start(self.etat_lanceur, False, False, 0)
            boutons2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            creer = Gtk.Button(label=_("Créer le lanceur"))
            creer.connect("clicked", self.creer_lanceur)
            supprimer = Gtk.Button(label=_("Supprimer le lanceur"))
            supprimer.connect("clicked", self.supprimer_lanceur)
            boutons2.pack_start(creer, False, False, 0)
            boutons2.pack_start(supprimer, False, False, 0)
            boite_lanceur.pack_start(boutons2, False, False, 0)
            boutons3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bureau = Gtk.Button(label=_("Créer un raccourci sur le bureau"))
            bureau.connect("clicked", self.creer_raccourci_bureau)
            retirer_bureau = Gtk.Button(label=_("Supprimer le raccourci du bureau"))
            retirer_bureau.connect("clicked", self.supprimer_raccourci_bureau)
            boutons3.pack_start(bureau, False, False, 0)
            boutons3.pack_start(retirer_bureau, False, False, 0)
            boite_lanceur.pack_start(boutons3, False, False, 0)
            page.pack_start(self.cadre(_("Lanceur dans le menu des applications"), boite_lanceur),
                            False, False, 0)
            return page

        def maj_parametres(self):
            lignes = []
            for nom, ok in etat_dependances():
                if ok:
                    lignes.append("<span foreground='#3a3'>✔</span>  " + GLib.markup_escape_text(nom))
                else:
                    lignes.append("<span foreground='#d33'>✘</span>  <b>"
                                  + GLib.markup_escape_text(nom) + "</b>" + _(" (manquant)"))
            self.etat_dep.set_markup("\n".join(lignes))
            cible = lanceur_installe()
            script = cible_programme()
            if cible is None:
                texte = _("Aucun lanceur dans le menu.")
            elif cible == script:
                texte = _("✔  Lanceur présent dans le menu (chercher « Convertisseur »).")
            else:
                texte = (_("Attention : le lanceur pointe vers un autre emplacement :\n") + cible
                         + _("\nClique sur « Créer le lanceur » pour le mettre à jour."))
            self.etat_lanceur.set_text(texte)
            return False

        def lancer_installation(self, _bouton):
            self.occupe(True)

            def tache():
                try:
                    installer_dependances(self.log_thread)
                finally:
                    GLib.idle_add(self.maj_parametres)
                    GLib.idle_add(self.occupe, False)

            threading.Thread(target=tache, daemon=True).start()

        def creer_lanceur(self, _bouton):
            try:
                installer_lanceur(self.ecrire_journal)
            except Exception as e:
                self.ecrire_journal(_("ERREUR lanceur : ") + str(e))
            self.maj_parametres()

        def supprimer_raccourci_bureau(self, _bouton):
            try:
                retirer_raccourci_bureau(self.ecrire_journal)
            except Exception as e:
                self.ecrire_journal(_("ERREUR lanceur : ") + str(e))

        def creer_raccourci_bureau(self, _bouton):
            try:
                installer_raccourci_bureau(self.ecrire_journal)
            except Exception as e:
                self.ecrire_journal(_("ERREUR lanceur : ") + str(e))
            self.maj_parametres()

        def supprimer_lanceur(self, _bouton):
            try:
                retirer_lanceur(self.ecrire_journal)
            except Exception as e:
                self.ecrire_journal(_("ERREUR lanceur : ") + str(e))
            self.maj_parametres()

        # --- Petits outils d'assemblage -------------------------------
        @staticmethod
        def cadre(titre, contenu):
            cadre = Gtk.Frame()
            cadre.set_label_widget(Gtk.Label(use_markup=True, label="<b>" + titre + "</b>"))
            contenu.set_border_width(10)
            cadre.add(contenu)
            return cadre

        def ligne_dossier(self, titre):
            boite = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            boite.set_hexpand(True)
            champ = Gtk.Entry()
            champ.set_hexpand(True)
            parcourir = Gtk.Button(label=_("Parcourir…"))
            parcourir.connect("clicked", lambda _b: self.choisir_dossier(champ, titre))
            vider = Gtk.Button(label=_("Vider"))
            vider.connect("clicked", lambda _b: champ.set_text(""))
            boite.pack_start(champ, True, True, 0)
            boite.pack_start(parcourir, False, False, 0)
            boite.pack_start(vider, False, False, 0)
            return boite, champ

        # --- Sélecteurs de fichiers (ceux de Mint) ---------------------
        def choisir(self, titre, action, libelle, multiple=False, filtre=False, depart=""):
            dialogue = Gtk.FileChooserNative.new(titre, self, action, libelle, _("Annuler"))
            if multiple:
                dialogue.set_select_multiple(True)
            if filtre:
                f = Gtk.FileFilter()
                f.set_name("Textures (png, dds)")
                for motif in ("*.png", "*.PNG", "*.dds", "*.DDS"):
                    f.add_pattern(motif)
                dialogue.add_filter(f)
                g = Gtk.FileFilter()
                g.set_name(_("Tous les fichiers"))
                g.add_pattern("*")
                dialogue.add_filter(g)
            dossier = depart if depart and os.path.isdir(depart) else self.dernier
            if dossier and os.path.isdir(dossier):
                dialogue.set_current_folder(dossier)
            resultat = []
            if dialogue.run() == Gtk.ResponseType.ACCEPT:
                resultat = list(dialogue.get_filenames())
            dialogue.destroy()
            return resultat

        def choisir_dossier(self, champ, titre):
            chemins = self.choisir(titre, Gtk.FileChooserAction.SELECT_FOLDER, _("Choisir"),
                                   depart=champ.get_text().strip())
            if chemins:
                champ.set_text(chemins[0])
                self.dernier = chemins[0]

        # --- Liste de fichiers -----------------------------------------
        def ajouter(self, _bouton):
            chemins = self.choisir(_("Choisir des fichiers"), Gtk.FileChooserAction.OPEN,
                                   _("Ouvrir"), multiple=True, filtre=True)
            existants = {ligne[0] for ligne in self.magasin}
            for c in chemins:
                if c not in existants:
                    self.magasin.append([c])
            if chemins:
                self.dernier = os.path.dirname(chemins[0])

        def retirer(self, _bouton):
            modele, chemins = self.vue.get_selection().get_selected_rows()
            references = [Gtk.TreeRowReference.new(modele, p) for p in chemins]
            for ref in references:
                self.magasin.remove(self.magasin.get_iter(ref.get_path()))

        def vider(self, _bouton):
            self.magasin.clear()

        # --- Options et journal ----------------------------------------
        def maj_options(self, *_args):
            nom = list(FORMATS)[self.format.get_active()]
            type_tex = FORMATS[nom][0]
            self.explication.set_markup(
                "<span alpha='70%'>" + GLib.markup_escape_text(_(EXPLICATIONS[nom])) + "</span>")
            # Pas de json pour une conversion vers PNG ; la transparence ne concerne que les albedo
            self.case_json.set_sensitive(type_tex != "png")
            self.transp.set_sensitive(type_tex == "albd")
            self.case_mips.set_sensitive(type_tex == "norm")

        def ecrire_journal(self, texte):
            tampon = self.journal.get_buffer()
            tampon.insert(tampon.get_end_iter(), texte + "\n")
            marque = tampon.create_mark(None, tampon.get_end_iter(), False)
            self.journal.scroll_to_mark(marque, 0.0, False, 0.0, 0.0)
            tampon.delete_mark(marque)
            return False

        def log_thread(self, texte):
            GLib.idle_add(self.ecrire_journal, texte)

        def occupe(self, oui):
            for bouton in (self.bouton_go, self.bouton_layout, self.bouton_installer):
                bouton.set_sensitive(not oui)
            if oui:
                self.spinner.start()
            else:
                self.spinner.stop()
            return False

        # --- Actions ---------------------------------------------------
        def lancer(self, _bouton):
            fichiers = [ligne[0] for ligne in self.magasin]
            if not fichiers:
                self.ecrire_journal(_("Ajoute d'abord des fichiers."))
                return
            apres = self.layout_apres.get_active()
            racine = self.racine.get_text().strip()
            if apres and not racine:
                self.ecrire_journal(_("Indique le dossier racine de la livrée, "
                                    "ou décoche la régénération du layout.json."))
                return
            parametres = (fichiers, list(FORMATS)[self.format.get_active()],
                          self.case_json.get_active(),
                          ("auto", "oui", "non")[self.transp.get_active()],
                          self.ecraser.get_active(), self.dossier.get_text().strip(),
                          racine if apres else "")
            self.occupe(True)

            def tache():
                try:
                    executer_conversions(*parametres, self.log_thread)
                except Exception as e:
                    self.log_thread(_("ERREUR : ") + str(e))
                finally:
                    GLib.idle_add(self.occupe, False)

            threading.Thread(target=tache, daemon=True).start()

        def lancer_layout(self, _bouton):
            racine = self.racine.get_text().strip()
            if not racine:
                self.ecrire_journal(_("Indique d'abord le dossier racine de la livrée."))
                return
            self.occupe(True)

            def tache():
                try:
                    regenerer_layout(racine, self.log_thread)
                except Exception as e:
                    self.log_thread(_("ERREUR layout.json : ") + str(e))
                finally:
                    GLib.idle_add(self.occupe, False)

            threading.Thread(target=tache, daemon=True).start()

    fenetre = Fenetre()
    fenetre.connect("destroy", Gtk.main_quit)
    fenetre.show_all()
    Gtk.main()


def lancer_fenetre():
    # Interface GTK (thème de Mint) par défaut ; interface Tk avec --tk ou si GTK est absent.
    if "--tk" not in sys.argv and not WINDOWS:
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk  # noqa: F401
        except Exception:
            print(_("GTK est indisponible : utilisation de l'interface Tk."))
            return lancer_fenetre_tk()
        return lancer_fenetre_gtk()
    return lancer_fenetre_tk()


if __name__ == "__main__":
    if "--installer-lanceur" in sys.argv:
        installer_lanceur(tk="--tk" in sys.argv)
    elif "--retirer-lanceur" in sys.argv:
        retirer_lanceur()
    else:
        lancer_fenetre()
