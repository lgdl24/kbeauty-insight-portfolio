"""Public sources for market signals: open APIs and brand official stores whose robots.txt and terms allow it."""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

BRANDS = ('Sungboon Editor', 'Anua', 'Medicube', 'Torriden')
# Headline ingredients of Sungboon Editor, the brand this project analyses for Olive International, as English
# Wikipedia articles, and the monitored sungboon.com products that carry them (STORES['sungboon'], 2026-12-10).
TOPICS = {
    'Tomato': '토마토(그린토마토)', 'Peptide': '펩타이드', 'Collagen': '콜라겐',
    'Nicotinamide_mononucleotide': 'NMN', 'Epidermal_growth_factor': 'EGF',
}
TOPIC_PRODUCTS = {
    'Tomato': ['그린토마토 NMN 포어 리프팅 앰플', '그린토마토 NMN 포어 리프팅 크림', '그린토마토 NMN 포어 하이드로 수딩 토너'],
    'Peptide': ['실크 펩타이드 EGF 하트핏 볼륨 리프팅 앰플'],
    'Collagen': ['딥 콜라겐 파워부스팅 마스크', '딥 콜라겐 레티날 파워 부스팅 크림', '딥 콜라겐 베리어 세럼 미스트'],
    'Nicotinamide_mononucleotide': ['그린토마토 NMN 포어 리프팅 앰플', '그린토마토 NMN 포어 리프팅 크림'],
    'Epidermal_growth_factor': ['실크 펩타이드 EGF 하트핏 볼륨 리프팅 앰플'],
}
# Barcodes kept only for the Open Prices coverage check. Korean cosmetics are rarely recorded there.
FOCUS = {
    '8809640738616': ('Anua', 'PDRN Hyaluronic Acid Capsule 100 Serum'),
    '8800289474989': ('Medicube', 'PDRN Pink Peptide Serum'),
    '8809504741653': ('Torriden', 'DIVE-IN Serum'),
}
# Honest client name with a contact page.
UA = os.environ.get('COLLECTOR_USER_AGENT') or 'KBeautyInsightAgent/0.1 (+https://github.com/lgdl24/kbeauty-insight-portfolio)'
WIKI = 'https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/'
BEAUTY = 'https://world.openbeautyfacts.org/cgi/search.pl'
PRICES = 'https://prices.openfoodfacts.org/api/v1/prices'
# Brand official stores whose terms of use (checked 2026-12-09) have no clause against reading public
# product pages, and whose robots.txt allows product pages. Only public price, stock and aggregate
# rating are read. role 'own' is the brand this project monitors for Olive International (Sungboon Editor);
# the others are competitors with products of the same kind.
# Not collected: sungbooneditor.com (Shopify terms section 12(i) forbid spidering, crawling and scraping),
# anua.com and medicube.us (terms forbid bots), Olive Young (robots disallow, terms need consent).
STORES = {
    # Sungboon Editor Korean store (Cafe24). robots.txt allows product pages; terms (checked 2026-12-10) have no
    # clause against reading public pages. Products chosen to match the competitors' kinds plus the collagen mask line.
    'sungboon': dict(platform='cafe24', base='https://sungboon.com', label='성분에디터', role='own', kinds={
        '1772': '세럼·앰플', '1774': '세럼·앰플', '2132': '세럼·앰플', '1895': '세럼·앰플', '1801': '크림', '2134': '크림',
        '1820': '크림', '1773': '토너·미스트', '1833': '토너·미스트', '449': '마스크'}, products={
        '1772': '그린토마토 NMN 포어 리프팅 앰플', '1774': '실크 펩타이드 EGF 하트핏 볼륨 리프팅 앰플',
        '2132': '핑크 PDRN 비타민 글로우 부스팅 앰플', '1895': '레드어성초 바하 리노 트러블 진정 앰플',
        '1801': '그린토마토 NMN 포어 리프팅 크림', '2134': '핑크 PDRN 비타민 글로우 부스팅 크림',
        '1820': '딥 콜라겐 레티날 파워 부스팅 크림', '1773': '그린토마토 NMN 포어 하이드로 수딩 토너',
        '1833': '딥 콜라겐 베리어 세럼 미스트', '449': '딥 콜라겐 파워부스팅 마스크'}),
}
OWN_STORE = 'sungboon'  # the analysed brand's own store
# Milk Touch (same group) was the daily own-store case until 2026-12-10, while no Sungboon Editor store was known.
# Its history stays in state/ and evidence/; it is no longer collected daily.
LEGACY_STORES = {
    'milktouch': dict(platform='cafe24', base='https://milktouch.co.kr', label='밀크터치', role='own', kinds={
        '1331': '세럼·앰플', '1343': '크림', '1357': '크림', '1341': '토너·미스트', '1376': '베이스', '1378': '베이스',
        '1380': '립', '1277': '립'}, products={
        '1331': '화이트 티트리 라하 트러블 릴리프 세럼', '1343': '산삼 골드 PDRN 더블 부스팅 크림',
        '1357': '서양송악 그린 히알루론 올데이 보습 진정 크림', '1341': '산삼 골드 PDRN 듀얼 토너 미스트',
        '1376': '바쿠치올 포어 블러 프라이머', '1378': '글루타치온 오로라 일루미네이팅 프라이머',
        '1380': '실버 베일 티슈 오프 립 타투', '1277': '블랙 필 오프 립 타투'}),
}
STORES.update({
    'anua': dict(platform='cafe24', base='https://anua.kr', label='아누아', role='competitor', kinds={
        '359': '세럼·앰플', '514': '세럼·앰플', '402': '크림', '466': '토너·미스트'}, products={
        '359': 'PDRN 히알루론산 캡슐 100 세럼 30ml', '514': '어성초 트러블 세럼 한정기획',
        '402': 'PDRN 히알루론산 100 수분 크림', '466': 'PDRN 히알루론산 수분 캡슐 미스트 100ml'}),
    'medicube': dict(platform='cafe24', base='https://themedicube.co.kr', label='메디큐브', role='competitor', kinds={
        '1717': '세럼·앰플', '1896': '크림', '1849': '토너·미스트'}, products={
        '1717': 'PDRN 핑크 펩타이드 앰플', '1896': 'PDRN 히알루로닉 수분크림', '1849': 'PDRN 핑크 시카 수딩 토너'}),
    'torriden': dict(platform='godomall', base='https://torriden.com', label='토리든', role='competitor', kinds={
        '2268': '세럼·앰플'}, products={'2268': '다이브인 저분자 히알루론산 세럼 50ml'}),
})


