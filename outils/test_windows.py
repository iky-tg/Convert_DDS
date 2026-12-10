# Test automatique de la version Windows (lancé par GitHub Actions sur une machine Windows).
# Installe Compressonator, convertit une image dans chaque format, relit les DDS,
# régénère un layout.json et crée les raccourcis.
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import convertisseur_dds as c  # noqa: E402

assert c.WINDOWS, "ce test doit tourner sous Windows"
erreurs = []


def log(texte):
    print(texte, flush=True)
    if "ERREUR" in texte or "ERROR" in texte:
        erreurs.append(texte)


c.installer_dependances(log)
assert os.path.exists(c.COMPRESSONATOR), "Compressonator non installé"

dossier = tempfile.mkdtemp()
livree = os.path.join(dossier, "livree")
textures = os.path.join(livree, "SimObjects", "Airplanes", "Test", "TEXTURE.test")
os.makedirs(textures)
with open(os.path.join(livree, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({"title": "test"}, f)

# Image de test : dégradé avec un peu de transparence
y, x = np.mgrid[0:256, 0:256]
rgba = np.dstack([x, y, 255 - x, np.where(x > 200, 128, 255)]).astype(np.uint8)
for nom_format in [n for n in c.FORMATS if not n.startswith("png")]:
    nom = nom_format.split()[0] + "_" + c.FORMATS[nom_format][1]
    src = os.path.join(textures, nom + ".png")
    Image.fromarray(rgba, "RGBA").save(src)
    c.executer_conversions([src], nom_format, True, "auto", True, "", "", log)
    dds = os.path.join(textures, nom + ".PNG.DDS")
    assert os.path.exists(dds) and os.path.exists(dds + ".json"), "pas de sortie pour " + nom_format
    os.remove(src)
    # Retour en PNG
    c.executer_conversions([dds], "png (depuis un DDS)", False, "auto", True, "", "", log)
    assert os.path.exists(os.path.join(textures, nom + ".png")), "DDS vers PNG raté : " + nom_format

c.regenerer_layout(livree, log)
with open(os.path.join(livree, "layout.json"), encoding="utf-8") as f:
    chemins = [e["path"] for e in json.load(f)["content"]]
assert chemins and all("\\" not in p for p in chemins), "chemins du layout.json incorrects"

c.installer_lanceur(log)
assert c.meme_chemin(c.lanceur_installe(), c.cible_programme()), "raccourci menu Démarrer incorrect"
c.installer_raccourci_bureau(log)
c.retirer_lanceur(log)

if erreurs:
    sys.exit("ÉCHEC : " + " / ".join(erreurs))
print("Tous les tests Windows sont réussis.")
