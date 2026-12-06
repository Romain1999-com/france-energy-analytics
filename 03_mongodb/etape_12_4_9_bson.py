# -*- coding: utf-8 -*-
import csv, hashlib, math, re, unicodedata, json, time
from pathlib import Path
from datetime import datetime
from collections import Counter

ROOT = Path(r"C:\France_Energy_Analytics\transfert_mongodb")
OUT = ROOT.parent / "referentiel_bson"
SCHEMAS = {'energie_nationale_principal': {'fields': [['id_heure', 'int32'], ['date_heure_utc', 'date'], ['annee', 'int32'], ['energie_Consommation (MW)', 'double'], ['energie_Prévision J-1 (MW)', 'double'], ['energie_Prévision J (MW)', 'double'], ['energie_Fioul (MW)', 'double'], ['energie_Charbon (MW)', 'double'], ['energie_Gaz (MW)', 'double'], ['energie_Nucléaire (MW)', 'double'], ['energie_Eolien (MW)', 'double'], ['energie_Solaire (MW)', 'double'], ['energie_Hydraulique (MW)', 'double'], ['energie_Pompage (MW)', 'double'], ['energie_Bioénergies (MW)', 'double'], ['energie_Ech. physiques (MW)', 'double'], ['energie_Taux de CO2 (g/kWh)', 'double'], ['energie_Ech. comm. Angleterre (MW)', 'double'], ['energie_Ech. comm. Espagne (MW)', 'double'], ['energie_Ech. comm. Italie (MW)', 'double'], ['energie_Ech. comm. Suisse (MW)', 'double'], ['energie_Ech. comm. Allemagne-Belgique (MW)', 'double'], ['energie_Fioul - TAC (MW)', 'double'], ['energie_Fioul - Cogénération (MW)', 'double'], ['energie_Fioul - Autres (MW)', 'double'], ['energie_Gaz - TAC (MW)', 'double'], ['energie_Gaz - Cogénération (MW)', 'double'], ['energie_Gaz - CCG (MW)', 'double'], ['energie_Gaz - Autres (MW)', 'double'], ["energie_Hydraulique - Fil de l'eau + éclusée (MW)", 'double'], ['energie_Hydraulique - Lacs (MW)', 'double'], ['energie_Hydraulique - STEP turbinage (MW)', 'double'], ['energie_Bioénergies - Déchets (MW)', 'double'], ['energie_Bioénergies - Biomasse (MW)', 'double'], ['energie_Bioénergies - Biogaz (MW)', 'double'], ['energie_Thermique_calcule (MW)', 'double'], ['energie_Production_totale_calculee (MW)', 'double'], ['energie_Production_renouvelable_calculee (MW)', 'double'], ['energie_Consommation_estimee (MWh)', 'double'], ['energie_Production_estimee (MWh)', 'double'], ['energie_Production_renouvelable_estimee (MWh)', 'double'], ['energie_Part_renouvelable_calculee (%)', 'double'], ['meteo_T', 'double'], ['meteo_TN', 'double'], ['meteo_TX', 'double'], ['meteo_RR1', 'double'], ['meteo_FF', 'double'], ['meteo_DD', 'double'], ['meteo_GLO', 'double'], ['meteo_INS', 'double'], ['meteo_U', 'double'], ['meteo_TD', 'double'], ['meteo_FXI', 'double'], ['meteo_FXY', 'double'], ['meteo_PSTAT', 'double'], ['meteo_PMER', 'double'], ['meteo_N', 'double'], ['population_totale', 'int64'], ['statut_population', 'string']], 'file': 'energie_meteo_population_national_principal.csv', 'count': 43824}, 'energie_nationale_strict': {'fields': [['id_heure', 'int32'], ['date_heure_utc', 'date'], ['annee', 'int32'], ['energie_Consommation (MW)', 'double'], ['energie_Prévision J-1 (MW)', 'double'], ['energie_Prévision J (MW)', 'double'], ['energie_Fioul (MW)', 'double'], ['energie_Charbon (MW)', 'double'], ['energie_Gaz (MW)', 'double'], ['energie_Nucléaire (MW)', 'double'], ['energie_Eolien (MW)', 'double'], ['energie_Solaire (MW)', 'double'], ['energie_Hydraulique (MW)', 'double'], ['energie_Pompage (MW)', 'double'], ['energie_Bioénergies (MW)', 'double'], ['energie_Ech. physiques (MW)', 'double'], ['energie_Taux de CO2 (g/kWh)', 'double'], ['energie_Ech. comm. Angleterre (MW)', 'double'], ['energie_Ech. comm. Espagne (MW)', 'double'], ['energie_Ech. comm. Italie (MW)', 'double'], ['energie_Ech. comm. Suisse (MW)', 'double'], ['energie_Ech. comm. Allemagne-Belgique (MW)', 'double'], ['energie_Fioul - TAC (MW)', 'double'], ['energie_Fioul - Cogénération (MW)', 'double'], ['energie_Fioul - Autres (MW)', 'double'], ['energie_Gaz - TAC (MW)', 'double'], ['energie_Gaz - Cogénération (MW)', 'double'], ['energie_Gaz - CCG (MW)', 'double'], ['energie_Gaz - Autres (MW)', 'double'], ["energie_Hydraulique - Fil de l'eau + éclusée (MW)", 'double'], ['energie_Hydraulique - Lacs (MW)', 'double'], ['energie_Hydraulique - STEP turbinage (MW)', 'double'], ['energie_Bioénergies - Déchets (MW)', 'double'], ['energie_Bioénergies - Biomasse (MW)', 'double'], ['energie_Bioénergies - Biogaz (MW)', 'double'], ['energie_Thermique_calcule (MW)', 'double'], ['energie_Production_totale_calculee (MW)', 'double'], ['energie_Production_renouvelable_calculee (MW)', 'double'], ['energie_Consommation_estimee (MWh)', 'double'], ['energie_Production_estimee (MWh)', 'double'], ['energie_Production_renouvelable_estimee (MWh)', 'double'], ['energie_Part_renouvelable_calculee (%)', 'double'], ['meteo_T', 'double'], ['meteo_TN', 'double'], ['meteo_TX', 'double'], ['meteo_RR1', 'double'], ['meteo_FF', 'double'], ['meteo_DD', 'double'], ['meteo_GLO', 'double'], ['meteo_INS', 'double'], ['meteo_U', 'double'], ['meteo_TD', 'double'], ['meteo_FXI', 'double'], ['meteo_FXY', 'double'], ['meteo_PSTAT', 'double'], ['meteo_PMER', 'double'], ['meteo_N', 'double'], ['population_totale', 'int64'], ['statut_population', 'string']], 'file': 'energie_meteo_population_national_strict.csv', 'count': 43824}, 'energie_regionale_principal': {'fields': [['code_region', 'string'], ['id_heure', 'int32'], ['date_heure_utc', 'date'], ['annee', 'int32'], ['energie_Consommation (MW)', 'double'], ['energie_Thermique (MW)', 'double'], ['energie_Nucléaire (MW)', 'double'], ['energie_Eolien (MW)', 'double'], ['energie_Solaire (MW)', 'double'], ['energie_Hydraulique (MW)', 'double'], ['energie_Pompage (MW)', 'double'], ['energie_Bioénergies (MW)', 'double'], ['energie_Ech. physiques (MW)', 'double'], ['energie_Eolien terrestre', 'double'], ['energie_Eolien offshore', 'double'], ['energie_TCO Thermique (%)', 'double'], ['energie_TCO Nucléaire (%)', 'double'], ['energie_TCO Eolien (%)', 'double'], ['energie_TCO Solaire (%)', 'double'], ['energie_TCO Hydraulique (%)', 'double'], ['energie_TCO Bioénergies (%)', 'double'], ['energie_TCH Thermique (%)', 'double'], ['energie_TCH Nucléaire (%)', 'double'], ['energie_TCH Eolien (%)', 'double'], ['energie_TCH Solaire (%)', 'double'], ['energie_TCH Hydraulique (%)', 'double'], ['energie_TCH Bioénergies (%)', 'double'], ['energie_Production_totale_calculee (MW)', 'double'], ['energie_Production_renouvelable_calculee (MW)', 'double'], ['energie_Consommation_estimee (MWh)', 'double'], ['energie_Production_estimee (MWh)', 'double'], ['energie_Production_renouvelable_estimee (MWh)', 'double'], ['energie_Part_renouvelable_calculee (%)', 'double'], ['meteo_T', 'double'], ['meteo_TN', 'double'], ['meteo_TX', 'double'], ['meteo_RR1', 'double'], ['meteo_FF', 'double'], ['meteo_DD', 'double'], ['meteo_GLO', 'double'], ['meteo_INS', 'double'], ['meteo_U', 'double'], ['meteo_TD', 'double'], ['meteo_FXI', 'double'], ['meteo_FXY', 'double'], ['meteo_PSTAT', 'double'], ['meteo_PMER', 'double'], ['meteo_N', 'double'], ['population_totale', 'int64'], ['statut_population', 'string'], ['consommation_estimee_kWh_par_habitant', 'double'], ['production_estimee_kWh_par_habitant', 'double']], 'file': 'energie_meteo_population_regional_principal.csv', 'count': 525888}, 'energie_regionale_strict': {'fields': [['code_region', 'string'], ['id_heure', 'int32'], ['date_heure_utc', 'date'], ['annee', 'int32'], ['energie_Consommation (MW)', 'double'], ['energie_Thermique (MW)', 'double'], ['energie_Nucléaire (MW)', 'double'], ['energie_Eolien (MW)', 'double'], ['energie_Solaire (MW)', 'double'], ['energie_Hydraulique (MW)', 'double'], ['energie_Pompage (MW)', 'double'], ['energie_Bioénergies (MW)', 'double'], ['energie_Ech. physiques (MW)', 'double'], ['energie_Eolien terrestre', 'double'], ['energie_Eolien offshore', 'double'], ['energie_TCO Thermique (%)', 'double'], ['energie_TCO Nucléaire (%)', 'double'], ['energie_TCO Eolien (%)', 'double'], ['energie_TCO Solaire (%)', 'double'], ['energie_TCO Hydraulique (%)', 'double'], ['energie_TCO Bioénergies (%)', 'double'], ['energie_TCH Thermique (%)', 'double'], ['energie_TCH Nucléaire (%)', 'double'], ['energie_TCH Eolien (%)', 'double'], ['energie_TCH Solaire (%)', 'double'], ['energie_TCH Hydraulique (%)', 'double'], ['energie_TCH Bioénergies (%)', 'double'], ['energie_Production_totale_calculee (MW)', 'double'], ['energie_Production_renouvelable_calculee (MW)', 'double'], ['energie_Consommation_estimee (MWh)', 'double'], ['energie_Production_estimee (MWh)', 'double'], ['energie_Production_renouvelable_estimee (MWh)', 'double'], ['energie_Part_renouvelable_calculee (%)', 'double'], ['meteo_T', 'double'], ['meteo_TN', 'double'], ['meteo_TX', 'double'], ['meteo_RR1', 'double'], ['meteo_FF', 'double'], ['meteo_DD', 'double'], ['meteo_GLO', 'double'], ['meteo_INS', 'double'], ['meteo_U', 'double'], ['meteo_TD', 'double'], ['meteo_FXI', 'double'], ['meteo_FXY', 'double'], ['meteo_PSTAT', 'double'], ['meteo_PMER', 'double'], ['meteo_N', 'double'], ['population_totale', 'int64'], ['statut_population', 'string'], ['consommation_estimee_kWh_par_habitant', 'double'], ['production_estimee_kWh_par_habitant', 'double']], 'file': 'energie_meteo_population_regional_strict.csv', 'count': 525888}, 'dim_calendrier': {'fields': [['id_heure', 'int32'], ['date_heure_utc', 'date'], ['date_heure_paris', 'string'], ['date_locale', 'string'], ['annee', 'int32'], ['trimestre', 'int32'], ['mois', 'int32'], ['jour', 'int32'], ['heure_locale', 'int32'], ['jour_semaine', 'int32'], ['semaine_iso', 'int32'], ['annee_iso', 'int32'], ['decalage_utc_minutes', 'int32'], ['heure_ete', 'bool'], ['weekend', 'bool'], ['saison', 'string']], 'file': 'dim_calendrier_horaire.csv', 'count': 43824}, 'dim_region': {'fields': [['code_region', 'string'], ['region', 'string'], ['nombre_departements', 'int32'], ['perimetre', 'string'], ['present_ds02', 'bool'], ['present_ds04', 'bool']], 'file': 'dim_region.csv', 'count': 12}, 'dim_population_regionale': {'fields': [['code_region', 'string'], ['region', 'string'], ['annee', 'int32'], ['date_reference', 'string'], ['population_totale', 'int64'], ['statut_estimation', 'string'], ['feuille_source', 'string'], ['cellule_population', 'string'], ['source', 'string'], ['unite', 'string'], ['version_source', 'string'], ['annee_arrete_resultats', 'int32'], ['validation_documentaire', 'string'], ['version_politique_qualite', 'string'], ['cellule_statut_estimation', 'string'], ['region_source_insee', 'string'], ['statut_population_harmonise', 'string'], ['id_region_annee', 'string'], ['perimetre', 'string'], ['version_preparation', 'string']], 'file': 'ds04_population_regionale.csv', 'count': 60}, 'dim_population_nationale': {'fields': [['annee', 'int32'], ['population_totale', 'int64'], ['nombre_regions', 'int32'], ['statut_estimation', 'string'], ['date_reference', 'string'], ['perimetre', 'string'], ['source', 'string'], ['unite', 'string'], ['version_preparation', 'string'], ['evolution_annuelle_pct', 'double']], 'file': 'ds04_population_nationale.csv', 'count': 5}, 'dictionnaire_donnees': {'fields': [['niveau', 'string'], ['mode', 'string'], ['variable', 'string'], ['origine', 'string'], ['type_pandas', 'string'], ['presents', 'int32'], ['absents', 'int32'], ['taux_presence_pct', 'double'], ['non_additif_temps', 'bool']], 'file': 'dictionnaire_final.csv', 'count': 222}, 'indicateurs_annuels': {'fields': [['niveau', 'string'], ['mode', 'string'], ['indicateur', 'string'], ['annee', 'int32'], ['code_region', 'string'], ['heures_attendues', 'int32'], ['heures_valides', 'int32'], ['energie_observee_MWh', 'double'], ['population', 'int64'], ['kWh_par_habitant_observes', 'double'], ['annee_complete', 'bool']], 'file': 'indicateurs_annuels_observes.csv', 'count': 260}, 'reserves_methodologiques': {'fields': [['id_reserve', 'string'], ['theme', 'string'], ['description', 'string']], 'file': 'reserves_methodologiques_finales.csv', 'count': 8}}
KEYS = {
    "energie_nationale_principal": ["id_heure"],
    "energie_nationale_strict": ["id_heure"],
    "energie_regionale_principal": ["code_region", "id_heure"],
    "energie_regionale_strict": ["code_region", "id_heure"],
    "dim_calendrier": ["id_heure"], "dim_region": ["code_region"],
    "dim_population_regionale": ["code_region", "annee"],
    "dim_population_nationale": ["annee"],
    "dictionnaire_donnees": ["niveau", "mode", "variable"],
    "indicateurs_annuels": ["niveau", "mode", "indicateur", "annee", "code_region"],
    "reserves_methodologiques": ["id_reserve"]
}
REGIONS = set("11 24 27 28 32 44 52 53 75 76 84 93".split())

