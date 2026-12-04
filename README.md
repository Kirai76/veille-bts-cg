# Veille SCI à l'IS

Site de veille sur les SCI soumises à l'impôt sur les sociétés, mis à jour automatiquement toutes les heures par GitHub.

Adresse du site : https://kirai76.github.io/veille-bts-cg/

## Fichiers

- `template.html` : la page. Le texte et le design se modifient ici.
- `data/journal.json` : les « Repères » écrits à la main. Ajoute-y une entrée pour une nouvelle info importante.
- `data/news.json` : les articles collectés. Le robot le met à jour tout seul.
- `scripts/build.py` : collecte les actualités et construit le site. Les sujets suivis sont dans la liste `QUERIES`.
- `.github/workflows/update.yml` : lance la mise à jour toutes les heures.

## Si le rond devient rouge dans l'onglet Actions

Ouvre la ligne en échec. Les messages d'erreur et d'avertissement apparaissent en haut de la page, dans « Annotations ». Ils disent quoi corriger : fichier manquant, ou GitHub Pages à régler dans Settings > Pages avec Source = GitHub Actions.

## Si le site ne se met plus à jour

GitHub arrête les mises à jour planifiées d'un dépôt public après 60 jours sans activité. Ici le robot enregistre les nouveaux articles dans `data/news.json`, ce qui compte comme activité. En cas d'arrêt : onglet **Actions**, puis **Mise à jour du site**, puis **Run workflow**.
