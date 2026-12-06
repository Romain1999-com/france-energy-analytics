from pathlib import Path
from collections import Counter
import pandas as pd
import numpy as np
import json
import time

# ============================================================
# P09_REC02 - Test pilote de reconstruction solaire
# ============================================================

debut_traitement = time.perf_counter()

ROOT = Path(
    "/content/drive/MyDrive/Projet_Final_Data_Analyst"
)

P09 = ROOT / "04_Complement_P09_Solaire"

print("=" * 80)
print("P09_REC02 - TEST PILOTE DE RECONSTRUCTION SOLAIRE")
print("=" * 80)

# ============================================================
# 1. Chargement de la configuration
# ============================================================

with (
    P09 / "metadata" /
    "configuration_reconstruction_p09.json"
).open(encoding="utf-8") as f:

    config = json.load(f)

manifeste_p09 = pd.read_csv(
    P09 / "metadata" / "manifeste_sources_p09.csv",
    sep=";",
    dtype={
        "code_departement": str,
        "code_region": str
    }
)

DEPARTEMENT_PILOTE = "01"

sources_pilote = manifeste_p09.loc[
    manifeste_p09["code_departement"]
    .eq(DEPARTEMENT_PILOTE)
].copy()

assert len(sources_pilote) == 2

VARIABLES = ["GLO", "INS", "N"]

COLONNES = config["colonnes_sources"]

TAILLE_BLOC = config["taille_bloc_lecture"]

DATE_DEBUT = pd.Timestamp(
    config["date_debut_utc"]
)

DATE_FIN = pd.Timestamp(
    config["date_fin_exclue_utc"]
)

MODES = {
    "REFERENCE": [0, 1],
    "COMPLEMENTAIRE": [0, 1, 9]
}

print("\nDEPARTEMENT PILOTE :", DEPARTEMENT_PILOTE)

print(
    sources_pilote[
        ["fichier", "code_region", "periode_source"]
    ].to_string(index=False)
)

# ============================================================
# 2. Initialisation des compteurs
# ============================================================

compteurs = Counter()

qualite_pilote = Counter()

diagnostic_pilote = Counter()

agregats_blocs = []

cles_observees = set()

doublons_detectes = 0

# ============================================================
# 3. Lecture sequentielle des fichiers
# ============================================================

