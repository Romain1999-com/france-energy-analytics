import csv
import re
import hashlib
from pathlib import Path
from collections import defaultdict

racine = Path(r"C:\France_Energy_Analytics")
dossier = racine / "referentiel_sql"

source = dossier / "referentiel_conversion_sql_provisoire.csv"

profil = dossier / (
    "profil_physique_sql_20261203_101819_289914.csv"
)

destination = racine / "modele_physique_sql"

print("=" * 70)
print("13.3.6.2 - REFERENTIEL SQL DEFINITIF")
print("13.3.6.3 - GENERATION DDL MYSQL")
print("=" * 70)

def lire_csv(chemin):
    with chemin.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:
        return list(csv.DictReader(f, delimiter=";"))

def ecrire_csv(chemin, lignes):
    with chemin.open(
        "x",
        encoding="utf-8-sig",
        newline=""
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(lignes[0]),
            delimiter=";"
        )
        writer.writeheader()
        writer.writerows(lignes)

def q(nom):
    assert re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_]*", nom
    ), nom
    assert len(nom) <= 64
    return "`" + nom + "`"

lignes = lire_csv(source)
profils = lire_csv(profil)

assert len(lignes) == 297
assert len(profils) == 297

profils = {
    (p["collection"], p["champ"]): p
    for p in profils
}

assert len(profils) == 297

tables = defaultdict(dict)
mapping = []

optimisations = {
    "statut_population": "VARCHAR(20)",
    "saison": "VARCHAR(16)",
    "region": "VARCHAR(64)",
    "region_source_insee": "VARCHAR(64)",
    "perimetre": "VARCHAR(64)",
    "variable": "VARCHAR(128)",
    "indicateur": "VARCHAR(64)",
    "id_reserve": "VARCHAR(16)"
}

for ligne in lignes:

    collection = ligne["collection_source"]
    champ = ligne["champ_bson"]
    table = ligne["table_sql"]
    colonne = ligne["colonne_sql"]

    p = profils[(collection, champ)]

    assert int(p["nulls"]) == int(ligne["nombre_null"])
    assert int(p["non_nulls"]) == int(ligne["nombre_non_null"])

    type_sql = optimisations.get(
        colonne,
        ligne["type_sql_propose"]
    )

    longueur = int(p["longueur_max"])
    octets = int(p["octets_max"])

    if type_sql == "TEXT" and colonne != "description":

        if longueur <= 16:
            type_sql = "VARCHAR(32)"

        elif longueur <= 64:
            type_sql = "VARCHAR(128)"

        elif longueur <= 128:
            type_sql = "VARCHAR(255)"

    limite = re.fullmatch(
        r"(?:VARCHAR|CHAR)\((\d+)\)",
        type_sql
    )

    if limite:
        assert longueur <= int(limite.group(1)), (
            table, colonne, longueur
        )

    if type_sql == "TEXT":
        assert octets <= 65535

    nullable = (
        int(p["nulls"]) > 0
        or ligne["nullable_source"].lower() == "true"
    )

    if colonne in tables[table]:

        ancien = tables[table][colonne]

        assert ancien["type_sql"] == type_sql, (
            table, colonne
        )

        ancien["nullable"] = (
            ancien["nullable"] or nullable
        )

        ancien["longueur_max"] = max(
            ancien["longueur_max"], longueur
        )

        ancien["nulls"] += int(p["nulls"])

    else:

        tables[table][colonne] = {
            "type_sql": type_sql,
            "nullable": nullable,
            "longueur_max": longueur,
            "nulls": int(p["nulls"]),
            "extra": "",
            "origine": "MongoDB"
        }

    mapping.append({
        "collection_source": collection,
        "champ_bson": champ,
        "type_bson": ligne["type_bson"],
        "table_sql": table,
        "colonne_sql": colonne,
        "type_sql": type_sql,
        "id_mode": ligne["id_mode"]
    })

def ajouter_colonne(
    table,
    colonne,
    type_sql,
    nullable=False,
    extra=""
):
    assert colonne not in tables[table]

    tables[table][colonne] = {
        "type_sql": type_sql,
        "nullable": nullable,
        "longueur_max": 0,
        "nulls": 0,
        "extra": extra,
        "origine": "ETL"
    }

for table in [
    "fait_energie_nationale",
    "fait_energie_regionale"
]:
    ajouter_colonne(
        table, "id_mode", "TINYINT UNSIGNED"
    )

ajouter_colonne(
    "dim_mode", "id_mode", "TINYINT UNSIGNED"
)

ajouter_colonne(
    "dim_mode", "mode", "VARCHAR(32)"
)

ajouter_colonne(
    "dim_mode", "description", "VARCHAR(255)"
)

