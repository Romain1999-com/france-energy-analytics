import mysql.connector
from getpass import getpass

print("=" * 65)
print("13.2.2 - VALIDATION CONNEXION PYTHON / MYSQL")
print("=" * 65)

print("Connecteur :", mysql.connector.__version__)

utilisateur = input("Utilisateur MySQL [root] : ").strip() or "root"
mot_de_passe = getpass("Mot de passe MySQL : ")

connexion = None
curseur = None

try:
    connexion = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user=utilisateur,
        password=mot_de_passe,
        connection_timeout=10,
        use_pure=True
    )

    print("\n[OK] Connexion MySQL")

    curseur = connexion.cursor()

    requetes = {
        "Version MySQL": "SELECT VERSION()",
        "Utilisateur authentifie": "SELECT CURRENT_USER()",
        "Encodage serveur": "SELECT @@character_set_server",
        "Collation serveur": "SELECT @@collation_server",
        "Moteur par defaut": "SELECT @@default_storage_engine",
        "Taille maximale paquet": "SELECT @@max_allowed_packet",
        "Fuseau horaire serveur": "SELECT @@global.time_zone",
        "Fuseau horaire session": "SELECT @@session.time_zone",
        "Mode SQL": "SELECT @@sql_mode",
        "Buffer InnoDB": "SELECT @@innodb_buffer_pool_size",
        "Casse des noms de tables": "SELECT @@lower_case_table_names"
    }

    print("\nPARAMETRES MYSQL")

    for nom, requete in requetes.items():
        curseur.execute(requete)
        valeur = curseur.fetchone()[0]
        print(f"[OK] {nom} : {valeur}")

    print("\nBASES EXISTANTES")

    curseur.execute("SHOW DATABASES")
    bases = [ligne[0] for ligne in curseur.fetchall()]

    for base in bases:
        print(" -", base)

    print("\nCONTROLE DE LA BASE CIBLE")

    cible = "france_energy_analytics"

    if cible in bases:
        print("Base cible deja presente et visible.")
        print("Aucune modification effectuee.")
    else:
        print("Base cible non visible dans MySQL.")

    print("\nModification des bases : NON")
    print("Creation de tables : NON")
    print("Insertion de donnees : NON")

    print("\nSTATUT : CONNEXION_PYTHON_MYSQL_VALIDEE")

except mysql.connector.Error as erreur:
    print("\n[ERREUR]", erreur)
    print("STATUT : CONNEXION_MYSQL_NON_VALIDEE")
    raise SystemExit(1)

finally:
    if curseur is not None:
        curseur.close()

    if connexion is not None:
        connexion.close()
