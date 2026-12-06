
import csv
import json
import math
import time
import hashlib
import getpass

from pathlib import Path
from datetime import datetime, date, timezone
from collections import defaultdict
from itertools import zip_longest

import mysql.connector
from pymongo import MongoClient


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(r"C:\France_Energy_Analytics")
MODEL = ROOT / "modele_physique_sql"
DATABASE = "france_energy_analytics"

EXPECTED = {
    "dim_calendrier": 43824,
    "dim_region": 12,
    "dim_mode": 2,
    "dim_population_nationale": 5,
    "dim_population_regionale": 60,
    "dictionnaire_donnees": 222,
    "indicateurs_annuels": 260,
    "reserves_methodologiques": 8,
    "fait_energie_nationale": 87648,
    "fait_energie_regionale": 1051776
}

VIEWS = {
    "v_energie_nationale_principal": 43824,
    "v_energie_nationale_strict": 43824,
    "v_energie_regionale_principal": 525888,
    "v_energie_regionale_strict": 525888
}

KEYS = {
    "dim_calendrier": ["id_heure"],
    "dim_region": ["code_region"],
    "dim_population_nationale": ["annee"],
    "dim_population_regionale": ["code_region", "annee"],
    "dictionnaire_donnees": ["niveau", "mode", "variable"],
    "indicateurs_annuels": [
        "niveau", "mode", "indicateur", "annee", "code_region"
    ],
    "reserves_methodologiques": ["id_reserve"],
    "energie_nationale_principal": ["id_heure"],
    "energie_nationale_strict": ["id_heure"],
    "energie_regionale_principal": ["code_region", "id_heure"],
    "energie_regionale_strict": ["code_region", "id_heure"]
}

EXPECTED_SOURCE = {
    "dim_calendrier": 43824,
    "dim_region": 12,
    "dim_population_nationale": 5,
    "dim_population_regionale": 60,
    "dictionnaire_donnees": 222,
    "indicateurs_annuels": 260,
    "reserves_methodologiques": 8,
    "energie_nationale_principal": 43824,
    "energie_nationale_strict": 43824,
    "energie_regionale_principal": 525888,
    "energie_regionale_strict": 525888
}

EXPECTED_NULLS = {
    "dim_calendrier": 0,
    "dim_region": 0,
    "dim_population_nationale": 1,
    "dim_population_regionale": 0,
    "dictionnaire_donnees": 0,
    "indicateurs_annuels": 40,
    "reserves_methodologiques": 0,
    "energie_nationale_principal": 125137,
    "energie_nationale_strict": 125190,
    "energie_regionale_principal": 2422483,
    "energie_regionale_strict": 2422777
}

START = time.perf_counter()
CONTROLS = []
COMPARISONS = []

OUTPUT = ROOT / (
    "validation_finale_mysql_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

OUTPUT.mkdir(exist_ok=False)


# ============================================================
# FONCTIONS
# ============================================================

def check(label, condition):
    CONTROLS.append({
        "controle": label,
        "statut": "OK" if condition else "ECHEC"
    })

    print(f"[{'OK' if condition else 'ECHEC'}] {label}")

    if not condition:
        raise RuntimeError(label)


def read_csv(path):
    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f, delimiter=";"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quote(name):
    return "`" + name.replace("`", "``") + "`"


def scalar(cursor, sql, params=None):
    cursor.execute(sql, params or ())
    return cursor.fetchone()[0]


def normalize(value, sql_type):
    if value is None:
        return None

    sql_type = sql_type.upper()

    if sql_type.startswith("DATETIME"):
        if isinstance(value, str):
            value = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

        if value.tzinfo is not None:
            value = value.astimezone(
                timezone.utc
            ).replace(tzinfo=None)

        return value

    if sql_type == "DATE":
        if isinstance(value, datetime):
            return value.date()

        if isinstance(value, str):
            return date.fromisoformat(value)

        return value

    if sql_type.startswith(("BOOLEAN", "BOOL", "TINYINT(1)")):
        if value not in (0, 1, False, True):
            raise ValueError(f"Booleen invalide : {value}")

        return bool(value)

    if sql_type.startswith("DOUBLE"):
        return float(value)

    if sql_type.startswith(
        ("INT", "BIGINT", "SMALLINT", "TINYINT")
    ):
        return int(value)

    return value


def equal_values(a, b):
    if a is None or b is None:
        return a is None and b is None

    if isinstance(a, float) or isinstance(b, float):
        return (
            math.isfinite(a)
            and math.isfinite(b)
            and a == b
        )

    return a == b


def write_csv(path, rows):
    if not rows:
        return

    with path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0]),
            delimiter=";"
        )

        writer.writeheader()
        writer.writerows(rows)


