from pathlib import Path
import hashlib, time, gc, os
import pandas as pd
import numpy as np


def validation_117():
    start=time.time()
    base=Path('/content/drive/MyDrive/Projet_Final_Data_Analyst')
    src=base/'01_Harmonisation_Intersources'
    common=base/'00_Referentiels_Communs'
    out=base/'02_Validation_Finale'
    checks=[]; inputs={}; exports=[]; comparisons=[]; catalog=[]; annual=[]
    def check(label, ok):
        if not bool(ok): raise AssertionError(label)
        checks.append({'controle':label,'statut':'OK'})
    def sha(p):
        h=hashlib.sha256()
        with p.open('rb') as f:
            for b in iter(lambda:f.read(2**20),b''): h.update(b)
        return h.hexdigest()
    def read(p,**kw):
        if p not in inputs: inputs[p]=sha(p)
        return pd.read_csv(p,sep=';',encoding='utf-8-sig',**kw)
    manifest=read(src/'manifeste_harmonisation.csv')
    expected={f'energie_meteo_population_{l}_{m}.csv' for l in ['national','regional'] for m in ['principal','strict']}|{'couverture_intersources.csv','dictionnaire_intersources.csv','integrite_entrees_intersources.csv','controles_harmonisation.csv','bilan_harmonisation.csv'}
    check('Manifeste historique complet',len(manifest)==9 and set(manifest.fichier)==expected)
    for r in manifest.itertuples():
        p=src/r.fichier; inputs[p]=sha(p)
        check('SHA256 '+r.fichier,inputs[p]==r.sha256)
        header=pd.read_csv(p,sep=';',encoding='utf-8-sig',nrows=0)
        check('Colonnes '+r.fichier,len(header.columns)==r.colonnes)
        count=sum(len(x) for x in pd.read_csv(p,sep=';',encoding='utf-8-sig',usecols=[header.columns[0]],chunksize=100000))
        check('Lignes '+r.fichier,count==r.lignes)
    hist=read(src/'controles_harmonisation.csv'); bilan=read(src/'bilan_harmonisation.csv')
    check('Journal historique',len(hist)==112 and hist.statut.eq('OK').all())
    check('Bilan historique',len(bilan)==1 and bilan.statut.iloc[0]=='HARMONISATION_INTERSOURCES_VALIDEE' and bilan.controles_valides.iloc[0]==113)
    old=read(src/'integrite_entrees_intersources.csv')
    check('18 entrees historiques',len(old)==18 and old.fichier.is_unique)
    for r in old.itertuples():
        p=base/r.fichier; inputs[p]=sha(p); check('Entree historique '+r.fichier,inputs[p]==r.sha256)
    cal=read(common/'dim_calendrier_horaire.csv',dtype=str); reg=read(common/'dim_region.csv',dtype=str)
    cov=read(src/'couverture_intersources.csv'); dic=read(src/'dictionnaire_intersources.csv')
    check('Referentiels',len(cal)==43824 and cal.id_heure.is_unique and len(reg)==12 and reg.code_region.is_unique)
    check('Dictionnaire et couverture',len(cov)==len(dic)==222 and not cov.duplicated(['niveau','mode','variable']).any() and not dic.duplicated(['niveau','mode','variable']).any())
    for level,n in [('national',43824),('regional',525888)]:
        keys=['id_heure'] if level=='national' else ['code_region','id_heure']
        grid=cal[['id_heure','date_heure_utc','annee']].copy()
        if level=='regional': grid=reg[['code_region']].merge(grid,how='cross')
        grid=grid.sort_values(keys).reset_index(drop=True)
        frames={}
        for mode in ['principal','strict']:
            p=src/f'energie_meteo_population_{level}_{mode}.csv'
            d=read(p,dtype={k:str for k in keys+['annee']}).sort_values(keys).reset_index(drop=True)
            label=level+' '+mode
            check(label+' cles',len(d)==n and not d.duplicated(keys).any() and d[keys].equals(grid[keys]))
            check(label+' UTC',pd.to_datetime(d.date_heure_utc,utc=True).equals(pd.to_datetime(grid.date_heure_utc,utc=True)))
            check(label+' annees',d.annee.equals(grid.annee))
            check(label+' population',d.population_totale.gt(0).all() and d.statut_population.eq(np.where(d.annee.astype(int)<=2023,'DEFINITIVE','PROVISOIRE')).all())
            pk=['annee'] if level=='national' else ['code_region','annee']
            pop=read(base/'DS04_INSEE'/'processed'/('ds04_population_nationale.csv' if level=='national' else 'ds04_population_regionale.csv'),dtype={k:str for k in pk})
            ref=d[pk].merge(pop[pk+['population_totale']],on=pk,how='left',validate='many_to_one')
            check(label+' population source',np.array_equal(d.population_totale,ref.population_totale))
            cc=cov[(cov.niveau==level)&(cov['mode']==mode)].set_index('variable'); dd=dic[(dic.niveau==level)&(dic['mode']==mode)].set_index('variable')
            check(label+' dictionnaire',set(d.columns)==set(cc.index)==set(dd.index))
            for c in d.columns:
                present=int(d[c].notna().sum()); check(label+' couverture '+c,present==cc.loc[c,'presents'] and n-present==cc.loc[c,'absents'] and n==cc.loc[c,'lignes'])
                catalog.append(dict(niveau=level,mode=mode,variable=c,origine=dd.loc[c,'origine'],type_pandas=str(d[c].dtype),presents=present,absents=n-present,taux_presence_pct=100*present/n,non_additif_temps=c=='population_totale' or c.startswith('meteo_') or '%' in c or 'MW)' in c or 'g/kWh' in c))
            for measure,ratio in [('Consommation','consommation'),('Production','production')]:
                c=f'energie_{measure}_estimee (MWh)'; r=f'{ratio}_estimee_kWh_par_habitant'
                if level=='regional': check(label+' formule '+r,np.allclose(d[r],d[c]*1000/d.population_totale,equal_nan=True,rtol=1e-10,atol=1e-12))
                else: check(label+' ratio national absent',r not in d)
                for key,g in d.groupby(pk,sort=False):
                    key=key if isinstance(key,tuple) else (key,)
                    valid=int(g[c].notna().sum()); total=g[c].sum(min_count=1)
                    annual.append(dict(niveau=level,mode=mode,indicateur=measure,annee=key[-1],code_region=key[0] if level=='regional' else '',heures_attendues=len(g),heures_valides=valid,energie_observee_MWh=total,population=g.population_totale.iloc[0],kWh_par_habitant_observes=total*1000/g.population_totale.iloc[0] if level=='regional' else np.nan,annee_complete=valid==len(g)))
            frames[mode]=d
            print('Validation',label,'OK',flush=True)
        a,b=frames['principal'],frames['strict']; check(level+' schemas identiques',a.columns.equals(b.columns))
        for c in a.columns:
            if c.startswith('energie_') or c.endswith('par_habitant'):
                both=a[c].notna() & b[c].notna(); new=a[c].isna() & b[c].notna(); removed=a[c].notna() & b[c].isna()
                check(level+' strict sans ajout '+c,not new.any())
                check(level+' valeurs communes '+c,np.allclose(a.loc[both,c],b.loc[both,c],rtol=1e-10,atol=1e-10))
                comparisons.append(dict(niveau=level,variable=c,presents_principal=int(a[c].notna().sum()),presents_strict=int(b[c].notna().sum()),valeurs_ecartees=int(removed.sum())))
            else: check(level+' invariant '+c,a[c].equals(b[c]))
        del a,b,d,frames; gc.collect()
    reserves=pd.DataFrame([
        ('R01','Population','Non additive dans le temps; estimations 2024-2025 provisoires.'),
        ('R02','National','Ratios par habitant non calcules: perimetre RTE a confirmer.'),
        ('R03','Energie','MWh estimes; totaux annuels observes sans extrapolation.'),
        ('R04','Meteo','Stations non ponderees spatialement; Q9 exclu; couverture variable; 8508 heures departementales absentes en Seine-Saint-Denis.'),
        ('R05','Qualite','Modes principal et strict alternatifs; ne pas les additionner.'),
        ('R06','ML','Jointures contemporaines non synonymes de disponibilite a la prediction; prevenir les fuites temporelles.'),
        ('R07','Journal 11.6','112 controles archives; 113 au bilan CSV; 115 affiches. Trois exports controles apres capture du journal.'),
        ('R08','Renouvelables','Part calculee indicative; ne constitue pas une certification officielle.')],columns=['id_reserve','theme','description'])
    for p,h in list(inputs.items()): check('Entree intacte '+str(p.relative_to(base)),sha(p)==h)
    out.mkdir(exist_ok=True)
    def export(df,name):
        p=out/name; tmp=p.with_suffix('.tmp.csv'); df.to_csv(tmp,sep=';',encoding='utf-8-sig',index=False)
        reread=pd.read_csv(tmp,sep=';',encoding='utf-8-sig'); assert reread.shape==df.shape,name
        os.replace(tmp,p); exports.append(dict(fichier=name,lignes=len(df),colonnes=len(df.columns),sha256=sha(p))); print('Export',name,len(df))
    export(pd.DataFrame(comparisons),'comparaison_modes_finale.csv')
    export(pd.DataFrame(catalog),'dictionnaire_final.csv')
    export(pd.DataFrame(annual),'indicateurs_annuels_observes.csv')
    export(reserves,'reserves_methodologiques_finales.csv')
    export(pd.DataFrame([dict(fichier=str(p.relative_to(base)),sha256=h) for p,h in inputs.items()]),'integrite_validation_finale.csv')
    delivery=[]
    for r in manifest.itertuples():
        if r.fichier.startswith('energie_meteo_population_'): delivery.append(dict(fichier=str((src/r.fichier).relative_to(base)),lignes=r.lignes,sha256=r.sha256,usage='ETL / MongoDB / MySQL / Tableau / ML selon besoin'))
    for p,h in inputs.items():
        if p.name.startswith('ds04_population_') or p.name.startswith('dim_') or 'qualite_horaire' in p.name: delivery.append(dict(fichier=str(p.relative_to(base)),lignes='',sha256=h,usage='Dimension ou qualite'))
    export(pd.DataFrame(delivery),'registre_livraison_donnees.csv')
    export(pd.DataFrame(checks),'controles_validation_finale.csv')
    export(pd.DataFrame([dict(statut='PREPARATION_GENERALE_VALIDEE',controles_valides=len(checks),entrees_intactes=len(inputs),lignes_nationales_par_mode=43824,lignes_regionales_par_mode=525888,imputation=False,modification_source=False,nombre_exports=9)]),'bilan_validation_finale.csv')
    export(pd.DataFrame(exports),'manifeste_validation_finale.csv')
    print('Controles valides :',len(checks),'Exports :',len(exports),'Duree :',round(time.time()-start,2))
    print('STATUT : PREPARATION_GENERALE_VALIDEE')

if __name__=='__main__': validation_117()
