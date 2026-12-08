"""Explicit URL -> public rendered DOM materials. No writing or publishing."""
import argparse,fcntl,hashlib,html,itertools,json,re,sys,time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from naver_collection_checkpoint import atomic_write_json, save_checkpoint, has_attempt_evidence
from naver_review_wait import record_batch_metric
from naver_review_scope import validate_limit, NO_NEW_ROUNDS
from naver_safety_diagnostics import SafetyDiagnostics
from naver_safety_snapshot import observe_safety

class SafetySnapshotDeadline(RuntimeError):
    """Only the exact finite wait_for_function snapshot timeout, not any timeout."""

def check_safety(page, diagnostics, phase, original, status=200, redirect_approval=None):
    """No cached authorization: observe again at each action boundary."""
    def observation():
        validate_access(original,page.url,status,'',redirect_approval)
        from playwright.sync_api import TimeoutError
        try:
            snapshot=observe_safety(page)
        except TimeoutError as exc:
            if str(exc) != 'Page.wait_for_function: Timeout 2000ms exceeded.':raise
            # Validate the URL again, but never assert that the timed-out DOM was safe.
            validate_access(original,page.url,status,'',redirect_approval)
            raise SafetySnapshotDeadline('safety_snapshot_timeout_2s: '+phase) from exc
        if snapshot['url']!=page.url:
            raise RuntimeError('safety_unknown: URL changed during observation')
        validate_access(original,snapshot['url'],status,' '.join(snapshot['signals']),redirect_approval)
        return snapshot
    return diagnostics.run(phase+'.safety_snapshot',observation)

