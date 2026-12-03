# IMMO PULSE — V0.6

Outil privé d'analyse des marchés locatifs français. Profil de notation : rendement élevé avec tolérance au risque modérée.

## Démarrage local
1. Installer Docker Desktop.
2. Cloner le dépôt : `git clone https://github.com/asbai92/Immopulse.git`
3. Entrer dans le dossier : `cd Immopulse`
4. Lancer : `docker compose up --build`
5. Ouvrir http://localhost:8000.

Le port est publié sur `127.0.0.1` uniquement. La base SQLite persiste dans un volume Docker. Pour arrêter : `docker compose down`. Pour supprimer aussi les données locales : `docker compose down -v`.

## API
- `GET /api/health` — santé du service.
- `GET /api/stats` — compteurs de couverture.
- `GET /api/sources` — dernière exécution de chaque source.
- `POST /api/sync/all` — lance les synchronisations.
- `GET /api/cities?sort=gross_yield&limit=1000` — classement filtrable.
- `GET /api/cities?sort=score&limit=1000` — classement selon les scores recalculés à la lecture, sans dépendre d'une valeur persistée obsolète.
- `GET /api/cities/{code_insee}` — fiche commune et détail des familles.

## Scoring V0.6
Pondérations : rendement 35 %, demande 25 %, vacance/concurrence 20 %, économie 10 %, démographie 5 %, attractivité 5 %. Les sous-critères sont normalisés sur 100 puis agrégés. Dans la famille rentabilité, le loyer au m² n'est pas ajouté une deuxième fois au rendement brut : le modèle réserve des critères distincts à l'écart de prix par rapport au département et à la confiance de l'estimation locative. Ces deux indicateurs restent non renseignés tant que des sources vérifiables ne les alimentent pas. Les critères absents ne sont jamais transformés en zéro. Une note globale n'est affichée que si les six familles sont présentes et si la couverture pondérée atteint 70 %. Si demande < 40/100 ou vacance < 35/100, le score total est plafonné à 69/100.

Les scores sont recalculés à la lecture dans l'API, y compris pour le tri par score et le compteur de scores complets : le classement ne dépend donc pas d'un score stocké avant la dernière synchronisation. Les bornes de normalisation sont des paramètres initiaux à calibrer sur données observées et tests historiques. Les tests de connecteurs contrôlent les colonnes exactes et le traitement des valeurs LOVAC secretisées. Le score n'est pas une promesse de rendement et ne remplace pas l'analyse d'un bien.

## Connecteurs et limites

La base INSEE « Dossier complet » fournit environ 700 indicateurs communaux et supracommunaux et est désormais proposée en Parquet (environ 325 Mo) ou CSV. Elle constitue la piste privilégiée pour une ingestion statistique fiable à grande échelle. L'import INSEE actuel via Melodi reste volontairement en statut `validation_required` tant que les dimensions, périodes et variables ne sont pas validées : aucune donnée démographique n'est inventée ou attribuée par approximation.
- LOVAC : mapping vérifié sur les colonnes communales 2026 (`CODGEO_26`, `pp_vacant_26`, `pp_vacant_plus_2ans_26`, `ff_pp_total_25`). Le taux de vacance longue est calculé sur le stock privé 2025 ; les valeurs `s` restent manquantes.
- Terralyse : mapping explicite des colonnes du CSV national 2026 (loyers d'appartements 2025, prix médian 2025, rendement brut, précision et fiabilité du loyer). L'écart au prix médian départemental est calculé à partir des communes présentes dans le fichier. Source à créditer : Terralyse.
- DVF : tentative de découverte et agrégation de fichiers officiels. Les mutations multi-lots et cas particuliers exigent encore une validation métier ; les chiffres DVF restent exploratoires.
- INSEE Melodi : l'appel est effectué, mais les observations ne sont pas affectées aux communes tant que la structure de dimensions et la période ne sont pas vérifiées.

La synchronisation hebdomadaire est disponible via `SYNC_ON_START=true`. La valeur par défaut est false pour éviter de déclencher des téléchargements lourds sans action explicite.

## Tests
Depuis `backend` : `python -m unittest discover -s ../tests`.

## Sources
- INSEE Melodi : https://www.insee.fr/fr/information/1302169
- LOVAC : https://www.data.gouv.fr/datasets/logements-vacants-du-parc-prive-par-commune-departement-region-france-de-2020-a-2026
- Terralyse : https://www.data.gouv.fr/datasets/loyers-prix-et-rendement-locatif-brut-par-commune-millesime-2026
- DVF : https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres
