# Reproductibilité

1. Récupérer les sources référencées dans 01_sources et conserver leurs versions et empreintes.
2. Adapter les chemins locaux des scripts et notebooks de 02_data_preparation. Exécuter les préparations DS01 à DS04 puis l'harmonisation et ses contrôles.
3. Importer les onze collections avec les scripts de 03_mongodb et l'archive transfert_mongodb.zip.
4. Créer le schéma MySQL et exécuter l'ETL de 04_mysql ; utiliser des identifiants locaux, jamais des secrets inscrits dans le code.
5. Ouvrir le classeur TWBX autonome fourni dans la Release ; consulter les contrôles de 05_tableau.
6. Reproduire les analyses de 06_machine_learning avec le découpage chronologique documenté. Ne charger les fichiers joblib que depuis une source de confiance et dans un environnement compatible.
7. Consulter séparément les traitements et réserves du complément P09.

Environnements utilisés : Python/Google Colab, MongoDB, MySQL et Tableau Desktop. Les dépendances exactes doivent être reprises des journaux et notebooks ; ce guide ne prétend pas fournir un environnement verrouillé ni une exécution intégrale en une commande. Les sources évolutives peuvent différer des instantanés initiaux.