HOME=Path.home(); CACHE=HOME/'.hermes/profiles/hasbi/cache/images'
def now():return datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
def validate_url(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname not in ('brand.naver.com','smartstore.naver.com','m.smartstore.naver.com') or p.username is not None or p.password is not None or p.port not in (None,443) or not re.fullmatch(r'/[A-Za-z0-9_-]+/products/[0-9]+/?',p.path) or p.fragment or p.query or any(c.isspace() for c in url):
        raise ValueError('HTTPS brand.naver.com 또는 smartstore.naver.com/<스토어>/products/<상품번호> 형식이 필요합니다.')
    return p.path.rstrip('/').split('/')[-1]
def validate_redirect(original,final,redirect_approval=None):
    validate_url(original);validate_url(final)
    source,target=urlsplit(original),urlsplit(final)
    if redirect_approval is not None:
        from naver_redirect_approval import load
        approved=load(redirect_approval)
        if original not in approved['source_urls'] or '?' in final or '#' in final or target.netloc!=target.hostname:raise ValueError('승인 외 원본/최종 URL')
        from naver_redirect_approval import STORE_SCOPE,store_pair
        if approved['scope']==STORE_SCOPE:
            store_pair(original,final)
            return
    if target.hostname!=source.hostname:
        from naver_redirect_approval import load
        a=load(redirect_approval)
        if original not in a['source_urls'] or source.hostname!='m.smartstore.naver.com' or target.hostname!='smartstore.naver.com' or source.path!=target.path or source.netloc!='m.smartstore.naver.com' or target.netloc!='smartstore.naver.com' or '?' in original+final or '#' in original+final:
            raise ValueError('승인 외 호스트/상품 이동')
    elif target.path.rstrip('/')!=source.path.rstrip('/'):
        raise ValueError('다른 호스트 또는 상품으로 이동하여 중단')
def validate_access(original, final, status, text,redirect_approval=None):
    host=urlsplit(final).hostname or ''
    lower=text.lower()
    if host=='nid.naver.com' or '/nidlogin' in final.lower() or '로그인이 필요' in text or '로그인해 주세요' in text or '로그인 후 이용' in text:
        raise ValueError('requires_manual_login: 네이버 세션 만료 또는 상품 로그인 필요. 사용자의 직접 로그인 후 새 승인 필요; 자동 재시도하지 않습니다.')
    if status!=200 or any(marker in lower for marker in ('access denied','비정상적인 접근','접속이 제한','보안 확인','captcha','too many requests')):
        raise ValueError('상품 페이지 접근 제한/보안 확인: 우회 또는 자동 재시도하지 않습니다.')
    validate_redirect(original,final,redirect_approval)

def identity_table(text):
    start=text.find('\n상품정보\n');end=text.find('\n공지사항',start)
    return text[start:end] if start>=0 and end>start else ''

def verify_store_identity(original,final,observed,*,table_text=None):
    from naver_redirect_approval import store_pair
    store_pair(original,final)
    if observed is None and isinstance(table_text,str) and table_text:
        ids=re.findall(r'(?:^|\n)상품번호\s*\n([0-9]+)(?=\s*(?:\n|$))',table_text)
        if ids!=[validate_url(original)]:raise ValueError('rendered product table identity missing/ambiguous/mismatch')
        return dict(observed_url=final,product_id=ids[0],method='rendered_product_table',product_table_text=table_text)
    if observed!=final:raise ValueError('rendered page product identity missing/mismatch')
    store_pair(final,observed)
    return dict(observed_url=observed,product_id=validate_url(observed),method='rendered_page_og_url')

def validate_store_identity_record(original,final,identity):
    if not isinstance(identity,dict):raise ValueError('page identity record required')
    table=identity.get('product_table_text')
    observed=None if identity.get('method')=='rendered_product_table' else identity.get('observed_url')
    if identity!=verify_store_identity(original,final,observed,table_text=table):raise ValueError('page identity evidence changed')
    return identity

def scroll_reviews(page, guard):
    """Bounded local DOM recovery only; never reconnect or scroll the page blindly."""
    from playwright.sync_api import Error, TimeoutError
    selector='#REVIEW_LIST li[id^="REVIEW_ITEM_"]'
    def position(box):
        return isinstance(box,dict) and all(isinstance(box.get(k),(int,float)) for k in ('x','y','width','height')) and box['width']>0 and box['height']>0
    box=None
    for observation in range(3):
        guard()
        try:
            page.locator(selector).last.scroll_into_view_if_needed(timeout=1000)
            # The scroll can trigger virtualization: resolve last AGAIN, not the old card.
            box=page.locator(selector).last.bounding_box(timeout=1000)
            if position(box):break
        except TimeoutError:
            pass
        except Error as exc:
            if not any(s in str(exc).lower() for s in ('not attached','detached','not connected')):raise
    else:
        guard()
        # Only a visible overflow ancestor of the exact review list, never body/html.
        box=page.locator('#REVIEW_LIST').evaluate('''list=>{
            if(!list || !list.isConnected)return null;
            for(let e=list;e && e!==document.body && e!==document.documentElement;e=e.parentElement){
                let s=getComputedStyle(e),r=e.getBoundingClientRect();
                if(/^(auto|scroll)$/.test(s.overflowY) && e.scrollHeight>e.clientHeight && r.width>0 && r.height>0 && r.bottom>0 && r.top<innerHeight && s.visibility!=='hidden'){
                    let top=Math.max(0,r.top),bottom=Math.min(innerHeight,r.bottom);
                    return {x:r.x,y:top,width:r.width,height:bottom-top};
                }
            }return null;
        }''',timeout=1000)
        if not position(box):raise RuntimeError('transient_review_dom: no stable last card or verified review scroll container')
    guard()
    page.mouse.move(box['x']+min(box['width']/2,200),box['y']+min(box['height']/2,20))
    # Hover itself can expose a modal; never reuse its preceding authorization.
    guard()
    page.mouse.wheel(0,7000)

def write(path,data):atomic_write_json(path,data)
def collect(url,root,limit='all',reviews_only=False,redirect_approval=None):
    product_id=validate_url(url)
    if redirect_approval is not None:
        from naver_redirect_approval import validate_location
        approved=validate_location(redirect_approval,root)
        if url not in approved['source_urls']:raise ValueError('승인 외 수집 URL')
    validate_limit(limit)
    if (root/'collection.json').exists():raise ValueError('수집 결과를 덮어쓰지 않습니다.')
    if has_attempt_evidence(root):raise ValueError('이전 수집 흔적이 있습니다. 자동 재접속하지 않으며 확인이 필요합니다.')
    root.mkdir(parents=True,exist_ok=True);CACHE.mkdir(parents=True,exist_ok=True)
    write(root/'attempt.json',{'status':'started','source_url':url,'checked_at':now()})
    report={'status':'started','source_url':url,'checked_at':now(),'product_id':product_id,'collector':'nasbi','method':'Ubuntu headed Chrome rendered DOM','requested_review_limit':limit,'option_selection':'not_selected','review_sort':'default_ranking','reviews':[],'images':[],'limitations':['선택하지 않은 옵션별 결제금액/사용연령은 확정하지 않음','상세 설명 이미지 OCR은 미실시','리뷰는 전체 옵션의 기본 랭킹순 표본, 전체 리뷰 또는 최신순 표본이 아님']}
    lock=(HOME/'tistory-publisher/results/publisher-profile.lock').open('a+')
    if redirect_approval is not None:report['redirect_approval']=redirect_approval
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            context=pw.chromium.launch_persistent_context(str(HOME/'.local/share/tistory-chrome'),channel='chrome',headless=False,no_viewport=True,chromium_sandbox=True)
            try:
                page=context.new_page()
                diagnostics=SafetyDiagnostics(page,root/'safety-observations.jsonl')
                response=page.goto(url,wait_until='domcontentloaded',timeout=60000)
                text=page.locator('body').inner_text();(root/'product-page.txt').write_text(text)
                report['http_status']=response.status if response else None
                report['final_url']=page.url
                check_safety(page,diagnostics,'initial',url,report['http_status'],redirect_approval)
                if not reviews_only:
                    page.locator('img[alt="대표이미지"]').first.wait_for(state='attached',timeout=20000)
                    page.wait_for_function("Array.from(document.images).some(e => e.alt === '대표이미지' && e.naturalWidth >= 500 && e.naturalHeight >= 500)",timeout=30000)
                try:page.wait_for_load_state('networkidle',timeout=10000)
                except Exception:pass
                text=page.locator('body').inner_text();(root/'product-page.txt').write_text(text)
                report['http_status']=response.status if response else None
                check_safety(page,diagnostics,'loaded',url,report['http_status'],redirect_approval)
                if redirect_approval and approved['scope']=='https_same_host_same_product_store_slug_only':
                    observed_urls=page.locator('meta[property="og:url"]').evaluate_all('(es)=>es.map(e=>e.content)')
                    if len(observed_urls)>1:raise ValueError('ambiguous page identity metadata')
                    observed=observed_urls[0] if observed_urls else None
                    report['product_identity']=verify_store_identity(url,page.url,observed,table_text=identity_table(text))
                    write(root/'product-identity.json',report['product_identity'])
                title=page.locator('meta[property="og:title"]').get_attribute('content') or page.title()
                name=title.rsplit(' : ',1)[0].strip();report['product_name']=name
                report['final_url']=page.url
                match=None if reviews_only else re.search(r'상품 가격\s*\n([\d,]+)원',text)
                report['observed_price']=int(match[1].replace(',','')) if match else None
                rating=None if reviews_only else re.search(r'\n평점\s*\n([0-5](?:\.\d+)?)\(최근 6개월 ([0-5](?:\.\d+)?)\s*.*?\)([\d,]+)건 리뷰',text,re.S)
                report['display_rating']=float(rating[1]) if rating else None
                report['recent_six_month_rating']=float(rating[2]) if rating else None
                report['display_review_count']=int(rating[3].replace(',','')) if rating else None
                # Capture the seller's product table separately from recommended products.
                start=text.find('\n상품정보\n');end=text.find('\n공지사항',start)
                report['product_table_text']=text[start:end] if not reviews_only and start>=0 and end>start else ''
                candidates=[] if reviews_only else page.locator('img[alt="대표이미지"]').evaluate_all('(es)=>es.filter(e=>e.naturalWidth>=500&&e.naturalHeight>=500).map(e=>e.currentSrc||e.src)')
                from PIL import Image
                from io import BytesIO
                seen_images=set()
                for image_url in dict.fromkeys(candidates):
                    if len(report['images'])>=10:break
                    ip=urlsplit(image_url)
                    if ip.scheme!='https' or ip.hostname!='shop-phinf.pstatic.net' or 'blur' in ip.query.lower():continue
                    response_image=context.request.get(image_url,timeout=30000)
                    if not response_image.ok:continue
                    data=response_image.body()
                    if not 0<len(data)<=10*1024*1024:continue
                    im=Image.open(BytesIO(data));im.verify();fmt=im.format
                    suffix={'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}.get(fmt)
                    if not suffix:continue
                    digest=hashlib.sha256(data).hexdigest()
                    if digest in seen_images:continue
                    seen_images.add(digest);target=CACHE/('nasbi_'+digest[:24]+suffix)
                    if target.exists() and target.read_bytes()!=data:raise ValueError('이미지 해시 충돌')
                    if not target.exists():target.write_bytes(data)
                    report['images'].append({'path':str(target),'source_url':image_url,'sha256':digest})
                if not reviews_only and not report['images']:raise ValueError('게시용 대표 이미지를 확보하지 못함')
                page.get_by_text('리뷰 전체보기',exact=True).filter(visible=True).first.click(timeout=20000)
                page.locator('#REVIEW_LIST li[id^="REVIEW_ITEM_"]').first.wait_for(state='visible',timeout=20000)
                seen={};batches=[];stalled=0;report['metrics']=[]
                js='''els=>els.map(e=>{let id=e.id.replace('REVIEW_ITEM_','');return {review_id:id,body:e.querySelector('[id="review_content_'+id+'"]')?.textContent?.trim()||'',option_text:e.querySelector('.dzRGJZVBXB')?.textContent?.trim()||'',rating_label:e.querySelector('.F6N7Rr56mQ')?.textContent?.trim()||'',date:e.querySelectorAll('.sDXjr3m0LZ')[1]?.textContent?.trim()||''}})'''
                # Monotonic timestamps below measure batches, never cap total runtime.
                for batch in itertools.count():
                    batch_started=time.monotonic()
                    check_safety(page,diagnostics,'batch',url,redirect_approval=redirect_approval)
                    report['final_url']=page.url
                    cards=page.locator('#REVIEW_LIST li[id^="REVIEW_ITEM_"]');rows=cards.evaluate_all(js);before=len(seen)
                    if not rows:raise RuntimeError('transient_review_dom: review cards disappeared during extraction')
                    for r in rows:
                        if limit!='all' and len(seen)>=limit:break
                        if r['review_id'].isdigit() and r['body'] and r['review_id'] not in seen:
                            m=re.fullmatch(r'([1-5])(.*)',r['rating_label'])
                            if not m:raise ValueError('별점 구조가 변경됨')
                            r.update(rating=int(m[1]),badges=m[2],batch=batch+1);seen[r['review_id']]=r
                    report['reviews']=list(seen.values());batches.append({'batch':batch+1,'new':len(seen)-before,'total':len(seen)})
                    report['batches']=batches
                    extracted=time.monotonic()
                    report['metrics'].append(record_batch_metric(batch+1,batch_started,extracted,extracted,len(seen)-before,len(seen),'not_waited'))
                    checkpoint=save_checkpoint(root,url,product_id,limit,batch+1,report['reviews'],batches,metrics=report['metrics'],product_identity=report.get('product_identity'),**({'final_url':page.url,'redirect_approval':redirect_approval} if redirect_approval else {}))
                    write(root/'progress.json',{'reviews':len(seen),'batch':batch+1,'checkpoint_path':str(checkpoint.relative_to(root)),'checkpoint_sha256':hashlib.sha256(checkpoint.read_bytes()).hexdigest()})
                    if limit!='all' and len(seen)>=limit:report['review_stop_reason']='target_reached';break
                    stalled=stalled+1 if len(seen)==before else 0
                    if stalled>=(NO_NEW_ROUNDS if limit=='all' else 3):
                        report['review_stop_reason']='no_new_reviews'
                        if limit=='all':report['completion_evidence']={'consecutive_no_new':stalled,'wait_ms':2500}
                        break
                    def scroll_guard():
                        check_safety(page,diagnostics,'scroll_guard',url,redirect_approval=redirect_approval)
                    scroll_reviews(page,scroll_guard)
                    # Early DOM readiness can skip late-arriving cards in virtualized lists.
                    # Keep the measured baseline until the coverage gate is satisfied.
                    page.wait_for_timeout(2500)
                    report['metrics'][-1]=record_batch_metric(batch+1,batch_started,extracted,time.monotonic(),len(seen)-before,len(seen),'fixed_coverage_gate')
                if not seen:raise ValueError('실제 후기 본문을 확보하지 못함')
                report['review_count']=len(seen)
                # Normalize to the existing safe review-card input contract, preserving IDs/variants.
                header=f'상품명: {name}\n'
                if report['display_rating'] is not None:header+=f'평균 평점: {report["display_rating"]} / 5\n'
                header+=f'전체 평점 표시 범위: 전체 옵션 통합 / 페이지 표시 총 {report["display_review_count"]}건\n실제 수집: {len(seen)}건 / 기본 랭킹순 / 전체 옵션\n'
                review_html='<div>'+html.escape(header).replace('\n','<br>')+'</div>'
                for r in seen.values():
                    review_html+='<article><span data-review-id="'+r['review_id']+'"></span><div class="line-clamp">'+html.escape(r['option_text'])+'</div><span translate="no">'+html.escape(r['body']).replace('\n','<br>')+'</span></article>'
                (root/'reviews.html').write_text(review_html)
                (root/'상품평.txt').write_text(header+'\n\n'+'\n\n'.join(f'리뷰 ID: {r["review_id"]}\n날짜: {r["date"]}\n별점: {r["rating"]}\n옵션: {r["option_text"]}\n{r["body"]}' for r in seen.values()))
                (root/'상품정보.txt').write_text(f'상품명: {name}\n상품 URL: {url}\n확인 시각: {report["checked_at"]}\n표시 가격: {report["observed_price"]}원 (옵션 미선택)\n표시 전체 평점: {report["display_rating"]}\n최근6개월 평점: {report["recent_six_month_rating"]}\n'+report['product_table_text']+'\n\n한계: '+'; '.join(report['limitations']))
            finally:context.close()
        report['status']='partial' if limit=='all' and report['review_stop_reason'].startswith('safety_') else 'completed'
        if report['status']=='completed':report['completed_at']=now()
    except SafetySnapshotDeadline as exc:
        # Stop all browser work. Preserve only already extracted/checkpointed data.
        report.update(status='partial',failure_kind='safety_snapshot_deadline',
                      end_reason='safety_snapshot_timeout_2s',review_stop_reason='safety_snapshot_timeout_2s',
                      review_count=len(report['reviews']),all_completed=False,
                      error=type(exc).__name__+': '+str(exc),
                      safety_caveat='Timed-out observation unresolved; no safety success claimed.')
    except Exception as exc:
        message=str(exc).lower()
        report['failure_kind']=('manual_auth' if 'requires_manual_login' in message else 'access_blocked' if any(x in message for x in ('captcha','접근 제한','보안 확인','인증 필요')) else 'transient_dom_exhausted' if 'transient_review_dom' in message else 'technical')
        report.update(status='needs_confirmation',review_stop_reason='requires_manual_login' if 'requires_manual_login' in str(exc) else 'technical_failure',error=type(exc).__name__+': '+str(exc)[:800]);raise
    finally:
        try:write(root/'collection.json',report)
        finally:lock.close()
    return report

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--url',required=True);ap.add_argument('--output',required=True,type=Path);ap.add_argument('--limit',type=lambda s: 'all' if s=='all' else int(s),default='all');ap.add_argument('--reviews-only',action='store_true');ap.add_argument('--redirect-approval',type=Path);a=ap.parse_args()
    ref=None
    if a.redirect_approval:
        from naver_redirect_approval import reference
        target=a.output.absolute().parent
        ref=reference(a.redirect_approval,'initial' if target.parent.name=='link-requests' else target.name)
    r=collect(a.url,a.output.resolve(),a.limit,reviews_only=a.reviews_only,redirect_approval=ref);print(json.dumps({'status':r['status'],'product_name':r['product_name'],'reviews':r['review_count'],'images':len(r['images'])},ensure_ascii=False))
if __name__=='__main__':main()
