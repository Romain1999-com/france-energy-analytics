import csv
import re
from pathlib import Path
from collections import Counter, defaultdict

racine = Path(r"C:\France_Energy_Analytics")
source = racine / "referentiel_bson" / "referentiel_conversion_bson.csv"
destination = racine / "referentiel_sql"

print("=" * 70)
print("13.3.5 - CONSTRUCTION DU REFERENTIEL SQL")
print("=" * 70)

with source.open(encoding="utf-8-sig", newline="") as f:
    lignes = list(csv.DictReader(f, delimiter=";"))

assert len(lignes) == 297

correspondances = {
    "energie_nationale_principal": ("fait_energie_nationale", 1),
    "energie_nationale_strict": ("fait_energie_nationale", 2),
    "energie_regionale_principal": ("fait_energie_regionale", 1),
    "energie_regionale_strict": ("fait_energie_regionale", 2)
}

types_sql = {
    "int32": "INT",
    "int64": "BIGINT",
    "double": "DOUBLE",
    "bool": "BOOLEAN",
    "boolean": "BOOLEAN",
    "date": "DATETIME(3)",
    "string": "TEXT"
}

chaines_courtes = {
    "code_region": "CHAR(2)",
    "niveau": "VARCHAR(32)",
    "mode": "VARCHAR(32)",
    "variable": "VARCHAR(255)",
    "indicateur": "VARCHAR(255)",
    "id_reserve": "VARCHAR(64)",
    "id_region_annee": "VARCHAR(32)",
    "date_heure_paris": "VARCHAR(40)"
}

dates_civiles = {
    "date_locale",
    "date_reference"
}

resultats = []
schemas = defaultdict(dict)
types_observes = Counter()

for ligne in lignes:

    collection = ligne["collection"]
    champ = ligne["champ_bson"]
    type_bson = ligne["type_bson"].lower()
    nullable = ligne["nullable"].lower() == "true"

    assert re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", champ), champ
    assert len(champ) <= 64, champ

    if type_bson not in types_sql:
        raise ValueError(
            f"Type BSON non reference : {type_bson} / {champ}"
        )

    table, id_mode = correspondances.get(
        collection, (collection, "")
    )

    type_sql = types_sql[type_bson]

    if type_bson == "string":

        if champ in chaines_courtes:
            type_sql = chaines_courtes[champ]

        elif champ in dates_civiles:
            type_sql = "DATE"

    types_observes[type_bson] += 1

    assert champ not in schemas[collection], (
        collection, champ
    )

    schemas[collection][champ] = (
        type_bson,
        type_sql
    )

    resultats.append({
        "collection_source": collection,
        "champ_csv": ligne["champ_csv"],
        "champ_bson": champ,
        "type_bson": type_bson,
        "table_sql": table,
        "colonne_sql": champ,
        "type_sql_propose": type_sql,
        "nullable_source": nullable,
        "nombre_null": ligne["nombre_null"],
        "nombre_non_null": ligne["nombre_non_null"],
        "cle_metier_source": ligne["cle_metier"],
        "id_mode": id_mode
    })

print("\nCOMPATIBILITE DES SCHEMAS")

for niveau in ["nationale", "regionale"]:

    principal = schemas[f"energie_{niveau}_principal"]
    strict = schemas[f"energie_{niveau}_strict"]

    assert principal == strict, (
        f"Difference de schema : {niveau}"
    )

    print(
        f"[OK] {niveau} : "
        f"{len(principal)} champs compatibles"
    )

print("\nTYPES BSON RECENSES")

for type_bson, nombre in sorted(types_observes.items()):
    print(f"{type_bson} : {nombre}")

print("\nREPARTITION PAR TABLE SQL")

tables = defaultdict(set)

for ligne in resultats:
    tables[ligne["table_sql"]].add(ligne["colonne_sql"])

tables["fait_energie_nationale"].add("id_mode")
tables["fait_energie_regionale"].add("id_mode")

tables["dim_mode"] = {
    "id_mode",
    "mode",
    "description"
}

for table, champs in sorted(tables.items()):
    print(f"[OK] {table} : {len(champs)} champs")

assert len(tables) == 10

destination.mkdir(exist_ok=True)

fichier = destination / "referentiel_conversion_sql_provisoire.csv"

with fichier.open(
    "x",
    encoding="utf-8-sig",
    newline=""
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=list(resultats[0]),
        delimiter=";"
    )

    writer.writeheader()
    writer.writerows(resultats)

print("\n" + "=" * 70)
print("BILAN")
print("=" * 70)

print("Collections sources :", len(schemas))
print("Champs sources :", len(resultats))
print("Tables SQL prevues :", len(tables))
print("Compatibilite principal / strict : OK")
print("Referentiel genere :", fichier)
print("Modification MongoDB : NON")
print("Modification MySQL : NON")
print("Modification des sources : NON")

print("\nSTATUT : REFERENTIEL_SQL_PROVISOIRE_GENERE")
