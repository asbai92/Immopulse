# IMMO PULSE V0.4 — ingestion multi-sources

## Lancement
Installer Docker Desktop, décompresser, ouvrir un terminal dans le dossier, lancer :
`docker compose up --build`
Puis ouvrir `http://localhost:8000` et cliquer sur **Synchroniser les sources**.

Le backend est local et écoute uniquement sur 127.0.0.1. SQLite est conservée dans un volume Docker.

## Connecteurs
- LOVAC : API tabulaire data.gouv.fr.
- Terralyse : découverte de la ressource dans les métadonnées data.gouv.fr, téléchargement côté serveur et parsing.
- DVF : découverte du millésime récent dans les métadonnées officielles, téléchargement automatique de l'archive et agrégation communale des prix d'appartements et volumes de ventes.
- INSEE : appel à l'API Melodi. La réponse est enregistrée comme état de validation, sans affecter de chiffres aux communes tant que la structure de dimensions et le millésime ne sont pas contrôlés.

## Pourquoi DVF n'est pas une API ?
L'État diffuse les fichiers DVF officiels semestriellement. Le serveur les récupère automatiquement. On ne dépend donc pas d'une API tierce non officielle. Les données transactionnelles sont agrégées à la commune ; aucune ligne de vente ou information permettant de retrouver un particulier n'est affichée.

## Endpoints
- GET `/api/health`
- GET `/api/sources`
- GET `/api/stats`
- GET `/api/cities?sort=gross_yield&limit=1000`
- POST `/api/sync/lovac`
- POST `/api/sync/terralyse`
- POST `/api/sync/dvf`
- POST `/api/sync/insee`
- POST `/api/sync/all`

## Limites de cette version
- Le schéma exact de Melodi doit être validé avant d'intégrer population, ménages, emploi et chômage.
- Le mapping Terralyse est prudent mais doit être contrôlé sur les en-têtes du fichier réel.
- L'agrégation DVF est une première estimation du prix médian des appartements par commune. Elle devra être affinée : mutations multi-lots, dépendances, ventes atypiques, seuils d'échantillon et territoires non couverts.
- La vacance LOVAC n'est pas assimilable à la vacance locative instantanée des annonces.
- Pas encore de score global sur 100 : on refuse de calculer une note complète sur deux ou trois familles seulement.
- Pas encore de système de comptes, d'hébergement public ou de sauvegarde distante.

## Sources
- INSEE Melodi : https://www.insee.fr/fr/information/1302169?question=comment-utiliser-l-api-melodi
- Base dossier complet INSEE : https://www.insee.fr/fr/statistiques/5359146
- LOVAC : https://www.data.gouv.fr/datasets/logements-vacants-du-parc-prive-par-commune-departement-region-france-de-2020-a-2026
- Terralyse : https://www.data.gouv.fr/datasets/loyers-prix-et-rendement-locatif-brut-par-commune-millesime-2026
- DVF : https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres
- DVF+ open-data : https://www.data.gouv.fr/datasets/dvf-open-data
