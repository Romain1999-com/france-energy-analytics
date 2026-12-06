from pathlib import Path
from collections import Counter
import pandas as pd
import numpy as np
import hashlib
import json
import time
import gc

# ============================================================
# P09_REC04B - Adaptation et validation des checkpoints
# ============================================================

debut_rec04b = time.perf_counter()

ROOT = Path(
    "/content/drive/MyDrive/Projet_Final_Data_Analyst"
)

P09 = ROOT / "04_Complement_P09_Solaire"
META = P09 / "metadata"
CHECKPOINTS = P09 / "checkpoints"
PILOTES = P09 / "validation" / "pilotes_v1_1"

print("=" * 80)
print("P09_REC04B - VALIDATION DES CHECKPOINTS")
print("=" * 80)

# ============================================================
# 1. Chargement des prerequis
# ============================================================

config_path = (
    META / "configuration_reconstruction_p09.json"
)

config = json.loads(
    config_path.read_text(encoding="utf-8")
)

assert config["version"] == "P09_SOLAIRE_V1.1"

assert config["statut_methodologie"] == (
    "PILOTES_VALIDES_RECONSTRUCTION_AUTORISEE"
)

plan_rec04b = pd.read_csv(
    META / "plan_reconstruction_p09.csv",
    sep=";",
    dtype=str
)

manifest_rec04b = pd.read_csv(
    META / "manifeste_sources_p09.csv",
    sep=";",
    dtype=str
)

assert len(plan_rec04b) == 188
assert plan_rec04b["fichier"].is_unique

assert len(manifest_rec04b) == 188
assert manifest_rec04b["fichier"].is_unique

manifest_index = manifest_rec04b.set_index(
    "fichier"
)

VARIABLES = ["GLO", "INS", "N"]

MODES = {
    mode: parametres["codes_qualite_acceptes"]
    for mode, parametres in config["modes"].items()
}

DATE_DEBUT = pd.Timestamp(
    config["date_debut_utc"]
)

DATE_FIN = pd.Timestamp(
    config["date_fin_exclue_utc"]
)

TAILLE_BLOC = config["taille_bloc_lecture"]

COLONNES = config["colonnes_sources"]


# Chargement robuste du calendrier officiel

chemin_calendrier = (
    ROOT / "00_Referentiels_Communs" /
    "dim_calendrier_horaire.csv"
)

assert chemin_calendrier.is_file()

calendrier = None

for separateur in [";", ",", "\t", "|"]:

    try:

        candidat = pd.read_csv(
            chemin_calendrier,
            sep=separateur,
            encoding="utf-8-sig",
            dtype=str
        )

    except pd.errors.ParserError:

        continue

    candidat.columns = (
        candidat.columns
        .str.replace("\ufeff", "", regex=False)
        .str.strip()
        .str.strip('"')
        .str.lower()
    )

    if {
        "id_heure",
        "date_heure_utc"
    }.issubset(candidat.columns):

        calendrier = candidat.copy()

        print(
            "Separateur calendrier reconnu :",
            repr(separateur)
        )

        break

assert calendrier is not None, (
    "Colonnes du calendrier non reconnues"
)

print("\nCOLONNES DU CALENDRIER")
print(" | ".join(calendrier.columns))

assert calendrier.columns.is_unique

calendrier["id_heure"] = pd.to_numeric(
    calendrier["id_heure"],
    errors="raise"
)

assert calendrier["id_heure"].notna().all()

assert (
    calendrier["id_heure"] % 1 == 0
).all()

calendrier["id_heure"] = (
    calendrier["id_heure"].astype("int64")
)

calendrier["date_heure_utc"] = pd.to_datetime(
    calendrier["date_heure_utc"],
    utc=True,
    errors="raise"
)

assert len(calendrier) == 43824
assert calendrier["id_heure"].is_unique
assert calendrier["date_heure_utc"].is_unique
assert calendrier["date_heure_utc"].notna().all()

