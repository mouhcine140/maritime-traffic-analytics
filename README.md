# Maritime Traffic Analytics

## Présentation

J'ai réalisé ce projet pour traiter et analyser des données de trafic maritime à partir des positions AIS des navires. Mon objectif était de mettre en place un pipeline de données, depuis la récupération des fichiers jusqu'à la consultation des statistiques via une API REST.

J'utilise les données AIS de 2025 disponibles sur la plateforme MarineCadastre (NOAA).

## Fonctionnement

J'ai organisé le projet en quatre étapes :

1. Téléchargement des fichiers AIS.
2. Nettoyage des données et suppression des doublons.
3. Calcul des statistiques par navire et par journée (distance parcourue, temps en mouvement, à quai ou au mouillage).
4. Stockage des données dans PostgreSQL et consultation des résultats via FastAPI.

J'ai également utilisé Nginx comme point d'accès à l'API et Docker Compose pour lancer les différents services. L'API utilise un compte PostgreSQL en lecture seule.

## Technologies utilisées

- Python 3.11 et Polars
- PostgreSQL 16
- FastAPI et Nginx
- Docker et Docker Compose
- GitHub Actions

## Lancer le projet

Il faut avoir Docker et Docker Compose installés, ainsi qu'une connexion Internet pour télécharger les données.

Depuis la racine du projet, je lance :

```bash
docker compose up -d --build
```

Par défaut, le pipeline traite les données du 8 janvier 2025. L'API devient disponible une fois le traitement terminé.

Pour traiter plusieurs journées, par exemple du 8 au 10 janvier 2025 :

```bash
AIS_START_DATE=2025-01-08 AIS_END_DATE=2025-01-10 docker compose up -d --build
```

Les dates sont inclusives et doivent appartenir à l'année 2025. Les données sont conservées dans des volumes Docker.

## Utilisation de l'API

La documentation Swagger est accessible à l'adresse : http://localhost:8080/api/docs

| Endpoint (GET) | Description |
|---|---|
| `/api/health` | État de l'API et de la base |
| `/api/datasets` | Journées disponibles |
| `/api/stats/summary` | Statistiques générales |
| `/api/stats/quality` | Qualité des données |
| `/api/stats/top-distance` | Top 5 des navires par distance |
| `/api/vessels` | Liste des navires |
| `/api/vessels/{mmsi}` | Statistiques d'un navire |
| `/api/vessels/{mmsi}/positions` | Positions d'un navire |

Sans filtre de date, les statistiques concernent la dernière journée chargée. Pour consulter plusieurs journées :

```bash
curl "http://localhost:8080/api/stats/summary?start_date=2025-01-08&end_date=2025-01-10"
```

## Résultats et tests

J'ai testé le projet sur les données du 8 au 10 janvier 2025. Voici les principaux résultats obtenus :

| Indicateur | Résultat |
|---|---:|
| Positions AIS valides | 18 688 812 |
| Navires uniques | 20 102 |
| Doublons supprimés | 4 917 |
| Taux de lignes valides | 99,97 % |
| Distance cumulée calculée | 745 751,06 NM |

J'ai également validé 28 tests automatisés et les 8 endpoints de l'API en local.

Une partie des durées reste classée comme inconnue. Les intervalles trop longs et les segments jugés incohérents sont filtrés lors du calcul des statistiques.

## Remarques

Le projet utilise une configuration de développement local. La version 1.1 modifie le schéma de la base : si une base de la version 1.0 existe déjà, il faut prévoir une migration ou utiliser un nouveau volume, sans supprimer les anciennes données.

## Bonus : Dashboard interactif

J'ai ajouté un dashboard avec Streamlit pour faciliter
la consultation des résultats du pipeline.

Il permet de sélectionner une période, de consulter les
statistiques maritimes et de visualiser les positions GPS
des navires sur une carte.

Le dashboard utilise l'API REST existante.

Pour lancer le projet avec le dashboard :

    docker compose --profile dashboard up -d --build

Le dashboard est accessible sur http://localhost:8501.
