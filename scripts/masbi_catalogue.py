"""맘맘·기준픽의 공개 페이지에서 세 가지 상품 항목만 수집한다."""
from __future__ import annotations
from blog_paths import project_root

import argparse
import fcntl
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import catalogue_snapshot as snapshot

BASE = project_root()
DATA = BASE / 'products/catalogue'
REPORTS = BASE / 'reports/masbi-catalogue'
BLOCKS = REPORTS / 'blocked-hosts.json'
UA = 'MasbiProductResearch/1.0'
FIELDS = {'product_name', 'category', 'coupang_url'}
COUPANG_HOSTS = {'link.coupang.com', 'coupa.ng', 'www.coupang.com', 'coupang.com', 'm.coupang.com'}
SOURCES = {'mommom': 'https://mom-mom.net', 'gijunpick': 'https://gijunpick.com'}
SEOUL = ZoneInfo('Asia/Seoul')


def now():
    return datetime.now(SEOUL).isoformat()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(name): os.unlink(name)


def normalize(text):
    return ' '.join(text.split())


def coupang_link(raw, base):
    """읽은 href만 검사한다. 단축 주소를 방문하거나 새 상품 주소를 만들지 않는다."""
    if not isinstance(raw, str): return None
    value = urljoin(base, raw)
    p = urlsplit(value)
    if p.hostname == 'mom-mom.net' and p.path == '/outlink':
        values = parse_qs(p.query).get('link', [])
        if len(values) != 1: return None
        value = values[0]; p = urlsplit(value)
    if (p.scheme != 'https' or p.hostname not in COUPANG_HOSTS or p.username or p.password
            or p.port not in (None, 443) or any(c.isspace() or ord(c) < 32 for c in value)):
        return None
    return value


def dedupe(records):
    result = {}
    for row in records:
        if set(row) != FIELDS or any(not isinstance(v, str) or not v.strip() for v in row.values()):
            raise ValueError('상품 레코드는 상품명·카테고리·쿠팡 링크 세 항목만 허용합니다.')
        if coupang_link(row['coupang_url'], '') != row['coupang_url']:
            raise ValueError('쿠팡 연결 주소 검증 실패')
        key = tuple(row[k] for k in ('product_name', 'category', 'coupang_url'))
        result.setdefault(key, row)
    return list(result.values())


def parse_mommom(html):
    soup = BeautifulSoup(html, 'html.parser')
    rows, no_link, total = [], 0, 0
    for h in soup.select('h3'):
        name = normalize(h.get_text(' ', strip=True))
        if not name: continue
        # 상품 카드보다 큰 영역으로 올라가 이웃 상품 링크를 가져오지 않는다.
        card = h.find_parent('div', class_=lambda c: c and 'RankingDetail' in c)
        if card is None: continue  # 광고·숙소 등 랭킹 상품이 아닌 h3 제외
        total += 1
        card = card.parent
        category_h = h.find_previous('h2')
        if not category_h: raise ValueError('맘맘 카테고리를 확인하지 못했습니다.')
        links = [coupang_link(a['href'], SOURCES['mommom']) for a in card.select('a[href]')]
        links = list(dict.fromkeys(x for x in links if x))
        if not links: no_link += 1; continue
        for link in links:
            rows.append({'product_name': name, 'category': normalize(category_h.get_text(' ', strip=True)), 'coupang_url': link})
    if not total or not rows: raise ValueError('맘맘 상품/쿠팡 링크 추출 결과가 비어 있습니다.')
    return dedupe(rows), {'cards_seen': total, 'cards_without_coupang_link': no_link}


def parse_gijunpick(html, category):
    soup = BeautifulSoup(html, 'html.parser')
    rows = []
    for a in soup.select('a[href]'):
        link = coupang_link(a['href'], SOURCES['gijunpick'])
        if not link: continue
        name = normalize(a.get_text(' ', strip=True))
        # 이름으로 된 판매 링크와 같은 카드 안의 제목만 사용한다.
        if not name or name.startswith(('쿠팡', '구매', '가격', '최신', '상품 보', '옵션')):
            name = ''
            for parent in list(a.parents)[:4]:
                if parent.name in ('body', 'main', 'html'): break
                headings = parent.select('h3')
                if len(headings) == 1:
                    name = normalize(headings[0].get_text(' ', strip=True)); break
        if not name or len(name) > 500 or name.startswith(('쿠팡', '구매')): continue
        rows.append({'product_name': name, 'category': category, 'coupang_url': link})
    return dedupe(rows)


