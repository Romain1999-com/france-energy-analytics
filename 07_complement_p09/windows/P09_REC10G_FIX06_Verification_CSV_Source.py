
# ============================================================
# P09_REC10G_FIX06
# Verification des moyennes GLO nationales dans le CSV source
# Lecture seule - aucune modification des donnees
# ============================================================

from pathlib import Path
import csv
import math
import hashlib

# ============================================================
# 1. Configuration
# ============================================================

SOURCE = Path(
    r"C:\France_Energy_Analytics\P09_Solaire"
    r"\transfert_p09_v1_1\donnees_navicat"
    r"\fait_p09_solaire_national.csv"
)

TOLERANCE = 0.000001

# ID heure : (valeur MongoDB, somme, contributions)

ANOMALIES = {
    4174:  (2, 5, 2),
    6730:  (81, 163, 2),
    6731:  (139, 279, 2),
    6739:  (12, 25, 2),
    6807:  (175, 351, 2),
    6826:  (56, 113, 2),
    7646:  (101, 203, 2),
    7835:  (42, 85, 2),
    8723:  (15, 31, 2),
    8748:  (52, 105, 2),
    8771:  (19, 39, 2),
    8892:  (56, 169, 3),
    15305: (84, 169, 2),
    22405: (289, 579, 2),
    22653: (15, 31, 2),
    23436: (176, 353, 2),
    24092: (10, 21, 2),
    31071: (334, 1004, 3),
    37891: (117, 235, 2),
}

controles = []

def verifier(nom, attendu, observe):
    controles.append({
        "controle": nom,
        "attendu": attendu,
        "observe": observe,
        "statut": (
            "CONFORME"
            if attendu == observe
            else "NON_CONFORME"
        )
    })

def proche(a, b):
    return math.isclose(
        a, b,
        rel_tol=0,
        abs_tol=TOLERANCE
    )

# ============================================================
# 2. Verification du fichier source
# ============================================================

print("=" * 75)
print("P09_REC10G_FIX06 - VERIFICATION CSV SOURCE")
print("=" * 75)

print("\nFichier source :", SOURCE)

if not SOURCE.is_file():
    raise FileNotFoundError(SOURCE)

verifier("Fichier source disponible", True, SOURCE.is_file())

sha256 = hashlib.sha256()

with SOURCE.open("rb") as fichier:
    for bloc in iter(lambda: fichier.read(1024 * 1024), b""):
        sha256.update(bloc)

print("Taille du fichier :", SOURCE.stat().st_size, "octets")
print("SHA256 :", sha256.hexdigest())

# ============================================================
# 3. Lecture du CSV
# ============================================================

colonnes_requises = {
    "id_heure",
    "date_heure_utc",
    "glo_reference",
    "glo_reference_somme",
    "glo_reference_contributions",
    "glo_reference_contributions_q9",
    "glo_reference_minimum",
    "glo_reference_maximum",
}

lignes_total = 0
ids = set()
doublons = 0
lignes_cibles = {}
valeurs_presentes = 0
valeurs_nulles = 0
erreurs_moyenne_csv = 0

with SOURCE.open(
    "r",
    encoding="utf-8-sig",
    newline=""
) as fichier:

    lecteur = csv.DictReader(
        fichier,
        delimiter=";"
    )

    colonnes = set(lecteur.fieldnames or [])

    manquantes = colonnes_requises - colonnes

    verifier(
        "Colonnes requises manquantes",
        0,
        len(manquantes)
    )

    if manquantes:
        raise ValueError(
            f"Colonnes manquantes : {manquantes}"
        )

    print("Nombre de colonnes :", len(colonnes))

    for ligne in lecteur:

        lignes_total += 1
        id_heure = int(ligne["id_heure"])

        if id_heure in ids:
            doublons += 1

        ids.add(id_heure)

        valeur = ligne["glo_reference"].strip()

        if valeur.lower() in ("", "null", "nan", "none"):
            valeurs_nulles += 1

        else:
            valeurs_presentes += 1

            moyenne = float(valeur)
            somme = float(ligne["glo_reference_somme"])
            contributions = int(
                float(ligne["glo_reference_contributions"])
            )

            if (
                contributions <= 0
                or not proche(moyenne, somme / contributions)
            ):
                erreurs_moyenne_csv += 1

        if id_heure in ANOMALIES:
            lignes_cibles[id_heure] = ligne

# ============================================================
# 4. Controles globaux du CSV
# ============================================================

