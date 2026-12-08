"""Read-only projection of local workflow evidence; never publishes or repairs."""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from blog_product_identity import product_identifier


def safe_path(path, root):
    path, root = Path(path), Path(root)
    if not path.is_relative_to(root):
        raise ValueError('허용된 경로가 아닙니다.')
    for part in [path, *path.parents]:
        if part.is_symlink():
            raise ValueError('심볼릭 링크를 읽지 않습니다.')
        if part == root:
            break
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('허용된 경로 밖입니다.')
    return path


def read_object(path, root, *, limit=2_000_000, allow_all=False):
    path = safe_path(path, root)
    if not path.exists():
        return {}
    oversized = path.stat().st_size > limit
    if not path.is_file() or (oversized and not allow_all):
        raise ValueError('일반 JSON 파일 크기 제한 초과')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('JSON 객체가 필요합니다.')
    if oversized:
        from naver_review_scope import recorded_limit
        if recorded_limit(data) != 'all':
            raise ValueError('일반 JSON 파일 크기 제한 초과')
    return data


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def required_request(request_dir):
    request_dir = Path(request_dir)
    data = read_object(request_dir/'request.json', request_dir.parent)
    if not data or data.get('request_id') != request_dir.name or not isinstance(data.get('product_name'), str) or not data['product_name'].strip():
        raise ValueError('필수 요청 파일/요청 ID/상품명 확인 필요')
    if data.get('channel', 'website') not in ('website', 'tistory') or ('test_only' in data and type(data['test_only']) is not bool):
        raise ValueError('요청의 채널/시험 여부 형식 확인 필요')
    return data


def publication_evidence(request_dir, reports_root):
    result = {'evidence_status': 'unknown', 'state_mismatch': False, 'reports': [], 'diagnostics': []}
    if reports_root is None:
        return result
    request_dir, reports_root = Path(request_dir), Path(reports_root)
    try:
        req = required_request(request_dir)
        product = read_object(request_dir/'product.json', request_dir.parent)
        draft = safe_path(request_dir/'draft/draft.md', request_dir.parent)
        if req.get('channel', 'website') != 'website' or req.get('test_only') or not draft.is_file():
            return result
        digest = sha256(draft)
        product_id = product_identifier(product)
        if not product_id:
            return result
        records = []
        for path in sorted(reports_root.glob('*/report.json')):
            try:
                data = read_object(path, reports_root)
                if data.get('draft_path') != str(draft.parent):
                    continue
                date = datetime.fromisoformat(data.get('started_at', ''))
                if date.tzinfo is None:
                    raise ValueError('보고서 시각에 시간대 없음')
                records.append((date, str(path), data))
            except (ValueError, OSError, TypeError) as exc:
                result['diagnostics'].append({'path': str(path), 'error': str(exc)})
        records.sort(key=lambda r: (r[0], r[1]))
        verified = []
        uncertain = bool(result['diagnostics'])
        for _, path, data in records:
            result['reports'].append({'path': path, 'deployment_status': data.get('deployment_status'), 'verification_status': data.get('verification_status')})
            same = data.get('content_sha256') == digest and data.get('product_id') == product_id
            valid = same and data.get('deployment_status') == 'success' and data.get('verification_required') is True and data.get('verification_status') == 'passed' and isinstance(data.get('live_verification'), dict) and data['live_verification'].get('status') == 'passed'
            url = data.get('publish_url')
            if valid and isinstance(url, str) and re.fullmatch(r'https://baby-product-review-blog\.web\.app/articles/[A-Za-z0-9_-]+/', url):
                verified.append((path, data))
            elif data.get('deploy_started') or data.get('deployment_status') not in ('not_started', None):
                uncertain = True
            elif not same:
                uncertain = True
        urls = {d['publish_url'] for _, d in verified}
        if uncertain or len(urls) > 1:
            result['evidence_status'] = 'uncertain'
        elif verified:
            path, data = verified[-1]
            result.update(evidence_status='verified', report_path=path, report_sha256=sha256(path), publish_url=data['publish_url'], verified_at=data.get('completed_at'))
        elif records:
            result['evidence_status'] = 'not_started' if all(d.get('deployment_status') == 'not_started' for _, _, d in records) else 'unknown'
    except (ValueError, OSError, TypeError) as exc:
        result['diagnostics'].append({'error': str(exc)})
    return result


