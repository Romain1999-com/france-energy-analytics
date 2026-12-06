# France Energy Analytics

**Analyse énergétique, météorologique et démographique de la France métropolitaine continentale — 2021–2025**

Projet final Data Analyst — AJC Formation, 2026 — Romain Gardais.

## Objectifs

Analyser la consommation et la production électriques, les disparités territoriales, le mix énergétique et les relations avec la météo et la population. Construire une chaîne de données traçable, des tableaux de bord et des modèles statistiques.

## Architecture

```mermaid
flowchart TD
 A[RTE] --> D[Python / Google Colab]
 B[Météo-France] --> D
 C[INSEE] --> D
 D --> E[Contrôles et harmonisation horaire]
 E --> F[MongoDB]
 F --> G[ETL Python]
 G --> H[MySQL]
 H --> I[Tableau]
 E --> J[Machine Learning]
```

## Périmètre et qualité

- 12 régions et 94 départements continentaux ; 43 824 heures sur cinq années.
- Deux modes analytiques : principal et strict. Le mode strict masque les valeurs sous réserve supplémentaire.
- Quatre tables analytiques : 43 824 lignes par table nationale et 525 888 par table régionale, soit 1 139 424 lignes.
- Gestion explicite des changements d'heure, des valeurs manquantes et des réserves méthodologiques. Pas d'imputation systématique.

## Résultats techniques

| Indicateur | Résultat |
|---|---:|
| Collections MongoDB | 11 |
| Documents MongoDB | 1 183 815 |
| Tables MySQL | 10 |
| Lignes MySQL | 1 183 817 |
| Vues SQL | 4 |
| Valeurs comparées lors de la validation MongoDB/MySQL | 60 570 972 |
| Divergences constatées lors de cette validation | 0 |
| Tableaux de bord Tableau | 6 |
| Modèles de régression évalués | 5 |

## Résultats analytiques

En 2025, en mode principal, la consommation observée atteint 443,83 TWh et la production 545,79 TWh. La part renouvelable de la production est de 28,39 %. Ces agrégats portent sur les observations disponibles et ne constituent pas une extrapolation des valeurs manquantes.

## Machine Learning

Découpage chronologique : apprentissage 2021–2023, validation 2024, test 2025. Comparaison de régressions linéaire, Ridge, Random Forest, Extra Trees et HistGradientBoosting.

Le modèle HistGradientBoosting retenu obtient sur le test principal une MAE de 431,08 MW, une RMSE de 585,32 MW et un MAPE de 0,848 %. Il s'agit d'une estimation conditionnelle horaire utilisant notamment les consommations passées et la météo observée, et non d'une prévision autonome à origine fixe.

Le clustering K-means distingue deux groupes de six régions, avec une silhouette de 0,366. Cette segmentation est exploratoire et ne bénéficie pas d'une validation indépendante.

## Organisation du dépôt

| Répertoire | Contenu |
|---|---|
| 02_data_preparation | Préparation, harmonisation et contrôles |
| 03_mongodb | Intégration documentaire |
| 04_mysql | Modèle relationnel, ETL et validation |
| 05_tableau | Visualisation et contrôles des KPI |
| 06_machine_learning | Modèles, résultats et figures |
| 07_complement_p09 | Complément analytique solaire |
| 10_validation_transversale | Éléments de validation |

## Livrables volumineux

Les tables régionales, archives MongoDB et ML, classeur Tableau autonome et complément P09 sont regroupés dans la Release v1.0.0, accompagnés d'un manifeste SHA-256. Les deux CSV P09 homonymes sont distingués par leur empreinte, sans modification de leur contenu.

## Limites

Les relations statistiques ne démontrent pas de causalité. La couverture météorologique varie selon les variables ; la radiation solaire présente notamment une couverture insuffisante dans le socle initial. Le complément P09 doit être interprété selon son périmètre et ses propres contrôles. Les estimations démographiques sont annuelles. Les modèles ML ne constituent pas un service opérationnel de prévision.

## Sources et réutilisation

RTE (éCO2mix), Météo-France (données climatologiques horaires), INSEE (estimations de population). Les droits propres aux producteurs restent applicables. La vérification des licences et des attributions exactes est en cours ; aucune licence globale de redistribution n'est accordée par ce README.

Le dépôt et sa Release restent privés pendant la finalisation.
