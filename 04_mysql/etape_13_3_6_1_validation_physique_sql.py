import csv
import re
import math
import time
from pathlib import Path
from datetime import date, datetime
from collections import defaultdict, Counter
from pymongo import MongoClient

debut = time.perf_counter()

racine = Path(r"C:\France_Energy_Analytics")
dossier = racine / "referentiel_sql"
source = dossier / "referentiel_conversion_sql_provisoire.csv"

print("=" * 70)
print("13.3.6.1 - VALIDATION PHYSIQUE SQL")
print("=" * 70)

with source.open(encoding="utf-8-sig", newline="") as f:
    lignes = list(csv.DictReader(f, delimiter=";"))

assert len(lignes) == 297

schemas = defaultdict(list)

for ligne in lignes:
    schemas[ligne["collection_source"]].append(ligne)

assert len(schemas) == 11

statistiques = {}
erreurs = Counter()
documents_total = 0

with MongoClient(
    "mongodb://127.0.0.1:27017/",
    serverSelectionTimeoutMS=5000
) as client:

    db = client["france_energy_analytics"]

    for collection, champs in schemas.items():

        print("\nCONTROLE :", collection, flush=True)

        compte = 0

        for ligne in champs:

            cle = (collection, ligne["champ_bson"])

            statistiques[cle] = {
                "collection": collection,
                "champ": ligne["champ_bson"],
                "type_sql": ligne["type_sql_propose"],
                "nulls": 0,
                "non_nulls": 0,
                "longueur_max": 0,
                "octets_max": 0,
                "minimum": None,
                "maximum": None
            }

        with db[collection].find(
            {},
            {"_id": 0}
        ).batch_size(2000) as curseur:

            for document in curseur:

                compte += 1

                for ligne in champs:

                    champ = ligne["champ_bson"]
                    type_sql = ligne["type_sql_propose"]
                    cle = (collection, champ)
                    stat = statistiques[cle]

                    if champ not in document:
                        erreurs[(collection, champ, "champ_absent")] += 1
                        continue

                    valeur = document[champ]

                    if valeur is None:
                        stat["nulls"] += 1
                        continue

                    stat["non_nulls"] += 1

                    if isinstance(valeur, str):

                        longueur = len(valeur)
                        octets = len(valeur.encode("utf-8"))

                        stat["longueur_max"] = max(
                            stat["longueur_max"], longueur
                        )

                        stat["octets_max"] = max(
                            stat["octets_max"], octets
                        )

                        limite = re.fullmatch(
                            r"(?:VARCHAR|CHAR)\((\d+)\)",
                            type_sql
                        )

                        if limite and longueur > int(limite.group(1)):
                            erreurs[(collection, champ, "longueur")] += 1

                        if type_sql == "TEXT" and octets > 65535:
                            erreurs[(collection, champ, "taille_text")] += 1

                        if type_sql == "DATE":
                            try:
                                d = date.fromisoformat(valeur)
                                if d.isoformat() != valeur or d.year < 1000:
                                    raise ValueError()
                            except ValueError:
                                erreurs[(collection, champ, "date")] += 1

                    elif type_sql in ("INT", "BIGINT", "DOUBLE"):

                        if isinstance(valeur, bool) or not isinstance(
                            valeur, (int, float)
                        ):
                            erreurs[(collection, champ, "type")] += 1
                            continue

                        if not math.isfinite(valeur):
                            erreurs[(collection, champ, "non_fini")] += 1
                            continue

                        if type_sql == "INT":
                            if not isinstance(valeur, int) or not (
                                -2147483648 <= valeur <= 2147483647
                            ):
                                erreurs[(collection, champ, "int32")] += 1

                        if type_sql == "BIGINT":
                            if not isinstance(valeur, int) or not (
                                -(2**63) <= valeur < 2**63
                            ):
                                erreurs[(collection, champ, "int64")] += 1

                        stat["minimum"] = (
                            valeur if stat["minimum"] is None
                            else min(stat["minimum"], valeur)
                        )

                        stat["maximum"] = (
                            valeur if stat["maximum"] is None
                            else max(stat["maximum"], valeur)
                        )

                    elif type_sql == "BOOLEAN":

                        if not isinstance(valeur, bool):
                            erreurs[(collection, champ, "boolean")] += 1

                    elif type_sql.startswith("DATETIME"):

                        if not isinstance(valeur, datetime):
                            erreurs[(collection, champ, "datetime")] += 1
                        elif valeur.year < 1000 or valeur.microsecond % 1000:
                            erreurs[(collection, champ, "precision_date")] += 1

                    else:
                        erreurs[(collection, champ, "type_inattendu")] += 1

                if compte % 100000 == 0:
                    print(f"  {compte:,} documents", flush=True)

        documents_total += compte

        for ligne in champs:

            champ = ligne["champ_bson"]
            stat = statistiques[(collection, champ)]

            if stat["nulls"] != int(ligne["nombre_null"]):
                erreurs[(collection, champ, "nombre_null")] += 1

            if stat["non_nulls"] != int(ligne["nombre_non_null"]):
                erreurs[(collection, champ, "nombre_non_null")] += 1

        print(f"[TERMINE] {collection} : {compte:,} documents")

assert documents_total == 1183815

print("\nCONTROLE DES LONGUEURS")

for stat in statistiques.values():

    if stat["longueur_max"] > 0:

        print(
            stat["collection"],
            "|", stat["champ"],
            "|", stat["type_sql"],
            "| caracteres :", stat["longueur_max"],
            "| octets :", stat["octets_max"]
        )

print("\nANOMALIES")

if erreurs:

    for cle, nombre in erreurs.items():
        print("[ERREUR]", cle, nombre)

else:
    print("Aucune anomalie detectee.")

sortie = dossier / (
    "profil_physique_sql_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    + ".csv"
)

with sortie.open("x", encoding="utf-8-sig", newline="") as f:

    resultats = list(statistiques.values())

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

print("Collections :", len(schemas))
print("Champs :", len(statistiques))
print("Documents :", f"{documents_total:,}")
print("Anomalies :", sum(erreurs.values()))
print("Duree :", round(time.perf_counter() - debut, 2), "s")
print("Profil genere :", sortie)
print("Modification MongoDB : NON")
print("Modification MySQL : NON")
print("Modification des sources : NON")

if erreurs:
    print("STATUT : VALIDATION_PHYSIQUE_SQL_A_CORRIGER")
    raise SystemExit(1)

print("STATUT : VALIDATION_PHYSIQUE_SQL_REUSSIE")
