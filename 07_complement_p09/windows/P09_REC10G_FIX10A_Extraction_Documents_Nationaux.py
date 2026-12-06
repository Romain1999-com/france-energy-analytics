
from pathlib import Path
import csv
import json
import hashlib
from datetime import datetime, timezone
from collections import Counter
import time

# ============================================================
# P09_REC10G_FIX10A
# Extraction securisee des documents nationaux a restaurer
# France Energy Analytics
# ============================================================

DEBUT = time.perf_counter()

ETAPE = "P09_REC10G_FIX10A"

ROOT = Path(r"C:\France_Energy_Analytics\P09_Solaire")

SOURCE = (
    ROOT
    / "transfert_p09_v1_1"
    / "donnees_navicat"
    / "fait_p09_solaire_national.csv"
)

DESTINATION = ROOT / "restauration_mongodb_p09" / "FIX10A"

FICHIER_EXTRACTION = (
    DESTINATION / "p09_national_19_documents_a_restaurer.csv"
)

FICHIER_CONTROLES = (
    DESTINATION / "controles_fix10a.csv"
)

FICHIER_MANIFESTE = (
    DESTINATION / "manifeste_restauration_fix10a.json"
)

IDS_CIBLES = {
    4174, 6730, 6731, 6739, 6807,
    6826, 7646, 7835, 8723, 8748,
    8771, 8892, 15305, 22405, 22653,
    23436, 24092, 31071, 37891
}

NOMBRE_LIGNES_ATTENDU = 43824
NOMBRE_COLONNES_ATTENDU = 101

CONTROLES = []


# ============================================================
# 1. FONCTIONS UTILITAIRES
# ============================================================

def sha256_fichier(chemin):
    empreinte = hashlib.sha256()

    with chemin.open("rb") as fichier:
        for bloc in iter(
            lambda: fichier.read(1024 * 1024),
            b""
        ):
            empreinte.update(bloc)

    return empreinte.hexdigest()


def verifier(nom, attendu, observe):
    conforme = attendu == observe

    CONTROLES.append({
        "controle": nom,
        "attendu": attendu,
        "observe": observe,
        "statut": (
            "CONFORME" if conforme
            else "NON_CONFORME"
        )
    })

    print(
        f"[{'OK' if conforme else 'ERREUR'}] "
        f"{nom} | attendu={attendu} | observe={observe}"
    )

    return conforme


def arreter_si_anomalies():
    anomalies = [
        c for c in CONTROLES
        if c["statut"] != "CONFORME"
    ]

    if anomalies:
        raise RuntimeError(
            f"{len(anomalies)} controle(s) non conforme(s). "
            "Procedure interrompue."
        )


print("=" * 75)
print(ETAPE)
print("EXTRACTION SECURISEE DES DOCUMENTS NATIONAUX")
print("=" * 75)

print("\nSource :", SOURCE)
print("Destination :", DESTINATION)


# ============================================================
# 2. VERIFICATION DU FICHIER ORIGINAL
# ============================================================

print("\n--- VERIFICATION DE LA SOURCE ---")

verifier(
    "Fichier source disponible",
    True,
    SOURCE.is_file()
)

verifier(
    "Nombre d'identifiants cibles",
    19,
    len(IDS_CIBLES)
)

arreter_si_anomalies()

TAILLE_SOURCE = SOURCE.stat().st_size
SHA256_SOURCE_AVANT = sha256_fichier(SOURCE)

print("Taille source :", TAILLE_SOURCE, "octets")
print("SHA256 source :", SHA256_SOURCE_AVANT)


# ============================================================
# 3. LECTURE ET EXTRACTION
# ============================================================

print("\n--- LECTURE DU CSV NATIONAL ---")

lignes_extraites = []
compteur_ids = Counter()

nombre_lignes = 0
lignes_invalides = 0
identifiants_invalides = 0

with SOURCE.open(
    "r",
    encoding="utf-8-sig",
    newline=""
) as fichier:

    lecteur = csv.reader(
        fichier,
        delimiter=";",
        quotechar='"'
    )

    colonnes = next(lecteur)

    verifier(
        "Nombre de colonnes source",
        NOMBRE_COLONNES_ATTENDU,
        len(colonnes)
    )

    verifier(
        "Unicite des noms de colonnes",
        len(colonnes),
        len(set(colonnes))
    )

    verifier(
        "Presence du champ id_heure",
        True,
        "id_heure" in colonnes
    )

    verifier(
        "Presence du champ date_heure_utc",
        True,
        "date_heure_utc" in colonnes
    )

    verifier(
        "Absence du champ parasite nav_result",
        False,
        "nav_result" in colonnes
    )

    verifier(
        "Absence du champ MongoDB _id",
        False,
        "_id" in colonnes
    )

    arreter_si_anomalies()

    index_id = colonnes.index("id_heure")

    for ligne in lecteur:

        nombre_lignes += 1

        if len(ligne) != len(colonnes):
            lignes_invalides += 1
            continue

        try:
            id_heure = int(ligne[index_id])

        except (ValueError, TypeError):
            identifiants_invalides += 1
            continue

        compteur_ids[id_heure] += 1

        if id_heure in IDS_CIBLES:
            lignes_extraites.append(ligne)