for _, source in sources_pilote.iterrows():

    fichier = ROOT / source["chemin_relatif"]

    assert fichier.exists()

    assert fichier.stat().st_size == int(
        source["taille_octets"]
    )

    assert fichier.stat().st_mtime_ns == int(
        source["date_modification_ns"]
    )

    print("\n" + "=" * 80)
    print("TRAITEMENT :", fichier.name)
    print("=" * 80)

    lignes_fichier = 0

    lecteur = pd.read_csv(
        fichier,
        sep=";",
        compression="gzip",
        encoding="utf-8-sig",
        usecols=COLONNES,
        dtype=str,
        chunksize=TAILLE_BLOC
    )

    for numero_bloc, bloc in enumerate(
        lecteur, start=1
    ):

        lignes_fichier += len(bloc)

        compteurs["lignes_lues"] += len(bloc)

        # ----------------------------------------------------
        # 3.1. Conversion des dates
        # ----------------------------------------------------

        dates = pd.to_datetime(
            bloc["AAAAMMJJHH"].str.strip(),
            format="%Y%m%d%H",
            errors="coerce",
            utc=True
        )

        compteurs["dates_invalides"] += int(
            dates.isna().sum()
        )

        dans_periode = (
            dates.ge(DATE_DEBUT)
            & dates.lt(DATE_FIN)
        )

        compteurs["lignes_hors_periode"] += int(
            (dates.notna() & ~dans_periode).sum()
        )

        bloc = bloc.loc[dans_periode].copy()

        bloc["date_heure_utc"] = dates.loc[
            dans_periode
        ]

        compteurs["lignes_cibles"] += len(bloc)

        if bloc.empty:
            continue

        # ----------------------------------------------------
        # 3.2. Controle des cles station-heure
        # ----------------------------------------------------

        stations = (
            bloc["NUM_POSTE"]
            .astype("string")
            .str.strip()
        )

        station_invalide = (
            stations.isna()
            | stations.eq("").fillna(False)
        )

        compteurs["stations_manquantes"] += int(
            station_invalide.sum()
        )

        bloc = bloc.loc[~station_invalide].copy()

        bloc["NUM_POSTE"] = stations.loc[
            ~station_invalide
        ]

        for cle in zip(
            bloc["NUM_POSTE"],
            bloc["date_heure_utc"]
        ):

            if cle in cles_observees:

                doublons_detectes += 1

            else:

                cles_observees.add(cle)

        # Aucun dedoublonnage arbitraire.
        # Le pilote sera bloque si des doublons existent.

        # ----------------------------------------------------
        # 3.3. Traitement des variables meteorologiques
        # ----------------------------------------------------

        for variable in VARIABLES:

            parametres = config["variables"][variable]

            colonne_q = parametres["colonne_qualite"]

            valeur_brute = (
                bloc[variable]
                .astype("string")
                .str.strip()
            )

            presente = (
                valeur_brute.notna()
                & valeur_brute.ne("").fillna(False)
            )

            valeurs = pd.to_numeric(
                valeur_brute,
                errors="coerce"
            )

            codes = pd.to_numeric(
                bloc[colonne_q],
                errors="coerce"
            )

            numerique = (
                valeurs.notna()
                & np.isfinite(valeurs)
            )

            physique = (
                numerique
                & valeurs.ge(parametres["minimum"])
                & valeurs.le(parametres["maximum"])
            )

            diagnostic_pilote[
                (variable, "mesures_presentes")
            ] += int(presente.sum())

            diagnostic_pilote[
                (variable, "mesures_numeriques")
            ] += int(numerique.sum())

            diagnostic_pilote[
                (variable, "non_numeriques")
            ] += int(
                (presente & ~numerique).sum()
            )

            diagnostic_pilote[
                (variable, "hors_bornes")
            ] += int(
                (numerique & ~physique).sum()
            )

            diagnostic_pilote[
                (variable, "code_qualite_absent_ou_invalide")
            ] += int(
                (presente & ~codes.isin([0, 1, 2, 9])).sum()
            )

            if variable == "N":

                diagnostic_pilote[
                    (variable, "ciel_invisible_N9")
                ] += int(valeurs.eq(9).sum())

            # Distribution des codes pour les mesures presentes

            for code in [0, 1, 2, 9]:

                qualite_pilote[
                    (variable, code)
                ] += int(
                    (presente & codes.eq(code)).sum()
                )

            # ------------------------------------------------
            # 3.4. Agregation pour chaque mode
            # ------------------------------------------------

            for mode, codes_acceptes in MODES.items():

                masque = (
                    physique
                    & codes.isin(codes_acceptes)
                ).fillna(False)

                diagnostic_pilote[
                    (variable, f"retenues_{mode}")
                ] += int(masque.sum())

                if not masque.any():
                    continue

                temporaire = pd.DataFrame({
                    "date_heure_utc":
                        bloc.loc[
                            masque,
                            "date_heure_utc"
                        ],

                    "valeur":
                        valeurs.loc[masque].astype(float),

                    "q9":
                        codes.loc[masque].eq(9).astype(int)
                })

                agregat = (
                    temporaire
                    .groupby(
                        "date_heure_utc",
                        as_index=False
                    )
                    .agg(
                        somme=("valeur", "sum"),
                        contributions=("valeur", "count"),
                        contributions_q9=("q9", "sum"),
                        minimum=("valeur", "min"),
                        maximum=("valeur", "max")
                    )
                )

                agregat["variable"] = variable

                agregat["mode"] = mode

                agregats_blocs.append(agregat)

        if numero_bloc % 5 == 0:

            print(
                f"Bloc {numero_bloc} | "
                f"Lignes lues : {lignes_fichier:,}"
            )

    print(
        "Fichier termine :",
        f"{lignes_fichier:,}",
        "lignes"
    )

