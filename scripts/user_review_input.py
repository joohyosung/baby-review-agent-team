"""사용자가 제공한 후기 자료를 실행하지 않고 읽기 전용으로 해석합니다."""
import hashlib
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


def validate_user_reviews(request):
    items = request.get('user_reviews', [])
    if not isinstance(items, list) or len(items) > 20:
        raise ValueError('user_reviews는 최대 20개 자료의 배열이어야 합니다.')
    total = 0
    for item in items:
        if not isinstance(item, dict) or item.get('format') not in ('text', 'html'):
            raise ValueError('사용자 후기 형식은 text 또는 html이어야 합니다.')
        content = item.get('content')
        if not isinstance(content, str) or not content.strip():
            raise ValueError('사용자 후기 본문이 비어 있습니다.')
        size = len(content.encode('utf-8'))
        total += size
        collected_all=request.get('workflow')=='naver_link_v1' and request.get('collected_materials') is True and (request.get('requested_review_limit')=='all' or type(request.get('requested_review_limit')) is int and request['requested_review_limit']>1000)
        if not collected_all and (size > 2_000_000 or total > 5_000_000):
            raise ValueError('사용자 후기 자료의 허용 크기를 초과했습니다.')
        url = item.get('source_url')
        if url is not None:
            if not isinstance(url, str):
                raise ValueError('사용자 후기 출처 주소 형식이 올바르지 않습니다.')
            p = urlsplit(url)
            if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
                raise ValueError('사용자 후기 출처는 HTTP 또는 HTTPS 주소여야 합니다.')
    return items


def prepare_user_reviews(request):
    result = []
    for index, item in enumerate(validate_user_reviews(request)):
        content = item['content']
        records = []
        if item['format'] == 'html':
            soup = BeautifulSoup(content, 'html.parser')
            for node in soup.select('script, style, svg, iframe, img, noscript'):
                node.decompose()
            cards = soup.select('article')
            for card in cards:
                body = card.select_one('span[translate="no"]')
                if not body:
                    body = card.select_one('.sdp-review__article__list__review__content')
                if not body or not body.get_text(strip=True):
                    continue
                variant = card.select_one('div[class*="line-clamp"]')
                identity = card.select_one('[data-review-id]')
                date = card.find(string=lambda t: bool(t and re.fullmatch(r'\d{4}\.\d{2}\.\d{2}', t.strip())))
                records.append({
                    'review_id': identity.get('data-review-id') if identity else None,
                    'published_at': str(date).strip() if date else None,
                    'variant': variant.get_text(' ', strip=True) if variant else None,
                    'content': body.get_text('\n', strip=True),
                })
            if not cards:
                text = soup.get_text('\n', strip=True)
                if text:
                    records.append({'content': text, 'review_id': None, 'published_at': None, 'variant': None})
        else:
            records.append({'content': content.strip(), 'review_id': None, 'published_at': None, 'variant': None})
        if not records:
            raise ValueError('사용자 제공 HTML에서 후기 본문을 찾지 못했습니다.')
        result.append({
            'user_review_index': index,
            'content_sha256': hashlib.sha256(content.encode('utf-8')).hexdigest(),
            'source_url': item.get('source_url'),
            'format': item['format'],
            'records': records,
            'origin': 'user_provided',
            'live_page_verified': False,
        })
    return result


