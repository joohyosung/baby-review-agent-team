"""Opt-in sequential source collection and deterministic offline provenance gate."""
import argparse,copy,hashlib,html,json
from pathlib import Path
from nasbi_collect_naver import validate_url,validate_redirect,collect,write
from naver_review_scope import validate_limit, resolve_limit, validate_collection

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def source_plan(primary,extras,limit):
    validate_url(primary)
    if not isinstance(extras,list) or not 1<=len(extras)<=9 or any(not isinstance(u,str) for u in extras):raise ValueError('보조 후기 URL 배열은 1~9개')
    urls=[primary]+extras
    for url in urls:validate_url(url)
    # Treat explicit :443/trailing slash aliases as duplicates without rewriting input.
    from urllib.parse import urlsplit
    keys=[(urlsplit(u).hostname,urlsplit(u).path.rstrip('/')) for u in urls]
    if len(set(keys))!=len(keys):raise ValueError('중복 후기 출처 거부')
    validate_limit(limit)
    if limit=='all':return [(u,'all') for u in urls]
    if limit<len(urls):raise ValueError('다중 후기 명시 총량은 출처 수 이상')
    count=len(urls);base,rest=divmod(limit,count)
    return [(u,base+(i<rest)) for i,u in enumerate(urls)]

def merge_sources(sources,limit):
    if not sources:raise ValueError('출처 없음')
    plan=source_plan(sources[0]['source_url'],[s['source_url'] for s in sources[1:]],limit)
    primary=sources[0];merged=copy.deepcopy(primary);accepted=[];excluded=[]
    options={r.get('option_text') for r in primary['reviews'] if r.get('option_text')}
    for index,(s,(url,budget)) in enumerate(zip(sources,plan)):
        if s.get('status')!='completed' or s.get('product_id')!=validate_url(url):raise ValueError('완료 출처 식별 필요')
        if 'final_url' in s:validate_redirect(url,s['final_url'],s.get('redirect_approval'))
        rows=s.get('reviews',[])
        actual=validate_collection(s)
        if (actual!='all' if budget=='all' else actual=='all' or actual>budget) or s.get('review_count')!=len(rows) or not rows or len({r['review_id'] for r in rows})!=len(rows):raise ValueError('출처 후기 상한/건수 오류')
        for r in rows:
            if not isinstance(r.get('review_id'),str) or not r['review_id'].isdigit() or not isinstance(r.get('body'),str) or not r['body'] or type(r.get('rating')) is not int or not 1<=r['rating']<=5 or not isinstance(r.get('option_text'),str):raise ValueError('출처 후기 원문 구조 오류')
            reason=None
            if index and s.get('product_name')!=primary.get('product_name'):reason='product_name_not_exactly_matched'
            elif index and (not r.get('option_text') or r['option_text'] not in options):reason='option_not_exactly_matched_to_primary'
            if reason:
                excluded.append({'source_url':url,'reason':reason,'review':copy.deepcopy(r)});continue
            item=copy.deepcopy(r)
            item.update(source_url=url,source_product_id=s['product_id'],source_review_id=r['review_id'],source_role='primary' if index==0 else 'reviews_only',review_id=hashlib.sha256(url.encode()).hexdigest()+':'+str(r['review_id']))
            accepted.append(item)
    merged.update(reviews=accepted,review_count=len(accepted),requested_review_limit=limit,review_stop_reason='all_sources_completed',exclusion_records=excluded,multisource_schema=1)
    return merged

def render(c):
    header=f'상품명: {c["product_name"]}\n'
    if c.get('display_rating') is not None:header+=f'평균 평점: {c["display_rating"]} / 5\n'
    header+=f'전체 평점 표시 범위: 전체 옵션 통합 / 페이지 표시 총 {c["display_review_count"]}건\n실제 수집: {c["review_count"]}건 / 기본 랭킹순 / 전체 옵션\n'
    out='<div>'+html.escape(header).replace('\n','<br>')+'</div>'
    for r in c['reviews']:
        out+='<article><span data-review-id="'+r['review_id']+'"></span><div class="line-clamp">'+html.escape(r['option_text'])+'</div><span translate="no">'+html.escape(r['body']).replace('\n','<br>')+'</span></article>'
    text=header+'\n\n'+'\n\n'.join(f'리뷰 ID: {r["review_id"]}\n날짜: {r["date"]}\n별점: {r["rating"]}\n옵션: {r["option_text"]}\n{r["body"]}' for r in c['reviews'])
    return out,text

def provenance(c):
    return {'source_collections':[{k:v for k,v in source.items() if k!='manifest'} for source in c['source_collections']], 'exclusion_records':c['exclusion_records'], 'requested_review_limit':c['requested_review_limit'], 'accepted_review_count':c['review_count'], 'raw_review_count':sum(s['manifest']['review_count'] for s in c['source_collections'])}

def review_materials(c):
    """Separate source URLs for downstream source/hash/index provenance."""
    result=[]
    for url in [c['source_url']]+c['review_source_urls']:
        rows=[r for r in c['reviews'] if r['source_url']==url]
        if not rows:continue
        subset=dict(c,reviews=rows,review_count=len(rows))
        if url!=c['source_url']:subset.update(display_rating=None,display_review_count=None)
        result.append({'format':'html','content':render(subset)[0],'source_url':url})
    return result

def source_paths(root,plan):return [root/'sources'/f'{index:02d}' for index in range(len(plan))]