# ============================================================
# 4. Consolidation des agregats horaires
# ============================================================

assert agregats_blocs, "Aucune mesure exploitable"

pilote_horaire = (
    pd.concat(
        agregats_blocs,
        ignore_index=True
    )
    .groupby(
        ["date_heure_utc", "variable", "mode"],
        as_index=False
    )
    .agg(
        somme=("somme", "sum"),
        contributions=("contributions", "sum"),
        contributions_q9=("contributions_q9", "sum"),
        minimum=("minimum", "min"),
        maximum=("maximum", "max")
    )
)

pilote_horaire["moyenne"] = (
    pilote_horaire["somme"]
    / pilote_horaire["contributions"]
)

pilote_horaire["code_departement"] = DEPARTEMENT_PILOTE

pilote_horaire["code_region"] = (
    sources_pilote["code_region"].iloc[0]
)

pilote_horaire["part_q9_pct"] = (
    100
    * pilote_horaire["contributions_q9"]
    / pilote_horaire["contributions"]
)

# ============================================================
# 5. Diagnostic des mesures et des codes qualite
# ============================================================

df_diagnostic_pilote = pd.DataFrame([
    {
        "variable": variable,
        "indicateur": indicateur,
        "nombre": nombre
    }
    for (variable, indicateur), nombre
    in diagnostic_pilote.items()
])

print("\n" + "=" * 80)
print("DIAGNOSTIC DES MESURES")
print("=" * 80)

print(
    df_diagnostic_pilote.pivot(
        index="variable",
        columns="indicateur",
        values="nombre"
    ).fillna(0).to_string()
)

df_qualite_pilote = pd.DataFrame([
    {
        "variable": variable,
        "code_qualite": code,
        "mesures_presentes": nombre
    }
    for (variable, code), nombre
    in qualite_pilote.items()
])

print("\nDISTRIBUTION DES CODES QUALITE")

print(
    df_qualite_pilote.pivot(
        index="variable",
        columns="code_qualite",
        values="mesures_presentes"
    ).fillna(0).to_string()
)

# ============================================================
# 6. Comparaison de la couverture horaire
# ============================================================

HEURES_ATTENDUES = int(
    (DATE_FIN - DATE_DEBUT)
    / pd.Timedelta(hours=1)
)

assert HEURES_ATTENDUES == 43824

synthese_pilote = (
    pilote_horaire
    .groupby(
        ["variable", "mode"],
        as_index=False
    )
    .agg(
        heures_valides=("date_heure_utc", "nunique"),
        contributions=("contributions", "sum"),
        contributions_q9=("contributions_q9", "sum"),
        minimum=("minimum", "min"),
        maximum=("maximum", "max")
    )
)

# Conservation des combinaisons sans aucune mesure

grille_modes = pd.MultiIndex.from_product(
    [VARIABLES, list(MODES)],
    names=["variable", "mode"]
).to_frame(index=False)

synthese_pilote = grille_modes.merge(
    synthese_pilote,
    on=["variable", "mode"],
    how="left"
)

for colonne in [
    "heures_valides",
    "contributions",
    "contributions_q9"
]:

    synthese_pilote[colonne] = (
        synthese_pilote[colonne]
        .fillna(0)
        .astype("int64")
    )

synthese_pilote["heures_attendues"] = HEURES_ATTENDUES

synthese_pilote["couverture_pct"] = (
    100
    * synthese_pilote["heures_valides"]
    / HEURES_ATTENDUES
).round(4)

synthese_pilote["part_q9_pct"] = (
    100
    * synthese_pilote["contributions_q9"]
    / synthese_pilote["contributions"].replace(0, np.nan)
).round(4)

print("\n" + "=" * 80)
print("COUVERTURE HORAIRE DU PILOTE")
print("=" * 80)

print(synthese_pilote.to_string(index=False))

comparaison_pilote = (
    synthese_pilote.pivot(
        index="variable",
        columns="mode",
        values="heures_valides"
    )
    .fillna(0)
)

