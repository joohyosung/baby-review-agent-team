"""Best-effort, content-free safety observations. Never a safety decision/retry."""
from collections import deque
import json
import re
import time
from urllib.parse import urlsplit


def safe_url(value):
    """Keep only clean Naver product identities; strip all other paths/secrets."""
    try:
        p=urlsplit(value)
        hosts=('brand.naver.com','smartstore.naver.com','m.smartstore.naver.com','nid.naver.com')
        if p.scheme!='https' or p.hostname not in hosts:return '[redacted]'
        origin='https://'+p.hostname
        if len(value)<=512 and p.netloc==p.hostname and not ('?' in value or '#' in value) and re.fullmatch(r'/[A-Za-z0-9_-]+/products/[0-9]+',p.path):return origin+p.path
        return origin+'/[redacted]'
    except Exception:return '[unavailable]'


class SafetyDiagnostics:
    """Append one small JSON line per operation. Failure probe has 250ms JS budget.

    CDP transport itself has no hard wall-clock guarantee (browser disconnect may
    fail before the probe). Never wait for a document/body or collect text/URLs
    from performance entries. Bounded in-memory lifecycle ring, no DOM traversal.
    """
    def __init__(self,page,path):
        self.page=page;self.path=path;self.previous_url=None
        self.events=deque(maxlen=12);self.session=None
        try:
            for event in ('domcontentloaded','load','crash','close'):
                page.on(event,lambda *args,event=event:self._event(event))
            page.on('framenavigated',lambda frame:self._event('main_frame_navigated') if frame==page.main_frame else None)
            self.session=page.context.new_cdp_session(page)
        except Exception:pass

    def _event(self,event):
        self.events.append({'event':event,'monotonic_s':round(time.monotonic(),6)})

    def _url(self):
        try:return safe_url(self.page.url)
        except Exception:return '[unavailable]'

    def _probe(self):
        started=time.monotonic()
        result: dict[str, object]={'status':'unavailable'}
        try:
            if self.session is not None:
                raw=self.session.send('Runtime.evaluate',{
                    'expression':'JSON.stringify({body_exists:!!document.body,ready_state:document.readyState,visibility:document.visibilityState,document_connected:!!document.documentElement?.isConnected,time_origin_ms:performance.timeOrigin,now_ms:performance.now()})',
                    'returnByValue':True,'timeout':250,'silent':True})
                value=json.loads(raw['result']['value'])
                # Explicit schema: never serialize arbitrary CDP output.
                result={'status':'observed'}
                for k in ('body_exists','document_connected'):
                    if isinstance(value.get(k),bool):result[k]=value[k]
                for k,allowed in (('ready_state',('loading','interactive','complete')),('visibility',('hidden','visible','prerender'))):
                    if value.get(k) in allowed:result[k]=value[k]
                for k in ('time_origin_ms','now_ms'):
                    if isinstance(value.get(k),(int,float)):result[k]=value[k]
        except Exception:result={'status':'unavailable'}
        result['duration_ms']=round((time.monotonic()-started)*1000,3)
        return result

    def run(self,phase,operation):
        started=time.monotonic();previous=self.previous_url;before=self._url()
        try:
            result=operation()
        except BaseException:
            # No diagnostic exception, including sink/probe failure, can mask the
            # original exception or make an unverified guard return successfully.
            elapsed=(time.monotonic()-started)*1000
            try:self._record(phase,previous,before,elapsed,'failed',probe=True)
            except BaseException:pass
            raise
        elapsed=(time.monotonic()-started)*1000
        try:self._record(phase,previous,before,elapsed,'ok',probe=False)
        except BaseException:pass
        return result

    def _record(self,phase,previous,before,elapsed,outcome,probe):
        current=self._url();self.previous_url=current
        record={'schema_version':1,'phase':phase,'outcome':outcome,
                'duration_ms':round(elapsed,3),'started_url':before,
                'previous_url':previous,'current_url':current,
                'lifecycle':list(self.events)}
        if probe:record['document']=self._probe();record['post_probe_url']=self._url()
        with self.path.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(record,ensure_ascii=True,allow_nan=False)+'\n')
