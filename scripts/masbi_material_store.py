"""Deterministic offline material persistence. No agent, network or image writes.

Files are durable first. A failed transaction leaves originals untouched; retry
same run key after an uncertain commit. Never reconstruct source files from DB.
"""
from blog_paths import project_root
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image
from psycopg.types.json import Jsonb

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()

def sha(value):
    return hashlib.sha256(value).hexdigest()

def collection_observation(request,c):
    """The persisted observation contract, shared by writer and exact readback."""
    ratings=[r['rating'] for r in c.get('reviews',[]) if isinstance(r.get('rating'),(int,float))]
    sample=sum(ratings)/len(ratings) if ratings else None
    return {'product_name':c.get('product_name',''),'specifications':c.get('product_table_text',''),'price':request.get('user_price',c.get('observed_price')),'currency':'KRW','price_source':'user_provided' if 'user_price' in request else 'naver_page_observed','option_scope':c.get('option_selection'),'rating_overall':c.get('display_rating'),'rating_period':c.get('recent_six_month_rating'),'rating_sample':sample,'rating_scopes':{'overall':'all_options_page_display','period':'recent_six_months','sample':c.get('review_sort'),'limitations':c.get('limitations',[])}}

def validate_readback(stored,request,manifest,run_id):
    """Compare independently read child tables, not just their manifest copy."""
    if (stored.get('request')!=dict(request,selected_run_id=run_id)
        or stored.get('status')!=manifest['status']
        or stored.get('status') not in ('completed','authorized_partial')
        or stored.get('manifest')!=manifest
        or stored.get('reviews')!=manifest['reviews']
        or stored.get('images')!=manifest['images']
        or stored.get('observation')!=collection_observation(request,manifest)):
        raise ValueError('material store exact readback conflict')

