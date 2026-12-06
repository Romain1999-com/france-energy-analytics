
from getpass import getpass
import mysql.connector

DATABASE = "france_energy_analytics"
ACCOUNT = "tableau_reader"
HOST = "localhost"

admin_password = getpass("Mot de passe MySQL root : ")
reader_password = getpass("Nouveau mot de passe Tableau : ")
confirmation = getpass("Confirmer le mot de passe Tableau : ")

if reader_password != confirmation:
    raise RuntimeError("Les mots de passe sont differents.")

if len(reader_password) < 16:
    raise RuntimeError("Utiliser au moins 16 caracteres.")

sql = mysql.connector.connect(
    host="127.0.0.1",
    port=3306,
    user="root",
    password=admin_password,
    charset="utf8mb4"
)

cursor = sql.cursor()

try:
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM mysql.user
        WHERE User = %s AND Host = %s
        """,
        (ACCOUNT, HOST)
    )

    if cursor.fetchone()[0] != 0:
        raise RuntimeError(
            "Le compte existe deja. Aucune modification effectuee."
        )

    cursor.execute(
        """
        CREATE USER 'tableau_reader'@'localhost'
        IDENTIFIED BY %s
        """,
        (reader_password,)
    )

    print("[OK] Compte Tableau cree")

    cursor.execute("""
        GRANT SELECT, SHOW VIEW
        ON france_energy_analytics.*
        TO 'tableau_reader'@'localhost'
    """)

    print("[OK] Droits de lecture attribues")

    cursor.execute("""
        SHOW GRANTS FOR 'tableau_reader'@'localhost'
    """)

    print("\n=== DROITS ATTRIBUES ===")

    for row in cursor.fetchall():
        print(row[0])

finally:
    cursor.close()
    sql.close()

# Test avec le nouveau compte.

reader = mysql.connector.connect(
    host="127.0.0.1",
    port=3306,
    user=ACCOUNT,
    password=reader_password,
    database=DATABASE,
    charset="utf8mb4"
)

cursor = reader.cursor()

try:
    cursor.execute("SHOW FULL TABLES")
    objects = cursor.fetchall()

    tables = sum(
        row[1] == "BASE TABLE" for row in objects
    )

    views = sum(
        row[1] == "VIEW" for row in objects
    )

    print("\n=== VERIFICATION DES OBJETS ===")
    print("Tables accessibles :", tables)
    print("Vues accessibles :", views)

    assert tables == 10
    assert views == 4

    cursor.execute("""
        SELECT COUNT(*)
        FROM fait_energie_nationale
    """)

    national = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM fait_energie_regionale
    """)

    regional = cursor.fetchone()[0]

    assert national == 87648
    assert regional == 1051776

    print("[OK] Fait national :", national)
    print("[OK] Fait regional :", regional)
    print("[OK] Aucune donnee analytique modifiee")

finally:
    cursor.close()
    reader.close()

print("\nSTATUT : COMPTE_TABLEAU_LECTURE_SEULE_VALIDE")