def workflow_summary(request_id, requests_root, link_root, reports_root):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', request_id):
        raise ValueError('올바른 요청 ID가 필요합니다.')
    requests_root = Path(requests_root)
    folder = safe_path(requests_root/request_id, requests_root)
    diagnostics = []
    def read(path, root, limit=2_000_000, *, allow_all=False):
        try:
            return read_object(path, root, limit=limit, allow_all=allow_all)
        except (ValueError, OSError, TypeError) as exc:
            diagnostics.append({'path': str(path), 'error': str(exc)})
            return {}
    request = read(folder/'request.json', requests_root)
    state = read(folder/'state.json', requests_root)
    link = {'progress_count': None, 'collection_count': None, 'unique_review_id_count': None, 'checkpoint_count': None}
    source = {}
    if link_root is not None:
        link_root = Path(link_root)
        lf = safe_path(link_root/request_id, link_root)
        source = read(lf/'link-request.json', link_root)
        progress = read(lf/'collection/progress.json', link_root)
        collection = read(lf/'collection/collection.json', link_root, 20_000_000, allow_all=True)
        reviews = collection.get('reviews')
        count = None
        if isinstance(reviews, list) and all(isinstance(r, dict) for r in reviews):
            count = len({str(r.get('review_id')) for r in reviews})
        link.update(source_url=source.get('product_info_url'), progress_count=progress.get('reviews'), collection_count=collection.get('review_count'), unique_review_id_count=count, collection_status=collection.get('status', 'missing'), stop_reason=collection.get('review_stop_reason'), normalized=safe_path(lf/'normalized-request.json', link_root).is_file())
        pointer = read(lf/'collection/checkpoint.json', link_root)
        if pointer:
            try:
                from naver_collection_checkpoint import read_checkpoint
                cp = read_checkpoint(lf/'collection', source.get('product_info_url'), pointer.get('limit', 500))
                link['checkpoint_count'] = len(cp['reviews']) if cp else None
            except (ValueError, OSError, TypeError, ImportError) as exc:
                diagnostics.append({'path': str(lf/'collection/checkpoint.json'), 'error': str(exc)})
    if not request and not state and not source and not diagnostics:
        raise ValueError('요청 기록이 없습니다.')
    publication = publication_evidence(folder, reports_root)
    publication['state_mismatch'] = publication['evidence_status'] == 'verified' and (state.get('status') != 'published' or state.get('published') is not True)
    diagnostics.extend(publication['diagnostics'])
    stages = state.get('stages', {})
    if not isinstance(stages, dict):
        diagnostics.append({'error': 'stages 객체 형식 오류'})
        stages = {}
    req = request or source
    return {'request_id': request_id, 'product_name': req.get('product_name'), 'channel': req.get('channel', 'website'), 'saved_url': state.get('saved_url'), 'visibility': req.get('visibility', 'private') if req.get('channel') == 'tistory' else 'public', 'writer': req.get('writer', 'rinsbi'), 'status': state.get('status', 'not_started'), 'execution_mode': state.get('execution_mode', 'unknown'), 'stages': [{'stage': n, 'status': d.get('status') or ('completed' if d.get('completed_at') else 'recorded'), 'return_code': d.get('return_code'), 'completed_at': d.get('completed_at')} for n,d in stages.items() if isinstance(d,dict)], 'draft': str(folder/'draft/draft.md') if safe_path(folder/'draft/draft.md', requests_root).is_file() else None, 'next_action': state.get('next_action'), 'has_error': bool(state.get('error')), 'note': '로컬 기록 요약입니다. 실제 공개 페이지 확인을 새로 수행하지 않았습니다.', 'link': link, 'pipeline': {'status': state.get('status', 'missing')}, 'publication': publication, 'diagnostics': diagnostics}