# ============================================================
# REFERENTIELS
# ============================================================

print("=" * 70)
print("13.7 - 13.8 : VALIDATION FINALE MYSQL")
print("=" * 70)

files = [
    "mapping_mongodb_mysql.csv",
    "referentiel_sql_definitif.csv",
    "referentiel_cles_etrangeres.csv",
    "creation_data_warehouse.sql"
]

initial_hashes = {
    name: sha256(MODEL / name)
    for name in files
}

mapping = read_csv(
    MODEL / "mapping_mongodb_mysql.csv"
)

reference = read_csv(
    MODEL / "referentiel_sql_definitif.csv"
)

foreign_keys = read_csv(
    MODEL / "referentiel_cles_etrangeres.csv"
)

groups = defaultdict(list)

for row in mapping:
    groups[row["collection_source"]].append(row)

check("Correspondances MongoDB SQL : 297", len(mapping) == 297)
check("Collections du mapping : 11", set(groups) == set(KEYS))
check("Colonnes du referentiel : 193", len(reference) == 193)
check("Cles etrangeres du referentiel : 8", len(foreign_keys) == 8)


# ============================================================
# CONNEXIONS
# ============================================================

user = input("Utilisateur MySQL [root] : ").strip() or "root"
password = getpass.getpass("Mot de passe MySQL : ")

mongo = None
sql = None
cursor = None

summary = {
    "statut": "VALIDATION_MYSQL_ECHOUEE"
}

