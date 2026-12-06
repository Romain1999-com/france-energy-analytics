import csv
import json
import hashlib
import time
from pathlib import Path
from datetime import datetime
from collections import Counter
from getpass import getpass

import mysql.connector

debut = time.perf_counter()

racine = Path(r"C:\France_Energy_Analytics")
modele = racine / "modele_physique_sql"
fichier_ddl = modele / "creation_data_warehouse.sql"

base = "france_energy_analytics"

sha_attendu = (
    "caca4ab017557bff78212df963e3d001"
    "c75f5fc53478eb3fc6e6006920e158cf"
)

print("=" * 70)
print("13.3.6.4 - CREATION DU DATA WAREHOUSE MYSQL")
print("=" * 70)

# Verification des fichiers

assert fichier_ddl.is_file()

sha_observe = hashlib.sha256(
    fichier_ddl.read_bytes()
).hexdigest()

assert sha_observe == sha_attendu, (
    "Empreinte SHA256 du DDL non conforme"
)

print("[OK] Empreinte SHA256 du DDL")

with (modele / "referentiel_sql_definitif.csv").open(
    encoding="utf-8-sig",
    newline=""
) as f:
    referentiel = list(
        csv.DictReader(f, delimiter=";")
    )

assert len(referentiel) == 193

tables_attendues = Counter(
    ligne["table_sql"]
    for ligne in referentiel
)

assert len(tables_attendues) == 10

vues_attendues = {
    "v_energie_nationale_principal",
    "v_energie_nationale_strict",
    "v_energie_regionale_principal",
    "v_energie_regionale_strict"
}

print("[OK] Referentiel SQL definitif")

# Lecture du DDL genere

contenu = fichier_ddl.read_text(
    encoding="utf-8-sig"
)

contenu = "\n".join(
    ligne for ligne in contenu.splitlines()
    if not ligne.strip().startswith("--")
)

instructions = [
    instruction.strip()
    for instruction in contenu.split(";")
    if instruction.strip()
]

assert len(instructions) == 18

print("[OK] Instructions SQL :", len(instructions))

# Authentification

utilisateur = input(
    "\nUtilisateur MySQL [root] : "
).strip() or "root"

mot_de_passe = getpass("Mot de passe MySQL : ")

connexion = None
curseur = None
creation_commencee = False

journal = {
    "base": base,
    "sha256_ddl": sha_observe,
    "instructions_executees": [],
    "controles": {},
    "statut": "EN_COURS"
}

