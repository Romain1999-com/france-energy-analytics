from pathlib import Path
import pandas as pd
import numpy as np
import hashlib, time, gc, os

def harmonisation_116():
    start=time.time()
    base=Path('/content/drive/MyDrive/Projet_Final_Data_Analyst')
    out=base/'01_Harmonisation_Intersources'
    common=base/'00_Referentiels_Communs'
    folders={i:base/n for i,n in enumerate(['DS01_RTE_National','DS02_RTE_Regional','DS03_Meteo_France','DS04_INSEE'],1)}
    checks=[]; inputs={}; exports=[]; coverage=[]; dictionary=[]
    def check(label, ok):
        if not bool(ok): raise AssertionError(label)
        checks.append({'controle':label,'statut':'OK'})
    def sha(p):
        h=hashlib.sha256()
        with p.open('rb') as f:
            for b in iter(lambda:f.read(2**20),b''): h.update(b)
        return h.hexdigest()
    def read(p, **kw):
        check('Disponible '+p.name,p.is_file())
        if p not in inputs: inputs[p]=sha(p)
        return pd.read_csv(p,sep=';',encoding='utf-8-sig',**kw)
    def export(df,name):
        p=out/name; tmp=p.with_suffix('.tmp.csv')
        df.to_csv(tmp,sep=';',encoding='utf-8-sig',index=False)
        count=sum(len(x) for x in pd.read_csv(tmp,sep=';',encoding='utf-8-sig',usecols=[df.columns[0]],chunksize=100000))
        check('Export '+name,count==len(df))
        os.replace(tmp,p)
        exports.append(dict(fichier=name,lignes=len(df),colonnes=len(df.columns),sha256=sha(p)))
        print('Export',name,len(df),flush=True)
    out.mkdir(exist_ok=True)
    for i,status in [(1,'PREPARATION_HORAIRE_DS01_VALIDEE'),(2,'PREPARATION_HORAIRE_DS02_VALIDEE'),(3,'PREPARATION_HORAIRE_DS03_VALIDEE'),(4,'PREPARATION_DS04_VALIDEE')]:
        b=read(folders[i]/'metadata'/f'bilan_preparation_ds0{i}.csv',dtype=str)
        check('Statut DS0'+str(i),status in b.to_numpy())
    cal=read(common/'dim_calendrier_horaire.csv',dtype=str)
    reg=read(common/'dim_region.csv',dtype=str)
    check('Calendrier',len(cal)==43824 and cal.id_heure.is_unique and cal.date_heure_utc.is_unique)
    check('Regions',len(reg)==12 and reg.code_region.is_unique)
    cal['annee']=cal.annee.astype(int)
    check('Annees civiles',set(cal.annee)==set(range(2021,2026)))
    for level,i,n in [('national',1,43824),('regional',2,525888)]:
        keys=['id_heure'] if i==1 else ['code_region','id_heure']
        basegrid=cal[['id_heure','date_heure_utc','annee']].copy()
        if i==2: basegrid=reg[['code_region']].merge(basegrid,how='cross')
        idx=pd.MultiIndex.from_frame(basegrid[keys])
        def aligned(path, numeric=True):
            d=read(path,dtype={k:str for k in keys})
            check(path.name+' colonnes cles',set(keys+['date_heure_utc','annee']).issubset(d.columns))
            check(path.name+' unicite',len(d)==n and not d.duplicated(keys).any())
            ix=pd.MultiIndex.from_frame(d[keys]); pos=ix.get_indexer(idx)
            check(path.name+' couverture cles',(pos>=0).all())
            d=d.iloc[pos].reset_index(drop=True)
            check(path.name+' UTC',pd.to_datetime(d.date_heure_utc,utc=True).equals(pd.to_datetime(basegrid.date_heure_utc,utc=True)))
            check(path.name+' annee',np.array_equal(d.annee.astype(int),basegrid.annee))
            return d.drop(columns=keys+['date_heure_utc','annee'])
        met=aligned(folders[3]/'processed'/f'ds03_{level}_horaire_principal.csv').add_prefix('meteo_')
        qname='nationale' if i==1 else 'regionale'
        q=aligned(folders[3]/'processed'/f'ds03_qualite_horaire_{qname}.csv'); del q
        q=aligned(folders[i]/'processed'/f'ds0{i}_qualite_horaire.csv'); del q
        pop=read(folders[4]/'processed'/f'ds04_population_{qname}.csv',dtype={'code_region':str})
        pk=['annee'] if i==1 else ['code_region','annee']
        pop['annee']=pop.annee.astype(int)
        status='statut_estimation' if i==1 else 'statut_population_harmonise'
        check(level+' population unique',len(pop)==(5 if i==1 else 60) and not pop.duplicated(pk).any())
        pop=pop[pk+['population_totale',status]].rename(columns={status:'statut_population'})
        popgrid=basegrid[pk].merge(pop,on=pk,how='left',validate='many_to_one',sort=False)
        check(level+' population complete',len(popgrid)==n and popgrid.population_totale.gt(0).all() and popgrid.statut_population.notna().all())
        for mode in ['principal','strict']:
            energy=aligned(folders[i]/'processed'/f'ds0{i}_{level}_horaire_{mode}.csv').add_prefix('energie_')
            result=pd.concat([basegrid,energy,met,popgrid[['population_totale','statut_population']]],axis=1)
            check(level+mode+' cardinalite',len(result)==n and not result.duplicated(keys).any() and result.columns.is_unique)
            # National: do not compute ratios until RTE geographic scope is confirmed.
            if i==2:
                for src,dst in [('Consommation_estimee (MWh)','consommation_estimee_kWh_par_habitant'),('Production_estimee (MWh)','production_estimee_kWh_par_habitant')]:
                    c='energie_'+src
                    check('Variable '+c,c in result.columns)
                    result[dst]=result[c]*1000/result.population_totale
            for c in result.columns:
                coverage.append(dict(niveau=level,mode=mode,variable=c,lignes=n,presents=int(result[c].notna().sum()),absents=int(result[c].isna().sum())))
                dictionary.append(dict(niveau=level,mode=mode,variable=c,origine='RTE' if c.startswith('energie_') else 'Meteo-France' if c.startswith('meteo_') else 'INSEE' if c in ['population_totale','statut_population'] else 'CALCUL' if c.endswith('par_habitant') else 'REFERENTIEL_COMMUN'))
            export(result,f'energie_meteo_population_{level}_{mode}.csv')
            del result,energy; gc.collect()
        del met,popgrid; gc.collect()
    for p,h in inputs.items(): check('Integrite '+p.name,sha(p)==h)
    export(pd.DataFrame(coverage),'couverture_intersources.csv')
    export(pd.DataFrame(dictionary),'dictionnaire_intersources.csv')
    export(pd.DataFrame([{'fichier':str(p.relative_to(base)),'sha256':h} for p,h in inputs.items()]),'integrite_entrees_intersources.csv')
    export(pd.DataFrame(checks),'controles_harmonisation.csv')
    export(pd.DataFrame([dict(statut='HARMONISATION_INTERSOURCES_VALIDEE',lignes_nationales_par_mode=43824,lignes_regionales_par_mode=525888,imputation=False,ratio_national_calcule=False,controles_valides=len(checks),referentiels_intacts=len(inputs))]),'bilan_harmonisation.csv')
    export(pd.DataFrame(exports),'manifeste_harmonisation.csv')
    print('Controles valides :',len(checks),'Exports :',len(exports),'Duree :',round(time.time()-start,2))
    print('STATUT : HARMONISATION_INTERSOURCES_VALIDEE')

if __name__=='__main__': harmonisation_116()