def now():
    return datetime.now(timezone.utc).isoformat()


def fetch(url):
    # Respect throttling. One bounded retry only for transient errors.
    for attempt in range(2):
        try:
            with urlopen(Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=30) as response:
                body = response.read(8 * 1024 * 1024 + 1)
                if len(body) > 8 * 1024 * 1024:
                    raise ValueError('response size exceeds limit')
                return json.loads(body)
        except HTTPError as error:
            if attempt or error.code not in (408, 429, 500, 502, 503, 504):
                raise
            retry = error.headers.get('Retry-After', '5')
            if not retry.isdigit() or int(retry) > 30:
                raise
            time.sleep(max(5, int(retry)))
        except (TimeoutError, OSError):
            if attempt:
                raise
            time.sleep(5)


def match_brand(row, brand):
    return re.search(r'(?<!\w)' + re.escape(brand) + r'(?!\w)',
                     str(row.get('brands', '')) + ' ' + str(row.get('product_name', '')), re.I)


def wiki(topic, start, end):
    url = WIKI + quote(topic) + '/daily/' + start.strftime('%Y%m%d') + '/' + end.strftime('%Y%m%d')
    response = fetch(url)
    rows = []
    for entry in response['items']:
        day = datetime.strptime(entry['timestamp'], '%Y%m%d%H').date()
        if not start <= day <= end or entry['article'] != topic or entry['project'] != 'en.wikipedia':
            raise ValueError('unexpected pageview metadata')
        if type(entry['views']) is not int or entry['views'] < 0:
            raise ValueError('invalid view count')
        rows.append({'topic': topic, 'day': day.isoformat(), 'views': entry['views']})
    if not rows:
        raise ValueError('no dated observations')
    return rows