dossier_journal = racine / (
    "creation_mysql_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

dossier_journal.mkdir(exist_ok=False)

try:

    connexion = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user=utilisateur,
        password=mot_de_passe,
        connection_timeout=10,
        use_pure=True,
        charset="utf8mb4",
        autocommit=False
    )

    curseur = connexion.cursor()

    print("\n[OK] Connexion MySQL")

    # Protection des bases existantes

    curseur.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.SCHEMATA
        WHERE SCHEMA_NAME = %s
        """,
        (base,)
    )

    if curseur.fetchone()[0] != 0:
        raise RuntimeError(
            "La base cible existe deja. "
            "Aucune creation ni suppression autorisee."
        )

    print("[OK] Base cible absente")

    # Execution du DDL

    print("\nCREATION DU DATA WAREHOUSE")

    creation_commencee = True

    for numero, instruction in enumerate(
        instructions, start=1
    ):

        curseur.execute(instruction)

        resume = " ".join(
            instruction.split()
        )[:110]

        journal["instructions_executees"].append({
            "numero": numero,
            "instruction": resume,
            "statut": "OK"
        })

        print(f"[OK] {numero:02d} - {resume}")

    connexion.commit()

    # Controle des tables et des vues

    print("\nCONTROLE DE LA STRUCTURE")

    curseur.execute(
        """
        SELECT TABLE_NAME, TABLE_TYPE
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = %s
        """,
        (base,)
    )

    objets = curseur.fetchall()

    tables_observees = {
        nom for nom, nature in objets
        if nature == "BASE TABLE"
    }

    vues_observees = {
        nom for nom, nature in objets
        if nature == "VIEW"
    }

    assert tables_observees == set(tables_attendues)
    assert vues_observees == vues_attendues

    print("[OK] Tables : 10/10")
    print("[OK] Vues : 4/4")

    # Controle des colonnes

    curseur.execute(
        """
        SELECT TABLE_NAME, COUNT(*)
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = %s
        GROUP BY TABLE_NAME
        """,
        (base,)
    )

    colonnes = {
        nom: nombre
        for nom, nombre in curseur.fetchall()
        if nom in tables_observees
    }

    assert colonnes == dict(tables_attendues)

    for table, nombre in sorted(colonnes.items()):
        print(f"[OK] {table} : {nombre} colonnes")

    assert sum(colonnes.values()) == 193

    # Controle des contraintes

    curseur.execute(
        """
        SELECT CONSTRAINT_TYPE, COUNT(*)
        FROM information_schema.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = %s
        GROUP BY CONSTRAINT_TYPE
        """,
        (base,)
    )

    contraintes = dict(curseur.fetchall())

    assert contraintes.get("PRIMARY KEY", 0) == 10
    assert contraintes.get("FOREIGN KEY", 0) == 8

    print("[OK] Cles primaires : 10/10")
    print("[OK] Cles etrangeres : 8/8")

    # Controle des moteurs

    curseur.execute(
        """
        SELECT TABLE_NAME, ENGINE
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = %s
          AND TABLE_TYPE = 'BASE TABLE'
        """,
        (base,)
    )

    moteurs = dict(curseur.fetchall())

    assert all(
        moteur == "InnoDB"
        for moteur in moteurs.values()
    )

    print("[OK] Moteur InnoDB : 10/10")

    # Controle de la collation

    curseur.execute(
        """
        SELECT DEFAULT_COLLATION_NAME
        FROM information_schema.SCHEMATA
        WHERE SCHEMA_NAME = %s
        """,
        (base,)
    )

    collation = curseur.fetchone()[0]

    assert collation == "utf8mb4_0900_bin"

    print("[OK] Collation :", collation)

    # Controle des index

    curseur.execute(
        """
        SELECT TABLE_NAME, INDEX_NAME,
               NON_UNIQUE, SEQ_IN_INDEX, COLUMN_NAME
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = %s
        ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
        """,
        (base,)
    )

    index = curseur.fetchall()

    index_observes = {
        (ligne[0], ligne[1])
        for ligne in index
    }

    index_attendus = {
        ("dim_calendrier", "ix_cal_date"),
        ("dim_mode", "uq_mode"),
        ("indicateurs_annuels", "uq_indicateur_metier"),
        ("fait_energie_nationale", "ix_nat_date"),
        ("fait_energie_nationale", "ix_nat_mode_annee"),
        ("fait_energie_regionale", "ix_reg_date"),
        (
            "fait_energie_regionale",
            "ix_reg_mode_region_annee"
        )
    }

    assert index_attendus.issubset(index_observes)

    print("[OK] Index explicites : 7/7")
    print("Index totaux :", len(index_observes))

    # Controle des effectifs initiaux

    print("\nCONTROLE DES EFFECTIFS INITIAUX")

    effectifs = {}

    for table in sorted(tables_observees):

        curseur.execute(
            f"SELECT COUNT(*) FROM `{base}`.`{table}`"
        )

        nombre = curseur.fetchone()[0]

        attendu = 2 if table == "dim_mode" else 0

        assert nombre == attendu, (
            table, nombre, attendu
        )

        effectifs[table] = nombre

        print(f"[OK] {table} : {nombre} lignes")

    curseur.execute(
        """
        SELECT id_mode, mode
        FROM dim_mode
        ORDER BY id_mode
        """
    )

    modes = curseur.fetchall()

    assert modes == [
        (1, "principal"),
        (2, "strict")
    ]

    print("[OK] Modes principal et strict")

    # Controle des vues

    for vue in sorted(vues_observees):

        curseur.execute(
            f"SELECT COUNT(*) FROM `{base}`.`{vue}`"
        )

        assert curseur.fetchone()[0] == 0

        print(f"[OK] Vue accessible : {vue}")

    journal["controles"] = {
        "tables": len(tables_observees),
        "colonnes": sum(colonnes.values()),
        "cles_primaires": 10,
        "cles_etrangeres": 8,
        "vues": len(vues_observees),
        "index_totaux": len(index_observes),
        "lignes_initiales": sum(effectifs.values()),
        "effectifs_par_table": effectifs,
        "collation": collation,
        "moteurs": moteurs
    }

    journal["statut"] = (
        "DATA_WAREHOUSE_MYSQL_CREE_VALIDE"
    )

except Exception as erreur:

    if connexion is not None:
        connexion.rollback()

    journal["statut"] = "CREATION_MYSQL_NON_VALIDEE"
    journal["erreur"] = str(erreur)
    journal["creation_commencee"] = creation_commencee

    print("\n[ERREUR]", erreur)

    if creation_commencee:
        print(
            "Une creation partielle est possible."
        )
        print(
            "Ne pas relancer avant verification."
        )

    print("Aucune suppression automatique.")

finally:

    if curseur is not None:
        curseur.close()

    if connexion is not None:
        connexion.close()

    journal["duree_secondes"] = round(
        time.perf_counter() - debut, 2
    )

    fichier_journal = (
        dossier_journal / "bilan_creation_mysql.json"
    )

    with fichier_journal.open(
        "x", encoding="utf-8"
    ) as f:
        json.dump(
            journal,
            f,
            ensure_ascii=False,
            indent=2
        )

print("\n" + "=" * 70)
print("BILAN")
print("=" * 70)

for cle, valeur in journal["controles"].items():
    print(cle, ":", valeur)

print("Duree :", journal["duree_secondes"], "s")
print("Journal :", fichier_journal)
print("Modification MongoDB : NON")
print("Modification des sources : NON")
print("Transfert des documents MongoDB : NON")

print("\nSTATUT :", journal["statut"])

if journal["statut"] != "DATA_WAREHOUSE_MYSQL_CREE_VALIDE":
    raise SystemExit(1)