def robots_allowed(text, url):
    """일반/명시 UA 그룹과 *, $ 경로 규칙을 처리한다."""
    groups, agents, rules = [], [], []
    for raw in text.splitlines() + ['User-agent: __end__']:
        line = raw.split('#', 1)[0].strip()
        if ':' not in line: continue
        k, v = (x.strip() for x in line.split(':', 1)); k = k.lower()
        if k == 'user-agent':
            if rules: groups.append((agents, rules)); agents, rules = [], []
            agents.append(v.lower())
        elif k in ('allow', 'disallow') and agents and v:
            rules.append((k == 'allow', v))
    chosen = [(aa, rr) for aa, rr in groups if any(x != '*' and x in UA.lower() for x in aa)]
    if not chosen: chosen = [(aa, rr) for aa, rr in groups if '*' in aa]
    path = urlsplit(url).path + ('?' + urlsplit(url).query if urlsplit(url).query else '')
    matches = []
    for _, rr in chosen:
        for allowed, pattern in rr:
            end = pattern.endswith('$'); body = pattern[:-1] if end else pattern
            regex = '^' + re.escape(body).replace(r'\*', '.*') + ('$' if end else '')
            if re.search(regex, path): matches.append((len(body.replace('*', '')), allowed))
    return max(matches)[1] if matches else True


class SourceBlocked(RuntimeError): pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base, blocks):
        self.base, self.blocks = base, blocks
        self.host = urlsplit(base).hostname
        self.rules = None; self.last_request = 0; self.pages = []
        self.opener = build_opener(NoRedirect())

    def read(self, path, is_robots=False):
        url = urljoin(self.base, path)
        if urlsplit(url).hostname != self.host: raise ValueError('외부 호스트 이동 금지')
        blocked = self.blocks.get(self.host, {})
        if blocked.get('date') == datetime.now(SEOUL).date().isoformat():
            raise SourceBlocked(blocked.get('reason', '오늘 접근 차단 기록'))
        if not is_robots and (self.rules is None or not robots_allowed(self.rules, url)):
            raise ValueError('robots.txt 수집 금지: ' + url)
        time.sleep(max(0, 1.2 - (time.monotonic() - self.last_request)))
        self.last_request = time.monotonic()
        try:
            with self.opener.open(Request(url, headers={'User-Agent': UA}), timeout=30) as r:
                body = r.read(8_000_001)
                if len(body) > 8_000_000: raise ValueError('페이지 크기 제한 초과')
                html = body.decode('utf-8', 'replace')
        except HTTPError as e:
            if e.code in (403, 429):
                self.blocks[self.host] = {'date': datetime.now(SEOUL).date().isoformat(), 'reason': f'HTTP {e.code}', 'url': url}
                atomic_json(BLOCKS, self.blocks)
                raise SourceBlocked(f'HTTP {e.code}: 해당 호스트 추가 요청 중단') from e
            raise
        if re.search(r'<title[^>]*>\s*(?:Access Denied|Just a moment|접근.*차단)', html, re.I):
            self.blocks[self.host] = {'date': datetime.now(SEOUL).date().isoformat(), 'reason': '접근 차단 화면', 'url': url}
            atomic_json(BLOCKS, self.blocks)
            raise SourceBlocked('접근 차단 화면')
        self.pages.append(url)
        return html

    def robots(self):
        self.rules = self.read('/robots.txt', is_robots=True)


def collect_source(source, client):
    client.robots()
    if source == 'mommom': return parse_mommom(client.read('/ranking'))
    index = BeautifulSoup(client.read('/c'), 'html.parser')
    categories = {}
    for a in index.select('a[href]'):
        p = urlsplit(urljoin(client.base, a['href']))
        if p.hostname == client.host and p.path.startswith('/c/') and not p.query:
            label = re.sub(r'\s*\d+개\s*항목.*$', '', normalize(a.get_text(' ', strip=True))).strip()
            categories.setdefault(p.path, label)
    if not categories or len(categories) > 60: raise ValueError('기준픽 분류 목록 구조 확인 필요')
    rows = []
    for path, label in categories.items():
        found = parse_gijunpick(client.read(path), label)
        if not found: raise ValueError('기준픽 분류의 상품명·링크 연결 확인 실패: ' + label)
        rows.extend(found)
    return dedupe(rows), {'categories_read': len(categories)}


def connect_db():
    import psycopg
    cfg = {}
    for line in (Path.home() / 'docker/blog-postgres/.env').read_text().splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() and not key.lstrip().startswith('#'): cfg[key.strip()] = value.strip().strip('"\'')
    return psycopg.connect(host='127.0.0.1', port=5432, dbname=cfg['POSTGRES_DB'], user=cfg['POSTGRES_USER'], password=cfg['POSTGRES_PASSWORD'], connect_timeout=5)


