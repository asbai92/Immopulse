# IMMO PULSE — V0.7

Outil privé d'analyse des marchés locatifs français. Profil de notation : rendement élevé avec tolérance au risque modérée.

## Démarrage local
1. Installer Docker Desktop.
2. Cloner le dépôt : `git clone https://github.com/asbai92/Immopulse.git`
3. Entrer dans le dossier : `cd Immopulse`
4. Lancer : `docker compose up --build`
5. Ouvrir http://localhost:8000.

Le port est publié sur `127.0.0.1` uniquement. La base SQLite persiste dans un volume Docker. Les imports de données sont automatiques ; aucun CSV ne doit être téléchargé manuellement. Pour arrêter : `docker compose down`. Pour supprimer aussi les données locales : `docker compose down -v`.

## API
- `GET /api/health` — santé du service et nombre de communes.
- `GET /api/stats` — compteurs de couverture et scores complets.
- `GET /api/quality` — couverture par source et par indicateur, contrôle des codes INSEE et répartition de la qualité.
- `GET /api/sources` — dernière exécution de chaque source.
- `POST /api/sync/all` — lance les synchronisations.
- `POST /api/sync/{source}` — lance LOVAC, TERRALYSE, DVF ou INSEE.
- `GET /api/cities?sort=gross_yield&limit=1000` — classement filtrable.
- `GET /api/cities?sort=score&limit=1000` — classement selon les scores recalculés à la lecture.
- `GET /api/cities/{code_insee}` — fiche commune et détail des familles.

## Scoring V0.7
Pondérations : rendement 35 %, demande 25 %, vacance/concurrence 20 %, économie 10 %, démographie 5 %, attractivité 5 %. Les sous-critères sont normalisés sur 100 puis agrégés. Le loyer au m² n'est pas ajouté une deuxième fois au rendement brut : les critères complémentaires portent sur l'écart de prix départemental et la fiabilité de l'estimation locative. Les critères absents ne sont jamais transformés en zéro. Une note globale n'est affichée que si les six familles sont présentes et si la couverture pondérée atteint 70 %. Si demande < 40/100 ou vacance < 35/100, le score total est plafonné à 69/100.

Les scores sont recalculés à la lecture dans l'API, y compris pour le tri par score. Les bornes de normalisation sont initiales et doivent être calibrées sur des données observées. Le score n'est pas une promesse de rendement et ne remplace pas l'analyse d'un bien.

## Connecteurs et contrôles de fiabilité
- **LOVAC** : extraction paginée via l'API tabulaire, contrôle du nombre total annoncé par `meta.total`, suivi du lien `next`, détection des boucles et rejet des extractions tronquées. Les taux de vacance 2025 utilisent un numérateur et un stock du même millésime ; les valeurs secretisées restent manquantes. La tendance 2020–2025 est affichée à titre indicatif, mais exclue du score en raison des ruptures méthodologiques.
- **Terralyse** : téléchargement automatique du jeu national 2026 ; mapping explicite des loyers d'appartements 2025, prix, rendement brut, précision et fiabilité du loyer. L'écart au prix médian départemental est calculé uniquement sur les communes présentes dans le fichier.
- **DVF** : téléchargement automatique de l'archive récente ; agrégation par mutation, déduplication des lignes locales et médiane des prix au m² par commune. Les lignes mal formées provoquent une erreur plutôt qu'une suppression silencieuse. Les communes sans transaction exploitable n'héritent pas d'une ancienne statistique.
- **INSEE population** : trois appels Melodi distincts (2012, 2017, 2023), contrôle du nombre d'observations annoncé, et prise en charge des codes corses 2A/2B.
- **INSEE comparateur** : téléchargement et lecture automatiques de l'archive officielle pour les revenus, la pauvreté, le chômage si disponible et la part des ménages locataires.
- **INSEE logement** : téléchargement automatique et mise en cache du Parquet officiel ; extraction des effectifs locataires LOG T10 et des résidences principales LOG T2 pour 2012, 2017 et 2023. Les valeurs confidentielles ou absentes restent manquantes.

Chaque synchronisation remplace le snapshot de sa source afin de retirer les anciennes valeurs devenues indisponibles. Une extraction vide ou anormalement réduite est rejetée avant remplacement. Les synchronisations sont indépendantes : l'échec d'une source ne doit pas effacer les données des autres.

## Contrôle des imports

Un audit national en lecture seule peut être lancé depuis GitHub Actions : onglet **Actions** → **IMMO PULSE national data audit** → **Run workflow**, puis choisir LOVAC, Terralyse, DVF, INSEE ou toutes les sources. Il télécharge et normalise les données sans modifier la base de l'application, contrôle les volumes minimaux et produit un rapport JSON téléchargeable (conservation 30 jours). Le contrôle INSEE logement inclut le téléchargement du Parquet officiel et peut donc être long ; il n'est exécuté que si INSEE ou toutes les sources sont sélectionnées. Le workflow manuel doit être présent sur la branche par défaut pour que le bouton apparaisse.
Le tableau de bord affiche désormais, pour chaque source, le nombre de communes couvertes et le taux de couverture dans la base. Il expose également le nombre de codes INSEE valides et les codes à vérifier. L'endpoint `/api/quality` fournit le détail des effectifs par indicateur pour auditer les premiers imports nationaux.

## Tests
Depuis `backend` : `python -m unittest discover -s ../tests -v`.

GitHub Actions exécute les tests Python, vérifie la syntaxe JavaScript du tableau de bord et construit l'image Docker à chaque modification de la branche principale.

## Sources officielles
- INSEE Melodi : https://www.insee.fr/fr/information/1302169
- INSEE Code officiel géographique : https://www.insee.fr/fr/information/2560452
- INSEE dossier complet Parquet : https://www.insee.fr/fr/statistiques/5359146
- LOVAC : https://www.data.gouv.fr/datasets/logements-vacants-du-parc-prive-par-commune-departement-region-france-de-2020-a-2026
- Terralyse : https://www.data.gouv.fr/datasets/loyers-prix-et-rendement-locatif-brut-par-commune-millesime-2026
- DVF : https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres
- API tabulaire data.gouv.fr : https://www.data.gouv.fr/dataservices/api-tabulaire-data-gouv-fr-beta