comparaison_pilote["gain_heures"] = (
    comparaison_pilote["COMPLEMENTAIRE"]
    - comparaison_pilote["REFERENCE"]
)

comparaison_pilote["gain_points_pct"] = (
    100
    * comparaison_pilote["gain_heures"]
    / HEURES_ATTENDUES
).round(4)

print("\nGAIN DE COUVERTURE")

print(comparaison_pilote.to_string())

# ============================================================
# 7. Controle de la coherence entre les deux modes
# ============================================================

ref = pilote_horaire.loc[
    pilote_horaire["mode"].eq("REFERENCE")
].copy()

comp = pilote_horaire.loc[
    pilote_horaire["mode"].eq("COMPLEMENTAIRE")
].copy()

verification = ref.merge(
    comp,
    on=["date_heure_utc", "variable"],
    how="outer",
    suffixes=("_ref", "_comp"),
    indicator=True
)

heures_ref_absentes_comp = int(
    verification["_merge"].eq("left_only").sum()
)

contributions_ref = (
    verification["contributions_ref"].fillna(0)
)

contributions_comp = (
    verification["contributions_comp"].fillna(0)
)

q9_comp = (
    verification["contributions_q9_comp"].fillna(0)
)

ecarts_contributions = int(
    (
        contributions_comp
        - contributions_ref
        != q9_comp
    ).sum()
)

controles_pilote = {
    "Deux fichiers traites":
        len(sources_pilote) == 2,

    "Aucune date invalide":
        compteurs["dates_invalides"] == 0,

    "Aucune station manquante":
        compteurs["stations_manquantes"] == 0,

    "Aucun doublon station-heure":
        doublons_detectes == 0,

    "Aucun doublon dans les agregats":
        not pilote_horaire.duplicated(
            ["date_heure_utc", "variable", "mode"]
        ).any(),

    "Contributions strictement positives":
        pilote_horaire["contributions"].gt(0).all(),

    "Aucune contribution Q9 en REFERENCE":
        ref["contributions_q9"].eq(0).all(),

    "Toutes les heures REFERENCE conservees":
        heures_ref_absentes_comp == 0,

    "Ecart de contributions explique par Q9":
        ecarts_contributions == 0,

    "Couverture inferieure ou egale a 100 pct":
        synthese_pilote["heures_valides"]
        .le(HEURES_ATTENDUES).all(),

    "Aucune diminution de couverture":
        comparaison_pilote["gain_heures"].ge(0).all(),

    "Toutes les variables exploitables en COMPLEMENTAIRE":
        synthese_pilote.loc[
            synthese_pilote["mode"].eq("COMPLEMENTAIRE"),
            "heures_valides"
        ].gt(0).all()
}

print("\n" + "=" * 80)
print("CONTROLES DU PILOTE")
print("=" * 80)

for nom, valide in controles_pilote.items():

    print(
        f"{'OK' if valide else 'ECHEC':<8} {nom}"
    )

# ============================================================
# 8. Bilan final
# ============================================================

print("\n" + "=" * 80)
print("BILAN P09_REC02")
print("=" * 80)

for nom, valeur in compteurs.items():

    print(f"{nom:<30} : {valeur:,}")

print("Doublons station-heure :", doublons_detectes)

print(
    "Cles station-heure uniques :",
    len(cles_observees)
)

print("Lignes agregees :", len(pilote_horaire))

print(
    "Controles valides :",
    sum(controles_pilote.values()),
    "/",
    len(controles_pilote)
)

print(
    "Duree du traitement :",
    round(time.perf_counter() - debut_traitement, 2),
    "secondes"
)

if all(controles_pilote.values()):

    print("\nSTATUT : PILOTE_P09_CONTROLES_INTERNES_VALIDES")

else:

    print("\nSTATUT : PILOTE_P09_A_VERIFIER")

print("\nFIN P09_REC02")
print("RESULTATS CONSERVES EN MEMOIRE")
print("AUCUN FICHIER MODIFIE")
print("AUCUNE TABLE EXISTANTE MODIFIEE")
print("=" * 80)