def build_aggregate(request,root):
    # Revalidate immutable legacy evidence against its recorded total, not a new default.
    recorded=json.loads((root/'collection.json').read_text()) if (root/'collection.json').is_file() else {}
    limit=resolve_limit(request,recorded if recorded else None)
    plan=source_plan(request['product_info_url'],request['review_source_urls'],limit)
    sources=[];refs=[]
    for (url,budget),folder in zip(plan,source_paths(root,plan)):
        p=folder/'collection.json'
        if p.resolve()!=p.absolute() or not p.is_file():raise ValueError('고정 출처 경로 오류')
        s=json.loads(p.read_text())
        if s.get('redirect_approval') is not None:
            from naver_redirect_approval import validate_location
            authorization=validate_location(s['redirect_approval'],folder)
            if authorization['scope']=='https_same_host_same_product_store_slug_only':
                from nasbi_collect_naver import validate_store_identity_record,identity_table
                identity=s.get('product_identity',{})
                validate_store_identity_record(url,s.get('final_url',''),identity)
                if json.loads((folder/'product-identity.json').read_text())!=identity:raise ValueError('source rendered identity changed')
                if identity['method']=='rendered_product_table' and identity_table((folder/'product-page.txt').read_text())!=identity['product_table_text']:raise ValueError('source rendered table changed')
        if s.get('source_url')!=url or s.get('requested_review_limit')!=budget:raise ValueError('원본 출처/상한 불일치')
        if sources and (s.get('images') or s.get('observed_price') is not None or s.get('display_rating') is not None or s.get('product_table_text')):raise ValueError('보조 출처는 후기 전용이어야 함')
        expected_html,expected_text=render(s)
        if (folder/'reviews.html').read_text()!=expected_html or (folder/'상품평.txt').read_text()!=expected_text:raise ValueError('출처 후기 원문 연결 불일치')
        # Byte hashes bind raw bodies and primary information as well as the manifest.
        files=[str(f.relative_to(folder)) for f in sorted(folder.rglob('*')) if f.is_file()]
        if not {'collection.json','reviews.html','상품평.txt','상품정보.txt'}.issubset(files):raise ValueError('출처 필수 원문 누락')
        hashes={}
        for name in files:
            f=folder/name
            if f.resolve()!=f.absolute():raise ValueError('출처 심볼릭 링크 거부')
            hashes[name]=sha(f)
        sources.append(s);refs.append({'source_url':url,'role':'primary' if not refs else 'reviews_only','manifest_path':str(p.absolute()),'artifact_sha256':hashes,'manifest':s})
        if s.get('redirect_approval') is not None:
            refs[-1].update(final_url=s['final_url'],redirect_approval=s['redirect_approval'])
    c=merge_sources(sources,limit)
    c.update(review_source_urls=request['review_source_urls'],source_collections=refs)
    return c

def validate_aggregate(request,path):
    path=Path(path);c=json.loads(path.read_text())
    if c!=build_aggregate(request,path.parent):raise ValueError('다중 후기 원문/provenance 변경')
    if (path.parent/'상품정보.txt').read_bytes()!=(path.parent/'sources/00/상품정보.txt').read_bytes():raise ValueError('첫 상품 정보 변경')
    return c

def collect_sources(request,root,redirect_approval=None):
    root=Path(root).absolute()
    if root.resolve()!=root:raise ValueError('수집 경로 심볼릭 링크/상위 탈출 거부')
    plan=source_plan(request['product_info_url'],request['review_source_urls'],request.get('requested_review_limit','all'))
    # Never reconnect partially attempted sources, even on --resume.
    if redirect_approval is not None:
        from naver_redirect_approval import validate_location
        a=validate_location(redirect_approval,root)
        if a['source_urls']!=[u for u,_ in plan]:raise ValueError('승인 출처 불일치')
    if root.exists() and any(root.iterdir()):raise ValueError('다중 출처 수집 흔적: 자동 재접속 금지')
    root.mkdir(parents=True,exist_ok=True)
    write(root/'attempt.json',{'status':'started','source_urls':[u for u,_ in plan]})
    try:
        for index,((url,budget),folder) in enumerate(zip(plan,source_paths(root,plan))):
            source=collect(url,folder,budget,reviews_only=index>0,**({'redirect_approval':redirect_approval} if redirect_approval else {}))
            if source.get('status')!='completed':raise ValueError('출처 부분 수집: 후속 출처/작성 중단')
        c=build_aggregate(request,root)
        review_html,text=render(c)
        (root/'reviews.html').write_text(review_html);(root/'상품평.txt').write_text(text)
        (root/'상품정보.txt').write_bytes((root/'sources/00/상품정보.txt').read_bytes())
        write(root/'collection.json',c)
        return c
    except Exception as exc:
        write(root/'collection.json',{'status':'needs_confirmation','source_url':request['product_info_url'],'review_source_urls':request['review_source_urls'],'review_stop_reason':'requires_manual_login' if 'requires_manual_login' in str(exc) else 'source_failure','error':str(exc)[:800]})
        raise

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--request',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--redirect-approval',type=Path);ap.add_argument('--limit',type=lambda s:'all' if s=='all' else int(s));a=ap.parse_args()
    from run_naver_link_request import validate
    request=validate(json.loads(a.request.read_text()))
    if a.limit is not None:
        validate_limit(a.limit)
        if 'requested_review_limit' in request and request['requested_review_limit']!=a.limit:raise ValueError('명시 수집 범위 변경 금지')
        request=dict(request,requested_review_limit=a.limit)
    ref=None
    if a.redirect_approval:
        from naver_redirect_approval import reference
        ref=reference(a.redirect_approval,'initial' if a.output.absolute().parent.parent.name=='link-requests' else a.output.absolute().parent.name)
    c=collect_sources(request,a.output,ref)
    print(json.dumps({'status':c['status'],'reviews':c['review_count'],'excluded':len(c['exclusion_records'])},ensure_ascii=False))
if __name__=='__main__':main()