def catalog(brand, day):
    # Search results are a bounded, community-maintained catalogue, not assortment or sales.
    params = dict(search_terms=brand, search_simple=1, action='process', json=1,
                  page_size=100, fields='code,product_name,brands,quantity,created_t,last_modified_t')
    result = fetch(BEAUTY + '?' + urlencode(params))
    entries = result['products']
    if not isinstance(entries, list) or int(result['count']) > len(entries):
        raise ValueError('catalog coverage truncated')
    rows = []
    for row in entries:
        code, name = str(row.get('code', '')), str(row.get('product_name', '')).strip()
        if not re.fullmatch(r'\d{8,14}', code) or not name or not match_brand(row, brand):
            continue
        rows.append(dict(day=day, brand=brand, code=code, name=name[:250],
                         quantity=str(row.get('quantity') or '')[:60],
                         source_created=row.get('created_t'), source_modified=row.get('last_modified_t')))
    # No match is a coverage finding (status NO_OBSERVATIONS), not a collection failure.
    return rows


def prices(code, start, end):
    # Query by exact barcode; dates checked locally. Keep only licensed factual fields.
    response = fetch(PRICES + '?' + urlencode(dict(product_code=code, size=100, order_by='-date')))
    entries = response['items']
    if int(response['total']) > len(entries):
        raise ValueError('price history truncated; pagination required')
    rows = []
    for row in entries:
        if str(row.get('product_code')) != code:
            raise ValueError('unexpected barcode filter')
        day = datetime.strptime(row['date'], '%Y-%m-%d').date()
        if not start <= day <= end:
            continue
        currency = row['currency']
        if not re.fullmatch('[A-Z]{3}', currency):
            raise ValueError('currency')
        price = float(row['price'])
        regular = float(row['price_without_discount']) if row.get('price_without_discount') is not None else None
        if not 0 <= price < 1e9 or (regular is not None and not price <= regular < 1e9):
            raise ValueError('price range')
        rows.append(dict(id=int(row['id']), day=day.isoformat(), code=code, brand=FOCUS[code][0],
                         currency=currency, price=price, regular=regular, discounted=row.get('price_is_discounted')))
    return rows


