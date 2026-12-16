# Veille SCI à l'IS

Site de veille sur les SCI soumises à l'impôt sur les sociétés. Il se met à jour tout seul toutes les 30 minutes grâce à GitHub.

## Fichiers

- `template.html` : la page (texte et design).
- `assets/` : le logo et les icônes (favicon, icône 192, icône 512, icône Apple). Pour changer de logo, remplace ces fichiers en gardant les mêmes noms.
- `scripts/build.py` : collecte les publications et construit le site. Les sources sont dans `DIRECT_FEEDS` (flux officiels) et `GNEWS_QUERIES` (recherches). Les sites retenus sont dans `OFFICIAL_DOMAINS` et `PRESS_DOMAINS`.
- `data/news.json` : les publications collectées. Le robot le met à jour tout seul.
- `.github/workflows/update.yml` : lance la mise à jour toutes les 30 minutes.

## Si le rond devient rouge dans l'onglet Actions

Ouvre la ligne en échec. Les messages d'erreur et d'avertissement apparaissent en haut de la page, dans « Annotations ».

## Logo sur Google

Google affiche l'icône d'un site à partir de la page d'accueil de son **nom de domaine**, pas d'un sous-dossier. Avec une adresse en `kirai76.github.io/veille-bts-cg/`, Google cherche l'icône sur `kirai76.github.io`, où il n'y en a pas. Pour que le logo puisse apparaître, renomme le dépôt en `kirai76.github.io` (Settings, puis General, puis Repository name). Le site sera alors à `https://kirai76.github.io/`. L'adresse du site dans les fichiers se règle toute seule.

Ensuite, dans Google Search Console, demande l'indexation de la page d'accueil. L'icône apparaît après le prochain passage de Google, de quelques jours à plusieurs semaines.

## Nouveautés de la version 4

- **À la une** : un carrousel de 6 diapositives (3 sur les SCI à l'IS, 3 sur la comptabilité), qui défile lentement ou à la main (boutons, points, glissement au doigt, flèches du clavier, bouton Pause).
- **Toutes les actualités** : 10 publications par page, avec pagination.
- **Échéances** : saisis la date de clôture de ton exercice, les dates se recalculent (mémorisée dans ton navigateur).
- **Territoire** : choix Tout / Métropole / DOM-TOM. Les publications sont classées « outre-mer » d'après leurs mots-clés (Guadeloupe, Martinique, La Réunion, outre-mer, etc.), leur site (outre-mer.gouv.fr, presse locale) ou les recherches outre-mer ajoutées dans `scripts/build.py`.

Version 5 : le carrousel ne garde que les sujets SCI (IS ou IR) et comptabilité des SCI, avec des illustrations dessinées pour le site (immeubles, maison, graphique, vagues pour l'outre-mer). De nouvelles recherches sur la SCI à l'IR et les revenus fonciers ont été ajoutées.
