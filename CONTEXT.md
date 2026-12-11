# CONTEXT.md — Convert DDS

## 1. Objectif
Convertisseur graphique PNG <-> DDS pour les textures de livrées MSFS 2020 sous Linux (albd1, albd3, albd7, norm, comp, emis), avec json `.PNG.DDS.json`, mipmaps, traitement par lot et régénération du `layout.json`.

## 2. Utilisateur et façon de travailler
- Franck (pseudo public **iky_tg**, GitHub **iky-tg**), débutant en code, francophone.
- Tâches guidées pas à pas, UNE étape à la fois ; pour chaque outil : où le télécharger et comment l'installer sous Linux.
- Réponses courtes, modifications ciblées (limiter la consommation de crédit).
- Projets dans /home/franck/Projets.

## 3. Environnement
Linux Mint 22.3 Cinnamon, Acer Nitro AN515-58, MSFS 2020 via Steam/Proton, GIMP 2.10.36, Python 3.12.3, numpy, Pillow, GTK3 (python3-gi), python3-tk, zenity, Compressonator CLI 4.6.0 (/usr/local/compressonator).

## 4. Découvertes techniques
- albd1=BC1, albd3=BC3, albd7=BC7 sRGB (DXGI 99), norm=BC5 signé (BC5S, encodeur/décodeur maison), comp=BC1 ou BC7 linéaire (DXGI 98), emis=BC1 ou BC7 sRGB. Mipmaps toujours générées.
- Compressonator se lance via /bin/bash (erreur Exec format sinon) ; son en-tête DDS est renormalisé (`corriger_entete`).
- Le json doit s'appeler `.PNG.DDS.json` (sinon damier rose). Flags : base FL_BITMAP_COMPRESSION + FL_BITMAP_MIPMAP ; albedo transparent + HasTransp ; comp + NO_GAMMA_CORRECTION + METAL_ROUGH_AO_DATA ; norm + TANGENT_DXT5N + NO_GAMMA_CORRECTION. SourceFileDate en FILETIME Windows.
- Mipmaps norm : `REGLAGES["mips_norm_simples"]` (True = moyenne simple comme les originaux, défaut).
- layout.json : `regenerer_layout` (manifest.json requis à la racine).
- paint.net lit mal le BC5S : d'où l'outil.

## 5. Architecture
Un seul fichier `convertisseur_dds.py` : conversions, `executer_conversions` commune, interface GTK3 (défaut) ou Tk (`--tk` / repli), toutes deux avec onglets Conversion et Paramètres, icône dessinée par code (`creer_icone`), lanceur de menu (`--installer-lanceur` / `--retirer-lanceur`). Tout nouveau texte affiché doit passer par `_()` et avoir sa traduction dans `ANGLAIS`. Mémo détaillé : `docs/memo.txt`.

## 6. État
Validé en jeu : norm, albd1, comp BC1, json, layout. Interface GTK finie et appréciée. Onglet Paramètres (action 0) fait le 7 décembre 2026 : vérification des dépendances (✔/✘), bouton « Installer ce qui manque » (pkexec, un seul mot de passe ; réutilise les .deb de Téléchargements, sinon les télécharge), création / suppression du lanceur ; testé sauf l'installation réelle (tout était déjà installé). Version anglaise (action 1) faite le 7 décembre 2026 : fonction `_()` + dictionnaire `ANGLAIS` (clé = texte français) ; français si LANGUAGE/LC_ALL/LC_MESSAGES/LANG commence par fr, anglais sinon ; forcer avec `--fr` / `--en` ; noms internes (FORMATS, auto/oui/non) restés en français, seul l'affichage est traduit ; testée en GTK (affichage + conversion, json HasTransp correct avec « yes ») et en Tk (affichage, onglet Paramètres ajouté aussi en Tk).

