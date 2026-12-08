"""Validate an immutable Nasbi handoff without network access."""
from blog_paths import project_root
import hashlib,json,re,html
from pathlib import Path

ROOT=project_root() / 'link-requests'
from naver_review_scope import resolve_limit, validate_collection, recorded_limit

def fixed_path(path, root):
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts or path.resolve()!=path or not path.is_relative_to(root):
        raise ValueError('고정 증거 경로 오류')
    return path

def retry_approval_path(folder,name,path):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}',name):raise ValueError('승인 시도명 오류')
    path=Path(path)
    allowed={folder/'collection-retry-approval.json',folder/f'collection-retry-approval-{name}.json'}
    if path not in allowed:raise ValueError('승인 경로 오류')
    return fixed_path(path,folder)

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_manifest_path(request):
    rid=request.get('request_id','')
    if not isinstance(rid,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',rid):raise ValueError('요청 번호 오류')
    folder=fixed_path(ROOT/rid,ROOT)
    p=fixed_path(Path(request.get('collection_manifest','')),folder)
    rel=p.relative_to(folder).parts
    named=len(rel)==4 and rel[0]=='collection-attempts' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}',rel[1]) and rel[2:]==('collection','collection.json')
    if rel==('partial-acceptance','collection','collection.json'):
        from naver_partial_acceptance import validate_acceptance
        c=json.loads(p.read_text());a=validate_acceptance(c)
        validate_manifest_path(dict(request,collection_manifest=a['evidence']['source_manifest']))
        return p
    if rel!=('collection','collection.json') and not named:raise ValueError('고정 수집 기록 경로 오류')
    if not p.is_file():raise ValueError('고정 수집 기록 파일 오류')
    original=fixed_path(folder/'input.json',folder)
    registered=fixed_path(folder/'link-request.json',folder)
    data=json.loads(original.read_text())
    manifest=json.loads(p.read_text())
    limit=resolve_limit(data,manifest)
    if request.get('requested_review_limit',limit)!=limit:raise ValueError('후기 범위 전달 변경')
    if json.loads(registered.read_text())!=data:raise ValueError('원본 접수 불일치')
    for key in ('request_id','product_info_url','affiliate_url','channel'):
        if data.get(key)!=request.get(key):raise ValueError('원본 요청 식별 불일치')
    if 'review_source_urls' in data or 'review_source_urls' in request:
        if data.get('review_source_urls')!=request.get('review_source_urls') or limit!=request.get('requested_review_limit'):raise ValueError('보조 후기 출처/상한 변경')
    if named:
        audit_path=fixed_path(p.parents[1]/'attempt-authorization.json',folder)
        if not audit_path.is_file():raise ValueError('등록된 시도 승인 필요')
        audit=json.loads(audit_path.read_text())
        if audit.get('redirect_approval') is not None:
            from naver_redirect_approval import validate_location
            validate_location(audit['redirect_approval'],p.parent)
        if audit.get('request_id')!=rid or audit.get('source_url')!=data['product_info_url'] or audit.get('authorization')!='explicit --resume --collection-attempt after human diagnosis and manual login; no automatic retry':raise ValueError('시도 승인 식별 불일치')
        hashes=audit.get('prior_artifact_sha256',{})
        if hashes.get('input.json')!=sha(original) or hashes.get('link-request.json')!=sha(registered):raise ValueError('원본 입력 해시 불일치')
        approval=audit.get('approval')
        if approval is not None:
            approval_path=retry_approval_path(folder,rel[1],Path(audit.get('approval_path',str(folder/'collection-retry-approval.json'))))
            if sha(approval_path)!=audit.get('approval_sha256') or json.loads(approval_path.read_text())!=approval:raise ValueError('승인 원본 변경')
            from naver_interruption_audit import validate_retry_header,validate_prior_states
            validate_retry_header(approval,folder,rel[1])
            from run_naver_link_request import prior_evidence
            if approval['prior_artifact_sha256']!=prior_evidence(folder,rel[1]):raise ValueError('기존 전체 증거 연결 불일치')
            prior=[folder]+[x for x in (folder/'collection-attempts').iterdir() if x.name!=rel[1]]
            expected_diagnoses={'collection' if x==folder else str(x.relative_to(folder)) for x in prior}
            if not isinstance(approval['diagnoses'],dict) or set(approval['diagnoses'])!=expected_diagnoses or any(not isinstance(v,str) or not v.strip() for v in approval['diagnoses'].values()):raise ValueError('기존 실패별 진단 필요')
            validate_prior_states(folder,prior,approval)
            if any(k in hashes and hashes[k]!=v for k,v in approval['prior_artifact_sha256'].items()):raise ValueError('승인 증거 해시 충돌')
            hashes={**hashes,**approval['prior_artifact_sha256']}
        elif any(x.name!=rel[1] for x in (folder/'collection-attempts').iterdir()):raise ValueError('이전 시도별 명시 승인 필요')
        for relative,expected in hashes.items():
            evidence=fixed_path(folder/relative,folder)
            if not evidence.is_file() or sha(evidence)!=expected:raise ValueError('이전 시도 증거 변경')
    return p

