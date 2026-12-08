"""공개 블로그 HTML에서 사용자 구매 링크와 게시 내용을 확인한다."""
import hashlib
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler,Request,build_opener
from bs4 import BeautifulSoup

ORIGIN='https://baby-product-review-blog.web.app'
NAVER_NOTICE='이 포스팅은 네이버 쇼핑 커넥트 활동의 일환으로, 판매 발생 시 수수료를 제공받습니다.'
NOTICE='이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
from blog_request_contract import ARTICLE_HEADINGS
HEADINGS=ARTICLE_HEADINGS
LEGACY_HEADINGS=['상품 정보','장점','단점','종합 후기']
LIMITATIONS=['공개 HTML 확인이며 JavaScript 실행·화면 배치 검사는 아닙니다.','배너 설정 코드만 확인하며 실제 광고 송출·승인·수익은 확인하지 않습니다.','구매 링크는 클릭하거나 쿠팡으로 접속하지 않습니다.']

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def text(node):
    return ' '.join(node.get_text(' ',strip=True).split()) if node else ''

def checksum(value):return hashlib.sha256(value.encode()).hexdigest()

def allowed_url(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.netloc!='baby-product-review-blog.web.app' or not re.fullmatch(r'/articles/[a-z0-9-]+/',p.path) or p.query or p.fragment:
        raise ValueError('현재 블로그의 글 주소만 확인할 수 있습니다.')
    return url

def body_of(soup):
    articles=soup.select('main#article > article')
    return articles[0] if len(articles)==1 else None

def expectation(html,url,entry,price_record=None,rating_record=None):
    allowed_url(url)
    soup=BeautifulSoup(html,'html.parser');article=body_of(soup)
    body=article.select_one('.article-body') if article else None
    if body is None:raise ValueError('정적 HTML에서 글 본문을 확인하지 못했습니다.')
    price=(price_record or {}).get('final_used_price')
    expected={'version':1,'affiliate_provider':(entry.get('affiliate') or {}).get('provider','coupang_partners'),'url':url,'title':entry['title'],'description':entry['excerpt'],'affiliate_url':(entry.get('affiliate') or {}).get('url'),
              'price':f'{price:,}원' if price is not None else None,'rating':(rating_record or {}).get('public_value'),
              'body_sha256':checksum(text(body)),'images':[{'src':img.get('src'),'alt':img.get('alt')} for img in article.select('.product-info-layout img')]}
    expected['section_headings'] = re.findall(r'^## (.+)$', entry.get('content_markdown', ''), re.M) or LEGACY_HEADINGS
    checks=inspect_html(html,expected)
    if not all(checks.values()):raise ValueError('배포 전 정적 HTML 검사 실패: '+', '.join(k for k,v in checks.items() if not v))
    return expected

def inspect_html(html,expected):
    allowed_url(expected['url'])
    soup=BeautifulSoup(html,'html.parser');article=body_of(soup)
    body=article.select_one('.article-body') if article else None
    canonical=soup.select('link[rel~=canonical]');description=soup.select_one('meta[name=description]')
    robots=','.join(x.get('content','').lower() for x in soup.select('meta[name=robots],meta[name=googlebot]'))
    checks={'article_present':article is not None,'product_title':bool(article and text(article.select_one('h1'))==expected['title']),
            'page_title':bool(soup.title and text(soup.title).startswith(expected['title'])),
            'description':bool(description and description.get('content')==expected['description']),
            'canonical':len(canonical)==1 and canonical[0].get('href')==expected['url'],
            'index_allowed':not re.search(r'\b(?:noindex|none)\b',robots),
            'section_order':bool(body and [text(h) for h in body.select('h2')]==expected.get('section_headings', LEGACY_HEADINGS)),
            'body_matches_build':bool(body and checksum(text(body))==expected['body_sha256'])}
    def table_value(label):
        result=[]
        for tr in body.select('tr') if body else []:
            cells=tr.find_all(['td','th'],recursive=False)
            if len(cells)>=2 and text(cells[0])==label:result.append(re.sub(r'\s+','',text(cells[1])))
        return result
    for field,label in [('price','가격'),('rating','평점')]:
        if expected.get(field) is not None:checks[field]=table_value(label)==[re.sub(r'\s+','',expected[field])]
    links=article.select('a.affiliate-button') if article else []
    if expected.get('affiliate_url'):
        checks['user_affiliate_url']=len(links)==1 and links[0].get('href')==expected['affiliate_url']
        checks['affiliate_attributes']=len(links)==1 and {'sponsored','nofollow'}<=set(links[0].get('rel',[])) and links[0].get('target')=='_blank'
    if expected.get('section_headings') == HEADINGS:
        decision=body.select_one('.purchase-decision') if body else None
        details=body.select('.readability-detail') if body else []
        cta=links[0] if len(links)==1 else None
        detail_heading=body.select_one('#article-details') if body else None
        nodes=list(body.descendants) if body else []
        checks['purchase_decision_visible']=bool(decision and not decision.find_parent('details') and [text(h) for h in decision.select('h3')]==['이런 분께 적합','이런 분은 재고려'])
        checks['details_closed']=bool(details and all(not d.has_attr('open') and d.select_one('summary h3') and d.select_one('.readability-detail-body') for d in details))
        checks['purchase_provider_label']=bool(cta and ' '.join(cta.get_text().split()) == ('네이버에서 상품 보기' if expected.get('affiliate_provider') == 'naver_shopping_connect' else '쿠팡에서 상품 보기'))
        checks['purchase_before_details']=bool(decision and cta and detail_heading and nodes.index(decision)<nodes.index(cta)<nodes.index(detail_heading))
    if expected.get('affiliate_provider') == 'naver_shopping_connect':
        checks['naver_disclosure'] = bool(article and NAVER_NOTICE in text(article.select_one('.affiliate-notice')))
        # React SSR comments split adjacent text nodes without a visible space.
        # Preserve real label whitespace; do not invent separators at comments.
        checks['naver_button_label'] = len(links) == 1 and ' '.join(links[0].get_text().split()) == '네이버에서 상품 보기'
    frames=soup.select('main#article iframe[title="쿠팡파트너스 다이나믹 배너"]')
    banner_ok=False;notice_ok=False
    if len(frames)==1:
        banner=BeautifulSoup(frames[0].get('srcdoc',''),'html.parser')
        code=' '.join(script.get_text() for script in banner.select('script:not([src])'))
        banner_ok=bool(banner.select_one('script[src="https://ads-partners.coupang.com/g.js"]') and 'new PartnersCoupang.G' in code and re.search(r'["\']?id["\']?\s*:\s*1039359\b',code) and re.search(r'["\']?template["\']?\s*:\s*["\']carousel["\']',code) and re.search(r'["\']?trackingCode["\']?\s*:\s*["\']AF5829598["\']',code))
        section=frames[0].find_parent('section');notice_ok=NOTICE in text(section)
    checks.update(banner_configuration=banner_ok,affiliate_disclosure=notice_ok)
    checks['image_references']=bool(article is not None and [{'src':img.get('src'),'alt':img.get('alt')} for img in article.select('.product-info-layout img')]==expected.get('images',[]))
    return checks

def fetch(url):
    allowed_url(url)
    request=Request(url,headers={'User-Agent':'BlogPublicationVerifier/1.0','Accept':'text/html','Cache-Control':'no-cache'})
    with build_opener(NoRedirect()).open(request,timeout=10) as response:
        raw=response.read(4_000_001)
        if len(raw)>4_000_000:raise ValueError('공개 HTML 크기 제한 초과')
        if response.geturl()!=url:raise ValueError('다른 주소로 이동한 응답은 허용하지 않습니다.')
        return response.status,dict(response.headers.items()),raw.decode('utf-8')

def verify(expected,fetcher=None,sleeper=None):
    fetcher=fetcher or fetch;sleeper=sleeper or time.sleep
    allowed_url(expected['url']);attempts=[]
    for attempt in range(1,4):
        result={'attempt':attempt,'checks':{}}
        stop=False
        try:
            status,headers,html=fetcher(expected['url']);headers={k.lower():v for k,v in headers.items()}
            result['http_status']=status
            checks={'http_200':status==200,'html_response':'text/html' in headers.get('content-type','').lower(),
                    'header_index_allowed':not re.search(r'\b(?:noindex|none)\b',headers.get('x-robots-tag','').lower())}
            checks.update(inspect_html(html,expected));result['checks']=checks
            if status in (403,429):stop=True
            if all(checks.values()):
                attempts.append(result);return {'status':'passed','url':expected['url'],'attempts':attempts,'limitations':LIMITATIONS}
            result['error']='확인 실패: '+', '.join(k for k,v in checks.items() if not v)
        except HTTPError as exc:
            result.update(http_status=exc.code,error='HTTP '+str(exc.code));stop=exc.code not in (404,500,502,503,504)
        except Exception as exc:result['error']=str(exc)
        attempts.append(result)
        if stop:break
        if attempt<3:sleeper(2)
    return {'status':'failed','url':expected['url'],'attempts':attempts,'limitations':LIMITATIONS}