def aggregate_user_review_ratings(request):
    """Aggregate star icons only for cards whose selected item matches the request name."""
    from collections import Counter
    from decimal import Decimal, ROUND_HALF_UP

    name_tokens = set(re.findall(r'[0-9A-Za-z가-힣]+', request.get('product_name', '').casefold().replace('애착젖병', '젖병')))
    if not name_tokens:
        return None
    # An explicitly supplied product-level mean takes precedence over sample cards.
    declared = []
    for index, item in enumerate(validate_user_reviews(request)):
        text = (BeautifulSoup(item['content'], 'html.parser').get_text('\n', strip=True)
                if item['format'] == 'html' else item['content'])
        identity = re.search(r'^상품명\s*:\s*(.+)$', text, re.M)
        if not identity:
            continue
        # Known display-only promotional prefix; retain every model/variant token.
        declared_name = re.sub(r'^\s*\[국민템\]\s*', '', identity.group(1))
        tokens = set(re.findall(r'[0-9A-Za-z가-힣]+', declared_name.casefold().replace('애착젖병', '젖병')))
        if tokens != name_tokens:
            continue
        for match in re.finditer(r'^(표시 비율 기반 추정 평균|평균 평점|평점 평균|플랫폼 공식 전체 평점)\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*5\s*점?\s*$', text, re.M):
            average = Decimal(match.group(2))
            if not 0 <= average <= 5:
                raise ValueError('사용자 자료의 명시 평균은 0~5점이어야 합니다.')
            estimated = '추정' in match.group(1)
            public = f"{average.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}점 / 5점"
            if estimated:
                public += ' (표시 비율 기반 추정)'
            declared.append({
                'method': 'user_provided_declared_average', 'scale': 5,
                'product_name': request['product_name'], 'average': float(average),
                'public_value': public, 'official_platform_rating': False,
                'is_estimate': estimated,
                'sources': [{'user_review_index': index,
                             'content_sha256': hashlib.sha256(item['content'].encode('utf-8')).hexdigest(),
                             'declared_average_text': match.group(0),
                             'source_url': item.get('source_url')}],
                'limitations': ['사용자 자료에 명시된 상품 전체 평균을 우선 사용하며 개별 후기 표본으로 재계산하지 않음.',
                                '플랫폼 공식 숫자 평점으로 검증하지 않음. 원문과 분포·범위·시각은 요청 자료에 보존됨.'] +
                               (['반올림된 표시 비율 기반 추정치로 공식 숫자 평점과 다를 수 있음.'] if estimated else [])})
    if declared:
        if len({(r['average'], r['is_estimate']) for r in declared}) != 1:
            raise ValueError('사용자 자료의 명시 평균들이 충돌합니다.')
        result = declared[0]
        result['sources'] = [source for record in declared for source in record['sources']]
        return result
    values, seen, excluded, excluded_ratings = [], set(), Counter(), Counter()
    source_records = []
    total_rating_cards = 0
    matching_rating_cards = 0
    readable_body_count = 0
    for index, item in enumerate(validate_user_reviews(request)):
        if item.get('format') != 'html':
            continue
        digest = hashlib.sha256(item['content'].encode('utf-8')).hexdigest()
        soup = BeautifulSoup(item['content'], 'html.parser')
        for card_index, card in enumerate(soup.select('article')):
            variant_node = card.select_one('div[class*="line-clamp"]')
            variant = variant_node.get_text(' ', strip=True) if variant_node else ''
            icons = [c for node in card.find_all('i') for c in node.get('class', [])
                     if c in ('twc-bg-full-star', 'twc-bg-half-star', 'twc-bg-empty-star')]
            if len(icons) != 5:
                continue
            total_rating_cards += 1
            variant_tokens = set(re.findall(r'[0-9A-Za-z가-힣]+', variant.casefold()))
            identity = card.select_one('[data-review-id]')
            review_id = identity.get('data-review-id') if identity else None
            score = icons.count('twc-bg-full-star') + 0.5 * icons.count('twc-bg-half-star')
            if not name_tokens.issubset(variant_tokens):
                excluded[variant or '<variant missing>'] += 1
                excluded_ratings[(variant or '<variant missing>', f'{score:g}')] += 1
                continue
            matching_rating_cards += 1
            body = card.select_one('span[translate="no"]') or card.select_one('.sdp-review__article__list__review__content')
            if body and body.get_text(strip=True):
                readable_body_count += 1
            dedupe_key = (index, review_id) if review_id else (index, digest, card_index)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            values.append(score)
            source_records.append({'user_review_index': index, 'content_sha256': digest,
                                   'review_id': review_id, 'variant': variant, 'rating': score})
    if not values:
        if total_rating_cards:
            raise ValueError('별점 카드가 있지만 요청 상품과 일치하는 옵션별 카드가 없어 평점을 안전하게 집계하지 못했습니다.')
        return None
    average = sum(values) / len(values)
    public_value = f"{Decimal(str(average)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}점 / 5점"
    distribution = Counter(f'{value:g}' for value in values)
    return {
        'method': 'user_provided_star_icons',
        'scale': 5,
        'product_name': request['product_name'],
        'total_rating_cards': total_rating_cards,
        'matching_rating_card_count': matching_rating_cards,
        'matching_card_count': len(values),
        'distinct_review_id_count': len({record['review_id'] for record in source_records if record.get('review_id') is not None}),
        'readable_body_count': readable_body_count,
        'rating_distribution': dict(sorted(distribution.items(), key=lambda x: float(x[0]))),
        'average': average,
        'public_value': public_value,
        'sources': source_records,
        'excluded_variant_counts': dict(excluded),
        'excluded_rating_distribution': [
            {'variant': variant, 'rating': rating, 'count': count}
            for (variant, rating), count in sorted(excluded_ratings.items())
        ],
        'limitations': [
            '사용자가 제공한 HTML 카드의 별 아이콘을 집계한 평균이며 원문 사이트의 현재 전체 평점이 아님.',
            '선택상품 텍스트가 요청 상품명 토큰을 모두 포함한 카드만 집계함.',
            '출처 진위·최신성 및 구매·사용 여부는 별도로 검증하지 않음.'
        ]
    }


def validate_provenance(source, request):
    items = validate_user_reviews(request)
    index = source.get('user_review_index')
    if type(index) is not int or not 0 <= index < len(items):
        raise ValueError('사용자 후기의 원본 자료 번호가 일치하지 않습니다.')
    item = items[index]
    digest = hashlib.sha256(item['content'].encode('utf-8')).hexdigest()
    if source.get('content_sha256') != digest:
        raise ValueError('사용자 후기의 원본 내용 해시가 일치하지 않습니다.')
    if source.get('url') != (item.get('source_url') or ''):
        raise ValueError('사용자 후기의 출처 주소가 원본과 다릅니다.')
    if source.get('source_type') != 'user_provided_review' or source.get('live_page_verified') is not False:
        raise ValueError('사용자 제공 후기를 직접 웹 조사한 결과로 표시할 수 없습니다.')
    return ('user_provided', index)
