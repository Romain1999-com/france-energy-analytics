# France Energy Analytics

## Machine Learning

Periode etudiee : 2021-2025.

### Apprentissage supervise

Objectif : estimation conditionnelle de la consommation
electrique nationale a granularite horaire.

- Entrainement : 2021-2023.
- Validation : 2024.
- Test final : 2025.
- Variables explicatives : 33.
- Modeles supervises compares : 5.
- Modele retenu : ML05_HistGradientBoosting.
- Critere de selection : MAE sur la validation.

Le modele exploite notamment la consommation passee,
les variables calendaires et la meteorologie observee.

Il ne constitue pas une prevision operationnelle autonome
a J-1. Les references RTE doivent etre comparees en tenant
compte des differences d'information disponible.

Aucune optimisation supplementaire sur le test final.

### Apprentissage non supervise

- Algorithme : K-Means.
- Regions : 12.
- Variables : 8.
- Normalisation : StandardScaler.
- Nombre de clusters : 2.
- Score de silhouette : 0.366227.
- Variance PCA cumulee :
  73.8885 %.
- Concordance principal/strict : 12/12 regions.

Cluster 1 : production deficitaire et mix diversifie.
Cluster 2 : production excedentaire et dominante nucleaire.

Les appellations sont descriptives et interpretatives.

### Reserves methodologiques

- Classification exploratoire sur douze regions.
- Separation moderee des clusters.
- Dependances entre les parts de production.
- Absence d'imputation des donnees manquantes.
- Absence d'extrapolation des heures absentes.
- Les modes principal et strict ne constituent pas
  des echantillons independants.
- L'importance des variables ne demontre pas
  une relation causale.
- Les jours feries constituent une piste d'amelioration
  pour une future version du modele supervise.
- Les modeles Joblib doivent etre charges uniquement
  depuis une source de confiance et avec un environnement
  logiciel compatible.

### Repertoires

- data : jeux de donnees specialises.
- models : modeles sauvegardes.
- results : resultats analytiques.
- figures : visualisations.
- metadata : configurations et manifestes.
- logs : controles et bilans.
- livraison_finale : documents de consolidation.

### Reproductibilite

Les configurations, les empreintes SHA256 et les bilans
des traitements sont conserves avec les livrables.

Les fichiers sources n'ont pas ete modifies lors
de la consolidation finale.
