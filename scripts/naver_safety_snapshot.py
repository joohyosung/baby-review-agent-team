"""Fresh public-DOM safety observations, never rendered whole-body text.

2000ms is a finite Playwright observation timeout, not a hard transport deadline.
Run04 reached 872/1004ms successful reads then failed at 1001ms; allow 2x
that nominal budget without retries. Fixed post-scroll coverage wait is separate.
"""
SAFETY_TIMEOUT_MS=2000
SNAPSHOT_JS=r'''() => {
    const body=document.body;
    if(!body || !body.isConnected || document.visibilityState!=='visible')return false;
    const start=performance.now(), signals=new Set();
    const markers=['access denied','비정상적인 접근','접속이 제한','보안 확인','captcha','로그인이 필요','로그인해 주세요','로그인 후 이용','too many requests'];
    let nodes=0, chars=0;
    function budget(){if(++nodes>100000 || chars>1000000 || performance.now()-start>1500)throw Error('safety_unknown: DOM observation budget exceeded');}
    function visible(e){
        for(let p=e;p;p=p.parentElement){
            const s=getComputedStyle(p);
            if(p.hidden || s.display==='none' || s.visibility==='hidden' || s.visibility==='collapse' || Number(s.opacity)===0)return false;
        }
        return Array.from(e.getClientRects()).some(r=>r.width>0&&r.height>0);
    }
    function scan(root){
        const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT,{
            acceptNode(n){
                budget();
                if(n.nodeType===1 && (n.matches('script,style,noscript,template,[hidden]') || (n!==root && /^REVIEW_ITEM_/.test(n.id))))return NodeFilter.FILTER_REJECT;
                return NodeFilter.FILTER_ACCEPT;
            }
        });
        let n,tail='',segments=[];
        while(n=walker.nextNode()){
            if(n.nodeType!==3)continue;
            const t=n.nodeValue.toLowerCase().replace(/\s+/g,' ');chars+=t.length;budget();
            // Keep bounded text provenance so split inline markup works without
            // treating hidden text, scripts or review prose as visible UI.
            const joined=tail+t;
            segments.push({e:n.parentElement,start:tail.length,end:joined.length});
            for(const marker of markers){
                for(let at=joined.indexOf(marker);at>=0;at=joined.indexOf(marker,at+marker.length)){
                    budget();
                    if(segments.filter(s=>s.end>at&&s.start<at+marker.length).every(s=>visible(s.e)))signals.add(marker);
                }
            }
            const cut=Math.max(0,joined.length-40);
            tail=joined.slice(cut);
            segments=segments.filter(s=>s.end>cut).map(s=>({e:s.e,start:Math.max(0,s.start-cut),end:s.end-cut}));
        }
    }
    scan(body);
    // Hit-test a small fixed grid to find CSS-positioned overlays even when
    // nested inside excluded review prose. Do not style-walk every review node.
    const overlays=new Set();
    for(const x of [0.1,0.5,0.9])for(const y of [0.1,0.5,0.9]){
        for(let e=document.elementFromPoint(innerWidth*x,innerHeight*y);e&&e!==body;e=e.parentElement){
            budget();const s=getComputedStyle(e);
            if(s.position==='fixed' || (s.position==='absolute' && Number(s.zIndex)>0))overlays.add(e);
        }
    }
    for(const e of overlays)if(visible(e))scan(e);
    // Dialogs inside a review subtree are UI, not review prose. Never inspect
    // iframe contents or issue requests; visible challenge frames are stop signals.
    for(const e of document.querySelectorAll('[role="dialog"],[aria-modal="true"],dialog[open],input[type="password"],iframe')){
        budget();
        if(!visible(e))continue;
        if(e.matches('input'))signals.add('로그인이 필요');
        else if(e.matches('iframe')){
            if(/captcha|challenge|보안/i.test([e.title,e.id,e.getAttribute('src')||''].join(' ')))signals.add('captcha');
        } else scan(e);
    }
    budget();
    if(body!==document.body || !body.isConnected)throw Error('safety_unknown: replaced document');
    return {url:location.href,signals:Array.from(signals)};
}'''

def observe_safety(page):
    handle=page.wait_for_function(SNAPSHOT_JS,timeout=SAFETY_TIMEOUT_MS,polling=100)
    try:
        result=handle.json_value()
    finally:
        try:handle.dispose()
        except Exception:pass # Handle cleanup must not replace the observation exception.
    allowed={'access denied','비정상적인 접근','접속이 제한','보안 확인','captcha','로그인이 필요','로그인해 주세요','로그인 후 이용','too many requests'}
    if not isinstance(result,dict) or not isinstance(result.get('url'),str) or not isinstance(result.get('signals'),list) or any(s not in allowed for s in result['signals']):
        raise RuntimeError('safety_unknown: invalid observation')
    return result
