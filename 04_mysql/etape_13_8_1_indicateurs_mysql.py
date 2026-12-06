
import csv
import json
import math
import time
from pathlib import Path
from datetime import datetime
from collections import Counter
from getpass import getpass

import mysql.connector


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(r"C:\France_Energy_Analytics")
DATABASE = "france_energy_analytics"

OUTPUT = ROOT / (
    "validation_indicateurs_mysql_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

OUTPUT.mkdir(exist_ok=False)

START = time.perf_counter()

REL_TOL = 1e-10
ABS_TOL_MWH = 1e-5
ABS_TOL_KWH = 1e-6

YEARS = {
    2021: 8760,
    2022: 8760,
    2023: 8760,
    2024: 8784,
    2025: 8760
}

REGIONS = {
    "11", "24", "27", "28",
    "32", "44", "52", "53",
    "75", "76", "84", "93"
}

MODES = {
    1: "principal",
    2: "strict"
}

MEASURES = {
    "Consommation": "energie_consommation_estimee_mwh",
    "Production": "energie_production_estimee_mwh"
}

CONTROLS = []
RESULTS = []
MODE_COMPARISONS = []

summary = {
    "statut": "VALIDATION_INDICATEURS_MYSQL_ECHOUEE"
}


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


def close_enough(a, b, absolute_tolerance):
    if a is None or b is None:
        return a is None and b is None

    return math.isclose(
        float(a),
        float(b),
        rel_tol=REL_TOL,
        abs_tol=absolute_tolerance
    )


def write_csv(name, rows):
    if not rows:
        return

    with (OUTPUT / name).open(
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
# CONNEXION
# ============================================================

print("=" * 70)
print("13.8.1 - VALIDATION INDEPENDANTE DES INDICATEURS")
print("=" * 70)

user = input("Utilisateur MySQL [root] : ").strip() or "root"
password = getpass("Mot de passe MySQL : ")

sql = None
cursor = None

try:
    sql = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user=user,
        password=password,
        database=DATABASE,
        charset="utf8mb4",
        autocommit=False
    )

    cursor = sql.cursor()

    cursor.execute("SET SESSION time_zone = '+00:00'")

    sql.start_transaction(
        readonly=True,
        consistent_snapshot=True,
        isolation_level="REPEATABLE READ"
    )

    check("Connexion MySQL en lecture seule", True)

    # ========================================================
    # REFERENTIELS DE POPULATION
    # ========================================================

    print("\nREFERENTIELS DE POPULATION")

    cursor.execute("""
        SELECT annee, population_totale
        FROM dim_population_nationale
    """)

    population_nationale = dict(cursor.fetchall())

    check(
        "Population nationale : 5 annees",
        set(population_nationale) == set(YEARS)
        and all(p > 0 for p in population_nationale.values())
    )

    cursor.execute("""
        SELECT code_region, annee, population_totale
        FROM dim_population_regionale
    """)

    population_regionale = {
        (region, annee): population
        for region, annee, population in cursor.fetchall()
    }

    check(
        "Population regionale : 60 couples region-annee",
        set(population_regionale) == {
            (region, annee)
            for region in REGIONS
            for annee in YEARS
        }
        and all(p > 0 for p in population_regionale.values())
    )

    # ========================================================
    # INDICATEURS DE REFERENCE
    # ========================================================

    print("\nINDICATEURS DE REFERENCE")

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

    reference = {}

    for row in cursor.fetchall():
        key = tuple(row[:5])

        if key in reference:
            raise RuntimeError(
                f"Indicateur duplique : {key}"
            )

        reference[key] = {
            "heures_attendues": row[5],
            "heures_valides": row[6],
            "energie_mwh": row[7],
            "population": row[8],
            "kwh_habitant": row[9],
            "annee_complete": bool(row[10])
        }

    expected_keys = set()

    for mode in MODES.values():
        for indicateur in MEASURES:
            for annee in YEARS:

                expected_keys.add((
                    "national", mode,
                    indicateur, annee, None
                ))

                for region in REGIONS:
                    expected_keys.add((
                        "regional", mode,
                        indicateur, annee, region
                    ))

    check(
        "260 indicateurs de reference",
        len(reference) == 260
        and set(reference) == expected_keys
    )

    # ========================================================
    # AGREGATIONS INDEPENDANTES MYSQL
    # ========================================================

    print("\nRECALCUL DES INDICATEURS HORAIRES")

    calculated = {}

    for niveau in ("national", "regional"):

        if niveau == "national":
            table = "fait_energie_nationale"
            region_select = "NULL AS code_region"
            region_group = ""

        else:
            table = "fait_energie_regionale"
            region_select = "code_region"
            region_group = ", code_region"

        for indicateur, column in MEASURES.items():

            query = f"""
                SELECT
                    id_mode,
                    annee,
                    {region_select},
                    COUNT(*) AS heures_attendues,
                    COUNT(`{column}`) AS heures_valides,
                    SUM(`{column}`) AS energie_mwh,
                    MIN(population_totale),
                    MAX(population_totale)
                FROM `{table}`
                GROUP BY id_mode, annee {region_group}
            """

            cursor.execute(query)
            rows = cursor.fetchall()

            expected_groups = (
                10 if niveau == "national" else 120
            )

            check(
                f"{niveau} - {indicateur} : "
                f"{len(rows)} groupes",
                len(rows) == expected_groups
            )

            for row in rows:

                (
                    id_mode,
                    annee,
                    region,
                    expected_hours,
                    valid_hours,
                    energy,
                    min_population,
                    max_population
                ) = row

                key = (
                    niveau,
                    MODES[id_mode],
                    indicateur,
                    annee,
                    region
                )

                if key in calculated:
                    raise RuntimeError(
                        f"Agregat duplique : {key}"
                    )

                if niveau == "national":
                    population = population_nationale[annee]
                else:
                    population = population_regionale[
                        (region, annee)
                    ]

                if not (
                    min_population
                    == max_population
                    == population
                ):
                    raise RuntimeError(
                        f"Population horaire incoherente : {key}"
                    )

                if expected_hours != YEARS[annee]:
                    raise RuntimeError(
                        f"Calendrier incomplet : {key}"
                    )

                if not 0 <= valid_hours <= expected_hours:
                    raise RuntimeError(
                        f"Heures valides incoherentes : {key}"
                    )

                if energy is None or not math.isfinite(energy):
                    raise RuntimeError(
                        f"Energie invalide : {key}"
                    )

                complete = (
                    valid_hours == expected_hours
                )

                kwh = (
                    energy * 1000 / population
                    if (niveau == "regional" or complete) else None
                )

                calculated[key] = {
                    "heures_attendues": expected_hours,
                    "heures_valides": valid_hours,
                    "energie_mwh": float(energy),
                    "population": population,
                    "kwh_habitant": kwh,
                    "annee_complete": complete
                }

    check(
        "260 indicateurs recalcules",
        set(calculated) == expected_keys
    )

    # ========================================================
    # COMPARAISON DES INDICATEURS
    # ========================================================

    print("\nCOMPARAISON DES INDICATEURS")

    max_energy_error = 0.0
    max_kwh_error = 0.0
    failures = 0

    for key in sorted(
        expected_keys,
        key=lambda k: tuple(
            "" if v is None else str(v) for v in k
        )
    ):

        niveau, mode, indicateur, annee, region = key

        ref = reference[key]
        calc = calculated[key]

        energy_error = abs(
            calc["energie_mwh"] - ref["energie_mwh"]
        )

        max_energy_error = max(
            max_energy_error,
            energy_error
        )

        if (
            calc["kwh_habitant"] is not None
            and ref["kwh_habitant"] is not None
        ):
            kwh_error = abs(
                calc["kwh_habitant"]
                - ref["kwh_habitant"]
            )

            max_kwh_error = max(
                max_kwh_error, kwh_error
            )

        else:
            kwh_error = None

        checks = {
            "heures_attendues": (
                calc["heures_attendues"]
                == ref["heures_attendues"]
            ),
            "heures_valides": (
                calc["heures_valides"]
                == ref["heures_valides"]
            ),
            "energie": close_enough(
                calc["energie_mwh"],
                ref["energie_mwh"],
                ABS_TOL_MWH
            ),
            "population": (
                calc["population"]
                == ref["population"]
            ),
            "kwh_habitant": close_enough(
                calc["kwh_habitant"],
                ref["kwh_habitant"],
                ABS_TOL_KWH
            ),
            "annee_complete": (
                calc["annee_complete"]
                == ref["annee_complete"]
            )
        }

        valid = all(checks.values())

        if not valid:
            failures += 1

            print(
                f"[ECHEC] {key} : "
                f"{[k for k, v in checks.items() if not v]}"
            )

        RESULTS.append({
            "niveau": niveau,
            "mode": mode,
            "indicateur": indicateur,
            "annee": annee,
            "code_region": region,
            "heures_attendues_reference": ref["heures_attendues"],
            "heures_attendues_mysql": calc["heures_attendues"],
            "heures_valides_reference": ref["heures_valides"],
            "heures_valides_mysql": calc["heures_valides"],
            "energie_reference_mwh": ref["energie_mwh"],
            "energie_mysql_mwh": calc["energie_mwh"],
            "ecart_absolu_mwh": energy_error,
            "population_reference": ref["population"],
            "population_mysql": calc["population"],
            "kwh_habitant_reference": ref["kwh_habitant"],
            "kwh_habitant_mysql": calc["kwh_habitant"],
            "ecart_absolu_kwh_habitant": kwh_error,
            "annee_complete_reference": ref["annee_complete"],
            "annee_complete_mysql": calc["annee_complete"],
            "controles_valides": sum(checks.values()),
            "statut": "OK" if valid else "ECHEC"
        })

    check(
        f"Indicateurs conformes : {260 - failures}/260",
        failures == 0
    )

    # ========================================================
    # COMPARAISON PRINCIPAL / STRICT
    # ========================================================

    print("\nCOMPARAISON DES MODES ANALYTIQUES")

    for key, principal in calculated.items():

        niveau, mode, indicateur, annee, region = key

        if mode != "principal":
            continue

        strict_key = (
            niveau,
            "strict",
            indicateur,
            annee,
            region
        )

        strict = calculated[strict_key]

        lost_hours = (
            principal["heures_valides"]
            - strict["heures_valides"]
        )

        energy_difference = (
            principal["energie_mwh"]
            - strict["energie_mwh"]
        )

        if lost_hours < 0:
            raise RuntimeError(
                f"Mode strict incoherent : {key}"
            )

        if (
            principal["population"] != strict["population"]
            or principal["heures_attendues"]
            != strict["heures_attendues"]
        ):
            raise RuntimeError(
                f"Referentiels divergents : {key}"
            )

        MODE_COMPARISONS.append({
            "niveau": niveau,
            "indicateur": indicateur,
            "annee": annee,
            "code_region": region,
            "heures_valides_principal": principal["heures_valides"],
            "heures_valides_strict": strict["heures_valides"],
            "heures_valides_perdues": lost_hours,
            "energie_principal_mwh": principal["energie_mwh"],
            "energie_strict_mwh": strict["energie_mwh"],
            "difference_energie_mwh": energy_difference
        })

    check(
        "130 comparaisons principal / strict",
        len(MODE_COMPARISONS) == 130
    )

    # ========================================================
    # SYNTHESE
    # ========================================================

    distribution = Counter(
        f"{key[0]}_{key[1]}"
        for key in calculated
    )

    complete_count = sum(
        r["annee_complete"]
        for r in calculated.values()
    )

    null_ratio_count = sum(
        r["kwh_habitant"] is None
        for r in calculated.values()
    )

    check(
        "Coherence des ratios et annees completes",
        null_ratio_count == sum(
            key[0] == "national"
            and not value["annee_complete"]
            for key, value in calculated.items()
        )
        and all(
            (value["kwh_habitant"] is None)
            == (
                key[0] == "national"
                and not value["annee_complete"]
            )
            for key, value in calculated.items()
        )
    )

    sql.rollback()

    summary = {
        "statut": "VALIDATION_METIER_MYSQL_REUSSIE",
        "indicateurs_reference": len(reference),
        "indicateurs_recalcules": len(calculated),
        "indicateurs_valides": 260 - failures,
        "indicateurs_non_conformes": failures,
        "controles_elementaires_indicateurs": 260 * 6,
        "comparaisons_modes": len(MODE_COMPARISONS),
        "indicateurs_annee_complete": complete_count,
        "indicateurs_annee_incomplete": 260 - complete_count,
        "ratios_kwh_habitant_null": null_ratio_count,
        "ecart_max_energie_mwh": max_energy_error,
        "ecart_max_kwh_habitant": max_kwh_error,
        "tolerance_relative": REL_TOL,
        "tolerance_absolue_mwh": ABS_TOL_MWH,
        "tolerance_absolue_kwh": ABS_TOL_KWH,
        "distribution": dict(distribution),
        "modification_mysql": False,
        "modification_mongodb": False,
        "modification_sources": False
    }

except Exception as error:

    summary["erreur"] = str(error)

    print("\n[ERREUR]", error)

finally:

    if sql is not None:
        sql.rollback()

    if cursor is not None:
        cursor.close()

    if sql is not None:
        sql.close()

    summary["duree_secondes"] = round(
        time.perf_counter() - START, 2
    )

    write_csv(
        "controles_indicateurs_mysql.csv",
        CONTROLS
    )

    write_csv(
        "comparaison_indicateurs_mysql.csv",
        RESULTS
    )

    write_csv(
        "comparaison_modes_mysql.csv",
        MODE_COMPARISONS
    )

    with (OUTPUT / "bilan_validation_metier.json").open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            indent=2,
            ensure_ascii=False
        )

    print("\n" + "=" * 70)
    print("BILAN FINAL DE LA VALIDATION METIER")
    print("=" * 70)

    print(json.dumps(
        summary,
        indent=2,
        ensure_ascii=False
    ))

    print("\nDossier :", OUTPUT)
    print("STATUT :", summary["statut"])

if summary["statut"] != "VALIDATION_METIER_MYSQL_REUSSIE":
    raise SystemExit(1)