def save_collection(conn,request,manifest_path,*,run_id=None,fail_at=None,input_bytes=None,execution_mode='draft_only'):
    path=Path(manifest_path)
    if path.is_symlink():raise ValueError('manifest symlink refused')
    if input_bytes is not None and json.loads(input_bytes)!=request:raise ValueError('request raw input conflict')
    raw=path.read_bytes()
    c=json.loads(raw)
    url=urlsplit(c['source_url'])
    from nasbi_collect_naver import validate_url
    validate_url(c['source_url'])
    if 'review_source_urls' in request:
        from naver_multisource import validate_aggregate
        validate_aggregate(request,path)
    elif c.get('multisource_schema') is not None:raise ValueError('multi-source request provenance missing')
    if c['source_url']!=request['product_info_url'] or str(c['product_id'])!=url.path.rstrip('/').split('/')[-1]:
        raise ValueError('product identity conflict')
    reviews=c.get('reviews',[])
    if c.get('review_count',len(reviews))!=len(reviews) or len({str(r['review_id']) for r in reviews})!=len(reviews):
        raise ValueError('review identity/count conflict')
    from naver_review_scope import resolve_limit, validate_collection
    resolve_limit(request,c);validate_collection(c)
    status=c['status']
    if status=='authorized_partial':
        if execution_mode!='draft_only' or request.get('test_only'):raise ValueError('authorized partial is draft_only')
        from naver_collection_contract import validate_manifest_path
        validate_manifest_path(dict(request,collection_manifest=str(path)))
    selectable=status in ('completed','authorized_partial')
    if status not in ('completed','partial','in_progress','failed','needs_confirmation','authorized_partial'):
        raise ValueError('invalid collection status')
    if status=='completed' and not reviews:raise ValueError('completed collection without reviews')
    images=[]
    for image in c.get('images',[]):
        image_path=Path(image['path'])
        if image_path.is_symlink() or sha(image_path.read_bytes())!=image['sha256']:raise ValueError('image hash conflict')
        with Image.open(image_path) as obj:
            images.append((image,obj.format,obj.size,image_path.stat().st_size))
    execution_mode='test_only' if request.get('test_only') else execution_mode
    key=run_id or sha(str(path.absolute()).encode())
    payload_hash=sha(canonical(c));input_hash=sha(input_bytes if input_bytes is not None else canonical(request))
    try:
        # Serialize conflicting same-request writers across different collection keys.
        conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(request['request_id'],))
        prior=conn.execute('SELECT input_sha256,execution_mode FROM content_requests WHERE request_id=%s',(request['request_id'],)).fetchone()
        if prior and prior!=(input_hash,execution_mode):raise ValueError('request input/mode conflict')
        old=conn.execute('SELECT payload_sha256,manifest_sha256,request_id FROM collection_runs WHERE run_id=%s',(key,)).fetchone()
        if old:
            if old!=(payload_hash,sha(raw),request['request_id']):raise ValueError('collection key conflict')
            conn.commit();return key
        platform=url.hostname+('/'+url.path.split('/')[1] if 'review_source_urls' in request else '')
        product=conn.execute('INSERT INTO products(platform,source_product_id) VALUES (%s,%s) ON CONFLICT(platform,source_product_id) DO UPDATE SET source_product_id=EXCLUDED.source_product_id RETURNING id',(platform,str(c['product_id']))).fetchone()[0]
        conn.execute('INSERT INTO collection_runs(run_id,product_id,request_id,attempt,source_url,collected_at,status,stop_reason,manifest_path,manifest_sha256,payload_sha256,manifest) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(key,product,request['request_id'],path.parent.parent.name,c['source_url'],c['checked_at'],status,c.get('review_stop_reason'),str(path.absolute()),sha(raw),payload_hash,Jsonb(c)))
        obs=collection_observation(request,c)
        price=obs['price'];price_source=obs['price_source'];sample=obs['rating_sample']
        conn.execute('INSERT INTO product_observations VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',(key,obs['product_name'],Jsonb(obs['specifications']),price,'KRW',price_source,Jsonb(obs['option_scope']),obs['rating_overall'],obs['rating_period'],sample,Jsonb(obs['rating_scopes']),Jsonb(obs)))
        for index,r in enumerate(reviews):
            version=conn.execute('INSERT INTO review_versions(product_id,review_id,content_sha256,body,rating,authored_at,option_text,review) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(product_id,review_id,content_sha256) DO UPDATE SET content_sha256=EXCLUDED.content_sha256 RETURNING id',(product,str(r['review_id']),sha(canonical({k:v for k,v in r.items() if k!='batch'})),r['body'],r.get('rating'),r.get('date'),r.get('option_text'),Jsonb(r))).fetchone()[0]
            conn.execute('INSERT INTO collection_reviews VALUES (%s,%s,%s)',(key,version,index))
        for index,(image,fmt,size,byte_size) in enumerate(images):
            asset=conn.execute('INSERT INTO image_assets(source_url,file_path,sha256,format,byte_size,width,height) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(source_url,file_path,sha256) DO UPDATE SET sha256=EXCLUDED.sha256 RETURNING id',(image['source_url'],image['path'],image['sha256'],fmt,byte_size,*size)).fetchone()[0]
            conn.execute('INSERT INTO collection_images VALUES (%s,%s,%s,%s)',(key,asset,index,'representative'))
        conn.execute('INSERT INTO content_requests VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(request_id) DO NOTHING',(request['request_id'],input_hash,Jsonb(request),product,key if selectable else None,request['affiliate_url'],request['channel'],request.get('visibility','private'),'test_only' if request.get('test_only') else execution_mode))
        if selectable:
            conn.execute('UPDATE content_requests SET selected_run_id=%s WHERE request_id=%s AND selected_run_id IS NULL',(key,request['request_id']))
        if fail_at=='before_commit':raise RuntimeError('injected before_commit')
        conn.commit()
    except Exception:
        conn.rollback();raise
    if fail_at=='after_commit':raise RuntimeError('injected after_commit')
    return key

def verify_downstream(conn,normalized,*,base=project_root()):
    """Read-only fail-closed gate, including direct downstream entry points."""
    marker=base/'link-requests'/normalized['request_id']/'material-store-required.json'
    if not marker.exists():return False
    path=Path(normalized['collection_manifest'])
    run=sha(str(path.absolute()).encode())
    row=conn.execute('SELECT r.manifest_sha256,r.status,q.selected_run_id FROM collection_runs r JOIN content_requests q ON q.request_id=r.request_id WHERE r.run_id=%s AND q.request_id=%s',(run,normalized['request_id'])).fetchone()
    if not row:raise ValueError('material store not committed')
    manifest=json.loads(path.read_text())
    from naver_review_scope import validate_collection
    validate_collection(manifest)
    if row!=(sha(path.read_bytes()),manifest['status'],run) or row[1] not in ('completed','authorized_partial'):raise ValueError('material store committed selection/hash conflict')
    return True

def read_collection(conn,run_id):
    row=conn.execute('SELECT manifest,status,request_id FROM collection_runs WHERE run_id=%s',(run_id,)).fetchone()
    if row is None:raise KeyError(run_id)
    req=conn.execute('SELECT input_json,selected_run_id FROM content_requests WHERE request_id=%s',(row[2],)).fetchone()
    observation=conn.execute('SELECT observation FROM product_observations WHERE run_id=%s',(run_id,)).fetchone()
    if req is None or observation is None:raise ValueError('material store readback missing request/observation')
    return {'manifest':row[0],'status':row[1],'request':dict(req[0],selected_run_id=req[1]),'observation':observation[0], 'reviews':[r[0] for r in conn.execute('SELECT v.review FROM collection_reviews c JOIN review_versions v ON v.id=c.review_version_id WHERE c.run_id=%s ORDER BY c.position',(run_id,))], 'images':[dict(zip(('path','source_url','sha256'),r)) for r in conn.execute('SELECT a.file_path,a.source_url,a.sha256 FROM collection_images c JOIN image_assets a ON a.id=c.image_asset_id WHERE c.run_id=%s ORDER BY c.position',(run_id,))]}