# ============================================================
# 4. CONTROLES DE LA SOURCE ET DE L'EXTRACTION
# ============================================================

print("\n--- CONTROLES DE CONFORMITE ---")

verifier(
    "Nombre total de lignes source",
    NOMBRE_LIGNES_ATTENDU,
    nombre_lignes
)

verifier(
    "Lignes de structure invalide",
    0,
    lignes_invalides
)

verifier(
    "Identifiants invalides",
    0,
    identifiants_invalides
)

verifier(
    "Nombre d'identifiants distincts",
    NOMBRE_LIGNES_ATTENDU,
    len(compteur_ids)
)

verifier(
    "Nombre de groupes d'identifiants dupliques",
    0,
    sum(
        1 for nombre in compteur_ids.values()
        if nombre > 1
    )
)

verifier(
    "Borne minimale id_heure",
    1,
    min(compteur_ids, default=None)
)

verifier(
    "Borne maximale id_heure",
    43824,
    max(compteur_ids, default=None)
)

verifier(
    "Calendrier horaire complet",
    True,
    set(compteur_ids) == set(range(1, 43825))
)

verifier(
    "Nombre de lignes extraites",
    19,
    len(lignes_extraites)
)

ids_extraits = [
    int(ligne[index_id])
    for ligne in lignes_extraites
]

verifier(
    "Nombre d'identifiants extraits distincts",
    19,
    len(set(ids_extraits))
)

verifier(
    "Correspondance exacte des identifiants cibles",
    sorted(IDS_CIBLES),
    sorted(ids_extraits)
)

verifier(
    "Lignes extraites comportant 101 champs",
    19,
    sum(
        len(ligne) == NOMBRE_COLONNES_ATTENDU
        for ligne in lignes_extraites
    )
)

SHA256_SOURCE_APRES_LECTURE = sha256_fichier(SOURCE)

verifier(
    "Integrite de la source apres lecture",
    SHA256_SOURCE_AVANT,
    SHA256_SOURCE_APRES_LECTURE
)

arreter_si_anomalies()


# ============================================================
# 5. PREPARATION DE LA DESTINATION
# ============================================================

print("\n--- PREPARATION DES EXPORTS ---")

DESTINATION.mkdir(
    parents=True,
    exist_ok=True
)

fichiers_existants = [
    str(chemin)
    for chemin in (
        FICHIER_EXTRACTION,
        FICHIER_CONTROLES,
        FICHIER_MANIFESTE
    )
    if chemin.exists()
]

verifier(
    "Absence de fichiers a ecraser",
    0,
    len(fichiers_existants)
)

arreter_si_anomalies()

lignes_extraites.sort(
    key=lambda ligne: int(ligne[index_id])
)


# ============================================================
# 6. EXPORT DES 19 ENREGISTREMENTS
# ============================================================

with FICHIER_EXTRACTION.open(
    "x",
    encoding="utf-8",
    newline=""
) as fichier:

    redacteur = csv.writer(
        fichier,
        delimiter=";",
        quotechar='"',
        lineterminator="\n",
        quoting=csv.QUOTE_MINIMAL
    )

    redacteur.writerow(colonnes)
    redacteur.writerows(lignes_extraites)

print("Extraction enregistree :", FICHIER_EXTRACTION)


# ============================================================
# 7. RELECTURE ET VALIDATION DE L'EXPORT
# ============================================================

print("\n--- VALIDATION DU FICHIER EXTRAIT ---")

with FICHIER_EXTRACTION.open(
    "r",
    encoding="utf-8",
    newline=""
) as fichier:

    lecteur = csv.reader(
        fichier,
        delimiter=";",
        quotechar='"'
    )

    colonnes_exportees = next(lecteur)
    lignes_exportees = list(lecteur)

verifier(
    "Nombre de colonnes exportees",
    101,
    len(colonnes_exportees)
)

