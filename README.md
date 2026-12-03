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
- `GET /api/cities?sort=score&limit=1000` — classement selon les scores recalculés à la lecture.
- `GET /api/cities/{code_insee}` — fiche commune et détail des familles.

## Scoring V0.6
Pondérations : rendement 35 %, demande 25 %, vacance/concurrence 20 %, économie 10 %, démographie 5 %, attractivité 5 %. Les sous-critères sont normalisés sur 100 puis agrégés. Le loyer au m² n'est pas ajouté une deuxième fois au rendement brut : les critères complémentaires portent sur l'écart de prix départemental et la fiabilité de l'estimation locative. Les critères absents ne sont jamais transformés en zéro. Une note globale n'est affichée que si les six familles sont présentes et si la couverture pondérée atteint 70 %. Si demande < 40/100 ou vacance < 35/100, le score total est plafonné à 69/100.

Les scores sont recalculés à la lecture dans l'API, y compris pour le tri par score. Les bornes de normalisation sont initiales et doivent être calibrées sur données observées. Le score n'est pas une promesse de rendement et ne remplace pas l'analyse d'un bien.

## Connecteurs et limites
- LOVAC : mapping vérifié sur les colonnes communales 2026. Le taux de vacance longue est calculé sur le stock privé 2025 ; les valeurs secretisées `s` restent manquantes.
- Terralyse : mapping explicite des colonnes du fichier national 2026 (loyers d'appartements 2025, prix médian, rendement brut, précision et fiabilité du loyer). L'écart au prix médian départemental est calculé à partir des communes présentes dans le fichier.
- DVF : agrégation par mutation (date, disposition, commune et valeur), déduplication des lignes locales à partir des identifiants de volume/plan lorsqu'ils sont présents, somme des surfaces d'appartements et médiane des prix par mutation. Les ventes atypiques et mutations mixtes exigent encore une validation métier.
- INSEE : trois appels Melodi distincts pour les millésimes 2012, 2017 et 2023 afin d'extraire la population totale et ses évolutions. Le connecteur télécharge également automatiquement la base officielle du comparateur de territoires 2026 pour enrichir les communes avec le niveau de vie médian, le taux de pauvreté, le taux de chômage si présent et la part des ménages locataires (calculée comme le complément de la part propriétaire). Cette dernière reste un indicateur de structure, pas une mesure de croissance des locataires. La série historique du tableau LOG T10 (2012/2017/2023) est identifiée comme source de référence pour ajouter le nombre de résidences principales locatives et son évolution ; son intégration au connecteur reste à faire. Les indicateurs non diffusés pour secret statistique restent manquants. Les données doivent être validées sur un premier import réel avant d'être considérées comme définitives.

## Tests
Depuis `backend` : `python -m unittest discover -s ../tests`.

## Sources
- INSEE Melodi : https://www.insee.fr/fr/information/1302169
- LOVAC : https://www.data.gouv.fr/datasets/logements-vacants-du-parc-prive-par-commune-departement-region-france-de-2020-a-2026
- Terralyse : https://www.data.gouv.fr/datasets/loyers-prix-et-rendement-locatif-brut-par-commune-millesime-2026
- DVF : https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres


### Intégration à venir — demande locative historique INSEE
La publication officielle [Logement en 2023 – Base des principaux indicateurs](https://www.insee.fr/fr/statistiques/8997194) confirme que les millésimes 2012, 2017 et 2023 sont diffusés dans la géographie au 01/01/2026. Elle fournit un classeur communal XLSX de 59 Mo et le jeu Melodi `DS_RP_LOGEMENT_PRINC`. Le classeur contient les effectifs permettant de calculer les tableaux de la fiche détaillée ; c'est la piste prioritaire pour extraire LOG T10 sans scraper les pages commune par commune. Téléchargement : https://www.insee.fr/fr/statistiques/fichier/8997194/base_cc_logement_2023_xlsx.zip. La structure exacte des colonnes et le mapping des modalités locataire/propriétaire restent à vérifier avant toute intégration automatique. Voir aussi la [publication communale LOG T10](https://www.insee.fr/fr/statistiques/9001791?geo=DEP-75), qui expose les effectifs locataires pour 2012, 2017 et 2023.


### Nouvelle piste d'import national à tester — base du dossier complet INSEE
La base du dossier complet INSEE 2026 constitue une seconde piste plus industrialisable que le classeur Excel : elle rassemble environ 700 indicateurs, couvre les recensements 2012, 2017 et 2023 en géographie communale au 01/01/2026, et est diffusée en Parquet (307 Mo) ou CSV (659 Mo). L'INSEE recommande le Parquet pour éviter le CSV décompressé de 7 Go. La structure publiée expose notamment `GEO`, `GEO_OBJECT`, `TIME_PERIOD`, `ID_TAB`, `TAB_MEASURE`, `TAB_MEASURE_LABEL` et `OBS_VALUE`. Cette base est donc à examiner en priorité pour retrouver les mesures correspondant à LOG T10 et leur identifiant exact. Attention : l'existence des indicateurs de logement dans la base ne prouve pas encore que les effectifs locataires du tableau LOG T10 y sont présents sous une forme exploitable. Aucun mapping ni import n'est activé tant que l'identifiant de tableau, les libellés de mesure et les valeurs ne sont pas validés sur plusieurs communes.
Source officielle : https://www.insee.fr/fr/statistiques/5359146 — archive Parquet : https://www.insee.fr/fr/statistiques/fichier/5359146/dossier_complet.parquet.

### Requête cible dans la base du dossier complet INSEE
Le guide officiel de la base du dossier complet confirme que le format Parquet contient les champs `GEO_OBJECT`, `GEO`, `TIME_PERIOD`, `ID_TAB`, `TAB_MEASURE`, `TAB_MEASURE_LABEL`, `OBS_VALUE`, `UNIT_MEASURE` et `UNIT_MULT`. Il indique explicitement que l'on peut filtrer un tableau par son identifiant `ID_TAB`, puis lire ses mesures par période. La piste d'extraction à tester est donc `GEO_OBJECT='COM'`, `ID_TAB='LOG_T10'`, périodes 2012/2017/2023, puis identification de la seule mesure correspondant au nombre de locataires (sans confondre effectif et pourcentage, ni inclure une seconde fois la ligne « dont HLM »). Le guide confirme la structure technique, mais le contenu réel de la tranche LOG_T10 et ses codes de mesure restent à inspecter avant d'activer le connecteur. La base Parquet complète fait 307 Mo ; le guide recommande ce format plutôt que le CSV décompressé de 7 Go.
Guide officiel : https://www.insee.fr/fr/statistiques/fichier/5359146/guide_base_dossier_complet_comparateur.pdf.

### Précision technique sur LOG T10
Le jeu Melodi `DS_RP_LOGEMENT_PRINC` ne doit pas être utilisé comme substitut direct de LOG T10 : sa dimension `OCS` distingue notamment les résidences principales (`DW_MAIN`), secondaires et vacantes, mais ne code pas à elle seule le statut propriétaire/locataire. Le dictionnaire INSEE donne les modalités historiques de statut d'occupation (locataire vide, HLM et meublé), mais le tableau LOG T10 agrège les locataires en une ligne. Le connecteur ne doit donc pas déduire la croissance locative à partir du seul stock de résidences principales. La source prioritaire reste le classeur communal officiel qui contient les effectifs nécessaires aux tableaux de la fiche synthétique ; le mapping des colonnes et la règle d'agrégation doivent être testés sur plusieurs communes avant activation.