class ProductPage(HTMLParser):
    """Observed public Open Beauty Facts product-page tags."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = None
        self.fields = {}
        self.active = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'meta' and values.get('property') == 'og:title':
            self.title = values.get('content')
        if tag == 'h1' and values.get('itemprop') == 'name':
            self.active, self.parts = ('h1','name'), []
        elif tag == 'span' and values.get('id') == 'barcode':
            self.active, self.parts = ('span','code'), []

    def handle_data(self, data):
        if self.active: self.parts.append(data)

    def handle_endtag(self, tag):
        if self.active and self.active[0] == tag:
            self.fields[self.active[1]] = ''.join(self.parts).strip()
            self.active = None


def product_html(code, day):
    url = 'https://world.openbeautyfacts.org/product/' + code
    with urlopen(Request(url, headers={'User-Agent':UA,'Accept':'text/html'}),timeout=35) as response:
        payload=response.read(4*1024*1024+1)
    if len(payload)>4*1024*1024: raise ValueError('HTML size limit')
    parser=ProductPage()
    parser.feed(payload.decode('utf-8'))
    parser.close()
    if parser.fields.get('code') != code or not parser.fields.get('name') or not parser.title:
        raise ValueError('product markup changed or barcode mismatch')
    return [dict(day=day,code=code,brand=FOCUS[code][0],
                 name=parser.fields['name'][:250],title=parser.title[:250],
                 url=url)]



def page(url):
    time.sleep(2)  # one request every 2 seconds at most
    with urlopen(Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'}), timeout=35) as response:
        payload = response.read(4 * 1024 * 1024 + 1)
    if len(payload) > 4 * 1024 * 1024:
        raise ValueError('HTML size limit')
    return payload.decode('utf-8', 'replace')


def cafe24(html, no):
    """Schema.org Product, or ProductGroup for option products, plus og product price tags."""
    node = None
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get('@type') in ('Product', 'ProductGroup'):
            node = data
    if not node:
        raise ValueError('product markup changed')
    variants = node.get('hasVariant') or [node]
    offers = [v.get('offers') for v in variants if isinstance(v.get('offers'), dict)]
    ident = str(node.get('sku') or node.get('productGroupID') or '')
    if not offers or not ident.endswith('_' + no) and not re.search(r'_' + no + r'(?:_|$)', ident):
        raise ValueError('product markup changed or product mismatch')
    if any(o.get('priceCurrency') != 'KRW' or not str(o.get('availability', '')).startswith('https://schema.org/') for o in offers):
        raise ValueError('offer markup changed')
    meta = lambda name: (re.search(r'<meta property="' + re.escape(name) + r'" content="(\d+)"', html) or [None, None])[1]
    regular = int(meta('product:price:amount') or offers[0]['price'])
    sale = int(meta('product:sale_price:amount') or offers[0]['price'])
    rating = next((v['aggregateRating'] for v in variants if v.get('aggregateRating')), node.get('aggregateRating')) or {}
    # Some shops (anua.kr) keep the list price only in the struck-through "custom price" element, not in the meta tags.
    # If that element is absent from the markup, the list price is unknown rather than equal to the sale price.
    custom = re.search(r'id="span_product_price_custom">(.*?)</span>', html, re.S)
    if custom is not None:
        struck = re.search(r'<strike>\s*([\d,]+)\s*원', custom.group(1))
        if struck and int(struck.group(1).replace(',', '')) > regular:
            regular = int(struck.group(1).replace(',', ''))
    # sungboon.com shows the list price only in its product header: <p class="od_custom"><span class="custom" id="price37000">.
    od = re.search(r'<p class="od_custom">\s*<span class="custom" id="price(\d+)">([\d,]+)\s*원', html)
    if od is not None and od.group(1) == od.group(2).replace(',', '') and int(od.group(1)) >= sale:
        regular = max(regular, int(od.group(1)))
    known = custom is not None or od is not None or regular != sale
    return dict(name=str(node.get('name') or '')[:250], price=regular, sale_price=sale, list_price_known=known,
                in_stock=any(str(o['availability']).endswith('InStock') for o in offers),
                rating=float(rating['ratingValue']) if rating.get('ratingValue') is not None else None,
                review_count=int(rating['reviewCount']) if rating.get('reviewCount') is not None else None)


def godomall(html, no):
    """NHN Godomall product page: og:title and the hidden price and stock inputs."""
    field = lambda name: (re.search(r'name="' + name + r'"[^>]*value="([^"]*)"', html) or [None, None])[1]
    title = (re.search(r'<meta property="og:title" content="([^"]+)"', html) or [None, None])[1]
    price, fixed, stock = field('set_goods_price'), field('set_goods_fixedPrice'), field('set_goods_stock')
    if not title or price is None or stock is None or not re.fullmatch(r'\d+(\.\d+)?', price) or no not in html:
        raise ValueError('product markup changed or product mismatch')
    sale = int(float(price)); regular = int(float(fixed)) if fixed and re.fullmatch(r'\d+(\.\d+)?', fixed) else sale
    return dict(name=title[:250], price=max(regular, sale), sale_price=sale, list_price_known=True, in_stock=stock == '∞' or (stock.isdigit() and int(stock) > 0),
                rating=None, review_count=None)


def ownstore(item, day):
    """One public product page of a brand's own store. No review text and no personal data."""
    store, no = item.split(':')
    config = STORES[store]
    url = config['base'] + ('/product/detail.html?product_no=' if config['platform'] == 'cafe24' else '/goods/goods_view.php?goodsNo=') + no
    values = (cafe24 if config['platform'] == 'cafe24' else godomall)(page(url), no)
    if not 0 < values['sale_price'] <= values['price'] < 10 ** 7:
        raise ValueError('price range')
    return [dict(day=day, store=store, product_no=no, kind=config['kinds'][no], url=url, **values)]


def collect(source, start, end, day):
    if source == 'wiki':
        tasks = [(topic, wiki, (topic, start, end)) for topic in TOPICS]
        workers = 3
    elif source == 'catalog':
        tasks = [(brand, catalog, (brand, day)) for brand in BRANDS]
        workers = 2
    elif source == 'product_html':
        tasks = [(code, product_html, (code, day)) for code in FOCUS]
        workers = 2
    elif source == 'prices':
        tasks = [(code, prices, (code, start, end)) for code in FOCUS]
        workers = 1
    elif source == 'ownstore':
        tasks = [(s + ':' + no, ownstore, (s + ':' + no, day)) for s, c in STORES.items() for no in c['products']]
        workers = 1
    else:
        raise ValueError(source)

    def one(task):
        item, operation, args = task
        try:
            rows = operation(*args)
            return dict(item=item, status='OK' if rows else 'NO_OBSERVATIONS', fetched_at=now(), rows=rows)
        except Exception as exc:
            code = getattr(exc, 'code', None)
            return dict(item=item, status='ERROR', fetched_at=now(),
                        error=f'{type(exc).__name__} {code or ""}'.strip(), rows=[])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, tasks))