verifier(
    "Conservation exacte des en-tetes",
    True,
    colonnes_exportees == colonnes
)

verifier(
    "Nombre de lignes exportees",
    19,
    len(lignes_exportees)
)

verifier(
    "Conservation exacte des valeurs originales",
    True,
    lignes_exportees == lignes_extraites
)

verifier(
    "Nombre de champs metier exportes",
    1919,
    sum(len(ligne) for ligne in lignes_exportees)
)

SHA256_SOURCE_FINAL = sha256_fichier(SOURCE)

verifier(
    "Integrite finale du CSV source",
    SHA256_SOURCE_AVANT,
    SHA256_SOURCE_FINAL
)

arreter_si_anomalies()


# ============================================================
# 8. EXPORT DES CONTROLES
# ============================================================

with FICHIER_CONTROLES.open(
    "x",
    encoding="utf-8",
    newline=""
) as fichier:

    redacteur = csv.DictWriter(
        fichier,
        fieldnames=[
            "controle",
            "attendu",
            "observe",
            "statut"
        ],
        delimiter=";",
        lineterminator="\n"
    )

    redacteur.writeheader()
    redacteur.writerows(CONTROLES)

SHA256_EXTRACTION = sha256_fichier(FICHIER_EXTRACTION)
SHA256_CONTROLES = sha256_fichier(FICHIER_CONTROLES)

nombre_controles = len(CONTROLES)

controles_valides = sum(
    c["statut"] == "CONFORME"
    for c in CONTROLES
)

duree = round(time.perf_counter() - DEBUT, 2)


# ============================================================
# 9. MANIFESTE DE RESTAURATION
# ============================================================

manifeste = {
    "etape": ETAPE,
    "date_execution_utc": datetime.now(
        timezone.utc
    ).isoformat(),

    "source": {
        "fichier": str(SOURCE),
        "taille_octets": TAILLE_SOURCE,
        "sha256": SHA256_SOURCE_FINAL,
        "lignes": nombre_lignes,
        "colonnes": len(colonnes)
    },

    "extraction": {
        "fichier": str(FICHIER_EXTRACTION),
        "taille_octets": FICHIER_EXTRACTION.stat().st_size,
        "sha256": SHA256_EXTRACTION,
        "lignes": len(lignes_exportees),
        "colonnes": len(colonnes_exportees),
        "identifiants": sorted(ids_extraits)
    },

    "rapport_controles": {
        "fichier": str(FICHIER_CONTROLES),
        "sha256": SHA256_CONTROLES
    },

    "controles_valides": controles_valides,
    "controles_total": nombre_controles,

    "modification_source": False,
    "modification_mongodb": False,
    "modification_mysql": False,
    "imputation": False,

    "duree_secondes": duree,

    "statut": "FIX10A_EXTRACTION_VALIDEE"
}

with FICHIER_MANIFESTE.open(
    "x",
    encoding="utf-8"
) as fichier:

    json.dump(
        manifeste,
        fichier,
        ensure_ascii=False,
        indent=4
    )


# ============================================================
# 10. RESULTAT FINAL
# ============================================================

print("\n--- DOCUMENTS EXTRAITS ---")

index_date = colonnes.index("date_heure_utc")

for ligne in lignes_exportees:
    print(
        f"id_heure={ligne[index_id]:>5} | "
        f"date_heure_utc={ligne[index_date]}"
    )

print("\n" + "=" * 75)
print("BILAN FINAL")
print("=" * 75)

print("Lignes source             :", nombre_lignes)
print("Colonnes source           :", len(colonnes))
print("Documents extraits        :", len(lignes_exportees))
print("Champs par document       :", len(colonnes_exportees))
print("Total champs extraits     :", 1919)
print("Controles valides         :", controles_valides)
print("Controles total           :", nombre_controles)
print("SHA256 source             :", SHA256_SOURCE_FINAL)
print("SHA256 extraction         :", SHA256_EXTRACTION)
print("SHA256 controles          :", SHA256_CONTROLES)
print("SHA256 manifeste          :", sha256_fichier(FICHIER_MANIFESTE))
print("Modification source       : NON")
print("Modification MongoDB      : NON")
print("Modification MySQL        : NON")
print("Imputation                : NON")
print("Duree (secondes)          :", duree)
print("Statut                    : FIX10A_EXTRACTION_VALIDEE")
print("=" * 75)

print("\nFICHIERS GENERES :")

for chemin in (
    FICHIER_EXTRACTION,
    FICHIER_CONTROLES,
    FICHIER_MANIFESTE
):
    print("-", chemin)
