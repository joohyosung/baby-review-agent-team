"""Shared validated draft -> private Tistory publisher. Never deploys the website."""
from blog_paths import project_root
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from blog_affiliate import affiliate_provider, NAVER_NOTICE

PUBLISHER_ROOT = Path.home()/'tistory-publisher'
IMAGE_ROOT = Path.home()/'.hermes/profiles/hasbi/cache/images'
CONFIG = project_root() / 'config/tistory.json'


def inline(text):
    # This adapter intentionally accepts the writers' small Markdown contract.
    if re.search(r'<[^>]+>|!?\[[^]]*\]\(|`', text):
        raise ValueError('지원하지 않는 Markdown/HTML입니다. 원고를 확인하세요.')
    return re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', html.escape(text))


def render(markdown, title):
    lines=markdown.strip().splitlines()
    if not lines or lines.pop(0).strip() != '# '+title:
        raise ValueError('원고 첫 제목이 상품명과 다릅니다.')
    out=[]; i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1; continue
        heading=re.fullmatch(r'(#{2,4})\s+(.+)',line)
        if heading:
            level=len(heading[1]);out.append(f'<h{level}>{inline(heading[2])}</h{level}>');i+=1
        elif line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                cells=[x.strip() for x in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-{3,}:?',x) for x in cells):rows.append(cells)
                i+=1
            if not rows or any(len(r)!=len(rows[0]) for r in rows):raise ValueError('표 구조 오류')
            out.append('<table><tbody>'+''.join('<tr>'+''.join(f'<{t}>{inline(c)}</{t}>' for c in row)+'</tr>' for n,row in enumerate(rows) for t in ['th' if n==0 else 'td'])+'</tbody></table>')
        elif re.match(r'[-*] ',line):
            items=[]
            while i<len(lines) and re.match(r'[-*] ',lines[i].strip()):
                items.append('<li>'+inline(lines[i].strip()[2:])+'</li>');i+=1
            out.append('<ul>'+''.join(items)+'</ul>')
        else:
            parts=[]
            while i<len(lines) and lines[i].strip() and not re.match(r'#{1,6} |\||[-*] ',lines[i].strip()):
                parts.append(lines[i].strip());i+=1
            if not parts:raise ValueError('지원하지 않는 Markdown 구조')
            out.append('<p>'+inline(' '.join(parts))+'</p>')
    return ''.join(out)


def make_manifest(root, request):
    folder=root/'tistory'; manifest=folder/'post.json'
    if manifest.exists():return manifest
    if request.get('channel')!='tistory' or request.get('visibility','private') not in ('private','public'):raise ValueError('티스토리 공개 범위를 확인하세요')
    draft=json.loads((root/'draft/draft.json').read_text())
    md=(root/'draft/draft.md').read_text()
    if draft.get('title')!=request['product_name'] or draft.get('content_markdown')!=md:raise ValueError('원고 계약 불일치')
    body=render(md,request['product_name'])
    provider=affiliate_provider(request)
    notice=NAVER_NOTICE if provider=='naver_shopping_connect' else '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
    label='네이버에서 상품 확인하기' if provider=='naver_shopping_connect' else '상품 구매하기'
    body='<p><strong>'+notice+'</strong></p>'+body+'<p>가격과 판매 조건은 구매 시점에 달라질 수 있습니다. 주문 전 판매 페이지에서 옵션과 배송 조건을 확인해 주세요.</p><p><a href="'+html.escape(request['affiliate_url'],quote=True)+'">'+label+'</a></p>'
    folder.mkdir(exist_ok=True)
    images=[]
    for raw in request.get('user_images',[]):
        if raw in request.get('reference_images',[]):continue
        source=Path(raw)
        if source.is_symlink() or source.resolve().parent!=IMAGE_ROOT.resolve():raise ValueError('이미지 캐시 경로 오류')
        target=folder/f'image-{len(images)+1:02d}{source.suffix.lower()}'
        if target.exists() and target.read_bytes()!=source.read_bytes():raise ValueError('고정 이미지가 변경되었습니다.')
        if not target.exists():shutil.copyfile(source,target)
        images.append(str(target))
    post={'request_id':'hasbi-'+hashlib.sha256(request['request_id'].encode()).hexdigest()[:40], 'blog_url':'https://baby-product-review.tistory.com','title':request['product_name'],'html_content':body,'images':images,'visibility':request.get('visibility','private')}
    # Exclusive write: a frozen manifest is never silently regenerated on recovery.
    with manifest.open('x') as f:json.dump(post,f,ensure_ascii=False,indent=2)
    return manifest


def run_publisher(root, request, state, atomic_json, verify=False):
    manifest=root/'tistory/post.json' if verify else make_manifest(root,request)
    visibility=request.get('visibility','private')
    if json.loads(manifest.read_text()).get('visibility') != visibility:raise ValueError('고정 원고의 공개 범위가 요청과 다릅니다.')
    config=json.loads(CONFIG.read_text())
    email=config.get('account_email')
    if not email or '@' not in email:raise ValueError('티스토리 계정 설정이 필요합니다.')
    state.update(status='tistory_verification_pending' if verify else 'tistory_publishing', channel='tistory')
    state.setdefault('stages',{})['publish']={'status':'running','visibility':request.get('visibility','private')}
    atomic_json(root/'state.json',state)
    env=dict(os.environ,DISPLAY=config.get('display',':20'))
    command=[sys.executable,str(PUBLISHER_ROOT/'tistory_publisher_v1.py'),'--input',str(manifest),'--verify-existing' if verify else ('--public' if visibility == 'public' else '--private'),'--account-email',email]
    try:
        result=subprocess.run(command,env=env,capture_output=True,text=True,timeout=2600)
        (root/'tistory/publish-output.txt').write_text((result.stdout or '')+(result.stderr or ''))
        post=json.loads(manifest.read_text());receipt_path=PUBLISHER_ROOT/'results'/(post['request_id']+'.json')
        receipt=json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
        # Recompute fingerprint using the tested publisher's own validation function.
        sys.path.insert(0,str(PUBLISHER_ROOT))
        from tistory_publisher_v1 import prepare
        _,_,fingerprint=prepare(manifest)
        ok=result.returncode==0 and receipt.get('status')=='verified_'+visibility and receipt.get('fingerprint')==fingerprint and receipt.get('visibility')==visibility and re.fullmatch(r'https://baby-product-review\.tistory\.com/\d+',receipt.get('saved_url',''))
        if ok:state.update(status='published_'+visibility,published=True,saved_url=receipt['saved_url'],visibility=visibility)
        else:state['status']='tistory_reconcile_required'
        state['stages']['publish'].update(status='success' if ok else 'needs_confirmation',return_code=result.returncode,completed_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat())
        return 0 if ok else 9
    finally:
        if state['status'] in ('tistory_publishing','tistory_verification_pending'):state['status']='tistory_reconcile_required'
        atomic_json(root/'state.json',state)
        print(json.dumps({'status':state['status'],'visibility':request.get('visibility','private'),'saved_url':state.get('saved_url')},ensure_ascii=False))


def recover_private(root, request, state, atomic_json):
    if state.get('status') in ('published_private','published_public'):
        print('이미 저장·검증된 요청입니다. 새 글을 만들지 않습니다.');return 0
    if state.get('status') in ('tistory_publishing','tistory_verification_pending','tistory_reconcile_required'):
        manifest=root/'tistory/post.json'
        if not manifest.exists():raise ValueError('기존 티스토리 입력 파일 확인이 필요합니다. 새 글을 만들지 않습니다.')
        post=json.loads(manifest.read_text());receipt=PUBLISHER_ROOT/'results'/(post['request_id']+'.json')
        if not receipt.exists() or not json.loads(receipt.read_text()).get('saved_url'):
            print('저장 결과를 수동 확인해야 합니다. 자동 재게시하지 않습니다.');return 9
        return run_publisher(root,request,state,atomic_json,verify=True)
    return None


def publish_private(root, request, state, atomic_json):
    return run_publisher(root,request,state,atomic_json)