def check(ok, msg):
    if not ok: raise ValueError(msg)

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024), b""): h.update(b)
    return h.hexdigest()

def normalize(n):
    n=unicodedata.normalize("NFKD", n).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", n).strip("_")

def convert(value, kind, name):
    if value == "": return None
    if kind == "string":
        if name == "code_region": check(value in REGIONS, "Code region invalide")
        if name in ("date_locale", "date_reference", "version_source"):
            check(datetime.strptime(value,"%Y-%m-%d").strftime("%Y-%m-%d")==value,"Date civile invalide")
        if name == "date_heure_paris":
            check(datetime.fromisoformat(value).utcoffset() is not None,"Offset absent")
        return value
    if kind in ("int32", "int64"):
        check(re.fullmatch(r"[+-]?\d+",value),"Entier invalide")
        x=int(value); bits=32 if kind=="int32" else 64
        check(-2**(bits-1)<=x<2**(bits-1),"Entier hors limites")
        return x
    if kind=="double":
        x=float(value); check(math.isfinite(x),"Double non fini"); return x
    if kind=="bool":
        check(value.lower() in ("true","false"),"Booleen invalide"); return value.lower()=="true"
    if kind=="date":
        check(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",value),"UTC invalide")
        return datetime.fromisoformat(value.replace("Z","+00:00"))
    raise ValueError(kind)

def rows(path, spec):
    names=[n for n,t in spec["fields"]]
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f,delimiter=";",strict=True)
        check(next(reader)==names, f"En-tete inattendu : {path.name}")
        for i,row in enumerate(reader,1):
            check(len(row)==len(names),f"Largeur incorrecte : {path.name} ligne {i}")
            try: yield i,{n:convert(v,t,n) for (n,t),v in zip(spec["fields"],row)}
            except Exception as e: raise ValueError(f"{path.name} ligne {i}: {e}") from e

