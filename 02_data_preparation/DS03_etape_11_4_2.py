# France Energy Analytics - 11.4.2.8
from pathlib import Path
import pandas as pd
import numpy as np
import hashlib, json, time, gc, os

BASE = Path('/content/drive/MyDrive/Projet_Final_Data_Analyst')
DS = BASE / 'DS03_Meteo_France'
COMMON = BASE / '00_Referentiels_Communs'
OUT = DS / 'metadata/checkpoints_preparation_horaire_v1'
OUT.mkdir(parents=True, exist_ok=True)
VERSION = 'DS03_PREPARATION_V1.0'
VARS = ['T','TN','TX','RR1','FF','DD','GLO','INS','U','TD','FXI','FXY','PSTAT','PMER','N']
START = pd.Timestamp('2020-12-31 23:00:00')
END = pd.Timestamp('2025-12-31 23:00:00')
GRID = pd.date_range(START, END, freq='h', inclusive='left')

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def ref(p):
    return pd.read_csv(p,sep=None,engine='python',dtype=str,encoding='utf-8-sig')

refs = [COMMON/'dim_calendrier_horaire.csv', COMMON/'referentiel_departement_region.csv', DS/'metadata/politique_qualite_nationale_v2.csv', DS/'metadata/registre_r07_integre_national_v2.csv', DS/'metadata/bilan_validation_finale_r07.csv']
ref_hash = {str(p):sha(p) for p in refs}
geo=ref(refs[1]); mapping=dict(zip(geo.code_departement.str.zfill(2),geo.code_region.str.zfill(2)))
assert len(mapping)==94 and len(set(mapping.values()))==12
assert len(ref(refs[2]))==8
r07=ref(refs[3]); dates=pd.to_datetime(r07.date_heure,utc=True)
assert len(r07)==49 and not ((dates>=START.tz_localize('UTC')) & (dates<END.tz_localize('UTC'))).any()
assert 'TRAITEMENT_R07_VALIDE_NATIONALEMENT' in ref(refs[4]).to_numpy()
assert pd.DatetimeIndex(pd.to_datetime(ref(refs[0]).date_heure_utc,utc=True)).tz_localize(None).equals(GRID)
files=sorted(p for p in (DS/'raw').rglob('HOR_departement_*.csv.gz') if p.name.split('_')[2] in mapping)
assert len(files)==188 and len({p.name for p in files})==188
assert all(sum(p.name.split('_')[2]==d for p in files)==2 for d in mapping)
# Essonne first, then all remaining files.
files.sort(key=lambda p:(p.name.split('_')[2]!='91',p.name))
cols=['NUM_POSTE','AAAAMMJJHH']+VARS+['Q'+v for v in VARS]
script_signature=hashlib.sha256(json.dumps({'version':VERSION,'refs':ref_hash,'vars':VARS},sort_keys=True).encode()).hexdigest()