try:
    mongo = MongoClient(
        "mongodb://127.0.0.1:27017/",
        serverSelectionTimeoutMS=5000
    )

    mongo.admin.command("ping")
    db = mongo[DATABASE]

    sql = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user=user,
        password=password,
        database=DATABASE,
        autocommit=False
    )

    cursor = sql.cursor()

    cursor.execute("SET SESSION time_zone = '+00:00'")

    sql.start_transaction(
        readonly=True,
        consistent_snapshot=True,
        isolation_level="REPEATABLE READ"
    )

    check("Connexions MongoDB et MySQL", True)

    # ========================================================
    # STRUCTURE SQL
    # ========================================================

    print("\nCONTROLE DE LA STRUCTURE SQL")

    cursor.execute("""
        SELECT TABLE_NAME
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = %s
        AND TABLE_TYPE = 'BASE TABLE'
    """, (DATABASE,))

    check(
        "Tables SQL : 10",
        {r[0] for r in cursor.fetchall()} == set(EXPECTED)
    )

    check(
        "Colonnes SQL : 193",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM information_schema.COLUMNS c
            JOIN information_schema.TABLES t
              ON c.TABLE_SCHEMA = t.TABLE_SCHEMA
             AND c.TABLE_NAME = t.TABLE_NAME
            WHERE c.TABLE_SCHEMA = %s
              AND t.TABLE_TYPE = 'BASE TABLE'
        """, (DATABASE,)) == 193
    )

    check(
        "Cles primaires : 10",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM information_schema.TABLE_CONSTRAINTS
            WHERE CONSTRAINT_SCHEMA = %s
              AND CONSTRAINT_TYPE = 'PRIMARY KEY'
        """, (DATABASE,)) == 10
    )

    check(
        "Cles etrangeres : 8",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM information_schema.TABLE_CONSTRAINTS
            WHERE CONSTRAINT_SCHEMA = %s
              AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """, (DATABASE,)) == 8
    )

    check(
        "Index SQL : 21",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM (
                SELECT TABLE_NAME, INDEX_NAME
                FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = %s
                GROUP BY TABLE_NAME, INDEX_NAME
            ) AS indexes_sql
        """, (DATABASE,)) == 21
    )

    cursor.execute("""
        SELECT TABLE_NAME
        FROM information_schema.VIEWS
        WHERE TABLE_SCHEMA = %s
    """, (DATABASE,))

    check(
        "Vues SQL : 4",
        {r[0] for r in cursor.fetchall()} == set(VIEWS)
    )

    # ========================================================
    # EFFECTIFS
    # ========================================================

    print("\nCONTROLE DES EFFECTIFS")

    for table, expected in EXPECTED.items():
        count = scalar(
            cursor,
            f"SELECT COUNT(*) FROM {quote(table)}"
        )

        check(f"{table} : {count:,}", count == expected)

    for view, expected in VIEWS.items():
        count = scalar(
            cursor,
            f"SELECT COUNT(*) FROM {quote(view)}"
        )

        check(f"{view} : {count:,}", count == expected)

    check(
        "Collections MongoDB : 11",
        set(db.list_collection_names()) == set(KEYS)
    )

    for collection, expected in EXPECTED_SOURCE.items():
        count = db[collection].count_documents({})

        check(
            f"MongoDB {collection} : {count:,}",
            count == expected
        )

    # ========================================================
    # COMPARAISON EXHAUSTIVE DES VALEURS
    # ========================================================

    print("\nCOMPARAISON EXHAUSTIVE MONGODB MYSQL")

    total_cells = 0
    total_nulls = 0
    total_documents = 0

    for collection, rows in groups.items():

        table = rows[0]["table_sql"]
        mode = rows[0]["id_mode"].strip()

        bson_fields = [r["champ_bson"] for r in rows]
        sql_fields = [r["colonne_sql"] for r in rows]
        sql_types = [r["type_sql"] for r in rows]

        keys = KEYS[collection]

        key_positions = [
            bson_fields.index(k) for k in keys
        ]

        sql_keys = [
            sql_fields[i] for i in key_positions
        ]

        projection = {
            field: 1 for field in bson_fields
        }

        projection["_id"] = 0

        query = (
            "SELECT "
            + ", ".join(map(quote, sql_fields))
            + " FROM " + quote(table)
        )

        params = ()

        if mode:
            query += " WHERE id_mode = %s"
            params = (int(mode),)

        print(f"\n{collection} -> {table}")

        n = 0
        nulls = 0
        cells = 0

        def compare_document(document, sql_row):
            nonlocal_dummy = None

            if document is None or sql_row is None:
                raise RuntimeError(
                    f"Effectif divergent : {collection}"
                )

            missing = [
                field for field in bson_fields
                if field not in document
            ]

            if missing:
                raise RuntimeError(
                    f"Champs BSON absents : {missing}"
                )

            local_nulls = 0

            for field, column, typ, actual in zip(
                bson_fields,
                sql_fields,
                sql_types,
                sql_row
            ):
                expected = normalize(document[field], typ)
                actual = normalize(actual, typ)

                if not equal_values(expected, actual):
                    key = {
                        k: document[k] for k in keys
                    }

                    raise RuntimeError(
                        f"Ecart {collection} | {key} | "
                        f"{field} -> {column} | "
                        f"MongoDB={expected!r} | "
                        f"MySQL={actual!r}"
                    )

                if expected is None:
                    local_nulls += 1

            return local_nulls

        # Grandes tables : lecture progressive ordonnee.
        if collection.startswith("energie_"):

            query += " ORDER BY " + ", ".join(
                map(quote, sql_keys)
            )

            cursor.execute(query, params)

            mongo_cursor = db[collection].find(
                {},
                projection
            ).sort(
                [(k, 1) for k in keys]
            ).batch_size(2000)

            try:
                for document, sql_row in zip_longest(
                    mongo_cursor, cursor
                ):
                    nulls += compare_document(
                        document, sql_row
                    )

                    n += 1
                    cells += len(bson_fields)

                    if n % 100000 == 0:
                        print(
                            f"  {n:,}/"
                            f"{EXPECTED_SOURCE[collection]:,}"
                        )

            finally:
                mongo_cursor.close()

        # Dimensions et referentiels :
        # comparaison par cle metier, sans ordre impose.
        else:
            cursor.execute(query, params)

            sql_rows = {}

            for sql_row in cursor:
                key = tuple(
                    normalize(
                        sql_row[i],
                        sql_types[i]
                    )
                    for i in key_positions
                )

                if key in sql_rows:
                    raise RuntimeError(
                        f"Cle SQL dupliquee : {key}"
                    )

                sql_rows[key] = sql_row

            for document in db[collection].find(
                {}, projection
            ):
                key = tuple(
                    normalize(
                        document[bson_fields[i]],
                        sql_types[i]
                    )
                    for i in key_positions
                )

                if key not in sql_rows:
                    raise RuntimeError(
                        f"Cle SQL absente : {key}"
                    )

                nulls += compare_document(
                    document,
                    sql_rows.pop(key)
                )

                n += 1
                cells += len(bson_fields)

            if sql_rows:
                raise RuntimeError(
                    f"Lignes SQL supplementaires : {collection}"
                )

        check(
            f"{collection} - effectif",
            n == EXPECTED_SOURCE[collection]
        )

        check(
            f"{collection} - NULL : {nulls:,}",
            nulls == EXPECTED_NULLS[collection]
        )

        COMPARISONS.append({
            "collection": collection,
            "table": table,
            "documents": n,
            "champs": len(bson_fields),
            "valeurs_comparees": cells,
            "nulls": nulls,
            "ecarts": 0
        })

        total_cells += cells
        total_nulls += nulls
        total_documents += n

        print(
            f"[OK] {cells:,} valeurs comparees | "
            f"0 ecart"
        )

    check(
        "Documents compares : 1,183,815",
        total_documents == 1183815
    )

    check(
        "NULL conserves : 5,095,628",
        total_nulls == 5095628
    )

    # ========================================================
    # INTEGRITE REFERENTIELLE
    # ========================================================

    print("\nINTEGRITE REFERENTIELLE")

    for fk in foreign_keys:

        child = quote(fk["table_enfant"])
        parent = quote(fk["table_parent"])

        child_cols = fk["colonnes_enfant"].split(",")
        parent_cols = fk["colonnes_parent"].split(",")

        joins = " AND ".join(
            f"e.{quote(c.strip())} = p.{quote(p.strip())}"
            for c, p in zip(child_cols, parent_cols)
        )

        not_null = " AND ".join(
            f"e.{quote(c.strip())} IS NOT NULL"
            for c in child_cols
        )

        orphan_count = scalar(cursor, f"""
            SELECT COUNT(*)
            FROM {child} e
            LEFT JOIN {parent} p ON {joins}
            WHERE {not_null}
              AND p.{quote(parent_cols[0].strip())} IS NULL
        """)

        check(
            f"{fk['contrainte']} : {orphan_count} orphelin",
            orphan_count == 0
        )

    # ========================================================
    # INTEGRITE TEMPORELLE
    # ========================================================

    print("\nINTEGRITE TEMPORELLE")

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT date_heure_utc),
            MIN(date_heure_utc),
            MAX(date_heure_utc)
        FROM dim_calendrier
    """)

    n, distinct, first, last = cursor.fetchone()

    check(
        "Calendrier UTC continu",
        n == distinct == 43824
        and first == datetime(2020, 12, 31, 23)
        and last == datetime(2025, 12, 31, 22)
        and (last - first).total_seconds() == 43823 * 3600
    )

    cursor.execute("""
        SELECT annee, COUNT(*)
        FROM dim_calendrier
        GROUP BY annee
        ORDER BY annee
    """)

    check(
        "Effectifs annuels",
        dict(cursor.fetchall()) == {
            2021: 8760,
            2022: 8760,
            2023: 8760,
            2024: 8784,
            2025: 8760
        }
    )

    for table in (
        "fait_energie_nationale",
        "fait_energie_regionale"
    ):
        errors = scalar(cursor, f"""
            SELECT COUNT(*)
            FROM {quote(table)} f
            JOIN dim_calendrier c
              ON f.id_heure = c.id_heure
            WHERE f.date_heure_utc <> c.date_heure_utc
               OR f.annee <> c.annee
        """)

        check(
            f"Coherence temporelle {table}",
            errors == 0
        )

    # ========================================================
    # POPULATIONS
    # ========================================================

    print("\nCONTROLE DES POPULATIONS")

    cursor.execute("""
        SELECT
            n.annee,
            n.population_totale,
            SUM(r.population_totale),
            COUNT(*)
        FROM dim_population_nationale n
        JOIN dim_population_regionale r
          ON n.annee = r.annee
        GROUP BY n.annee, n.population_totale
        ORDER BY n.annee
    """)

    populations = cursor.fetchall()

    check(
        "Sommes regionales et nationales",
        len(populations) == 5
        and all(
            national == regional
            and national > 0
            and regions == 12
            for _, national, regional, regions in populations
        )
    )

    # ========================================================
    # COLONNES TECHNIQUES ET MODES
    # ========================================================

    print("\nCOLONNES TECHNIQUES ET MODES")

    cursor.execute("""
        SELECT id_mode, mode
        FROM dim_mode
        ORDER BY id_mode
    """)

    check(
        "Modes principal et strict",
        cursor.fetchall() == [
            (1, "principal"),
            (2, "strict")
        ]
    )

    check(
        "Identifiants techniques des indicateurs",
        scalar(cursor, """
            SELECT COUNT(DISTINCT id_indicateur)
            FROM indicateurs_annuels
        """) == 260
    )

    check(
        "Codes regionaux techniques",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM indicateurs_annuels
            WHERE NOT (
                code_region_cle <=>
                COALESCE(code_region, '00')
            )
        """) == 0
    )

    check(
        "Unicite metier des indicateurs",
        scalar(cursor, """
            SELECT COUNT(*)
            FROM (
                SELECT niveau, mode, indicateur,
                       annee, code_region_cle
                FROM indicateurs_annuels
                GROUP BY niveau, mode, indicateur,
                         annee, code_region_cle
                HAVING COUNT(*) > 1
            ) AS doublons
        """) == 0
    )

    null_difference = (
        EXPECTED_NULLS["energie_nationale_strict"]
        - EXPECTED_NULLS["energie_nationale_principal"]
        + EXPECTED_NULLS["energie_regionale_strict"]
        - EXPECTED_NULLS["energie_regionale_principal"]
    )

    check(
        "NULL supplementaires strict : 347",
        null_difference == 347
    )

    # ========================================================
    # CONTROLE DES INDICATEURS ANNUELS
    # ========================================================

    print("\nCONTROLE DES INDICATEURS ANNUELS")

    cursor.execute("""
        SELECT
            niveau,
            mode,
            indicateur,
            annee,
            code_region,
            heures_attendues,
            heures_valides,
            energie_observee_mwh,
            population,
            kwh_par_habitant_observes,
            annee_complete
        FROM indicateurs_annuels
    """)

    annual_rows = cursor.fetchall()

    for row in annual_rows:
        (
            niveau, mode, indicateur, annee, region,
            expected_hours, valid_hours, energy,
            population, kwh, complete
        ) = row

        if not (
            expected_hours in (8760, 8784)
            and 0 <= valid_hours <= expected_hours
            and population > 0
            and math.isfinite(energy)
        ):
            raise RuntimeError(
                f"Indicateur incoherent : {row}"
            )

        if kwh is not None:
            expected_kwh = energy * 1000 / population

            if not math.isclose(
                kwh,
                expected_kwh,
                rel_tol=1e-8,
                abs_tol=1e-6
            ):
                raise RuntimeError(
                    f"Ratio annuel incoherent : {row}"
                )

    check(
        "260 indicateurs compares et controles",
        len(annual_rows) == 260
    )

    # ========================================================
    # INTEGRITE DES FICHIERS
    # ========================================================

    for name, initial_hash in initial_hashes.items():
        check(
            f"SHA256 intact : {name}",
            sha256(MODEL / name) == initial_hash
        )

    # Fin de la transaction en lecture seule.
    sql.rollback()

    summary = {
        "statut": "VALIDATION_FINALE_MYSQL_REUSSIE",
        "collections_mongodb": 11,
        "documents_mongodb": total_documents,
        "tables_mysql": 10,
        "lignes_mysql": sum(EXPECTED.values()),
        "colonnes_mysql": 193,
        "cles_primaires": 10,
        "cles_etrangeres": 8,
        "index_mysql": 21,
        "vues_mysql": 4,
        "valeurs_comparees": total_cells,
        "ecarts_valeurs": 0,
        "nulls_conserves": total_nulls,
        "nulls_supplementaires_strict": null_difference,
        "indicateurs_controles": 260,
        "controles_valides": len(CONTROLS),
        "modification_mongodb": False,
        "modification_mysql": False,
        "modification_referentiels": False
    }

except Exception as error:
    summary["erreur"] = str(error)

    print("\nERREUR :", error)

finally:
    if sql is not None:
        sql.close()

    if mongo is not None:
        mongo.close()

    summary["duree_secondes"] = round(
        time.perf_counter() - START, 2
    )

    write_csv(
        OUTPUT / "controles_validation_mysql.csv",
        CONTROLS
    )

    write_csv(
        OUTPUT / "comparaison_mongodb_mysql.csv",
        COMPARISONS
    )

    with (
        OUTPUT / "bilan_validation_mysql.json"
    ).open("w", encoding="utf-8") as f:
        json.dump(
            summary, f,
            indent=2,
            ensure_ascii=False
        )

    print("\n" + "=" * 70)
    print("BILAN FINAL MYSQL")
    print("=" * 70)

    print(json.dumps(
        summary,
        indent=2,
        ensure_ascii=False
    ))

    print("\nDossier :", OUTPUT)
    print("STATUT :", summary["statut"])

if summary["statut"] != "VALIDATION_FINALE_MYSQL_REUSSIE":
    raise SystemExit(1)
