
import csv
import json
import math
import re
import time
import getpass
import unicodedata

from pathlib import Path
from datetime import datetime
from itertools import product
from collections import Counter

import mysql.connector
from openpyxl import load_workbook


# ============================================================
# 1. CONFIGURATION
# ============================================================

DEBUT = time.perf_counter()

BASE = Path(r"C:\France_Energy_Analytics")

DOSSIER = BASE / (
    "validation_kpi_tableau_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

DOSSIER.mkdir(exist_ok=False)

FICHIERS = {
    "national": BASE / "CTRL04_KPI_nationaux.xlsx",
    "regional": BASE / "CTRL05_KPI_regionaux.xlsx"
}

MODES = ["principal", "strict"]
ANNEES = list(range(2021, 2026))

TOL_REL = 1e-10
TOL_ABS = 1e-7

CONTROLES = []
COMPARAISONS = []


# ============================================================
# 2. FONCTIONS UTILITAIRES
# ============================================================

def controle(nom, condition, detail=""):
    statut = "OK" if condition else "ECHEC"

    CONTROLES.append({
        "controle": nom,
        "statut": statut,
        "detail": str(detail)
    })

    print(f"[{statut}] {nom} : {detail}")


def normaliser(valeur):
    texte = unicodedata.normalize("NFKD", str(valeur))

    texte = "".join(
        c for c in texte
        if not unicodedata.combining(c)
    )

    texte = texte.casefold().strip()

    return re.sub(r"\s+", " ", texte)


def nombre(valeur):
    if valeur is None:
        return None

    if isinstance(valeur, bool):
        raise ValueError("Booleen inattendu dans un KPI")

    if not isinstance(valeur, (int, float)):
        raise ValueError(f"Valeur non numerique : {valeur}")

    resultat = float(valeur)

    if not math.isfinite(resultat):
        raise ValueError(f"Valeur non finie : {valeur}")

    return resultat


def ratio(a, b):
    if a is None or b is None or b <= 0:
        return None

    return float(a) / float(b)


def convertir(a, facteur):
    return None if a is None else float(a) / facteur


def comparer(a, b):
    if a is None or b is None:
        return a is None and b is None

    return math.isclose(
        float(a),
        float(b),
        rel_tol=TOL_REL,
        abs_tol=TOL_ABS
    )


def exporter_csv(nom, donnees):
    if not donnees:
        return

    with (DOSSIER / nom).open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(donnees[0].keys()),
            delimiter=";"
        )

        writer.writeheader()
        writer.writerows(donnees)


# ============================================================
# 3. LECTURE DES EXPORTS TABLEAU
# ============================================================

def lire_excel(niveau, fichier):

    regional = niveau == "regional"

    lignes_attendues = 120 if regional else 10
    dimensions = 3 if regional else 2

    codes_attendus = (
        list(range(13, 27))
        if regional
        else list(range(1, 13))
    )

    wb = load_workbook(fichier, data_only=True)

    try:
        if len(wb.worksheets) != 1:
            raise ValueError("Nombre de feuilles inattendu")

        ws = wb.worksheets[0]

        if ws.max_row != lignes_attendues + 1:
            raise ValueError("Nombre de lignes inattendu")

        if ws.max_column != dimensions + len(codes_attendus):
            raise ValueError("Nombre de colonnes inattendu")

        entetes = [
            c.value for c in ws[1]
        ]

        if entetes[0] != "Mode":
            raise ValueError("Colonne Mode absente")

        if regional and entetes[1] != "Region":
            raise ValueError("Colonne Region absente")

        if entetes[dimensions - 1] != "Annee (Dim Calendrier)":
            raise ValueError("Colonne Annee inattendue")

        codes = []

        for entete in entetes[dimensions:]:

            match = re.match(
                r"^CC(\d{2})\b",
                str(entete)
            )

            if not match:
                raise ValueError(
                    f"Entete KPI invalide : {entete}"
                )

            codes.append(int(match.group(1)))

        if sorted(codes) != codes_attendus:
            raise ValueError("Liste des KPI incorrecte")

        # Reconstruction exacte des cellules fusionnees

        fusion = {}

        for plage in ws.merged_cells.ranges:

            valeur = ws.cell(
                plage.min_row,
                plage.min_col
            ).value

            for ligne in range(
                plage.min_row,
                plage.max_row + 1
            ):
                for colonne in range(
                    plage.min_col,
                    plage.max_col + 1
                ):
                    fusion[(ligne, colonne)] = valeur

        def lire_cellule(ligne, colonne):
            return fusion.get(
                (ligne, colonne),
                ws.cell(ligne, colonne).value
            )

        resultats = {}

        for ligne in range(2, ws.max_row + 1):

            mode = normaliser(
                lire_cellule(ligne, 1)
            )

            region = (
                normaliser(lire_cellule(ligne, 2))
                if regional
                else ""
            )

            annee = int(
                lire_cellule(ligne, dimensions)
            )

            if mode not in MODES or annee not in ANNEES:
                raise ValueError("Dimension inattendue")

            if regional and region in ("", "none"):
                raise ValueError("Region manquante")

            cle = (mode, region, annee)

            if cle in resultats:
                raise ValueError(f"Doublon Excel : {cle}")

            resultats[cle] = {}

            for colonne, code in enumerate(
                codes,
                start=dimensions + 1
            ):

                cellule = ws.cell(ligne, colonne)

                resultats[cle][code] = {
                    "valeur": nombre(cellule.value),
                    "cellule": cellule.coordinate,
                    "indicateur": entetes[colonne - 1]
                }

        controle(
            f"Structure Excel {niveau}",
            len(resultats) == lignes_attendues,
            f"{len(resultats)} lignes, {len(codes)} KPI"
        )

        return resultats

    finally:
        wb.close()