def process(p):
    dep=p.name.split('_')[2]
    before=sha(p)
    dest=OUT/(p.name+'.parquet'); meta=OUT/(p.name+'.json')
    if meta.exists():
        m=json.loads(meta.read_text())
        assert m['signature']==script_signature and m['source_sha256']==before, f'Checkpoint incompatible: {p.name}'
        assert dest.is_file() and sha(dest)==m['parquet_sha256'], f'Checkpoint invalide: {p.name}'
        return m, True
    # Dense arrays bounded by the common hourly grid, not source volume.
    n=len(GRID); k=len(VARS)
    count=np.zeros((n,k),dtype=np.int64); q9=count.copy(); present=count.copy()
    sums=np.zeros((n,k)); mins=np.full((n,k),np.inf); maxs=np.full((n,k),-np.inf)
    sin=np.zeros(n); cos=np.zeros(n); rows=np.zeros(n,dtype=np.int64)
    # Compact station-hour uniqueness tracking: one boolean vector per station.
    seen={}; total=target=blocks=0; q2=0; dd_excluded=0
    for chunk in pd.read_csv(p,sep=';',compression='gzip',usecols=cols,dtype=str,chunksize=50000,encoding='utf-8-sig'):
        blocks+=1; total+=len(chunk)
        dt=pd.to_datetime(chunk.AAAAMMJJHH,format='%Y%m%d%H',errors='raise')
        mask=(dt>=START)&(dt<END)
        c=chunk.loc[mask]; target+=len(c)
        if c.empty: continue
        idx=((dt[mask]-START).dt.total_seconds()/3600).to_numpy(dtype=np.int64)
        assert c.NUM_POSTE.notna().all()
        for station, positions in c.groupby('NUM_POSTE',sort=False).indices.items():
            assert station.startswith(dep), f'Station hors departement: {station}'
            ix=idx[positions]
            bitmap=seen.setdefault(station,np.zeros(n,dtype=bool))
            assert len(np.unique(ix))==len(ix) and not bitmap[ix].any(), f'Doublon station-heure: {p.name} {station}'
            bitmap[ix]=True
        np.add.at(rows,idx,1)
        vals={}; valid={}
        for j,v in enumerate(VARS):
            x=pd.to_numeric(c[v],errors='coerce').to_numpy(dtype=float)
            q=c['Q'+v].str.strip().fillna('').to_numpy()
            raw=c[v].notna().to_numpy() & c[v].fillna('').str.strip().ne('').to_numpy()
            assert not (raw & ~np.isfinite(x)).any(), f'Mesure non numerique: {p.name} {v}'
            assert np.isin(q,['','0','1','2','9']).all(), f'Code inconnu: {p.name} {v}'
            assert not (raw & (q=='')).any(), f'Qualite absente: {p.name} {v}'
            q2+=int((raw & (q=='2')).sum())
            np.add.at(present[:,j],idx[raw],1)
            np.add.at(q9[:,j],idx[raw & (q=='9')],1)
            vals[v]=x; valid[v]=raw & np.isin(q,['0','1'])
        for j,v in enumerate(VARS):
            x=vals[v]; ok=valid[v].copy()
            if v=='DD':
                ok &= valid['FF'] & (vals['FF']>0) & (x>0) & (x<=360)
                dd_excluded+=int((valid[v]&~ok).sum())
                angle=np.deg2rad(x[ok]); np.add.at(sin,idx[ok],np.sin(angle)); np.add.at(cos,idx[ok],np.cos(angle))
            ii=idx[ok]; xx=x[ok]
            np.add.at(count[:,j],ii,1)
            if v!='DD':
                np.add.at(sums[:,j],ii,xx); np.minimum.at(mins[:,j],ii,xx); np.maximum.at(maxs[:,j],ii,xx)
    assert q2==0, f'R07 inattendu dans la periode: {p.name}'
    assert rows.sum()==target and (count<=present).all() and (count+q9<=present).all()
    assert sha(p)==before, f'Source modifiee: {p.name}'
    data={'date_heure_utc':GRID,'nombre_observations':rows,'DD_sin':sin,'DD_cos':cos}
    for j,v in enumerate(VARS):
        data[v+'_n']=count[:,j]; data[v+'_q9']=q9[:,j]; data[v+'_present']=present[:,j]
        if v!='DD':
            data[v+'_sum']=sums[:,j]; data[v+'_min']=np.where(count[:,j]>0,mins[:,j],np.nan); data[v+'_max']=np.where(count[:,j]>0,maxs[:,j],np.nan)
    result=pd.DataFrame(data).loc[rows>0].reset_index(drop=True)
    tmp=dest.with_suffix('.tmp.parquet'); result.to_parquet(tmp,index=False,compression='snappy')
    check=pd.read_parquet(tmp)
    pd.testing.assert_frame_equal(result,check)
    os.replace(tmp,dest)
    m={'fichier':p.name,'departement':dep,'region':mapping[dep],'signature':script_signature,'source_sha256':before,'parquet_sha256':sha(dest),'lignes_source':total,'lignes_cibles':target,'blocs':blocks,'heures':len(result),'stations_distinctes':len(seen),'r07':q2,'dd_exclues':dd_excluded,'mesures_autorisees':int(count.sum()),'mesures_q9':int(q9.sum()),'mesures_presentes':int(present.sum())}
    tmpmeta=meta.with_suffix('.tmp.json'); tmpmeta.write_text(json.dumps(m,indent=2)); os.replace(tmpmeta,meta)
    return m,False

if __name__=='__main__':
    t=time.time(); journal=[]
    for i,p in enumerate(files,1):
        m,reprise=process(p); journal.append(m)
        print(f"[{i:03d}/188] {'REPRISE' if reprise else 'OK'} {p.name} | cible={m['lignes_cibles']:,} | heures={m['heures']} | {time.time()-t:.1f}s",flush=True)
        gc.collect()
    assert all(sha(Path(p))==h for p,h in ref_hash.items())
    j=pd.DataFrame(journal); assert len(j)==188 and j.fichier.is_unique and j.r07.sum()==0
    # Cross-period uniqueness follows from disjoint source periods; verify hour ranges explicitly.
    for dep,g in j.groupby('departement'):
        a,b=[pd.read_parquet(OUT/(f+'.parquet'),columns=['date_heure_utc']) for f in g.fichier]
        assert not pd.Index(a.date_heure_utc).intersection(pd.Index(b.date_heure_utc)).size, f'Chevauchement des periodes: {dep}'
    dest=OUT/'journal_preparation_ds03.csv'; tmp=OUT/'journal_preparation_ds03.tmp.csv'
    j.to_csv(tmp,index=False,sep=';',encoding='utf-8-sig'); os.replace(tmp,dest)
    print('\nBILAN DS03 - AGREGATIONS INTERMEDIAIRES')
    for c in ['lignes_source','lignes_cibles','blocs','mesures_autorisees','mesures_q9','mesures_presentes','r07','dd_exclues']: print(c,':',int(j[c].sum()))
    print('Fichiers valides :',len(j)); print('Referentiels intacts :',len(ref_hash)); print('Duree secondes :',round(time.time()-t,2))
    print('Modification source : NON\nImputation : NON\nSTATUT : AGREGATIONS_INTERMEDIAIRES_DS03_VALIDEES')
