import csv, math, time, json
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path
from pymongo import MongoClient
from bson.codec_options import CodecOptions
import etape_12_4_9_bson as ref

def main():
    start=time.monotonic(); checks=[]; annual=[]; differences=[]
    def check(label, ok):
        if not ok: raise ValueError(label)
        checks.append({'controle':label,'statut':'OK'}); print('[OK]',label,flush=True)
    def close(a,b):
        return a is None and b is None or a is not None and b is not None and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
    with MongoClient('mongodb://127.0.0.1:27017/',serverSelectionTimeoutMS=5000) as client:
        db=client.get_database('france_energy_analytics',codec_options=CodecOptions(tz_aware=True,tzinfo=timezone.utc))
        check('Collections',set(db.list_collection_names())==set(ref.SCHEMAS))
        cal={d['id_heure']:d for d in db.dim_calendrier.find({}, {'_id':0})}
        begin=datetime(2020,12,31,23,tzinfo=timezone.utc)
        check('Calendrier UTC continu',len(cal)==43824 and {d['date_heure_utc'] for d in cal.values()}=={begin+timedelta(hours=i) for i in range(43824)})
        years=Counter(d['annee'] for d in cal.values())
        check('Annees civiles',years=={2021:8760,2022:8760,2023:8760,2024:8784,2025:8760})
        regions={d['code_region'] for d in db.dim_region.find()}
        check('Regions',regions==ref.REGIONS)
        pn={d['annee']:d for d in db.dim_population_nationale.find()}
        pr={(d['code_region'],d['annee']):d for d in db.dim_population_regionale.find()}
        check('Dimensions population',set(pn)==set(years) and set(pr)=={(r,y) for r in regions for y in years} and all(d['population_totale']>0 for d in list(pn.values())+list(pr.values())))
        check('Sommes population',all(pn[y]['population_totale']==sum(pr[r,y]['population_totale'] for r in regions) for y in years))
        catalog={(d['niveau'],d['mode'],d['variable']):d for d in db.dictionnaire_donnees.find()}
        expected={(d['niveau'],d['mode'],d['indicateur'],d['annee'],d['code_region']):d for d in db.indicateurs_annuels.find()}
        check('Referentiels documentaires',len(catalog)==222 and len(expected)==260 and db.reserves_methodologiques.count_documents({})==8)
        for level,tag,removed_expected in [('national','nationale',53),('regional','regionale',294)]:
            regional=level=='regional'; names=[f'energie_{tag}_{m}' for m in ('principal','strict')]; spec=ref.SCHEMAS[names[0]]
            fields={ref.normalize(n):n for n,t in spec['fields']}; keys=[(k,1) for k in ref.KEYS[names[0]]]
            counts=[Counter(),Counter()]; removed=Counter(); groups=defaultdict(lambda:[0,0,0.0]); seen=set(); n=0
            cursors=[db[c].find({}, {'_id':0}).sort(keys).batch_size(2000) for c in names]
            for a,b in zip_longest(*cursors):
                if a is None or b is None: raise ValueError('Longueurs differentes')
                key=tuple(a[k] for k,_ in keys)
                if key in seen or key!=tuple(b[k] for k,_ in keys): raise ValueError('Cle divergente')
                seen.add(key); n+=1
                c=cal[a['id_heure']]; y=a['annee']; r=a.get('code_region'); p=pr[r,y] if regional else pn[y]
                if a['date_heure_utc']!=c['date_heure_utc'] or y!=c['annee'] or a['population_totale']!=p['population_totale'] or a['statut_population']!=('DEFINITIVE' if y<=2023 else 'PROVISOIRE'): raise ValueError(f'Reference divergente {key}')
                if set(a)!=set(fields) or set(b)!=set(fields): raise ValueError('Schema divergent')
                for f,original in fields.items():
                    x,z=a[f],b[f]; counts[0][f]+=x is not None; counts[1][f]+=z is not None
                    mutable=original.startswith('energie_') or original.endswith('par_habitant')
                    if mutable and x is not None and z is None: removed[f]+=1
                    elif x!=z and not (mutable and close(x,z)): raise ValueError(f'Divergence {key} {f}')
                for mode,d in zip(('principal','strict'),(a,b)):
                    for measure in ('Consommation','Production'):
                        v=d[ref.normalize(f'energie_{measure}_estimee (MWh)')]
                        if regional and not close(d[measure.lower()+'_estimee_kwh_par_habitant'],None if v is None else v*1000/p['population_totale']): raise ValueError('Ratio horaire divergent')
                        g=groups[level,mode,measure,y,r]; g[0]+=1
                        if v is not None: g[1]+=1; g[2]+=v
                if n%100000==0: print(level,n,flush=True)
            check(level+' grille et references',n==spec['count'])
            check(level+' comparaison exhaustive',sum(removed.values())==removed_expected)
            for f,original in fields.items():
                differences.append(dict(niveau=level,variable=original,valeurs_ecartees=removed[f]))
                for i,mode in enumerate(('principal','strict')):
                    d=catalog[level,mode,original]
                    if d['presents']!=counts[i][f] or d['absents']!=n-counts[i][f]: raise ValueError('Couverture divergente '+original)
            check(level+' couverture dictionnaire',True)
            for k,(hours,valid,total) in groups.items():
                d=expected[k]; _,mode,measure,y,r=k; pop=(pr[r,y] if regional else pn[y])['population_totale']; total=total if valid else None
                ratio=total*1000/pop if regional and total is not None else None
                if not (hours==d['heures_attendues'] and valid==d['heures_valides'] and pop==d['population'] and (hours==valid)==d['annee_complete'] and close(total,d['energie_observee_mwh']) and close(ratio,d['kwh_par_habitant_observes'])): raise ValueError(f'Indicateur divergent {k}')
                annual.append(dict(niveau=level,mode=mode,indicateur=measure,annee=y,code_region=r,heures_attendues=hours,heures_valides=valid,energie_observee_MWh=total,population=pop,kWh_par_habitant_observes=ratio,annee_complete=hours==valid))
            check(level+' agregats annuels',True)
        check('260 indicateurs recalcules',len(annual)==260)
        stats=db.command('dbStats',scale=1)
        check('Effectifs et index',stats['objects']==1183815 and stats['indexes']==33)
        out=Path(r'C:\France_Energy_Analytics')/('validation_finale_mongodb_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
        out.mkdir()
        for name,rows in [('controles_metier.csv',checks),('comparaison_modes.csv',differences),('indicateurs_recalcules.csv',annual)]: ref.export(out/name,rows)
        bilan=dict(statut='VALIDATION_FINALE_MONGODB_REUSSIE',collections=11,documents=1183815,index=33,indicateurs=260,nulls_supplementaires=347,controles=len(checks),stockage_octets=stats['totalSize'],duree_secondes=round(time.monotonic()-start,2))
        ref.export(out/'bilan_final_mongodb.csv',[bilan]); print(json.dumps(bilan,indent=2)); print('Dossier :',out); print('STATUT : VALIDATION_FINALE_MONGODB_REUSSIE')
if __name__=='__main__': main()
