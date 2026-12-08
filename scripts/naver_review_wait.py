"""Local review collection metrics and bounded rendered-DOM waiting."""
import math
import re
import time
from urllib.parse import urlsplit

DOM_SNAPSHOT = """() => ({url: location.href, text: document.body?.innerText || '', reviews: Array.from(document.querySelectorAll('#REVIEW_LIST li[id^="REVIEW_ITEM_"]')).map(e => {const id=e.id.replace('REVIEW_ITEM_',''); return {review_id:id, body:e.querySelector('[id="review_content_'+id+'"]')?.textContent?.trim() || ''};})})"""
BLOCK_MARKERS = ('access denied', '비정상적인 접근', '접속이 제한', '보안 확인', 'captcha', '로그인이 필요', '로그인 후 이용', 'too many requests')


def wait_for_review_change(page, previous_ids, *, timeout_ms=2500, settle_ms=200, clock=None):
    if not 0 < settle_ms <= timeout_ms <= 2500:
        raise ValueError('대기 상한/안정 창 오류')
    clock = clock or time.monotonic
    started = clock()
    deadline = started + timeout_ms/1000
    original = urlsplit(page.url)
    signature = None
    stable_since = None
    while True:
        snapshot = page.evaluate(DOM_SNAPSHOT)
        current = clock()
        result = {'elapsed_ms': round((current-started)*1000, 3)}
        url = urlsplit(snapshot['url'])
        if (url.scheme, url.netloc, url.path.rstrip('/'), url.query, url.fragment) != (original.scheme, original.netloc, original.path.rstrip('/'), original.query, original.fragment):
            return dict(result, status='redirected')
        if any(word in snapshot.get('text', '').lower() for word in BLOCK_MARKERS):
            return dict(result, status='blocked')
        ready = tuple(sorted((r['review_id'], r['body']) for r in snapshot.get('reviews', []) if isinstance(r.get('review_id'), str) and re.fullmatch(r'[0-9]+', r['review_id']) and r['review_id'] not in previous_ids and isinstance(r.get('body'), str) and r['body'].strip()))
        if ready != signature:
            signature, stable_since = ready, current
        if ready and current-stable_since >= settle_ms/1000 - 1e-9 and current <= deadline + 1e-9:
            return dict(result, status='changed')
        if current >= deadline - 1e-9:
            return dict(result, status='timeout')
        page.wait_for_timeout(min(50, max(0, (deadline-current)*1000)))



def record_batch_metric(batch, started, extracted, waited, new_count, total, wait_result):
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (started, extracted, waited)) or not started <= extracted <= waited:
        raise ValueError('단조 시계 구간 오류')
    return {'batch': batch, 'elapsed_ms': round((waited-started)*1000, 3), 'extract_ms': round((extracted-started)*1000, 3), 'wait_ms': round((waited-extracted)*1000, 3), 'new_count': new_count, 'total': total, 'wait_result': wait_result}
