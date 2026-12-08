"""DB와 JSON의 중간 저장 기록 및 일치 상태 확인. 상품 컬럼은 늘리지 않는다."""
import fcntl
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from uuid import uuid4


def fingerprint(rows):
    return hashlib.sha256(json.dumps(sorted((r['product_name'],r['category'],r['coupang_url']) for r in rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def read_db(conn):
    return [dict(zip(('product_name','category','coupang_url'),row)) for row in conn.execute('SELECT product_name,category,coupang_url FROM masbi_products').fetchall()]


@contextmanager
def lock_snapshot(reports, write=False):
    path=reports/'.snapshot.lock'
    if write:
        reports.mkdir(parents=True,exist_ok=True)
    if not write and not path.exists():
        yield
        return
    with path.open('a' if write else 'r') as stream:
        try:fcntl.flock(stream, (fcntl.LOCK_EX if write else fcntl.LOCK_SH)|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('상품 자료 저장 중이어서 읽기를 보류합니다.') from None
        yield


def restore_text(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.'+path.name,dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            stream.write(value);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(name):os.unlink(name)


def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def finish(data,reports,journal,atomic_json,new):
    allowed={'products.json','mommom.json','gijunpick.json','snapshot-status.json'}
    targets=journal['after'] if new else journal['before']
    if not set(targets)<=allowed:raise ValueError('복구 파일 경로가 허용 범위를 벗어났습니다.')
    # 이전 파일은 손상된 캐시까지 포함해 원래 바이트 내용으로 복원한다.
    for name,value in targets.items():
        path=data/name
        if value is None:
            if path.exists():path.unlink()
        elif new:atomic_json(path,json.loads(value))
        else:restore_text(path,value)
    sync_dir(data)
    (reports/'.snapshot-transaction.json').unlink()
    sync_dir(reports)


def ensure_active(data):
    if (data/'retired.json').exists():
        raise ValueError('Masbi catalogue retired: discovery/recovery/recommendation disabled')


def recover_locked(data,reports,connect_db,atomic_json):
    ensure_active(data)
    path=reports/'.snapshot-transaction.json'
    if not path.is_file():return 'nothing_pending'
    journal=json.loads(path.read_text())
    with connect_db() as conn:
        actual=fingerprint(read_db(conn))
    if actual==journal['new_sha256']:
        finish(data,reports,journal,atomic_json,True);return 'completed_committed_files'
    if actual==journal['old_sha256']:
        finish(data,reports,journal,atomic_json,False);return 'restored_previous_files'
    raise ValueError('DB가 저장 전·후 어느 자료와도 일치하지 않습니다. 자동 변경 없이 점검을 기다립니다.')


def recover(data,reports,connect_db,atomic_json):
    with lock_snapshot(reports,True):return recover_locked(data,reports,connect_db,atomic_json)


def save(data,reports,products,source_rows,source_states,connect_db,atomic_json,now):
    with lock_snapshot(reports,True):
        recover_locked(data,reports,connect_db,atomic_json)
        generation=uuid4().hex
        metadata={'generation':generation,'products_sha256':fingerprint(products),'count':len(products),'saved_at':now(),'sources':source_states or {}}
        values={'products.json':products,'snapshot-status.json':metadata}
        for name,rows in (source_rows or {}).items():
            if name not in ('mommom','gijunpick'):raise ValueError('알 수 없는 수집처')
            values[name+'.json']=rows
        before={name:(data/name).read_text() if (data/name).is_file() else None for name in values}
        with connect_db() as conn:
            previous=read_db(conn)
            journal={'version':1,'generation':generation,'created_at':now(),'old_sha256':fingerprint(previous),'new_sha256':fingerprint(products),'before':before,'after':{name:json.dumps(value,ensure_ascii=False) for name,value in values.items()}}
            atomic_json(reports/'.snapshot-transaction.json',journal)
            conn.execute('DELETE FROM masbi_products')
            with conn.cursor() as cur:
                cur.executemany('INSERT INTO masbi_products (product_name,category,coupang_url) VALUES (%s,%s,%s)',[(r['product_name'],r['category'],r['coupang_url']) for r in products])
            # DB 커밋 결과가 불확실하면 기록을 남기고 다음 실행에서 실제 DB를 비교한다.
            conn.commit()
        finish(data,reports,journal,atomic_json,True)
        return metadata


@contextmanager
def reader(data,reports):
    ensure_active(data)
    with lock_snapshot(reports):
        if (reports/'.snapshot-transaction.json').exists():raise ValueError('상품 자료 저장·복구가 완료되지 않아 읽기를 보류합니다.')
        rows=json.loads((data/'products.json').read_text())
        path=data/'snapshot-status.json'
        metadata=json.loads(path.read_text()) if path.exists() else None
        if metadata and (metadata.get('products_sha256')!=fingerprint(rows) or metadata.get('count')!=len(rows)):
            raise ValueError('상품 목록과 저장 확인 기록이 달라 읽기를 보류합니다.')
        yield rows,metadata
