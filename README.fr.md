*[Read in English](README.md)*

# Convert DDS — convertisseur PNG ⇄ DDS pour les livrées MSFS 2020 et 2024 (Linux)

Outil graphique (Python + GTK 3) qui convertit par lot des textures de livrées pour **Microsoft Flight Simulator 2020 et 2024** : PNG vers DDS (albd1, albd3, albd7, norm, comp, emis) et DDS vers PNG. Il écrit aussi le fichier `.PNG.DDS.json` attendu par le simulateur et peut régénérer le `layout.json` d'une livrée.

Auteur : iky_tg. Code écrit avec l'aide de Claude (Anthropic).

## Pourquoi cet outil

- Créer des livrées sous Linux, sans passer par Windows.
- GIMP 2.10 lit mal les DDS.
- paint.net lit mal le **BC5 signé** utilisé par MSFS pour les cartes de normales : les norm enregistrées depuis paint.net deviennent trop claires dans le jeu. L'outil lit et écrit correctement ce format.

## Formats produits

| Choix | Format DDS | Remarque |
|---|---|---|
| albd1 | BC1 (DXT1) | léger, suffisant pour la plupart des livrées |
| albd3 | BC3 (DXT5) | transparence progressive |
| albd7 | BC7 sRGB | haute qualité |
| norm | BC5 signé (BC5S) | encodé par le programme lui-même |
| comp | BC1, ou BC7 linéaire | json avec les indicateurs métal / rugosité / AO |
| emis | BC1, ou BC7 sRGB | |
| png | — | DDS vers PNG (les norm sont décodées correctement) |

Les mipmaps sont toujours générées. Nommage : `texture.png` donne `texture.PNG.DDS` et `texture.PNG.DDS.json` ; `texture.PNG.DDS` donne `texture.png`.

## Fonctionnalités

- Explication de chaque format sous la liste des formats, et onglet **Aide** (à quoi sert chaque type de texture, lequel choisir).
- Traitement par lot, dossier de sortie au choix (vide = à côté du fichier d'origine), écrasement optionnel.
- Fichier `.PNG.DDS.json` avec les bons indicateurs selon le type (albedo transparent détecté automatiquement).
- Régénération du `layout.json` d'une livrée (dossier racine contenant `manifest.json`).
- Interface en français ou en anglais selon la langue du système (forcer avec `--fr` ou `--en`).
- Interface GTK 3 qui suit le thème du système, sélecteurs de fichiers natifs ; interface Tk de secours (`--tk`).
- Onglet **Paramètres** : vérifie les dépendances, installe ce qui manque (mot de passe demandé), deux cases à cocher pour les raccourcis (menu des applications, bureau) : elles montrent si chaque raccourci existe vraiment ; cocher le crée, décocher le supprime.
- Onglet **À propos** : auteur, licence, lien vers ce dépôt.
- Lanceur aussi en ligne de commande : `python3 convertisseur_dds.py --installer-lanceur` (retrait : `--retirer-lanceur`).

## Installation (Linux Mint / Ubuntu)

Méthode simple : installer seulement `python3-numpy` et `python3-pil` (`sudo apt install python3-numpy python3-pil`), lancer l'outil, puis cliquer sur **Installer ce qui manque** dans l'onglet Paramètres. Installation à la main :

1. Modules Python et interface :
   `sudo apt install python3-numpy python3-pil python3-gi gir1.2-gtk-3.0 python3-tk zenity`
2. **Compressonator CLI** d'AMD (moteur pour BC1, BC3, BC7), version `.deb` Linux : <https://github.com/GPUOpen-Tools/compressonator/releases>
   `sudo apt install ./compressonatorcli_linux_x86_64_4.6.0.deb` (installé dans `/usr/local/compressonator`).
3. Sur Linux Mint 22 / Ubuntu 24.04, deux bibliothèques OpenEXR 2.5 manquent : télécharger `libopenexr25` et `libilmbase25` (Ubuntu 22.04, <https://packages.ubuntu.com/jammy/amd64/libopenexr25/download> et `.../libilmbase25/download>`), les extraire avec `dpkg -x paquet.deb extrait_exr`, puis copier `extrait_exr/usr/lib/x86_64-linux-gnu/.` dans `/usr/local/compressonator/pkglibs/`. Vérification : `LD_LIBRARY_PATH=/usr/local/compressonator/pkglibs ldd /usr/local/compressonator/compressonatorcli-bin | grep "not found"` ne doit rien afficher.

Le format norm et la conversion DDS vers PNG fonctionnent sans Compressonator.

## Lancement

```
git clone https://github.com/iky-tg/Convert_DDS.git
cd Convert_DDS
python3 convertisseur_dds.py
```

## État

Tous les formats ont été validés en jeu dans MSFS 2020 (Steam / Proton), y compris les textures 4096, ainsi que la conversion DDS vers PNG et le traitement par lot. Les livrées DDS produites fonctionnent aussi dans **MSFS 2024** pour les avions venus de 2020. Les avions natifs 2024 demandent des textures KTX2, pas encore gérées.

## Windows (expérimental)

L'outil est fait d'abord pour Linux. Une version Windows expérimentale, non distribuée officiellement, est fabriquée automatiquement par GitHub (onglet **Actions**, artefact `ConvertDDS-Windows`). Au premier lancement, onglet **Paramètres**, **Installer ce qui manque** télécharge Compressonator (environ 76 Mo, sans droits administrateur).

## Licence

MIT (voir `LICENSE`).