# ============================================================
# 4. RECALCUL INDEPENDANT MYSQL
# ============================================================

def recalculer_sql(cur, niveau):

    regional = niveau == "regional"

    table = (
        "fait_energie_regionale"
        if regional
        else "fait_energie_nationale"
    )

    region_select = (
        "r.region AS region,"
        if regional
        else "'' AS region,"
    )

    region_join = (
        "JOIN dim_region r ON r.code_region = f.code_region"
        if regional
        else ""
    )

    region_group = (
        ", r.region"
        if regional
        else ""
    )

    habitants = """
        , SUM(f.consommation_estimee_kwh_par_habitant)
            AS consommation_habitant

        , SUM(f.production_estimee_kwh_par_habitant)
            AS production_habitant
    """ if regional else ""

    requete = f"""
        SELECT
            m.mode,
            {region_select}
            d.annee,

            COUNT(*) AS heures,

            COUNT(f.energie_consommation_estimee_mwh)
                AS heures_consommation,

            COUNT(f.energie_production_estimee_mwh)
                AS heures_production,

            COUNT(f.energie_production_renouvelable_estimee_mwh)
                AS heures_renouvelables,

            SUM(f.energie_consommation_estimee_mwh)
                AS consommation,

            SUM(f.energie_production_estimee_mwh)
                AS production,

            SUM(f.energie_production_renouvelable_estimee_mwh)
                AS renouvelables,

            SUM(
                CASE
                    WHEN f.energie_production_estimee_mwh
                         IS NOT NULL
                    THEN f.energie_production_renouvelable_estimee_mwh
                END
            ) AS renouvelables_communes,

            SUM(
                CASE
                    WHEN f.energie_production_renouvelable_estimee_mwh
                         IS NOT NULL
                    THEN f.energie_production_estimee_mwh
                END
            ) AS production_renouvelables_commune,

            SUM(
                CASE
                    WHEN f.energie_consommation_estimee_mwh
                         IS NOT NULL
                    THEN f.energie_production_estimee_mwh
                END
            ) AS production_commune,

            SUM(
                CASE
                    WHEN f.energie_production_estimee_mwh
                         IS NOT NULL
                    THEN f.energie_consommation_estimee_mwh
                END
            ) AS consommation_commune,

            SUM(
                f.energie_production_estimee_mwh
                - f.energie_consommation_estimee_mwh
            ) AS solde

            {habitants}

        FROM {table} f

        JOIN dim_mode m
            ON m.id_mode = f.id_mode

        JOIN dim_calendrier d
            ON d.id_heure = f.id_heure

        {region_join}

        GROUP BY m.mode, d.annee {region_group}

        ORDER BY m.mode, region, d.annee
    """

    cur.execute(requete)

    resultats = {}

    for ligne in cur.fetchall():

        cle = (
            normaliser(ligne["mode"]),
            normaliser(ligne["region"]),
            int(ligne["annee"])
        )

        c = ligne["consommation"]
        p = ligne["production"]
        r = ligne["renouvelables"]
        h = ligne["heures"]

        heures_attendues = (
            8784 if cle[2] == 2024 else 8760
        )

        if h != heures_attendues:
            raise ValueError(
                f"Nombre d'heures incorrect : {cle}, {h}"
            )

        valeurs = [
            convertir(c, 1000),
            convertir(c, 1000000),

            convertir(p, 1000),
            convertir(p, 1000000),

            convertir(r, 1000),
            convertir(r, 1000000),

            ratio(
                ligne["renouvelables_communes"],
                ligne["production_renouvelables_commune"]
            ),

            ratio(
                ligne["production_commune"],
                ligne["consommation_commune"]
            ),

            convertir(ligne["solde"], 1000000),

            ratio(ligne["heures_consommation"], h),

            ratio(ligne["heures_production"], h),

            ratio(ligne["heures_renouvelables"], h)
        ]

        if regional:
            valeurs.extend([
                convertir(ligne["consommation_habitant"], 1),
                convertir(ligne["production_habitant"], 1)
            ])

        premier_code = 13 if regional else 1

        if cle in resultats:
            raise ValueError(f"Doublon SQL : {cle}")

        resultats[cle] = {
            premier_code + i: valeur
            for i, valeur in enumerate(valeurs)
        }

    controle(
        f"Recalcul SQL {niveau}",
        len(resultats) == (120 if regional else 10),
        f"{len(resultats)} combinaisons"
    )

    return resultats


