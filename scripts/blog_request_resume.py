"""단계별 결과 검증과 명시적 재개. 실제 에이전트/배포 호출은 하지 않는다."""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

STAGE_FILES = {
    'materials': ('product.json', 'materials.json', 'workflow-identity.json'),
    'reviews': ('review-research.json',),
    'draft': ('draft/draft.json', 'draft/draft.md', 'draft/research.json', 'rinsbi-result.json'),
}

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def stage_files(root, stage):
    files=list(STAGE_FILES[stage])
    if stage=='materials':
        materials=load(root/'materials.json')
        if materials.get('source')=='hyosbi_user_url':
            files.append('hyosbi-collection.json')
            if materials.get('thumbnail'): files.append(materials['thumbnail']['filename'])
    return tuple(files)

def checkpoint(root, state, stage):
    files = stage_files(root,stage)
    hashes = {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}
    state.setdefault('checkpoints', {})[stage] = {'request_fingerprint': state['request_fingerprint'], 'files': hashes}

def reusable(root, state, stage):
    record = state.get('checkpoints', {}).get(stage, {})
    if record.get('request_fingerprint') != state.get('request_fingerprint'):
        return False
    try:
        if set(record.get('files', {})) != set(stage_files(root,stage)): return False
    except (OSError,ValueError,KeyError,TypeError): return False
    try:
        return all(hashlib.sha256((root/name).read_bytes()).hexdigest() == value
                   for name, value in record['files'].items())
    except OSError:
        return False

def archive(root, names, attempt):
    """실패/변경 결과는 지우지 않고 시도별 보관함으로 옮긴다."""
    for name in names:
        source = root/name
        if source.exists():
            target = root/'attempt-history'/str(attempt)/name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ValueError('기존 시도 보관함과 충돌합니다: ' + name)
            shutil.move(str(source), str(target))

def publication_state(root, state, reports):
    """배포가 시작되지 않았다고 확인된 실패만 다시 실행할 수 있다."""
    records = []
    for path in reports.glob('*/report.json'):
        try:
            item = load(path)
        except (ValueError, OSError):
            continue
        if str(item.get('draft_path', '')) == str(root/'draft'):
            records.append(item)
    if any(item.get('deploy_started') and item.get('deployment_status') != 'success' for item in records):
        return 'uncertain'
    successes=[item for item in records if item.get('deployment_status')=='success']
    if successes:
        if any(not item.get('verification_required') or (item.get('verification_status')=='passed' and item.get('live_verification',{}).get('status')=='passed') for item in successes):
            return 'published'
        return 'published_unverified'
    if state.get('status') == 'published':
        return 'published'
    attempted = state.get('stages', {}).get('publish')
    if attempted:
        # Publisher's anchored validation rejection is emitted only before receipt
        # creation, posts mutation, build or deploy. Never infer this from exit 1 alone.
        output=attempted.get('output','')
        if (not records and not (root/'publication-approval-consumed.json').exists()
            and attempted.get('return_code')==1 and attempted.get('status')=='failed_or_uncertain'
            and output.startswith('검사 실패: ') and len(output.splitlines())==1):
            return 'not_started'
        started = attempted.get('started_at')
        records = [item for item in records if not started or item.get('started_at','') >= started]
        if records and all(item.get('deploy_started') is False and item.get('deployment_status') == 'not_started' for item in records):
            return 'not_started'
        return 'uncertain'
    return 'not_started'

def reuse_plan(old_request, new_request):
    # 다른 상품/옵션/구매 링크/참고 사진은 같은 조사로 간주하지 않는다.
    for key in ('product_name', 'options', 'affiliate_url', 'force_public_identification', 'material_mode', 'user_product_info'):
        if old_request.get(key) != new_request.get(key):
            raise ValueError('다른 상품·옵션·구매 링크의 조사 자료는 재사용할 수 없습니다: ' + key)
    old_images, new_images = old_request.get('user_images') or [], new_request.get('user_images') or []
    if (old_images[-1:] != new_images[-1:]):
        raise ValueError('상품정보 참고 이미지가 달라 상품 자료 재사용을 중단합니다.')
    return {'materials': True, 'reviews': old_request.get('user_reviews') == new_request.get('user_reviews')}

def seed_reuse(root, request, state, source_root, reports, atomic_json, make_identity, product_identifier, validate_reviews, parse_user_price):
    old_state, old_request = load(source_root/'state.json'), load(source_root/'request.json')
    if request.get('product_source_url') or old_request.get('product_source_url'):
        raise ValueError('상품 URL 수집 요청은 --reuse-from 대신 동일 요청 --resume을 사용합니다. 입력 변경 시 새로 수집합니다.')
    old_request['product_name'] = old_request['product_name'].strip()
    if 'user_price' in old_request:
        old_request['user_price'] = parse_user_price(old_request['user_price'])
    if digest(old_request) != old_state.get('request_fingerprint'):
        raise ValueError('원본 요청 내용이 변경되어 자료를 재사용할 수 없습니다.')
    if publication_state(source_root, old_state, reports) != 'not_started':
        raise ValueError('이미 게시되었거나 배포 결과가 불확실한 요청은 새 요청으로 재게시하지 않습니다.')
    plan = reuse_plan(old_request, request)
    if not reusable(source_root, old_state, 'materials'):
        raise ValueError('재사용할 상품 자료의 완료 기록 또는 파일 검증값이 없습니다.')
    product = load(source_root/'product.json')
    materials = load(source_root/'materials.json')
    identity = make_identity(request, product, product_identifier(product))
    product['request_id'] = request['request_id']
    product['product_id'] = identity['product_id']
    materials.update(request_id=request['request_id'], workflow_identity=identity)
    materials.pop('review_research', None)
    materials.pop('rating_record', None)
    # 사용자 입력 가격은 원본 수집 가격으로 승격시키지 않는다.
    original = materials.get('price_record', {}).get('original_collected_price')
    product['price'] = original
    product['price_source'] = 'request_research' if original is not None else 'unavailable'
    for name, value in (('product.json', product), ('materials.json', materials), ('research.json', materials), ('workflow-identity.json', identity)):
        atomic_json(root/name, value)
    checkpoint(root, state, 'materials')
    reused = ['materials']
    if plan['reviews'] and reusable(source_root, old_state, 'reviews'):
        review = load(source_root/'review-research.json')
        review['request_id'] = request['request_id']
        review['product_id'] = identity['product_id']
        if validate_reviews(review, request, product):
            atomic_json(root/'review-research.json', review)
            checkpoint(root, state, 'reviews')
            reused.append('reviews')
    state['reused_from'] = {'request_id': old_request['request_id'], 'stages': reused,
                            'checked_at': datetime.now(ZoneInfo('Asia/Seoul')).isoformat()}
    return reused
