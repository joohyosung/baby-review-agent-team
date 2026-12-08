"""Approved Masbi catalogue reset. Default is read-only; --apply is explicit.

Requires an independently restored backup proof and disabled system timer.
Never reads archived catalogue as input, restores rows, runs collectors or publishes.
"""
from blog_paths import project_root
import argparse
import fcntl
import hashlib
import json
import os
import subprocess
from contextlib import ExitStack
from pathlib import Path
from masbi_catalogue import connect_db,atomic_json
from catalogue_snapshot import fingerprint,read_db,lock_snapshot
BASE=project_root()
REPORT=BASE/'reports/masbi-db-redesign'
NEW_TABLES={'products','collection_runs','product_observations','review_versions','collection_reviews','image_assets','collection_images','content_requests'}
OLD_TABLES={'products','product_images','agent_jobs','masbi_products'}

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def timer_state():
    result={}
    for action in ('is-enabled','is-active'):
        p=subprocess.run(['systemctl',action,'masbi-collector.timer'],text=True,capture_output=True)
        result[action]=p.stdout.strip()
    if result!={'is-enabled':'disabled','is-active':'inactive'}:
        raise RuntimeError('BLOCKED: masbi-collector.timer must be disabled/inactive; readback='+json.dumps(result))
    return result

def active_writers():
    names={'run_masbi.sh','masbi_catalogue.py','run_naver_link_request.py','run_blog_request.py','nasbi_collect_naver.py','rinsbi_publish.py','save_products.py'}
    found=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit() or int(p.name)==os.getpid():continue
        try:args=(p/'cmdline').read_bytes().split(b'\0')
        except OSError:continue
        if any(Path(arg.decode(errors='replace')).name in names for arg in args if arg):found.append(int(p.name))
    if found:raise RuntimeError('BLOCKED active writers: '+str(found))

def validate_proof():
    proof=json.loads((REPORT/'backup-proof.json').read_text())
    if proof['original_rows_sha256']!=proof['restored_rows_sha256'] or proof['original_count']!=503 or proof['restored_count']!=503:raise RuntimeError('backup restore proof mismatch')
    if digest(Path(proof['dump_path']))!=proof['dump_sha256']:raise RuntimeError('backup dump changed')
    return proof

def plan(conn):
    tables={r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")}
    counts={t:conn.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in sorted(tables)}
    if tables==OLD_TABLES:
        if any(counts[t] for t in OLD_TABLES-{'masbi_products'}):raise RuntimeError('unexpected nonempty legacy table')
        return {'phase':'legacy','counts':counts,'rows_sha256':fingerprint(read_db(conn))}
    if tables==NEW_TABLES:
        if any(counts.values()):raise RuntimeError('new DB has data: never reset again')
        return {'phase':'new_empty','counts':counts}
    raise RuntimeError('unexpected table set; no reset: '+str(sorted(tables)))

def apply(conn,proof,state):
    data=BASE/'products/catalogue';reports=BASE/'reports/masbi-catalogue'
    archive=BASE/'backups/masbi-db-redesign-retired-catalogue';archive.mkdir(exist_ok=True)
    journal=REPORT/'transition.json'
    prior=json.loads(journal.read_text()) if journal.exists() else None
    if state['phase']=='legacy' and state['rows_sha256']!=proof['original_rows_sha256']:raise RuntimeError('DB changed since backup')
    if state['phase']=='new_empty' and (not prior or prior['dump_sha256']!=proof['dump_sha256']):raise RuntimeError('missing matching transition journal')
    record=prior or {'dump_sha256':proof['dump_sha256'],'phase':'prepared','archived_files':{}}
    atomic_json(journal,record)
    # Retirement is durable BEFORE DB reset. A crash leaves discovery fail-closed,
    # never an invitation to restore catalogue JSON into the empty material DB.
    atomic_json(data/'retired.json',{'state':'retired','restore_rows':False,'archive':str(archive),'transition_journal':str(journal)})
    for path in [data/n for n in ('products.json','mommom.json','gijunpick.json','snapshot-status.json')]+[reports/'.snapshot-transaction.json']:
        target=archive/('journal.json' if path.name=='.snapshot-transaction.json' else path.name)
        if path.exists():
            if target.exists() and digest(target)!=digest(path):raise RuntimeError('archive collision')
            if not target.exists():
                import shutil
                shutil.copy2(path,target)
                if digest(target)!=digest(path):raise RuntimeError('archive hash mismatch')
            record['archived_files'][str(path)]={'archive':str(target),'sha256':digest(target)}
            atomic_json(journal,record)
            path.unlink()
    record['phase']='archived';atomic_json(journal,record)
    if state['phase']=='legacy':
        try:
            conn.execute('DROP TABLE product_images,agent_jobs,products,masbi_products')
            conn.execute((BASE/'migrations/002_masbi_materials.sql').read_text())
            conn.commit()
        except Exception:
            conn.rollback();raise
    readback=plan(conn)
    if readback['phase']!='new_empty':raise RuntimeError('schema readback failed')
    record['phase']='db_committed';record['readback']=readback;atomic_json(journal,record)
    atomic_json(BASE/'config/masbi-material-store-enabled.json',{'schema_version':1,'new_requests_only':True,'transition_journal':str(journal)})
    if not (BASE/'config/masbi-material-store-enabled.json').is_file():raise RuntimeError('activation readback failed')
    record['phase']='activated';atomic_json(journal,record)
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');a=parser.parse_args()
    try:
        timer=timer_state();active_writers();proof=validate_proof()
        with ExitStack() as stack:
            reports=BASE/'reports/masbi-catalogue'
            lock=stack.enter_context((reports/'.collector.lock').open('a' if a.apply else 'r'))
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            stack.enter_context(lock_snapshot(reports,write=a.apply))
            conn=stack.enter_context(connect_db())
            state=plan(conn)
            if state['phase']=='legacy' and state['rows_sha256']!=proof['original_rows_sha256']:raise RuntimeError('DB changed since backup')
            print(json.dumps({'timer':timer,'state':state,'apply':a.apply},ensure_ascii=False))
            if a.apply:print(json.dumps(apply(conn,proof,state),ensure_ascii=False))
        return 0
    except Exception as exc:
        print(str(exc));return 1
if __name__=='__main__':raise SystemExit(main())