# ============================================================
# 5. COMPARAISON TABLEAU / MYSQL
# ============================================================

def comparer_resultats(niveau, excel, sql, cles_attendues):

    controle(
        f"Exhaustivite des cles Excel {niveau}",
        set(excel) == cles_attendues,
        f"{len(excel)} cles"
    )

    controle(
        f"Exhaustivite des cles MySQL {niveau}",
        set(sql) == cles_attendues,
        f"{len(sql)} cles"
    )

    controle(
        f"Correspondance des cles {niveau}",
        set(excel) == set(sql),
        f"Excel={len(excel)}, MySQL={len(sql)}"
    )

    debut = len(COMPARAISONS)

    for cle in sorted(set(excel) & set(sql)):

        mode, region, annee = cle

        for code, cellule in excel[cle].items():

            a = cellule["valeur"]
            b = sql[cle][code]

            ok = comparer(a, b)

            ecart = (
                abs(a - b)
                if a is not None and b is not None
                else None
            )

            COMPARAISONS.append({
                "niveau": niveau,
                "mode": mode,
                "region": region,
                "annee": annee,
                "code_kpi": f"CC{code:02d}",
                "indicateur": cellule["indicateur"],
                "cellule_excel": cellule["cellule"],
                "valeur_tableau": a,
                "valeur_mysql": b,
                "ecart_absolu": ecart,
                "statut": "OK" if ok else "ECHEC"
            })

    lignes = COMPARAISONS[debut:]

    erreurs = sum(
        x["statut"] != "OK"
        for x in lignes
    )

    attendu = 1680 if niveau == "regional" else 120

    controle(
        f"Comparaison numerique {niveau}",
        len(lignes) == attendu and erreurs == 0,
        f"{len(lignes)} valeurs, {erreurs} ecarts"
    )


# ============================================================
# 6. EXECUTION PRINCIPALE
# ============================================================

connexion = None
cur = None
erreur_fatale = None