def export(path, records):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]),delimiter=";"); w.writeheader(); w.writerows(records)

def main():
    start=time.monotonic()
    check(not OUT.exists(),f"Dossier deja present : {OUT}")
    manifest=ROOT/"manifeste_transfert_mongodb.csv"
    mh=sha(manifest)
    with manifest.open(encoding="utf-8-sig",newline="") as f: entries=list(csv.DictReader(f,delimiter=";"))
    check(len(entries)==11 and {r["collection"] for r in entries}==set(SCHEMAS),"Manifeste non conforme")
    ref=[]; bilan=[]; hashes={}; total=0
    for entry in entries:
        c=entry["collection"]; spec=SCHEMAS[c]; path=ROOT/"data"/spec["file"]
        check(entry["fichier"]==spec["file"] and int(entry["documents_attendus"])==spec["count"] and int(entry["nombre_colonnes"])==len(spec["fields"]),f"Manifeste divergent : {c}")
        check(path.stat().st_size==int(entry["taille_octets"]),f"Taille divergente : {c}")
        hashes[path]=sha(path); check(hashes[path]==entry["sha256"].lower(),f"SHA256 divergent : {c}")
        mapping={n:normalize(n) for n,t in spec["fields"]}
        check(len(set(mapping.values()))==len(mapping) and all(mapping.values()) and "_id" not in mapping.values(),f"Collision de noms : {c}")
        seen=set(); nulls=Counter(); count=0
        for i,doc in rows(path,spec):
            key=tuple(doc[n] for n in KEYS[c])
            for n,v in zip(KEYS[c],key):
                allowed=c=="indicateurs_annuels" and n=="code_region" and doc["niveau"]=="national"
                check((v is None)==allowed,f"Cle invalide : {c} ligne {i} champ {n}")
            check(key not in seen,f"Doublon : {c} ligne {i} cle {key}"); seen.add(key)
            nulls.update(n for n,v in doc.items() if v is None); count+=1
        check(count==spec["count"],f"Effectif divergent : {c}")
        for n,t in spec["fields"]:
            ref.append(dict(collection=c,champ_csv=n,champ_bson=mapping[n],type_bson=t,nullable=str(nulls[n]>0),nombre_null=nulls[n],nombre_non_null=count-nulls[n],cle_metier=str(n in KEYS[c])))
        bilan.append(dict(collection=c,documents=count,colonnes=len(mapping),cles_uniques=len(seen),valeurs_null=sum(nulls.values()),statut="OK")); total+=count
        print(f"[OK] {c} : {count:,} documents | {len(mapping)} champs | {sum(nulls.values()):,} null",flush=True)
    check(total==1183815 and len(ref)==297,"Totaux incorrects")
    for path,h in hashes.items(): check(sha(path)==h,f"Source modifiee : {path.name}")
    check(sha(manifest)==mh,"Manifeste modifie")
    OUT.mkdir()
    export(OUT/"referentiel_conversion_bson.csv",ref)
    export(OUT/"controles_conversion_bson.csv",bilan)
    export(OUT/"referentiel_cles_mongodb.csv",[dict(collection=c,ordre=i+1,champ_bson=normalize(n)) for c,ks in KEYS.items() for i,n in enumerate(ks)])
    print(f"Collections : 11/11\nChamps : {len(ref)}\nDocuments : {total:,}\nSources intactes : 11/11\nDuree : {time.monotonic()-start:.2f} s\nSTATUT : REFERENTIEL_CONVERSION_BSON_VALIDE")

if __name__=="__main__": main()
