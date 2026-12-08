"""작성자 선택과 제휴 링크 계약. 네트워크 호출 없음."""
from urllib.parse import urlsplit

NAVER_NOTICE = '이 포스팅은 네이버 쇼핑 커넥트 활동의 일환으로, 판매 발생 시 수수료를 제공받습니다.'


def selected_writer(request):
    writer = request.get('writer', 'rinsbi')
    if writer not in ('rinsbi', 'nasbi'):
        raise ValueError('writer는 rinsbi 또는 nasbi여야 합니다.')
    return writer


def affiliate_provider(request):
    raw = request.get('affiliate_url')
    try:
        p = urlsplit(raw) if isinstance(raw, str) else None
        if (not p or p.scheme != 'https' or p.username or p.password or p.port not in (None, 443)
                or not p.path.strip('/') or any(c.isspace() or ord(c) < 32 for c in raw)):
            raise ValueError()
        provider = {'link.coupang.com':'coupang_partners', 'naver.me':'naver_shopping_connect'}[p.hostname]
    except (ValueError, KeyError):
        raise ValueError('사용자가 발급한 HTTPS link.coupang.com 또는 naver.me 제휴 링크가 필요합니다.') from None
    if request.get('affiliate_provider', provider) != provider:
        raise ValueError('affiliate_provider와 제휴 링크 도메인이 일치하지 않습니다.')
    return provider