try:

    print("\n=== VALIDATION KPI TABLEAU / MYSQL ===\n")

    exports = {}

    for niveau, fichier in FICHIERS.items():

        if not fichier.is_file():
            raise FileNotFoundError(fichier)

        exports[niveau] = lire_excel(
            niveau,
            fichier
        )

    print("\n=== CONNEXION MYSQL ===\n")

    mot_de_passe = getpass.getpass(
        "Mot de passe MySQL root : "
    )

    connexion = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password=mot_de_passe,
        database="france_energy_analytics",
        charset="utf8mb4",
        autocommit=False,
        use_pure=True
    )

    del mot_de_passe

    cur = connexion.cursor(dictionary=True)

    cur.execute("SET SESSION time_zone = '+00:00'")

    connexion.start_transaction(
        readonly=True,
        consistent_snapshot=True,
        isolation_level="REPEATABLE READ"
    )

    controle(
        "Transaction MySQL en lecture seule",
        True,
        "Connexion et transaction ouvertes"
    )

    cur.execute(
        "SELECT region FROM dim_region"
    )

    regions = [
        normaliser(x["region"])
        for x in cur.fetchall()
    ]

    controle(
        "Referentiel des regions",
        len(regions) == 12
        and len(set(regions)) == 12,
        f"{len(regions)} regions"
    )

    cles_nationales = set(
        product(MODES, [""], ANNEES)
    )

    cles_regionales = set(
        product(MODES, regions, ANNEES)
    )

    print("\n=== RECALCUL DES KPI ===\n")

    sql_national = recalculer_sql(
        cur,
        "national"
    )

    sql_regional = recalculer_sql(
        cur,
        "regional"
    )

    print("\n=== COMPARAISON DES RESULTATS ===\n")

    comparer_resultats(
        "national",
        exports["national"],
        sql_national,
        cles_nationales
    )

    comparer_resultats(
        "regional",
        exports["regional"],
        sql_regional,
        cles_regionales
    )

    controle(
        "Nombre total de valeurs comparees",
        len(COMPARAISONS) == 1800,
        len(COMPARAISONS)
    )

    compte_kpi = Counter(
        x["code_kpi"]
        for x in COMPARAISONS
    )

    controle(
        "Exhaustivite des 26 KPI",
        compte_kpi == Counter({
            f"CC{i:02d}": 10 if i <= 12 else 120
            for i in range(1, 27)
        }),
        f"{len(compte_kpi)} KPI"
    )

except Exception as exc:

    erreur_fatale = str(exc)

    controle(
        "Execution du script",
        False,
        erreur_fatale
    )

finally:

    if connexion is not None:

        try:
            connexion.rollback()
        finally:
            if cur is not None:
                cur.close()

            connexion.close()


# ============================================================
# 7. BILAN ET EXPORTS
# ============================================================

erreurs = [
    x for x in COMPARAISONS
    if x["statut"] != "OK"
]

controles_echoues = [
    x for x in CONTROLES
    if x["statut"] != "OK"
]

ecarts = [
    x["ecart_absolu"]
    for x in COMPARAISONS
    if x["ecart_absolu"] is not None
]

reussite = (
    erreur_fatale is None
    and len(COMPARAISONS) == 1800
    and len(erreurs) == 0
    and len(controles_echoues) == 0
)

statut = (
    "VALIDATION_KPI_TABLEAU_REUSSIE"
    if reussite
    else "VALIDATION_KPI_TABLEAU_ECHEC"
)

bilan = {
    "statut": statut,

    "kpi_distincts": len({
        x["code_kpi"]
        for x in COMPARAISONS
    }),

    "valeurs_nationales": sum(
        x["niveau"] == "national"
        for x in COMPARAISONS
    ),

    "valeurs_regionales": sum(
        x["niveau"] == "regional"
        for x in COMPARAISONS
    ),

    "valeurs_comparees": len(COMPARAISONS),

    "valeurs_conformes": (
        len(COMPARAISONS) - len(erreurs)
    ),

    "ecarts_significatifs": len(erreurs),

    "ecart_absolu_maximal": (
        max(ecarts) if ecarts else None
    ),

    "tolerance_relative": TOL_REL,
    "tolerance_absolue": TOL_ABS,

    "controles": len(CONTROLES),

    "controles_echoues": len(controles_echoues),

    "modification_mysql": False,
    "modification_mongodb": False,
    "modification_excel": False,

    "erreur_fatale": erreur_fatale,

    "duree_secondes": round(
        time.perf_counter() - DEBUT,
        2
    )
}

exporter_csv(
    "comparaison_kpi_tableau_mysql.csv",
    COMPARAISONS
)

exporter_csv(
    "controles_validation_tableau.csv",
    CONTROLES
)

if erreurs:
    exporter_csv(
        "ecarts_kpi_tableau_mysql.csv",
        erreurs
    )

with (DOSSIER / "bilan_validation_tableau.json").open(
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        bilan,
        f,
        ensure_ascii=False,
        indent=4
    )

print("\n" + "=" * 70)
print("BILAN FINAL")
print("=" * 70)

print(
    json.dumps(
        bilan,
        ensure_ascii=False,
        indent=4
    )
)

print("\nDossier des resultats :", DOSSIER)

if not reussite:
    raise SystemExit(1)