verifier("Nombre de lignes CSV", 43824, lignes_total)

verifier("Nombre de cles distinctes", 43824, len(ids))

verifier("Doublons id_heure", 0, doublons)

verifier("GLO reference - valeurs presentes", 3641,
         valeurs_presentes)

verifier("GLO reference - valeurs nulles", 40183,
         valeurs_nulles)

verifier("Erreurs de moyenne dans le CSV", 0,
         erreurs_moyenne_csv)

verifier("Lignes cibles retrouvees", 19,
         len(lignes_cibles))

# ============================================================
# 5. Comparaison des 19 anomalies
# ============================================================

resultats = []

print("\n" + "=" * 75)
print("COMPARAISON DES 19 ANOMALIES")
print("=" * 75)

for id_heure, attendu in sorted(ANOMALIES.items()):

    if id_heure not in lignes_cibles:
        continue

    ancienne, somme_mongo, n_mongo = attendu
    ligne = lignes_cibles[id_heure]

    valeur_csv = float(ligne["glo_reference"])
    somme_csv = float(ligne["glo_reference_somme"])

    n_csv = int(
        float(ligne["glo_reference_contributions"])
    )

    q9_csv = int(
        float(ligne["glo_reference_contributions_q9"])
    )

    minimum = float(ligne["glo_reference_minimum"])
    maximum = float(ligne["glo_reference_maximum"])

    moyenne_theorique = somme_mongo / n_mongo

    resultat = {
        "id_heure": id_heure,
        "date_heure_utc": ligne["date_heure_utc"],
        "valeur_mongodb": ancienne,
        "valeur_csv": valeur_csv,
        "moyenne_theorique": moyenne_theorique,
        "ecart": valeur_csv - ancienne,
        "somme_conforme": proche(somme_csv, somme_mongo),
        "contributions_conformes": n_csv == n_mongo,
        "moyenne_conforme": proche(
            valeur_csv, moyenne_theorique
        ),
        "troncature_confirmee": (
            math.trunc(valeur_csv) == ancienne
            and not proche(valeur_csv, ancienne)
        ),
        "sans_q9": q9_csv == 0,
        "dans_bornes": (
            minimum - TOLERANCE
            <= valeur_csv
            <= maximum + TOLERANCE
        ),
    }

    resultats.append(resultat)

    print(
        f"ID {id_heure:5d} | "
        f"MongoDB = {ancienne:10.6f} | "
        f"CSV = {valeur_csv:12.9f} | "
        f"Ecart = {resultat['ecart']:.9f}"
    )

# ============================================================
# 6. Validation des comparaisons
# ============================================================

for champ, nom in [
    ("somme_conforme", "Sommes CSV / MongoDB conformes"),
    ("contributions_conformes", "Contributions conformes"),
    ("moyenne_conforme", "Moyennes CSV conformes"),
    ("troncature_confirmee", "Troncatures confirmees"),
    ("sans_q9", "Valeurs sans contribution Q9"),
    ("dans_bornes", "Valeurs CSV dans les bornes"),
]:

    nombre = sum(
        bool(r[champ]) for r in resultats
    )

    verifier(nom, 19, nombre)

# ============================================================
# 7. Rapport final
# ============================================================

print("\n" + "=" * 75)
print("BILAN DES CONTROLES")
print("=" * 75)

for controle in controles:

    print(
        f"[{controle['statut']}] "
        f"{controle['controle']} | "
        f"Attendu : {controle['attendu']} | "
        f"Observe : {controle['observe']}"
    )

valides = sum(
    c["statut"] == "CONFORME"
    for c in controles
)

non_conformes = len(controles) - valides

print("\n" + "=" * 75)
print("SYNTHESE FINALE")
print("=" * 75)

print("Controles valides :", valides)
print("Controles total :", len(controles))
print("Controles non conformes :", non_conformes)
print("Anomalies comparees :", len(resultats))
print("Modification du CSV : NON")
print("Modification de MongoDB : NON")
print("Modification de MySQL : NON")

if non_conformes == 0:

    print(
        "STATUT GLOBAL : "
        "TRONCATURE_CONFIRMEE_PAR_CSV_SOURCE"
    )

    print("Correction ciblee autorisee.")

else:

    print(
        "STATUT GLOBAL : "
        "COMPARAISON_CSV_A_VERIFIER"
    )

    print("Correction non autorisee.")

print("=" * 75)