ajouter_colonne(
    "indicateurs_annuels",
    "id_indicateur",
    "BIGINT UNSIGNED",
    extra="AUTO_INCREMENT"
)

ajouter_colonne(
    "indicateurs_annuels",
    "code_region_cle",
    "CHAR(2)",
    extra=(
        "GENERATED ALWAYS AS "
        "(COALESCE(`code_region`, '00')) STORED"
    )
)

pk = {
    "dim_calendrier": ["id_heure"],
    "dim_region": ["code_region"],
    "dim_mode": ["id_mode"],
    "dim_population_nationale": ["annee"],
    "dim_population_regionale": [
        "code_region", "annee"
    ],
    "fait_energie_nationale": [
        "id_mode", "id_heure"
    ],
    "fait_energie_regionale": [
        "id_mode", "code_region", "id_heure"
    ],
    "dictionnaire_donnees": [
        "niveau", "mode", "variable"
    ],
    "indicateurs_annuels": ["id_indicateur"],
    "reserves_methodologiques": ["id_reserve"]
}

assert set(pk) == set(tables)

for table, colonnes in pk.items():

    for colonne in colonnes:

        assert colonne in tables[table]

        info = tables[table][colonne]

        assert info["nulls"] == 0, (
            table, colonne
        )

        assert info["type_sql"] != "TEXT"

        info["nullable"] = False

fk = [
    (
        "dim_population_regionale",
        ["code_region"],
        "dim_region",
        ["code_region"]
    ),
    (
        "fait_energie_nationale",
        ["id_heure"],
        "dim_calendrier",
        ["id_heure"]
    ),
    (
        "fait_energie_nationale",
        ["id_mode"],
        "dim_mode",
        ["id_mode"]
    ),
    (
        "fait_energie_nationale",
        ["annee"],
        "dim_population_nationale",
        ["annee"]
    ),
    (
        "fait_energie_regionale",
        ["id_heure"],
        "dim_calendrier",
        ["id_heure"]
    ),
    (
        "fait_energie_regionale",
        ["id_mode"],
        "dim_mode",
        ["id_mode"]
    ),
    (
        "fait_energie_regionale",
        ["code_region"],
        "dim_region",
        ["code_region"]
    ),
    (
        "fait_energie_regionale",
        ["code_region", "annee"],
        "dim_population_regionale",
        ["code_region", "annee"]
    )
]

for table, cols, ref, refcols in fk:

    for col, refcol in zip(cols, refcols):

        assert col in tables[table]
        assert refcol in tables[ref]

        enfant = tables[table][col]
        parent = tables[ref][refcol]

        assert enfant["type_sql"] == parent["type_sql"], (
            table, col, ref, refcol,
            enfant["type_sql"],
            parent["type_sql"]
        )

        assert enfant["nulls"] == 0, (
            table, col
        )

        enfant["nullable"] = False

index = {
    "fait_energie_nationale": [
        ("ix_nat_date", ["date_heure_utc"]),
        ("ix_nat_mode_annee", ["id_mode", "annee"])
    ],
    "fait_energie_regionale": [
        ("ix_reg_date", ["date_heure_utc"]),
        (
            "ix_reg_mode_region_annee",
            ["id_mode", "code_region", "annee"]
        )
    ],
    "dim_calendrier": [
        ("ix_cal_date", ["date_heure_utc"])
    ]
}

ordre = [
    "dim_calendrier",
    "dim_region",
    "dim_mode",
    "dim_population_nationale",
    "dim_population_regionale",
    "dictionnaire_donnees",
    "indicateurs_annuels",
    "reserves_methodologiques",
    "fait_energie_nationale",
    "fait_energie_regionale"
]

def liste_sql(colonnes):
    return ", ".join(q(c) for c in colonnes)

ddl = [
    "-- France Energy Analytics",
    "-- Generated physical data warehouse",
    "CREATE DATABASE `france_energy_analytics`",
    "CHARACTER SET utf8mb4",
    "COLLATE utf8mb4_0900_bin;",
    "",
    "USE `france_energy_analytics`;",
    "SET SESSION time_zone = '+00:00';",
    ""
]

referentiel = []
relations = []

