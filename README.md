# Maritime Traffic Analytics
[![CI/CD](https://github.com/mouhcine140/maritime-traffic-analytics/actions/workflows/ci-cd.yml/badge.svg?branch=main)](https://github.com/mouhcine140/maritime-traffic-analytics/actions/workflows/ci-cd.yml)

## Présentation

J'ai réalisé ce projet pour traiter et analyser des données de trafic maritime
à partir des positions AIS des navires.

Mon objectif est de mettre en place un pipeline de données automatisé,
depuis la récupération des fichiers jusqu'à la consultation des statistiques
via une API REST et un dashboard.

Source des données : [MarineCadastre - NOAA](https://hub.marinecadastre.gov/pages/vesseltraffic), année 2025.

## Architecture

```mermaid
flowchart TD
    A[MarineCadastre - NOAA] -->|Fichiers AIS| B[Pipeline Python / Polars]
    B -->|Nettoyage et calcul des KPI| C[(PostgreSQL 16)]
    B -->|Fichiers Parquet et rapports| P[Volume Docker]
    D[FastAPI] -->|Requetes SQL en lecture seule| C
    U[Utilisateur] -->|Port 8080| G[NGINX Gateway]
    G -->|/api/| D
    G -->|/dashboard/| S[Streamlit]
    S -->|Requetes REST| G
```

Chaque composant fonctionne dans son propre conteneur.
NGINX constitue le point d'entrée unique de la solution.
La base de données, l'API et Streamlit ne sont pas directement exposés
sur la machine hôte.

## Fonctionnement

J'ai organisé le pipeline en quatre étapes :

1. Téléchargement automatique des fichiers AIS avec gestion des erreurs réseau.
2. Nettoyage, filtrage et suppression des doublons.
3. Calcul des statistiques par navire et par journée.
4. Stockage des positions et des statistiques dans PostgreSQL.

Les données intermédiaires sont conservées au format Parquet.
Une journée peut être retraitée sans créer de doublons dans la base.

## Choix techniques

| Technologie | Pourquoi ce choix ? | Alternative envisagée |
|---|---|---|
| Python | Simplicité et bibliothèques adaptées aux données | Java ou Scala, plus complexes pour cet exercice |
| Polars | Lecture lazy et traitement de volumes importants | Pandas, Spark |
| Parquet | Format compressé et adapté aux traitements analytiques | CSV, moins efficace pour les traitements répétés |
| PostgreSQL | SQL, transactions et intégrité des données | MongoDB ou data lake |
| FastAPI | API légère et documentation Swagger automatique | Flask |
| NGINX | Reverse proxy et point d'entrée unique | Traefik |
| Docker Compose | Déploiement local reproductible de plusieurs services | Kubernetes, trop complexe pour ce projet |
| GitHub Actions | Automatisation des tests et de la livraison des images | Jenkins |
| Streamlit | Interface interactive simple à développer en Python | Dash ou Grafana |

## Règles de calcul

La distance est estimée avec la formule de Haversine entre deux positions
consécutives du même navire.

J'ai retenu les seuils suivants :

- 0,5 nœud pour distinguer les faibles déplacements.
- 300 secondes comme intervalle maximal entre deux observations.
- 60 nœuds comme limite de vitesse GPS plausible.

Ces seuils sont des choix méthodologiques et pourront être ajustés
selon les besoins métier.

Le statut AIS et les vitesses permettent de distinguer les activités
à quai, en mouvement, au mouillage ou inconnues.

Je ne considère pas automatiquement un navire immobile comme étant à quai.

## Lancer le projet

Prérequis : Docker, Docker Compose et une connexion Internet.

Depuis la racine du projet :

```bash
docker compose up -d --build
```

Par défaut, le pipeline traite les données du 8 janvier 2025.

Pour traiter plusieurs journées :

```bash
AIS_START_DATE=2025-01-08 AIS_END_DATE=2025-01-10 docker compose up -d --build
```

Les dates sont inclusives et doivent appartenir à l'année 2025.
Les données sont conservées dans des volumes Docker.

L'API et le dashboard deviennent disponibles après le traitement initial.

| Interface | Adresse |
|---|---|
| Swagger | http://localhost:8080/api/docs |
| Dashboard | http://localhost:8080/dashboard/ |
| Healthcheck API | http://localhost:8080/api/health |

## Utilisation de l'API

| Endpoint (GET) | Description |
|---|---|
| `/api/health` | État de l'API et de la base |
| `/api/datasets` | Journées disponibles |
| `/api/stats/summary` | Statistiques générales |
| `/api/stats/quality` | Qualité des données |
| `/api/stats/top-distance` | Top 5 des navires par distance |
| `/api/vessels` | Liste des navires |
| `/api/vessels/{mmsi}` | Statistiques d'un navire |
| `/api/vessels/{mmsi}/positions` | Positions GPS d'un navire |

Sans filtre de date, les statistiques concernent la dernière journée chargée.

Exemple de consultation sur plusieurs journées :

```bash
curl "http://localhost:8080/api/stats/summary?start_date=2025-01-08&end_date=2025-01-10"
```

L'API utilise un compte PostgreSQL en lecture seule.

## Résultats

J'ai testé le projet sur les données du 8 au 10 janvier 2025 inclus.

| Indicateur | Résultat |
|---|---:|
| Lignes brutes | 18 693 729 |
| Positions AIS valides | 18 688 812 |
| Navires uniques | 20 102 |
| Doublons supprimés | 4 917 |
| Taux de lignes valides | 99,97 % |
| Distance cumulée calculée | 745 751,06 NM |
| Temps à quai | 80 890,04 h |
| Temps en mouvement | 96 554,94 h |
| Temps au mouillage | 16 254,55 h |
| Durées inconnues | 337 346,73 h |

Les durées correspondent à des heures cumulées pour l'ensemble des navires.

Le top 5 des navires et le nombre de points par navire sont consultables
via l'API.

## Analyse des durées inconnues

Les durées inconnues représentent environ 63,5 % des durées observées
admissibles sur la période étudiée.

J'ai réalisé une analyse complémentaire sur les trois journées en réutilisant
les règles de classification et les seuils du pipeline.

Les résultats du diagnostic correspondent exactement aux durées enregistrées
dans les statistiques journalières.

| Situation | Heures inconnues | Part |
|---|---:|---:|
| Statut absent et deux vitesses faibles | 189 134,15 | 56,07 % |
| Statut 0 et deux vitesses faibles | 96 088,71 | 28,48 % |
| Statut 12 et deux vitesses faibles | 31 901,75 | 9,46 % |

Ces trois situations représentent environ 94 % des durées inconnues.

Les deux vitesses sont inférieures ou égales à 0,5 nœud.
J'ai conservé ces durées comme inconnues car une faible vitesse ne suffit
pas à confirmer qu'un navire est à quai.

Une évolution serait d'utiliser PostGIS et les zones géographiques des quais
pour améliorer la classification.

## Bonus : Dashboard

J'ai ajouté une interface Streamlit permettant de :

- Sélectionner une période.
- Consulter les principaux indicateurs maritimes.
- Visualiser les durées d'activité.
- Consulter le top 5 des navires.
- Afficher les positions GPS sur une carte.
- Consulter les indicateurs de qualité des données.

Le dashboard utilise exclusivement l'API REST pour récupérer les données
métier et reste accessible via NGINX.

## Tests et CI/CD

J'ai mis en place un workflow GitHub Actions qui réalise :

1. L'installation des dépendances et la vérification de la syntaxe.
2. L'exécution des 28 tests automatisés.
3. La validation de Docker Compose et la construction des images.
4. Le déploiement temporaire des services dans le runner.
5. Les tests de l'API, du dashboard et des permissions PostgreSQL.
6. La publication des images sur GHCR lors des push sur main.
7. Le nettoyage de l'environnement de validation.

Les images sont identifiées par le SHA du commit.

Cette configuration assure l'intégration continue, la validation du
déploiement et la livraison continue des images. Elle ne réalise pas
de déploiement permanent sur un serveur de production.

Les services disposent de healthchecks et leurs logs sont accessibles
avec Docker Compose.

## Limites et évolutions possibles

| Limite actuelle | Évolution envisagée |
|---|---|
| Traitement journalier indépendant | Assurer la continuité des segments entre deux journées |
| Classification basée sur le statut et les vitesses | Ajouter des zones géographiques avec PostGIS |
| Distances estimées entre positions GPS | Améliorer l'estimation des trajectoires |
| Volume important sur une année complète | Partitionnement PostgreSQL ou data lake Parquet |
| Retraitement des journées déjà chargées | Suivi des fichiers traités et orchestration Prefect |
| Connexions SQL ouvertes par requête | Pool de connexions |
| Logs et healthchecks locaux | Monitoring et centralisation des logs |
| Configuration locale sans authentification API | HTTPS, authentification et gestion des secrets |
| Livraison des images Docker | Déploiement permanent automatisé |

### Impact du traitement journalier

Le pipeline ne relie pas le dernier point d'un navire au premier point
du lendemain.

J'ai mesuré l'impact de cette limitation sur les trois journées étudiées,
en conservant les mêmes critères d'admissibilité des segments :

- 16 704 segments non comptabilisés.
- 546,70 heures supplémentaires, soit 0,1029 % des durées actuelles.
- 350,66 milles nautiques supplémentaires, soit 0,047 % de la distance actuelle.

L'impact global est faible sur la période étudiée, mais devra être réévalué
sur d'autres périodes.
