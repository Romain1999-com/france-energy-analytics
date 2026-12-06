
import csv
import json
import math
import time
from pathlib import Path
from datetime import datetime, date, timezone
from collections import Counter
from getpass import getpass

from pymongo import MongoClient
import mysql.connector

ROOT = Path(r"C:\France_Energy_Analytics")
MODEL = ROOT / "modele_physique_sql"
DB = "france_energy_analytics"
BATCH = 2000

EXPECTED = {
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
    "energie_regionale_strict": 525888,
}

TARGETS = {
    "dim_calendrier": 43824,
    "dim_region": 12,
    "dim_mode": 2,
    "dim_population_nationale": 5,
    "dim_population_regionale": 60,
    "dictionnaire_donnees": 222,
    "indicateurs_annuels": 260,
    "reserves_methodologiques": 8,
    "fait_energie_nationale": 87648,
    "fait_energie_regionale": 1051776,
}

VIEWS = {
    "v_energie_nationale_principal": 43824,
    "v_energie_nationale_strict": 43824,
    "v_energie_regionale_principal": 525888,
    "v_energie_regionale_strict": 525888,
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def quote(name):
    return "`" + name.replace("`", "``") + "`"


def convert(value, sql_type, nullable):
    if value is None:
        require(nullable, "NULL interdit")
        return None

    sql_type = sql_type.upper()

    if sql_type == "BOOLEAN":
        require(type(value) is bool, "Booleen invalide")
        return int(value)

    if sql_type.startswith(("INT", "BIGINT", "TINYINT")):
        require(
            isinstance(value, int) and not isinstance(value, bool),
            "Entier invalide"
        )
        return value

    if sql_type == "DOUBLE":
        require(
            isinstance(value, (int, float))
            and not isinstance(value, bool),
            "Nombre invalide"
        )
        require(math.isfinite(value), "Nombre non fini")
        return float(value)

    if sql_type.startswith("DATETIME"):
        require(isinstance(value, datetime), "Datetime invalide")
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.replace(tzinfo=None)

    if sql_type == "DATE":
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return date.fromisoformat(value)

    if sql_type.startswith(("VARCHAR", "CHAR", "TEXT")):
        require(isinstance(value, str), "Texte invalide")
        if "(" in sql_type:
            limit = int(sql_type.split("(")[1].split(")")[0])
            require(len(value) <= limit, "Texte trop long")
        return value

    raise RuntimeError(f"Type SQL non gere : {sql_type}")


def main():
    start = time.perf_counter()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output = ROOT / f"journal_etl_{stamp}"
    output.mkdir()

    mapping = read_csv(MODEL / "mapping_mongodb_mysql.csv")
    schema = read_csv(MODEL / "referentiel_sql_definitif.csv")

    ref = {
        (r["table_sql"], r["colonne_sql"]): r
        for r in schema
    }

    require(len(ref) == 193, "Referentiel SQL incomplet")

    mongo = None
    sql = None
    cursor = None
    committed = False
    journal = []

    print("=" * 70)
    print("13.4 - 13.5 - 13.6 : ETL MONGODB VERS MYSQL")
    print("=" * 70)

    try:
        mongo = MongoClient(
            "mongodb://127.0.0.1:27017/",
            serverSelectionTimeoutMS=5000,
            tz_aware=True
        )
        mongo.admin.command("ping")
        source = mongo[DB]

        user = input("Utilisateur MySQL [root] : ").strip() or "root"
        password = getpass("Mot de passe MySQL : ")

        sql = mysql.connector.connect(
            host="127.0.0.1",
            port=3306,
            user=user,
            password=password,
            database=DB,
            charset="utf8mb4",
            autocommit=False,
            raise_on_warnings=True
        )

        cursor = sql.cursor()
        cursor.execute("SET SESSION time_zone = '+00:00'")
        cursor.execute("SET SESSION foreign_key_checks = 1")
        cursor.execute("SELECT @@SESSION.sql_mode")
        sql_mode = cursor.fetchone()[0]
        require(
            "STRICT_TRANS_TABLES" in sql_mode
            or "STRICT_ALL_TABLES" in sql_mode,
            "Mode SQL strict absent"
        )

        print("\nCONTROLES PREALABLES")

        require(
            set(source.list_collection_names()) == set(EXPECTED),
            "Collections MongoDB inattendues"
        )

        for collection, expected in EXPECTED.items():
            actual = source[collection].count_documents({})
            require(actual == expected, f"Effectif invalide : {collection}")
            print(f"[OK] {collection} : {actual:,}")

        cursor.execute("""
            SELECT TABLE_NAME, COLUMN_NAME, EXTRA
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
        """, (DB,))

        physical = {}
        for table, column, extra in cursor.fetchall():
            if table in TARGETS:
                physical[(table, column)] = extra

        require(set(physical) == set(ref), "Schema physique different")

        for table in TARGETS:
            cursor.execute(f"SELECT COUNT(*) FROM {quote(table)}")
            count = cursor.fetchone()[0]
            expected = 2 if table == "dim_mode" else 0
            require(count == expected, f"Table non initiale : {table}")

        cursor.execute("SELECT id_mode, mode FROM dim_mode ORDER BY id_mode")
        require(
            cursor.fetchall() == [(1, "principal"), (2, "strict")],
            "Dimension mode incorrecte"
        )

        plans = {}

        for collection in EXPECTED:
            rows = [
                r for r in mapping
                if r["collection_source"] == collection
            ]

            require(bool(rows), f"Mapping absent : {collection}")

            tables = {r["table_sql"] for r in rows}
            require(len(tables) == 1, "Mapping multitable inattendu")
            table = tables.pop()

            require(table in TARGETS, f"Table inconnue : {table}")

            fields = [
                (r["champ_bson"], r["colonne_sql"])
                for r in rows
            ]

            columns = [column for _, column in fields]
            require(len(columns) == len(set(columns)), "Colonnes dupliquees")

            mode = None
            if collection.startswith("energie_"):
                mode = 1 if collection.endswith("_principal") else 2
                require(
                    all(r["id_mode"] == str(mode) for r in rows),
                    f"Mode incorrect : {collection}"
                )
                require("id_mode" not in columns, "Mode deja mappe")
                columns.append("id_mode")

            insertable = {
                column
                for (t, column), extra in physical.items()
                if t == table
                and "auto_increment" not in extra.lower()
                and "generated" not in extra.lower()
            }

            require(
                set(columns) == insertable,
                f"Mapping incomplet ou excedentaire : {collection}"
            )

            for r in rows:
                require(
                    r["type_sql"].upper()
                    == ref[(table, r["colonne_sql"])]["type_sql"].upper(),
                    f"Type divergent : {r['colonne_sql']}"
                )

            plans[collection] = (table, fields, columns, mode)

        print("[OK] Mapping et structure SQL")
        print("[OK] Tables initiales et contraintes")

        sql.rollback()
        sql.start_transaction()

        print("\nEXTRACTION - TRANSFORMATION - CHARGEMENT")

        for collection, expected in EXPECTED.items():
            table, fields, columns, mode = plans[collection]

            print(f"\nETL : {collection} -> {table}")

            statement = (
                f"INSERT INTO {quote(table)} "
                f"({', '.join(quote(c) for c in columns)}) "
                f"VALUES ({', '.join(['%s'] * len(columns))})"
            )

            batch = []
            loaded = 0
            nulls = Counter()
            collection_start = time.perf_counter()
            source_fields = {field for field, _ in fields}

            with source[collection].find(
                {},
                batch_size=BATCH
            ) as documents:

                for document in documents:
                    require(
                        set(document) - {"_id"} == source_fields,
                        f"Champs BSON divergents : {collection}"
                    )

                    values = []

                    for field, column in fields:
                        value = document[field]
                        spec = ref[(table, column)]
                        nullable = spec["nullable"].lower() == "true"

                        try:
                            converted = convert(
                                value,
                                spec["type_sql"],
                                nullable
                            )
                        except Exception as exc:
                            raise RuntimeError(
                                f"{collection} / {document['_id']} "
                                f"/ {field} : {exc}"
                            ) from exc

                        if converted is None:
                            nulls[column] += 1

                        values.append(converted)

                    if mode is not None:
                        values.append(mode)

                    batch.append(tuple(values))

                    if len(batch) >= BATCH:
                        cursor.executemany(statement, batch)
                        require(
                            cursor.rowcount == len(batch),
                            "Insertion incomplete"
                        )
                        loaded += len(batch)
                        batch.clear()

                        if loaded % 50000 == 0:
                            print(f"  {loaded:,}/{expected:,}")

                if batch:
                    cursor.executemany(statement, batch)
                    require(
                        cursor.rowcount == len(batch),
                        "Dernier lot incomplet"
                    )
                    loaded += len(batch)

            require(loaded == expected, "Effectif charge incorrect")

            journal.append({
                "collection": collection,
                "table": table,
                "documents": loaded,
                "nulls": sum(nulls.values()),
                "nulls_par_colonne": dict(nulls),
                "duree_secondes": round(
                    time.perf_counter() - collection_start, 2
                )
            })

            print(f"[OK] {loaded:,} lignes inserees")
            print(f"     NULL conserves : {sum(nulls.values()):,}")

        print("\nCONTROLES AVANT COMMIT")

        total = 0

        for table, expected in TARGETS.items():
            cursor.execute(f"SELECT COUNT(*) FROM {quote(table)}")
            actual = cursor.fetchone()[0]
            require(actual == expected, f"Effectif final incorrect : {table}")
            total += actual
            print(f"[OK] {table} : {actual:,}")

        for view, expected in VIEWS.items():
            cursor.execute(f"SELECT COUNT(*) FROM {quote(view)}")
            actual = cursor.fetchone()[0]
            require(actual == expected, f"Vue incorrecte : {view}")
            print(f"[OK] {view} : {actual:,}")

        require(total == 1183817, "Total final incorrect")

        extracted = sum(r["documents"] for r in journal)
        require(extracted == 1183815, "Total source incorrect")

        # Conservation du nombre de NULL pour chaque colonne importee.
        for collection, plan in plans.items():
            table, fields, columns, mode = plan

            expressions = [
                f"SUM({quote(column)} IS NULL)"
                for _, column in fields
            ]

            query = (
                f"SELECT {', '.join(expressions)} "
                f"FROM {quote(table)}"
            )

            if mode is not None:
                query += " WHERE id_mode = %s"
                cursor.execute(query, (mode,))
            else:
                cursor.execute(query)

            actual_nulls = cursor.fetchone()

            entry = next(
                r for r in journal
                if r["collection"] == collection
            )

            for (_, column), actual in zip(fields, actual_nulls):
                expected_nulls = entry["nulls_par_colonne"].get(column, 0)
                require(
                    int(actual or 0) == expected_nulls,
                    f"NULL divergents : {collection}.{column}"
                )

            print(f"[OK] NULL SQL : {collection}")

        sql.commit()
        committed = True

        bilan = {
            "statut": "ETL_MONGODB_MYSQL_REUSSI",
            "collections": len(EXPECTED),
            "documents_extraits": extracted,
            "tables": len(TARGETS),
            "lignes_finales": total,
            "vues": len(VIEWS),
            "nulls_conserves": sum(r["nulls"] for r in journal),
            "duree_secondes": round(time.perf_counter() - start, 2),
            "modification_mongodb": False,
            "modification_sources": False,
            "commit": True
        }

        with (output / "journal_etl.json").open(
            "w", encoding="utf-8"
        ) as f:
            json.dump(journal, f, indent=2, ensure_ascii=False)

        with (output / "bilan_etl.json").open(
            "w", encoding="utf-8"
        ) as f:
            json.dump(bilan, f, indent=2, ensure_ascii=False)

        print("\n" + "=" * 70)
        print("BILAN ETL")
        print("=" * 70)
        print(json.dumps(bilan, indent=2))
        print(f"Dossier : {output}")
        print("STATUT : ETL_MONGODB_MYSQL_REUSSI")

    except BaseException as exc:
        if sql is not None and not committed:
            sql.rollback()

        failure = {
            "statut": "ERREUR_ETL",
            "erreur": str(exc),
            "commit_effectue": committed,
            "journal": journal
        }

        with (output / "erreur_etl.json").open(
            "w", encoding="utf-8"
        ) as f:
            json.dump(failure, f, indent=2, ensure_ascii=False)

        print(f"\n[ERREUR] {exc}")

        if committed:
            print("Donnees validees : ne pas relancer le chargement.")
        else:
            print("Rollback demande. Verifier les effectifs avant reprise.")

        print(f"Journal : {output}")
        raise

    finally:
        if cursor is not None:
            cursor.close()
        if sql is not None:
            sql.close()
        if mongo is not None:
            mongo.close()


if __name__ == "__main__":
    main()