for table in ordre:

    definitions = []

    for colonne, info in tables[table].items():

        definition = (
            q(colonne) + " " + info["type_sql"]
        )

        if info["extra"].startswith("GENERATED"):

            definition += " " + info["extra"]

        else:

            definition += (
                " NULL" if info["nullable"]
                else " NOT NULL"
            )

            if info["extra"]:
                definition += " " + info["extra"]

        definitions.append(definition)

        referentiel.append({
            "table_sql": table,
            "colonne_sql": colonne,
            "type_sql": info["type_sql"],
            "nullable": info["nullable"],
            "cle_primaire": colonne in pk[table],
            "origine": info["origine"],
            "longueur_max_observee": info["longueur_max"],
            "nombre_null_source": info["nulls"],
            "extra": info["extra"]
        })

    definitions.append(
        "PRIMARY KEY (" + liste_sql(pk[table]) + ")"
    )

    if table == "dim_mode":

        definitions.append(
            "UNIQUE KEY `uq_mode` (`mode`)"
        )

    if table == "indicateurs_annuels":

        cle = [
            "niveau",
            "mode",
            "indicateur",
            "annee",
            "code_region_cle"
        ]

        for colonne in cle:

            assert colonne in tables[table]
            assert tables[table][colonne]["nulls"] == 0
            assert not tables[table][colonne]["nullable"]

        definitions.append(
            "UNIQUE KEY `uq_indicateur_metier` ("
            + liste_sql(cle) + ")"
        )

        definitions.append(
            "CHECK (`code_region` IS NULL "
            "OR `code_region` <> '00')"
        )

    for numero, relation in enumerate(fk, start=1):

        enfant, cols, parent, refcols = relation

        if enfant != table:
            continue

        nom_fk = f"fk_{numero:02d}"

        definitions.append(
            "CONSTRAINT " + q(nom_fk)
            + " FOREIGN KEY (" + liste_sql(cols) + ")"
            + " REFERENCES " + q(parent)
            + " (" + liste_sql(refcols) + ")"
            + " ON DELETE RESTRICT ON UPDATE RESTRICT"
        )

        relations.append({
            "contrainte": nom_fk,
            "table_enfant": enfant,
            "colonnes_enfant": ",".join(cols),
            "table_parent": parent,
            "colonnes_parent": ",".join(refcols)
        })

    for nom_index, cols in index.get(table, []):

        assert all(c in tables[table] for c in cols)

        definitions.append(
            "KEY " + q(nom_index)
            + " (" + liste_sql(cols) + ")"
        )

    ddl.append(
        "CREATE TABLE " + q(table) + " (\n    "
        + ",\n    ".join(definitions)
        + "\n) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;"
    )

    ddl.append("")

    print(
        f"[OK] {table} : "
        f"{len(tables[table])} colonnes"
    )

ddl.extend([
    "INSERT INTO `dim_mode` "
    "(`id_mode`, `mode`, `description`) VALUES",
    "(1, 'principal', 'Mode analytique principal'),",
    "(2, 'strict', 'Mode analytique strict');",
    ""
])

vues = []

for niveau in ["nationale", "regionale"]:

    for mode, id_mode in [
        ("principal", 1),
        ("strict", 2)
    ]:

        vue = f"v_energie_{niveau}_{mode}"
        table = f"fait_energie_{niveau}"

        ddl.append(
            "CREATE VIEW " + q(vue)
            + " AS SELECT * FROM " + q(table)
            + " WHERE `id_mode` = "
            + str(id_mode) + ";"
        )

        vues.append(vue)

assert len(tables) == 10
assert len(referentiel) == 193
assert len(mapping) == 297
assert len(relations) == 8
assert len(vues) == 4

destination.mkdir(exist_ok=False)

ecrire_csv(
    destination / "referentiel_sql_definitif.csv",
    referentiel
)

ecrire_csv(
    destination / "mapping_mongodb_mysql.csv",
    mapping
)

ecrire_csv(
    destination / "referentiel_cles_etrangeres.csv",
    relations
)

fichier_ddl = destination / "creation_data_warehouse.sql"

with fichier_ddl.open("x", encoding="utf-8") as f:
    f.write("\n".join(ddl) + "\n")

bilan = [{
    "collections_sources": 11,
    "champs_sources": len(mapping),
    "tables_sql": len(tables),
    "colonnes_sql": len(referentiel),
    "cles_primaires": len(pk),
    "cles_etrangeres": len(relations),
    "vues_sql": len(vues),
    "lignes_finales_attendues": 1183817,
    "statut": "MODELE_PHYSIQUE_SQL_GENERE"
}]

ecrire_csv(
    destination / "bilan_modele_physique.csv",
    bilan
)

print("\n" + "=" * 70)
print("FICHIERS GENERES")
print("=" * 70)

for fichier in sorted(destination.iterdir()):

    empreinte = hashlib.sha256(
        fichier.read_bytes()
    ).hexdigest()

    print(fichier.name)
    print("  SHA256 :", empreinte)

print("\n" + "=" * 70)
print("BILAN")
print("=" * 70)

for cle, valeur in bilan[0].items():
    print(cle, ":", valeur)

print("Modification MongoDB : NON")
print("Modification MySQL : NON")
print("Modification des sources : NON")

print("\nSTATUT : MODELE_PHYSIQUE_SQL_GENERE")