def save_snapshot(products, source_rows=None, source_states=None):
    products = dedupe(products)
    if not products: raise ValueError('빈 목록으로 저장소를 지우지 않습니다.')
    validated={name:dedupe(rows) for name,rows in (source_rows or {}).items()}
    snapshot.save(DATA,REPORTS,products,validated,source_states,connect_db,atomic_json,now)
    return len(products)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collect', action='store_true', required=True)
    args = parser.parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    with (REPORTS / '.collector.lock').open('a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        blocks = json.loads(BLOCKS.read_text()) if BLOCKS.exists() else {}
        report = {'started_at': now(), 'sources': {}, 'fields': sorted(FIELDS), 'database_saved': False}
        try:
            report['recovery']=snapshot.recover(DATA,REPORTS,connect_db,atomic_json)
            # The retained cumulative catalogue is the durable ever-seen ledger.
            # Read it only after transaction recovery, before any external request.
            previous = []
            if (DATA/'snapshot-status.json').exists() or (DATA/'products.json').exists():
                with snapshot.reader(DATA, REPORTS) as (rows, _):
                    previous = dedupe(rows)
            cached_sources, cache_errors = {}, {}
            for source in SOURCES:
                path = DATA/(source+'.json')
                if not path.exists():
                    continue
                try:
                    cached_sources[source] = dedupe(json.loads(path.read_text()))
                    known = {row['product_name'] for row in previous}
                    previous.extend(row for row in cached_sources[source]
                                    if row['product_name'] not in known)
                except Exception as exc:
                    cache_errors[source] = str(exc)
            # Preserve legacy records, including differing links for the same name.
            previous = dedupe(previous)
        except Exception as exc:
            report.update(status='failed',error='이전 저장 복구 보류: '+str(exc),completed_at=now())
            atomic_json(REPORTS/'latest.json',report)
            print(report['error'],flush=True);return 1
        metadata_path=DATA/'snapshot-status.json'
        previous_sources=json.loads(metadata_path.read_text()).get('sources',{}) if metadata_path.exists() else {}
        success, fresh_rows = 0, {}
        for source, base in SOURCES.items():
            client = Client(base, blocks)
            entry = {'status': 'failed', 'pages_read': []}
            path = DATA / (source + '.json')
            try:
                rows, stats = collect_source(source, client)
                rows=dedupe(rows)
                if not rows:raise ValueError('빈 출처 결과로 기존 자료를 지우지 않습니다.')
                fresh_rows[source]=rows
                entry.update(status='success', count=len(rows), last_success_at=now(), **stats); success += 1
            except Exception as exc:
                entry.update(error=str(exc), status='blocked' if isinstance(exc, SourceBlocked) else 'failed')
                print(source + ' 수집 보류: ' + str(exc), flush=True)
            entry['pages_read'] = client.pages
            if source in cache_errors:
                entry['cache_error'] = cache_errors[source]
            if source in fresh_rows:
                entry.update(retained_records=0,stale=False)
            elif source in cached_sources:
                cached = cached_sources[source]
                entry.update(retained_records=len(cached),stale=True,last_success_at=previous_sources.get(source,{}).get('last_success_at'))
            else:
                entry.update(retained_records=0,stale=path.exists())
            report['sources'][source] = entry
        products = list(previous)
        seen = {row['product_name'] for row in products}
        new_records = skipped_records = 0
        source_updates = {}
        for source, rows in fresh_rows.items():
            accepted = []
            for row in rows:
                if row['product_name'] in seen:
                    skipped_records += 1
                    continue
                seen.add(row['product_name'])
                products.append(row)
                accepted.append(row)
                new_records += 1
            source_updates[source] = dedupe(cached_sources.get(source, []) + accepted)
        report.update(new_records=new_records, skipped_records=skipped_records)
        report.update(status='success' if success == 2 else 'partial' if success else 'failed',
                      sources_ok=success, sources_failed=2-success, products_collected=len(products))
        stamp = datetime.now(SEOUL).strftime('%Y%m%d-%H%M%S-%f')
        try:
            if not success: raise ValueError('새로 수집한 출처가 없어 저장하지 않습니다.')
            count = save_snapshot(products,source_updates,report['sources'])
            saved=json.loads((DATA/'snapshot-status.json').read_text())
            report.update(snapshot_generation=saved['generation'],products_sha256=saved['products_sha256'])
            report.update(database_saved=True, products_saved=count)
            print(f'성공 출처: {success}개\n실패 출처: {2-success}개\n신규 상품: {new_records}개\n이미 본 상품명 건너뜀: {skipped_records}개\n누적 상품 수: {count}개\nPostgreSQL 저장 완료: {count}개 상품', flush=True)
        except Exception as exc:
            report.update(status='failed', error=str(exc))
        report['fresh_records']=sum(len(rows) for rows in fresh_rows.values())
        report['retained_records']=sum(entry.get('retained_records',0) for entry in report['sources'].values())
        report['completed_at'] = now()
        atomic_json(REPORTS / (stamp + '.json'), report)
        atomic_json(REPORTS / 'latest.json', report)
        print('수집 보고서: ' + str(REPORTS / (stamp + '.json')), flush=True)
        return 0 if report['database_saved'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