def validate_handoff(request):
    if request.get('workflow')!='naver_link_v1':return
    if request.get('writer')!='rinsbi' or request.get('affiliate_provider')!='naver_shopping_connect':raise ValueError('새 링크 방식은 Rinsbi·네이버 제휴 전용입니다.')
    from blog_affiliate import affiliate_provider
    from nasbi_collect_naver import validate_url
    if affiliate_provider(request)!='naver_shopping_connect':raise ValueError('네이버 쇼핑 커넥트 링크 필요')
    validate_url(request.get('product_info_url',''))
    p=validate_manifest_path(request)
    if hashlib.sha256(p.read_bytes()).hexdigest()!=request.get('collection_sha256'):raise ValueError('수집 원문 변경')
    c=json.loads(p.read_text())
    evidence_root=p.parent
    if c.get('status')=='authorized_partial':
        from naver_partial_acceptance import validate_acceptance,provenance
        accepted=validate_acceptance(c)
        evidence_root=Path(accepted['evidence']['source_manifest']).parent
        if request.get('collection_provenance')!=provenance(c):raise ValueError('partial provenance changed')
    if c.get('redirect_approval') is not None:
        from naver_redirect_approval import validate_location
        from nasbi_collect_naver import validate_redirect
        authorization=validate_location(c['redirect_approval'],evidence_root)
        validate_redirect(c['source_url'],c.get('final_url',''),c['redirect_approval'])
        if authorization['scope']=='https_same_host_same_product_store_slug_only':
            from nasbi_collect_naver import validate_store_identity_record,identity_table
            identity=c.get('product_identity',{})
            identity_root=evidence_root/'sources/00' if c.get('multisource_schema') else evidence_root
            validate_store_identity_record(c['source_url'],c.get('final_url',''),identity)
            if json.loads((identity_root/'product-identity.json').read_text())!=identity:raise ValueError('rendered page identity evidence changed')
            if identity['method']=='rendered_product_table' and identity_table((identity_root/'product-page.txt').read_text())!=identity['product_table_text']:raise ValueError('rendered product table changed')
        if request.get('redirect_approval')!=c['redirect_approval'] or request.get('collection_final_url')!=c.get('final_url'):raise ValueError('redirect 원문/최종 URL 전달 변경')
        if authorization['target_attempt']!='initial' and json.loads((evidence_root.parent/'attempt-authorization.json').read_text()).get('redirect_approval')!=c['redirect_approval']:raise ValueError('redirect 시도 승인 연결 변경')
    elif 'redirect_approval' in request or 'collection_final_url' in request:raise ValueError('근거 없는 redirect 전달')
    if c.get('status') not in ('completed','authorized_partial') or c.get('source_url')!=request.get('product_info_url') or c.get('product_name')!=request.get('product_name') or c.get('observed_price')!=request.get('observed_price'):raise ValueError('수집 기록과 작성 요청 불일치')
    if request.get('material_mode')!='user_supplied' or request.get('collected_materials') is not True:raise ValueError('수집자료 전달 모드 오류')
    expected_reviews=[{'format':'html','content':(p.parent/'reviews.html').read_text(),'source_url':request['product_info_url']}]
    if 'review_source_urls' in request:
        from naver_multisource import validate_aggregate,review_materials,provenance
        validate_aggregate(request,p)
        expected_reviews=review_materials(c)
        if request.get('collection_provenance')!=provenance(c):raise ValueError('다중 출처 제외/provenance 전달 변경')
    elif c.get('multisource_schema') is not None:raise ValueError('다중 출처 요청 누락')
    if request.get('user_product_info')!=(p.parent/'상품정보.txt').read_text() or request.get('user_reviews')!=expected_reviews:raise ValueError('상품정보/후기 전달 내용 변경')
    if request.get('user_images')!=[i['path'] for i in c['images']] or request.get('reference_images')!=[]:raise ValueError('게시용 이미지 전달 불일치')
    if type(c.get('review_count')) is not int or c['review_count']<1 or len(c.get('reviews',[]))!=c['review_count'] or len({r['review_id'] for r in c['reviews']})!=c['review_count']:raise ValueError('후기 수집 기록 오류')
    validate_collection(c)
    if c.get('product_id')!=request['product_info_url'].rstrip('/').split('/')[-1]:raise ValueError('수집 상품 번호 불일치')
    for name in ('상품정보.txt','reviews.html','상품평.txt'):fixed_path(p.parent/name,p.parent)
    header=f'상품명: {c["product_name"]}\n'
    if c.get('display_rating') is not None:header+=f'평균 평점: {c["display_rating"]} / 5\n'
    header+=f'전체 평점 표시 범위: 전체 옵션 통합 / 페이지 표시 총 {c["display_review_count"]}건\n실제 수집: {c["review_count"]}건 / 기본 랭킹순 / 전체 옵션\n'
    expected_html='<div>'+html.escape(header).replace('\n','<br>')+'</div>'
    for r in c['reviews']:
        expected_html+='<article><span data-review-id="'+r['review_id']+'"></span><div class="line-clamp">'+html.escape(r['option_text'])+'</div><span translate="no">'+html.escape(r['body']).replace('\n','<br>')+'</span></article>'
    expected_text=header+'\n\n'+'\n\n'.join(f'리뷰 ID: {r["review_id"]}\n날짜: {r["date"]}\n별점: {r["rating"]}\n옵션: {r["option_text"]}\n{r["body"]}' for r in c['reviews'])
    if (p.parent/'reviews.html').read_text()!=expected_html or (p.parent/'상품평.txt').read_text()!=expected_text:raise ValueError('수집 후기 원문 연결 불일치')
    if not isinstance(c.get('images'),list) or not 1<=len(c['images'])<=10:raise ValueError('수집 이미지 수 오류')
    for i in c['images']:
        image=Path(i['path'])
        if image.resolve()!=image or hashlib.sha256(image.read_bytes()).hexdigest()!=i['sha256']:raise ValueError('이미지 원본 변경')
