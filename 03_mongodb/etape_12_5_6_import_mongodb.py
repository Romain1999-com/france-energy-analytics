# -*- coding: utf-8 -*-
import csv, json, time, hashlib
from collections import Counter
from datetime import timezone
from pymongo import MongoClient, ASCENDING
from bson import BSON, Int64
from bson.codec_options import CodecOptions
import etape_12_4_9_bson as ref

DB='france_energy_analytics'
BATCH=5000

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter=';'))

def main():
    start=time.monotonic()
    check=ref.check
    root=ref.ROOT
    out=root.parent/'journal_import_mongodb'
    check(not out.exists(), 'Journal deja present : ne pas relancer sans diagnostic')
    manifest=read(root/'manifeste_transfert_mongodb.csv')
    schema=read(ref.OUT/'referentiel_conversion_bson.csv')
    keys=read(ref.OUT/'referentiel_cles_mongodb.csv')
    controls=read(ref.OUT/'controles_conversion_bson.csv')
    check(len(manifest)==11 and {r['collection'] for r in manifest}==set(ref.SCHEMAS),'Manifeste incorrect')
    check(len(schema)==297 and len(controls)==11 and {r['collection'] for r in controls}==set(ref.SCHEMAS),'Referentiel incorrect')
    hashes={}
    for r in manifest:
        c=r['collection']; s=ref.SCHEMAS[c]; p=root/'data'/s['file']
        check(r['fichier']==s['file'] and int(r['documents_attendus'])==s['count'] and int(r['nombre_colonnes'])==len(s['fields']),c)
        hashes[p]=ref.sha(p); check(hashes[p]==r['sha256'].lower(),f'SHA256 incorrect : {c}')
        actual=[(x['champ_csv'],x['champ_bson'],x['type_bson']) for x in schema if x['collection']==c]
        check(actual==[(n,ref.normalize(n),t) for n,t in s['fields']],f'Schema divergent : {c}')
        check([x['champ_bson'] for x in sorted((x for x in keys if x['collection']==c),key=lambda x:int(x['ordre']))]==[ref.normalize(n) for n in ref.KEYS[c]],f'Cles divergentes : {c}')
        print('[OK SHA256]',c,flush=True)
    client=MongoClient('mongodb://127.0.0.1:27017/',serverSelectionTimeoutMS=5000)
    try:
        client.admin.command('ping')
        check(DB not in client.list_database_names(),'Base deja existante : arret sans ecrasement')
        db=client.get_database(DB,codec_options=CodecOptions(tz_aware=True,tzinfo=timezone.utc))
        out.mkdir()
        journal=[]
        for r in manifest:
            c=r['collection']; s=ref.SCHEMAS[c]; p=root/'data'/s['file']; t0=time.monotonic()
            print('\nIMPORT',c,flush=True)
            col=db.create_collection(c)
            keyfields=[ref.normalize(n) for n in ref.KEYS[c]]
            col.create_index([(n,ASCENDING) for n in keyfields],unique=True,name='uq_cle_metier')
            batch=[]; count=0; nulls=Counter()
            for i,raw in ref.rows(p,s):
                doc={ref.normalize(n):Int64(raw[n]) if kind=='int64' and raw[n] is not None else raw[n] for n,kind in s['fields']}
                doc['_id']=json.dumps([raw[n] for n in ref.KEYS[c]],ensure_ascii=False,separators=(',',':'))
                nulls.update(n for n,v in doc.items() if v is None)
                batch.append(doc)
                if len(batch)==BATCH:
                    result=col.insert_many(batch,ordered=True); count+=len(result.inserted_ids); batch=[]
                    if count%50000==0: print(f'  {count:,}/{s["count"]:,}',flush=True)
            if batch: count+=len(col.insert_many(batch,ordered=True).inserted_ids)
            check(count==s['count']==col.count_documents({}),f'Effectif incorrect : {c}')
            for fields in ([['date_heure_utc'],['annee']] if c.startswith('energie_') else ([['date_heure_utc']] if c=='dim_calendrier' else [])):
                col.create_index([(n,ASCENDING) for n in fields],name='ix_'+'_'.join(fields))
            if c.startswith('energie_regionale'): col.create_index([('code_region',1),('annee',1)],name='ix_region_annee')
            # Verification exhaustive des types et nulls dans le serveur, en une aggregation par collection.
            expected={'int32':'int','int64':'long','double':'double','bool':'bool','string':'string','date':'date'}
            group={'_id':None}
            for j,(n,kind) in enumerate(s['fields']):
                field='$'+ref.normalize(n)
                group[f'n{j}']={'$sum':{'$cond':[{'$eq':[{'$type':field},'null']},1,0]}}
                group[f'e{j}']={'$sum':{'$cond':[{'$in':[{'$type':field},[expected[kind],'null']]},0,1]}}
            stats=next(col.aggregate([{'$group':group}]))
            for j,(n,kind) in enumerate(s['fields']):
                k=ref.normalize(n); historical=next(x for x in schema if x['collection']==c and x['champ_csv']==n)
                check(stats[f'e{j}']==0 and stats[f'n{j}']==nulls[k]==int(historical['nombre_null']),f'Type ou null divergent : {c}.{k}')
            check(col.index_information()['uq_cle_metier']['unique'],f'Index non unique : {c}')
            journal.append(dict(collection=c,documents=count,champs=len(s['fields']),valeurs_null=sum(nulls.values()),index=len(col.index_information()),statut='OK',duree_secondes=round(time.monotonic()-t0,2)))
            with (out/'journal_import.csv').open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(journal[0]),delimiter=';'); w.writeheader(); w.writerows(journal)
            print('[OK]',c,count,'documents | types et nulls conformes',flush=True)
        check(set(db.list_collection_names())==set(ref.SCHEMAS),'Collections divergentes')
        check(sum(x['documents'] for x in journal)==1183815,'Total incorrect')
        for p,h in hashes.items(): check(ref.sha(p)==h,f'Source modifiee : {p}')
        bilan=dict(base=DB,collections=11,documents=1183815,champs=297,sources_intactes=11,duree_secondes=round(time.monotonic()-start,2),statut='IMPORT_MONGODB_INDEX_VALIDES')
        ref.export(out/'bilan_import.csv',[bilan])
        print(json.dumps(bilan,indent=2)); print('STATUT : IMPORT_MONGODB_INDEX_VALIDES')
    finally: client.close()

if __name__=='__main__':
    try: main()
    except Exception:
        print('ECHEC : conserver les collections et journaux existants, ne pas relancer sans diagnostic.',flush=True)
        raise
