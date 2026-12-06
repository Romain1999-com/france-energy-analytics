# France Energy Analytics - 11.4.3 et 11.4.4
from pathlib import Path
import pandas as pd
import numpy as np
import hashlib, json, os, time

def consolider(base):
    t=time.time(); base=Path(base); ds=base/'DS03_Meteo_France'; meta=ds/'metadata'; cp=meta/'checkpoints_preparation_horaire_v1'; common=base/'00_Referentiels_Communs'
    def sha(p):
        h=hashlib.sha256()
        with open(p,'rb') as f:
            for b in iter(lambda:f.read(1048576),b''): h.update(b)
        return h.hexdigest()
    def read(p): return pd.read_csv(p,sep=';',encoding='utf-8-sig',dtype=str)
    controls=[]
    def check(name,ok):
        assert bool(ok),name
        controls.append({'controle':name,'statut':'OK'})
    refs=[common/'dim_calendrier_horaire.csv',common/'referentiel_departement_region.csv',meta/'politique_qualite_nationale_v2.csv',meta/'registre_r07_integre_national_v2.csv',meta/'bilan_validation_finale_r07.csv']
    hashes={str(p):sha(p) for p in refs}; cal=read(refs[0]); geo=read(refs[1]); mapping=dict(zip(geo.code_departement.str.zfill(2),geo.code_region.str.zfill(2)))
    grid=pd.DatetimeIndex(pd.to_datetime(cal.date_heure_utc,utc=True)).tz_localize(None); n=len(grid)
    check('Calendrier commun',n==43824 and grid.equals(pd.date_range('2020-12-31 23:00',periods=n,freq='h')) and cal.id_heure.is_unique)
    check('Geographie',len(mapping)==94 and len(set(mapping.values()))==12)
    vs=['T','TN','TX','RR1','FF','DD','GLO','INS','U','TD','FXI','FXY','PSTAT','PMER','N']; k=len(vs)
    signature=hashlib.sha256(json.dumps({'version':'DS03_PREPARATION_V1.0','refs':hashes,'vars':vs},sort_keys=True).encode()).hexdigest()
    journal=read(cp/'journal_preparation_ds03.csv'); check('Journal complet',len(journal)==188 and journal.fichier.is_unique)
    check('Inventaire Parquet et JSON', {p.name for p in cp.glob('*.csv.gz.parquet')}=={f+'.parquet' for f in journal.fichier} and {p.name for p in cp.glob('*.csv.gz.json')}=={f+'.json' for f in journal.fichier})
    def acc():
        return dict(rows=np.zeros(n,dtype='int64'),deps=np.zeros(n,dtype='int64'),count=np.zeros((n,k),dtype='int64'),present=np.zeros((n,k),dtype='int64'),q9=np.zeros((n,k),dtype='int64'),sums=np.zeros((n,k)),mins=np.full((n,k),np.inf),maxs=np.full((n,k),-np.inf),sin=np.zeros(n),cos=np.zeros(n))
    national=acc(); region_frames=[]; quality_frames=[]; coverage=[]; trace=[]; depcov=[]
    def merge(a,b):
        for key in ['rows','deps','count','present','q9','sums','sin','cos']: a[key]+=b[key]
        np.minimum(a['mins'],b['mins'],out=a['mins']); np.maximum(a['maxs'],b['maxs'],out=a['maxs'])
    def frames(a,code,ndep):
        keys=cal[['id_heure','date_heure_utc','annee']].copy()
        if code is not None: keys.insert(1,'code_region',code)
        d=keys.copy(); q=keys.copy(); q['nombre_observations']=a['rows']; q['departements_presents']=a['deps']; q['departements_attendus']=ndep
        for j,v in enumerate(vs):
            c=a['count'][:,j]; p=a['present'][:,j]; z=a['q9'][:,j]; valid=c>0
            if v=='DD':
                strength=np.divide(np.hypot(a['sin'],a['cos']),c,out=np.zeros(n),where=valid); good=valid&(strength>1e-8)
                x=np.where(good,np.mod(np.degrees(np.arctan2(a['sin'],a['cos'])),360),np.nan); x=np.where(np.isclose(x,360,rtol=0,atol=1e-10),0,x); q['DD_resultante']=np.where(valid,strength,np.nan)
            elif v=='TN': x=np.where(valid,a['mins'][:,j],np.nan)
            elif v in ['TX','FXI','FXY']: x=np.where(valid,a['maxs'][:,j],np.nan)
            else: x=np.divide(a['sums'][:,j],c,out=np.full(n,np.nan),where=valid)
            d[v]=x; q[v+'_n']=c; q[v+'_present']=p; q[v+'_q9']=z; q[v+'_taux_disponibilite_pct']=np.divide(100*c,a['rows'],out=np.full(n,np.nan),where=a['rows']>0)
            check(f'{code or "NATIONAL"} {v} effectifs',((c+z<=p)&(p<=a['rows'])).all())
            check(f'{code or "NATIONAL"} {v} valeurs',np.isfinite(x[~np.isnan(x)]).all() and np.isnan(x[~valid]).all())
            coverage.append(dict(code_region=code or 'NATIONAL',variable=v,heures_attendues=n,heures_valides=int(np.isfinite(x).sum()),taux_couverture_pct=100*np.isfinite(x).mean(),contributions=int(c.sum()),mesures_presentes=int(p.sum()),mesures_q9=int(z.sum())))
        return d,q
    for code in sorted(set(mapping.values())):
        a=acc(); deps=[d for d,r in mapping.items() if r==code]
        for dep in sorted(deps):
            b=acc(); group=journal[journal.departement.str.zfill(2)==dep]; check(dep+' deux fichiers',len(group)==2)
            for row in group.to_dict('records'):
                f=row['fichier']; p=cp/(f+'.parquet'); m=json.loads((cp/(f+'.json')).read_text()); digest=sha(p)
                check(f+' integrite et signature',digest==m['parquet_sha256']==row['parquet_sha256'] and m['signature']==signature==row['signature'] and m['departement']==dep and m['region']==code and m['fichier']==f)
                check(f+' journal concordant',all(str(m[key])==row[key] for key in m))
                x=pd.read_parquet(p); ix=grid.get_indexer(pd.DatetimeIndex(x.date_heure_utc)); check(f+' heures',len(x)==m['heures'] and (ix>=0).all() and len(np.unique(ix))==len(ix) and not b['deps'][ix].any())
                rows=x.nombre_observations.to_numpy(dtype='int64'); check(f+' observations', (rows>0).all() and rows.sum()==m['lignes_cibles'])
                b['rows'][ix]=rows; b['deps'][ix]=1; b['sin'][ix]=x.DD_sin; b['cos'][ix]=x.DD_cos
                for j,v in enumerate(vs):
                    for key,suffix in [('count','_n'),('present','_present'),('q9','_q9')]: b[key][ix,j]=x[v+suffix].to_numpy(dtype='int64')
                    if v!='DD':
                        b['sums'][ix,j]=x[v+'_sum']; b['mins'][ix,j]=x[v+'_min'].fillna(np.inf); b['maxs'][ix,j]=x[v+'_max'].fillna(-np.inf)
                c=x[[v+'_n' for v in vs]].to_numpy(); z=x[[v+'_q9' for v in vs]].to_numpy(); pr=x[[v+'_present' for v in vs]].to_numpy()
                check(f+' effectifs et reconciliation', (c>=0).all() and (z>=0).all() and (c+z<=pr).all() and (pr<=rows[:,None]).all() and c.sum()==m['mesures_autorisees'] and z.sum()==m['mesures_q9'] and pr.sum()==m['mesures_presentes'] and pr.sum()-c.sum()-z.sum()==m['dd_exclues'] and m['r07']==0)
                trace.append({'fichier':f,'sha256_parquet':digest,'sha256_json':sha(cp/(f+'.json')),'statut':'OK'}); del x
            depcov.append({'code_departement':dep,'code_region':code,'heures_presentes':int(b['deps'].sum()),'heures_manquantes':int(n-b['deps'].sum()),'observations':int(b['rows'].sum())}); merge(a,b)
        merge(national,a); d,q=frames(a,code,len(deps)); region_frames.append(d); quality_frames.append(q); print('Region',code,'OK',flush=True)
    reg=pd.concat(region_frames,ignore_index=True); qr=pd.concat(quality_frames,ignore_index=True); nat,qn=frames(national,None,94)
    check('Grilles finales',len(reg)==len(qr)==525888 and len(nat)==len(qn)==43824 and not reg.duplicated(['code_region','id_heure']).any())
    for key,expected in [('rows',75890911),('count',474462871),('present',508982888),('q9',33038709)]: check('Total national '+key,national[key].sum()==expected)
    check('Directions exclues',national['present'].sum()-national['count'].sum()-national['q9'].sum()==1481308)
    check('Couverture departementale',sum(r['heures_manquantes'] for r in depcov)==8508)
    check('Referentiels intacts',all(sha(Path(p))==h for p,h in hashes.items()))
    processed=ds/'processed'; processed.mkdir(exist_ok=True)
    outputs={processed/'ds03_regional_horaire_principal.csv':reg,processed/'ds03_national_horaire_principal.csv':nat,processed/'ds03_qualite_horaire_regionale.csv':qr,processed/'ds03_qualite_horaire_nationale.csv':qn,meta/'couverture_variables_ds03.csv':pd.DataFrame(coverage),meta/'couverture_departements_ds03.csv':pd.DataFrame(depcov),meta/'integrite_checkpoints_ds03.csv':pd.DataFrame(trace),meta/'referentiel_variables_preparees_ds03.csv':pd.DataFrame([{'variable':v,'agregation':'MINIMUM' if v=='TN' else 'MAXIMUM' if v in ['TX','FXI','FXY'] else 'CIRCULAIRE' if v=='DD' else 'MOYENNE','codes_qualite':'0;1','ponderation':'STATIONS_NON_PONDEREES','imputation':False} for v in vs])}
    manifest=[]
    def export(p,d):
        tmp=p.with_suffix('.tmp.csv'); d.to_csv(tmp,index=False,sep=';',encoding='utf-8-sig'); count=0
        for chunk in pd.read_csv(tmp,sep=';',encoding='utf-8-sig',dtype=str,chunksize=50000):
            assert list(chunk.columns)==list(d.columns); count+=len(chunk)
        assert count==len(d); os.replace(tmp,p); manifest.append({'fichier':p.name,'lignes':count,'sha256':sha(p)}); print('Export',p.name,count,flush=True)
    for p,d in outputs.items(): export(p,d); check('Export '+p.name,True)
    export(meta/'controles_preparation_ds03.csv',pd.DataFrame(controls))
    export(meta/'bilan_preparation_ds03.csv',pd.DataFrame([{'statut':'PREPARATION_HORAIRE_DS03_VALIDEE','version':'DS03_PREPARATION_V1.0','fichiers':188,'lignes_cibles':75890911,'lignes_regionales':len(reg),'lignes_nationales':len(nat),'controles_valides':len(controls),'modification_source':False,'imputation':False,'duree_secondes':round(time.time()-t,2)}]))
    export(meta/'manifeste_exports_preparation_ds03.csv',pd.DataFrame(manifest))
    print('Controles valides :',len(controls)); print('Exports :',len(manifest)); print('Duree secondes :',round(time.time()-t,2)); print('STATUT : PREPARATION_HORAIRE_DS03_VALIDEE')

if __name__=='__main__':
    consolider('/content/drive/MyDrive/Projet_Final_Data_Analyst')