## 7. Reste à faire (dans l'ordre)
2. MSFS 2024 (l'utilisateur possède maintenant 2024, Steam/Proton, Community = /mnt/Commun/FS2024/Community) :
   - FAIT le 7 décembre 2026 : la livrée Stelam du Quasar (DDS + json produits par l'outil) fonctionne telle quelle dans MSFS 2024 (avion « legacy » 2020).
   - Recherche : les avions natifs ou « hybrides » 2024 demandent des textures .KTX2 (normalement compilées par le SDK 2024 sous Windows) ; un KTX2 Asobo contiendrait les mêmes blocs BC1/BC7 avec des métadonnées Asobo (ASOBO_flags, ASOBOtexversion, KTXwriter ASOBO_FlightSim), parfois une supercompression « 65536 » non standard. Piste possible : sortie KTX2 dans l'outil ; MISE DE CÔTÉ le 7 décembre 2026 (projet jugé ambitieux, l'utilisateur y réfléchit).
3. Explications des formats : FAITES le 11 décembre 2026 (dictionnaires `EXPLICATIONS` et `AIDE`) : une ligne d'aide grise sous la liste des formats (change selon le format choisi) et un onglet **Aide** (types de textures, canaux du comp, « lequel choisir ? », json, mipmaps), en GTK et en Tk, traduits en anglais. Aussi le 11 décembre 2026 : plus aucune mention du Quasar dans l'interface ; titre et sous-titre « MSFS 2020 / 2024 » ; bouton « Créer un raccourci sur le bureau » dans Paramètres (`installer_raccourci_bureau` : copie le .desktop du menu dans le dossier donné par xdg-user-dir DESKTOP, puis gio metadata::trusted). Attention : ne jamais nommer un paramètre `_` (ça masque la fonction de traduction).
   Version Windows (suite de la phase 3) : CODE ÉCRIT le 11 décembre 2026, PAS ENCORE TESTÉ sous Windows. `WINDOWS`/`FIGE` en tête de fichier ; langue via GetUserDefaultUILanguage ; interface Tk forcée (DPI, AppUserModelID) ; Compressonator cherché à côté du programme puis dans %LOCALAPPDATA%\ConvertDDS\compressonatorcli-4.6.0-win64 ; « Installer ce qui manque » télécharge le zip (76 Mo, non intégré à l'exe) sans droits admin ; raccourcis .lnk (menu Démarrer + bureau) via PowerShell (`powershell()`, valeurs passées en variables d'environnement) ; `cible_programme()` = l'exe ou le script. GitHub Actions `.github/workflows/windows.yml` : lance `outils/test_windows.py` (toutes les conversions, layout, raccourcis) puis fabrique `ConvertDDS.exe` (PyInstaller --onefile --windowed), téléchargeable dans l'onglet Actions (artefact ConvertDDS-Windows). DÉCISION du 11 décembre 2026 : seule la version Linux sera diffusée sur flightsim.to (présentée comme l'outil pour faire des livrées sous Linux, aucun équivalent trouvé) ; la version Windows reste pour l'usage personnel de l'utilisateur (il travaille rarement sous Windows), sans Release publique. Outils Windows existants repérés : MSFS Textures Toolbox (scripts PowerShell), MSFS Livery Tools (texconv), MSFS Livery Toolkit (complet, SDK). TESTÉ le 11 décembre 2026 : l'action GitHub passe (verte) ; l'exe s'ouvre en français sur le Windows 11 de l'utilisateur, installe Compressonator et convertit en BC7. Mode sombre ajouté ensuite : thème Sun Valley (module sv-ttk, `--collect-all sv_ttk` dans PyInstaller) clair/sombre selon le registre AppsUseLightTheme, barre de titre sombre (DwmSetWindowAttribute 20), `appliquer_theme_tk` + `colorer` pour Listbox/Text ; forçable avec --sombre / --clair. Ancien plan : vérifier que l'action GitHub passe, tester l'exe sur le Windows 11 de l'utilisateur (et dans MSFS) (pas de Release publique).
   Décisions d'origine : jugée réalisable le 7 décembre 2026. Décisions : un seul fichier qui détecte le système ; interface Tk sous Windows (GTK trop compliqué) ; Compressonator Windows (compressonatorcli-4.6.0-win64.zip, sans problème OpenEXR), lancé sans /bin/bash ; onglet Paramètres adapté (pas d'apt/pkexec) ; raccourci menu Démarrer à la place du .desktop ; distribution en .exe avec PyInstaller (choix de l'utilisateur : pas d'installation de Python pour les utilisateurs), à fabriquer sous Windows 11 (dual boot) ou par GitHub Actions. Tests possibles sur le Windows 11 de l'utilisateur, y compris dans MSFS.

Tests : TOUS FAITS ET VALIDÉS (confirmé par l'utilisateur le 11 décembre 2026) : tous les formats en jeu (albd1/3/7, norm, comp et emis BC1/BC7, textures 4096, mipmaps norm), DDS vers PNG parfait, lots, lanceur, raccourci bureau, « Installer ce qui manque » sous Linux et Windows. Reste seulement : mode sombre de l'exe Windows à vérifier.

Ajouts du 11 décembre 2026 (fin de soirée) : bouton « Supprimer le raccourci du bureau » (`retirer_raccourci_bureau`) ; onglet **À propos** (GTK et Tk) : avatar de l'utilisateur intégré en base64 (`AVATAR_PNG`, PNG 144 px 96 couleurs, 8 Ko), auteur iky_tg, mention « Code écrit avec l'aide de Claude (Anthropic) », licence MIT, crédit Compressonator, lien `URL_GITHUB`.

Onglet À propos réordonné : icône du programme en grand (128 px), nom, « Textures de livrées… » (`A_PROPOS_PROGRAMME`), puis avatar réduit à 96 px au-dessus de « Créé par… ». README : `README.md` en anglais (affiché par GitHub) avec lien vers `README.fr.md` en français, et inversement ; tout nouveau changement de fonctionnalité doit être reporté dans les deux.

Modification du 11 décembre 2026 (reprise) : les 4 boutons lanceur / raccourci bureau de l'onglet Paramètres sont remplacés par 2 cases à cocher (cadre « Raccourcis du programme » : « Dans le menu des applications » ou « Dans le menu Démarrer » sous Windows, et « Sur le bureau »), comme dans MSFS Addon Linker. Les cases reflètent l'état réel (`lanceur_installe()` et nouvelle fonction `raccourci_bureau_present()`), resynchronisées par `maj_parametres` ; cocher crée, décocher supprime. GTK : `on_raccourci` + drapeau `self.synchro` pour ne pas relancer l'action pendant la resynchronisation ; Tk : `ttk.Checkbutton` + `BooleanVar`. Cocher « Sur le bureau » crée aussi le lanceur du menu s'il manque. Testé et validé par l'utilisateur (GTK).

Question ouverte : mises à jour des dépendances dans le temps (paquets apt suivis par les mises à jour de Mint ; Compressonator 4.6.0 et OpenEXR 2.5 figés volontairement).

## 8. Reprendre dans une nouvelle conversation
Dire : « Je reprends le projet Convert DDS (~/Projets/Convert_DDS), lis CONTEXT.md, on attaque l'action n°3 de la section 7. » Joindre `convertisseur_dds.py` et CONTEXT.md.
