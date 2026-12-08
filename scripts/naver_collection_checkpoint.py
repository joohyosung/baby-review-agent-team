"""Durable partial evidence, never an authorization to reconnect or publish."""
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from blog_workflow_status import safe_path, read_object
from naver_review_scope import validate_limit


def atomic_write_json(path, payload):
    path = Path(path).absolute()
    safe_path(path, path.anchor and Path(path.anchor))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.'+path.name+'-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temp, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def validate_payload(data, source_url, limit):
    p = urlsplit(source_url)
    if p.scheme != 'https' or p.hostname not in ('brand.naver.com', 'smartstore.naver.com', 'm.smartstore.naver.com') or p.username is not None or p.password is not None or p.port not in (None, 443) or p.query or p.fragment or any(c.isspace() for c in source_url) or not re.fullmatch(r'/[A-Za-z0-9_-]+/products/[0-9]+/?', p.path):
        raise ValueError('체크포인트 상품 URL 오류')
    product_id = p.path.rstrip('/').split('/')[-1]
    if 'final_url' in data or 'redirect_approval' in data:
        from nasbi_collect_naver import validate_redirect
        validate_redirect(source_url,data.get('final_url',''),data.get('redirect_approval'))
        if data.get('redirect_approval'):
            from naver_redirect_approval import load,STORE_SCOPE
            if load(data['redirect_approval'])['scope']==STORE_SCOPE:
                from nasbi_collect_naver import validate_store_identity_record
                validate_store_identity_record(source_url,data.get('final_url',''),data.get('product_identity'))
    validate_limit(limit)
    if data.get('schema_version')==1 and limit!='all' and limit>1000:
        raise ValueError('기존 체크포인트 후기 상한 오류')
    if data.get('schema_version') not in (1, 2) or data.get('status') != 'partial' or data.get('source_url') != source_url or data.get('product_id') != product_id or data.get('limit') != limit:
        raise ValueError('체크포인트 식별/범위 오류')
    if type(data.get('batch')) is not int or data['batch']<1 or (data.get('schema_version')==1 and limit!='all' and data['batch']>80):
        raise ValueError('체크포인트 배치 오류')
    reviews = data.get('reviews')
    if not isinstance(reviews, list) or (limit!='all' and len(reviews) > limit) or not isinstance(data.get('batches'), list):
        raise ValueError('후기 상한/배치 구조 오류')
    ids = set()
    for row in reviews:
        if not isinstance(row, dict) or not isinstance(row.get('review_id'), str) or not re.fullmatch(r'[0-9]+', row['review_id']) or row['review_id'] in ids:
            raise ValueError('후기 고유 ID 오류')
        if not isinstance(row.get('body'), str) or not row['body'].strip() or type(row.get('rating')) is not int or not 1 <= row['rating'] <= 5 or not all(isinstance(row.get(k), str) for k in ('option_text', 'date')):
            raise ValueError('후기 원문/별점/옵션/날짜 오류')
        ids.add(row['review_id'])
    return data


def save_checkpoint(root, source_url, product_id, limit, batch, reviews, batches, *, metrics=None, final_url=None, redirect_approval=None, product_identity=None):
    root = Path(root).absolute()
    safe_path(root, Path(root.anchor))
    data = {'schema_version': 2, 'status': 'partial', 'source_url': source_url, 'product_id': product_id, 'limit': limit, 'checked_at': datetime.now(timezone.utc).isoformat(), 'batch': batch, 'reviews': reviews, 'batches': batches}
    if product_identity is not None:data['product_identity']=product_identity
    if metrics is not None: data['metrics'] = metrics
    if final_url is not None:data.update(final_url=final_url,redirect_approval=redirect_approval)
    if redirect_approval is not None:
        from naver_redirect_approval import validate_location
        validate_location(redirect_approval,root)
    validate_payload(data, source_url, limit)
    path = root/'checkpoints'/f'batch-{batch:04d}.json'
    safe_path(path, root)
    if path.exists():
        raise ValueError('기존 배치 원문을 덮어쓰지 않습니다.')
    atomic_write_json(path, data)
    pointer = {'schema_version': 2, 'status': 'partial', 'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'limit': limit, 'batch': batch, 'review_count': len(reviews)}
    atomic_write_json(root/'checkpoint.json', pointer)
    return path


def read_checkpoint(root, source_url, limit):
    root = Path(root).absolute()
    pointer = read_object(root/'checkpoint.json', root)
    if not pointer: return None
    relative = pointer.get('path')
    if not isinstance(relative, str) or not re.fullmatch(r'checkpoints/batch-[0-9]{4,}\.json', relative):
        raise ValueError('체크포인트 경로 오류')
    path = safe_path(root/relative, root)
    data = read_object(path, root, limit=max(20_000_000,path.stat().st_size) if limit=='all' or pointer.get('schema_version')==2 else 20_000_000)
    if pointer.get('schema_version') not in (1, 2) or pointer.get('status') != 'partial' or pointer.get('sha256') != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('체크포인트 SHA-256 불일치')
    validate_payload(data, source_url, limit)
    if pointer.get('limit') != limit or pointer.get('batch') != data['batch'] or pointer.get('review_count') != len(data['reviews']):
        raise ValueError('체크포인트 포인터 범위 불일치')
    if data.get('redirect_approval') is not None:
        from naver_redirect_approval import validate_location
        validate_location(data['redirect_approval'],root)
    return data


def has_attempt_evidence(root):
    root = Path(root)
    if not root.exists(): return False
    # Unknown files and temp/orphan snapshots also mean an interrupted attempt.
    return any(root.iterdir())