grille_attendue = pd.date_range(
    start=DATE_DEBUT,
    end=DATE_FIN,
    freq="h",
    inclusive="left"
)

assert pd.DatetimeIndex(
    calendrier["date_heure_utc"].sort_values()
).equals(grille_attendue)

print("\nCALENDRIER OFFICIEL VALIDE")
print("Nombre d'heures :", len(calendrier))
print("Premiere heure :", grille_attendue.min())
print("Derniere heure :", grille_attendue.max())
print("Identifiants uniques : OK")
print("Dates UTC uniques : OK")
print("Alignement temporel : OK")


print("\nConfiguration :", config["version"])
print("Heures calendrier :", len(calendrier))
print("Taille des blocs :", TAILLE_BLOC)

# ============================================================
# 2. Fonctions utilitaires
# ============================================================

def sha256_p09(chemin):

    h = hashlib.sha256()

    with Path(chemin).open("rb") as f:

        for bloc in iter(
            lambda: f.read(1024 * 1024),
            b""
        ):

            h.update(bloc)

    return h.hexdigest()


def ecrire_json_atomique(chemin, contenu):

    chemin = Path(chemin)

    temporaire = chemin.with_suffix(
        ".tmp.json"
    )

    temporaire.write_text(
        json.dumps(
            contenu,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporaire.replace(chemin)


def consolider_agregats(df):

    cles = [
        "date_heure_utc",
        "variable",
        "mode"
    ]

    return (
        df.groupby(
            cles,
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


def ajouter_indicateurs(df):

    df = df.copy()

    df["moyenne"] = (
        df["somme"] / df["contributions"]
    )

    df["part_q9_pct"] = (
        100 * df["contributions_q9"]
        / df["contributions"]
    )

    return df


# ============================================================
# 3. Comparaison avec le checkpoint historique
# ============================================================

def comparer_historique_p09(
    agregats,
    chemin_historique
):

    historique = pd.read_parquet(
        chemin_historique
    )

    historique["date_heure_utc"] = pd.to_datetime(
        historique["date_heure_utc"],
        utc=True,
        errors="raise"
    )

    assert historique["date_heure_utc"].is_unique

    resultats = []
    details = []

    for variable in VARIABLES:

        ancien = historique[
            [
                "date_heure_utc",
                f"{variable}_n",
                f"{variable}_sum",
                f"{variable}_max"
            ]
        ].rename(columns={
            f"{variable}_n": "n_historique",
            f"{variable}_sum": "somme_historique",
            f"{variable}_max": "maximum_historique"
        })

        nouveau = agregats.loc[
            agregats["variable"].eq(variable)
            & agregats["mode"].eq("REFERENCE"),
            [
                "date_heure_utc",
                "contributions",
                "somme"
            ]
        ].rename(columns={
            "contributions": "n_p09",
            "somme": "somme_p09"
        })

        comparaison = ancien.merge(
            nouveau,
            on="date_heure_utc",
            how="outer",
            validate="one_to_one"
        )

        for colonne in [
            "n_historique",
            "somme_historique",
            "n_p09",
            "somme_p09"
        ]:

            comparaison[colonne] = pd.to_numeric(
                comparaison[colonne],
                errors="raise"
            ).fillna(0)

        comparaison["ecart_n"] = (
            comparaison["n_historique"]
            - comparaison["n_p09"]
        )

        comparaison["ecart_somme"] = (
            comparaison["somme_historique"]
            - comparaison["somme_p09"]
        )

        identiques = (
            comparaison["ecart_n"].eq(0)
            & np.isclose(
                comparaison["ecart_somme"],
                0,
                rtol=0,
                atol=1e-8
            )
        )

        ecarts = comparaison.loc[
            ~identiques
        ].copy()

        ecarts["variable"] = variable

        if variable == "N":

            ecarts["justifie"] = (
                ecarts["ecart_n"].gt(0)
                & np.isclose(
                    ecarts["ecart_somme"],
                    9 * ecarts["ecart_n"],
                    rtol=0,
                    atol=1e-8
                )
                & ecarts["maximum_historique"].eq(9)
            )

        else:

            ecarts["justifie"] = False

        resultats.append({
            "variable": variable,
            "heures_controlees": len(comparaison),
            "contributions_historiques": int(
                comparaison["n_historique"].sum()
            ),
            "contributions_p09": int(
                comparaison["n_p09"].sum()
            ),
            "heures_avec_ecart": len(ecarts),
            "ecarts_justifies": int(
                ecarts["justifie"].sum()
            ),
            "ecarts_inexpliques": int(
                (~ecarts["justifie"]).sum()
            )
        })

        details.append(ecarts)

    return (
        pd.DataFrame(resultats),
        pd.concat(details, ignore_index=True)
    )


# ============================================================
# 4. Fonction de reconstruction par fichier
# ============================================================

def traiter_source_p09(ligne):

    debut = time.perf_counter()

    fichier = Path(ligne["chemin_source"])

    historique = Path(
        ligne["chemin_historique"]
    )

    dep = ligne["code_departement"]
    region = ligne["code_region"]

    source_ref = manifest_index.loc[
        fichier.name
    ]

    assert fichier.is_file()
    assert historique.is_file()

    assert fichier.stat().st_size == int(
        source_ref["taille_octets"]
    )

    assert fichier.stat().st_mtime_ns == int(
        source_ref["date_modification_ns"]
    )

    compteurs = Counter()
    diagnostic = Counter()
    qualite = Counter()

    agregats_blocs = []
    cles_observees = set()

    doublons = 0

    lecteur = pd.read_csv(
        fichier,
        sep=";",
        compression="gzip",
        encoding="utf-8-sig",
        usecols=COLONNES,
        dtype=str,
        chunksize=TAILLE_BLOC
    )

    for bloc in lecteur:

        compteurs["lignes_lues"] += len(bloc)

        # ----------------------------------------------------
        # Conversion et filtrage temporel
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
        # Controle station-heure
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

        bloc = bloc.loc[
            ~station_invalide
        ].copy()

        bloc["NUM_POSTE"] = stations.loc[
            ~station_invalide
        ]

        for cle in zip(
            bloc["NUM_POSTE"],
            bloc["date_heure_utc"]
        ):

            if cle in cles_observees:

                doublons += 1

            else:

                cles_observees.add(cle)

        # ----------------------------------------------------
        # Traitement meteorologique
        # ----------------------------------------------------

        for variable in VARIABLES:

            parametres = config["variables"][variable]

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
                bloc[parametres["colonne_qualite"]],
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

            diagnostic[
                (variable, "mesures_presentes")
            ] += int(presente.sum())

            diagnostic[
                (variable, "mesures_numeriques")
            ] += int(numerique.sum())

            diagnostic[
                (variable, "non_numeriques")
            ] += int(
                (presente & ~numerique).sum()
            )

            diagnostic[
                (variable, "hors_bornes")
            ] += int(
                (numerique & ~physique).sum()
            )

            diagnostic[
                (variable, "code_qualite_absent_ou_invalide")
            ] += int(
                (presente & ~codes.isin([0, 1, 2, 9]))
                .sum()
            )

            if variable == "N":

                diagnostic[
                    (variable, "ciel_invisible_N9")
                ] += int(valeurs.eq(9).sum())

            for code in [0, 1, 2, 9]:

                qualite[
                    (variable, code)
                ] += int(
                    (presente & codes.eq(code)).sum()
                )

            # ------------------------------------------------
            # Agregation par mode
            # ------------------------------------------------

            for mode, codes_acceptes in MODES.items():

                masque = (
                    physique
                    & codes.isin(codes_acceptes)
                ).fillna(False)

                diagnostic[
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
                    temporaire.groupby(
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

    # --------------------------------------------------------
    # Consolidation du fichier
    # --------------------------------------------------------

    if agregats_blocs:

        agregats = consolider_agregats(
            pd.concat(
                agregats_blocs,
                ignore_index=True
            )
        )

    else:

        # Un fichier sans mesure solaire exploitable
        # reste un fichier valide si ses controles passent.

        agregats = pd.DataFrame({
            "date_heure_utc": pd.Series(
                dtype="datetime64[ns, UTC]"
            ),
            "variable": pd.Series(dtype=str),
            "mode": pd.Series(dtype=str),
            "somme": pd.Series(dtype=float),
            "contributions": pd.Series(dtype="int64"),
            "contributions_q9": pd.Series(dtype="int64"),
            "minimum": pd.Series(dtype=float),
            "maximum": pd.Series(dtype=float)
        })

    agregats = ajouter_indicateurs(agregats)

    agregats["code_departement"] = dep
    agregats["code_region"] = region
    agregats["fichier_source"] = fichier.name

    agregats = agregats.merge(
        calendrier[
            ["id_heure", "date_heure_utc"]
        ],
        on="date_heure_utc",
        how="left",
        validate="many_to_one"
    )

    comparaison, ecarts = comparer_historique_p09(
        agregats,
        historique
    )

    df_diagnostic = pd.DataFrame([
        {
            "variable": variable,
            "indicateur": indicateur,
            "nombre": int(nombre)
        }
        for (variable, indicateur), nombre
        in diagnostic.items()
    ])

    df_qualite = pd.DataFrame([
        {
            "variable": variable,
            "code_qualite": code,
            "mesures_presentes": int(nombre)
        }
        for (variable, code), nombre
        in qualite.items()
    ])

    # --------------------------------------------------------
    # Controles de conservation
    # --------------------------------------------------------

    conservation = True

    for variable in VARIABLES:

        reference = agregats.loc[
            agregats["variable"].eq(variable)
            & agregats["mode"].eq("REFERENCE")
        ]

        complementaire = agregats.loc[
            agregats["variable"].eq(variable)
            & agregats["mode"].eq("COMPLEMENTAIRE")
        ]

        rapprochement = complementaire[
            [
                "date_heure_utc",
                "contributions",
                "contributions_q9"
            ]
        ].merge(
            reference[
                [
                    "date_heure_utc",
                    "contributions"
                ]
            ].rename(columns={
                "contributions": "n_reference"
            }),
            on="date_heure_utc",
            how="outer",
            validate="one_to_one"
        )

        rapprochement = rapprochement.fillna(0)

        conservation = (
            conservation
            and (
                rapprochement["contributions"]
                - rapprochement["n_reference"]
            ).eq(
                rapprochement["contributions_q9"]
            ).all()
        )

        conservation = (
            conservation
            and reference["contributions"].sum()
            == diagnostic[(variable, "retenues_REFERENCE")]
            and complementaire["contributions"].sum()
            == diagnostic[(variable, "retenues_COMPLEMENTAIRE")]
        )

    bornes_valides = True

    for variable in VARIABLES:

        sous_ensemble = agregats.loc[
            agregats["variable"].eq(variable)
        ]

        parametres = config["variables"][variable]

        bornes_valides = (
            bornes_valides
            and sous_ensemble["minimum"].ge(
                parametres["minimum"]
            ).all()
            and sous_ensemble["maximum"].le(
                parametres["maximum"]
            ).all()
        )

    controles = {

        "Aucune date invalide":
            compteurs["dates_invalides"] == 0,

        "Aucune station manquante":
            compteurs["stations_manquantes"] == 0,

        "Aucun doublon station-heure":
            doublons == 0,

        "Comptabilite des lignes":
            compteurs["lignes_lues"]
            == compteurs["dates_invalides"]
            + compteurs["lignes_hors_periode"]
            + compteurs["lignes_cibles"],

        "Unicite des cles station-heure":
            len(cles_observees)
            == compteurs["lignes_cibles"],

        "Toutes les heures reconnues":
            agregats["id_heure"].notna().all(),

        "Aucun doublon dans les agregats":
            not agregats.duplicated([
                "date_heure_utc",
                "variable",
                "mode"
            ]).any(),

        "Contributions positives":
            agregats["contributions"].gt(0).all(),

        "Compteurs Q9 conformes":
            (
                agregats["contributions_q9"].ge(0)
                & agregats["contributions_q9"].le(
                    agregats["contributions"]
                )
            ).all(),

        "Aucune contribution Q9 en REFERENCE":
            agregats.loc[
                agregats["mode"].eq("REFERENCE"),
                "contributions_q9"
            ].eq(0).all(),

        "Conservation des contributions":
            conservation,

        "Bornes physiques conformes":
            bornes_valides,

        "Moyennes comprises entre min et max":
            (
                agregats["moyenne"].ge(
                    agregats["minimum"] - 1e-8
                )
                & agregats["moyenne"].le(
                    agregats["maximum"] + 1e-8
                )
            ).all(),

        "Aucun ecart historique inexplique":
            comparaison["ecarts_inexpliques"]
            .eq(0).all()
    }

    return {
        "agregats": agregats,
        "diagnostic": df_diagnostic,
        "qualite": df_qualite,
        "comparaison": comparaison,
        "ecarts": ecarts,
        "compteurs": dict(compteurs),
        "cles": cles_observees,
        "doublons": doublons,
        "controles": {
            nom: bool(valide)
            for nom, valide in controles.items()
        },
        "duree_secondes": round(
            time.perf_counter() - debut,
            2
        )
    }


# ============================================================
# 5. Selection des quatre fichiers pilotes
# ============================================================

sources_test = plan_rec04b.loc[
    plan_rec04b["code_departement"].isin(
        ["01", "29"]
    )
].sort_values([
    "code_departement",
    "periode_source"
])

assert len(sources_test) == 4

print("\nSOURCES DU TEST")

print(
    sources_test[
        [
            "fichier",
            "code_departement",
            "code_region"
        ]
    ].to_string(index=False)
)

resultats_rec04b = {}

comparaisons_pilotes = []

# ============================================================
# 6. Traitement independant des fichiers
# ============================================================

for dep in ["01", "29"]:

    sources_dep = sources_test.loc[
        sources_test["code_departement"].eq(dep)
    ]

    cles_departement = set()
    doublons_interfichiers = 0

    agregats_dep = []

    for _, ligne in sources_dep.iterrows():

        nom = ligne["fichier"]

        print("\n" + "=" * 80)
        print("TRAITEMENT :", nom)
        print("=" * 80)

        resultat = traiter_source_p09(ligne)

        doublons_interfichiers += len(
            cles_departement.intersection(
                resultat["cles"]
            )
        )

        cles_departement.update(
            resultat["cles"]
        )

        del resultat["cles"]

        print("\nCOMPARAISON HISTORIQUE")

        print(
            resultat["comparaison"].to_string(
                index=False
            )
        )

        print("\nCONTROLES DU FICHIER")

        for controle, valide in (
            resultat["controles"].items()
        ):

            print(
                f"{'OK' if valide else 'ECHEC':<8}"
                f" {controle}"
            )

        print(
            "\nLignes sources :",
            resultat["compteurs"]["lignes_lues"]
        )

        print(
            "Lignes agregees :",
            len(resultat["agregats"])
        )

        print(
            "Duree :",
            resultat["duree_secondes"],
            "secondes"
        )

        resultats_rec04b[nom] = resultat

        agregats_dep.append(
            resultat["agregats"]
        )

        gc.collect()

    # --------------------------------------------------------
    # Comparaison avec le pilote valide P09_REC03F
    # --------------------------------------------------------

    reconstruction = consolider_agregats(
        pd.concat(
            agregats_dep,
            ignore_index=True
        )
    )

    reconstruction = ajouter_indicateurs(
        reconstruction
    )

    pilote = pd.read_parquet(
        PILOTES / f"pilote_{dep}_horaire.parquet"
    )

    cles = [
        "date_heure_utc",
        "variable",
        "mode"
    ]

    mesures = [
        "somme",
        "contributions",
        "contributions_q9",
        "minimum",
        "maximum",
        "moyenne",
        "part_q9_pct"
    ]

    rapprochement = pilote[
        cles + mesures
    ].merge(
        reconstruction[cles + mesures],
        on=cles,
        how="outer",
        suffixes=("_pilote", "_reconstruction"),
        indicator=True,
        validate="one_to_one"
    )

    ecarts_cles = int(
        rapprochement["_merge"].ne("both").sum()
    )

    ecarts_mesures = 0

    for mesure in mesures:

        tolerance = (
            0 if mesure in [
                "contributions",
                "contributions_q9"
            ]
            else 1e-8
        )

        ecarts_mesures += int(
            (
                ~np.isclose(
                    rapprochement[f"{mesure}_pilote"],
                    rapprochement[
                        f"{mesure}_reconstruction"
                    ],
                    rtol=0,
                    atol=tolerance
                )
            ).sum()
        )

    comparaisons_pilotes.append({
        "code_departement": dep,
        "lignes_pilote": len(pilote),
        "lignes_reconstruction": len(reconstruction),
        "doublons_interfichiers": doublons_interfichiers,
        "ecarts_cles": ecarts_cles,
        "ecarts_mesures": ecarts_mesures,
        "conforme": (
            doublons_interfichiers == 0
            and ecarts_cles == 0
            and ecarts_mesures == 0
        )
    })

    del cles_departement
    del agregats_dep
    del rapprochement
    del reconstruction
    del pilote

    gc.collect()

# ============================================================
# 7. Validation consolidee
# ============================================================

df_comparaison_rec04b = pd.DataFrame(
    comparaisons_pilotes
)

print("\n" + "=" * 80)
print("COMPARAISON AVEC LES PILOTES VALIDES")
print("=" * 80)

print(
    df_comparaison_rec04b.to_string(index=False)
)

total_controles = sum(
    len(r["controles"])
    for r in resultats_rec04b.values()
)

controles_valides = sum(
    sum(r["controles"].values())
    for r in resultats_rec04b.values()
)

validation_rec04b = (
    len(resultats_rec04b) == 4
    and controles_valides == total_controles
    and df_comparaison_rec04b["conforme"].all()
)

# ============================================================
# 8. Sauvegarde des checkpoints valides
# ============================================================

fichiers_sauvegardes = []

if validation_rec04b:

    print("\n" + "=" * 80)
    print("SAUVEGARDE DES CHECKPOINTS")
    print("=" * 80)

    for nom, resultat in resultats_rec04b.items():

        chemin = CHECKPOINTS / (
            nom + ".p09.parquet"
        )

        chemin_json = CHECKPOINTS / (
            nom + ".p09.json"
        )

        df = resultat["agregats"].reset_index(
            drop=True
        )

        if chemin.exists():

            pd.testing.assert_frame_equal(
                pd.read_parquet(chemin),
                df
            )

        else:

            temporaire = chemin.with_suffix(
                ".tmp.parquet"
            )

            df.to_parquet(
                temporaire,
                index=False,
                compression="snappy"
            )

            pd.testing.assert_frame_equal(
                pd.read_parquet(temporaire),
                df
            )

            temporaire.replace(chemin)

        ligne_plan = plan_rec04b.loc[
            plan_rec04b["fichier"].eq(nom)
        ].iloc[0]

        source = Path(
            ligne_plan["chemin_source"]
        )

        metadata_checkpoint = {
            "version": config["version"],
            "fichier_source": nom,
            "code_departement":
                ligne_plan["code_departement"],
            "code_region":
                ligne_plan["code_region"],
            "periode_source":
                ligne_plan["periode_source"],
            "taille_source_octets":
                source.stat().st_size,
            "date_modification_source_ns":
                source.stat().st_mtime_ns,
            "sha256_source":
                sha256_p09(source),
            "sha256_configuration":
                sha256_p09(config_path),
            "sha256_historique":
                sha256_p09(
                    ligne_plan["chemin_historique"]
                ),
            "checkpoint": chemin.name,
            "sha256_checkpoint": sha256_p09(chemin),
            "lignes_agregees": len(df),
            "compteurs": resultat["compteurs"],
            "doublons": resultat["doublons"],
            "controles": resultat["controles"],
            "diagnostic":
                resultat["diagnostic"].to_dict("records"),
            "qualite":
                resultat["qualite"].to_dict("records"),
            "comparaison_historique":
                resultat["comparaison"].to_dict("records"),
            "ecarts_historiques": json.loads(
                resultat["ecarts"].to_json(
                    orient="records",
                    date_format="iso"
                )
            ),
            "duree_secondes":
                resultat["duree_secondes"],
            "statut": "CHECKPOINT_P09_VALIDE"
        }

        if chemin_json.exists():

            ancien = json.loads(
                chemin_json.read_text(
                    encoding="utf-8"
                )
            )

            for cle in metadata_checkpoint:

                if cle != "duree_secondes":

                    assert ancien[cle] == (
                        metadata_checkpoint[cle]
                    )

        else:

            ecrire_json_atomique(
                chemin_json,
                metadata_checkpoint
            )

        fichiers_sauvegardes.extend([
            chemin,
            chemin_json
        ])

        print("OK", chemin.name)
        print("OK", chemin_json.name)

    # Rapport de comparaison des pilotes

    rapport = (
        P09 / "validation" /
        "comparaison_checkpoints_pilotes_p09.csv"
    )

    contenu = df_comparaison_rec04b.to_csv(
        sep=";",
        index=False
    ).encode("utf-8")

    if rapport.exists():

        assert rapport.read_bytes() == contenu

    else:

        rapport.write_bytes(contenu)

    print("\nRapport sauvegarde :", rapport.name)

else:

    print("\nSAUVEGARDE NON EFFECTUEE")
    print("Des ecarts doivent etre verifies.")

# ============================================================
# 9. Bilan final
# ============================================================

print("\n" + "=" * 80)
print("BILAN P09_REC04B")
print("=" * 80)

print("Fichiers traites :", len(resultats_rec04b))

print(
    "Lignes sources lues :",
    sum(
        r["compteurs"]["lignes_lues"]
        for r in resultats_rec04b.values()
    )
)

print(
    "Controles fichiers valides :",
    controles_valides,
    "/",
    total_controles
)

print(
    "Pilotes reproduits exactement :",
    int(df_comparaison_rec04b["conforme"].sum()),
    "/ 2"
)

print(
    "Doublons interfichiers :",
    df_comparaison_rec04b[
        "doublons_interfichiers"
    ].sum()
)

print(
    "Ecarts historiques inexpliques :",
    sum(
        r["comparaison"][
            "ecarts_inexpliques"
        ].sum()
        for r in resultats_rec04b.values()
    )
)

print(
    "Checkpoints Parquet sauvegardes :",
    sum(
        p.suffix == ".parquet"
        for p in fichiers_sauvegardes
    )
)

print(
    "Metadonnees JSON sauvegardees :",
    sum(
        p.suffix == ".json"
        for p in fichiers_sauvegardes
    )
)

print(
    "Duree totale :",
    round(
        time.perf_counter() - debut_rec04b,
        2
    ),
    "secondes"
)

if validation_rec04b:

    print(
        "\nSTATUT : "
        "CHECKPOINTS_P09_PILOTES_VALIDES"
    )

else:

    print(
        "\nSTATUT : "
        "CHECKPOINTS_P09_PILOTES_A_VERIFIER"
    )

print("\nFIN P09_REC04B")
print("AUCUNE DONNEE SOURCE MODIFIEE")
print("AUCUNE TABLE EXISTANTE MODIFIEE")
print("=" * 80)