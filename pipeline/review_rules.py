"""Rule baselines kept from the earlier project: keyword themes and VADER tone. Used only as comparison methods."""
import re

THEMES = {
    'H': ('보습·수분', r'보습|촉촉|속건조|hydrat|moisturi'),
    'G': ('광택', r'광택|윤기|glow|dewy'),
    'M': ('메이크업', r'메이크업|화장|퍼프|쿠션|make.?up|foundation'),
    'P': ('휴대·용량', r'휴대|용량|크기|여행|travel|portable|size'),
    'R': ('반복 사용·구매 언급', r'재구매|재주문|반복|덧뿌|다시 구매|네 번째 구매|repurchas|buy again'),
    'Q': ('분사·용기', r'분사|노즐|용기|펌프|누수|nozzle|pump|spray|leak'),
    'L': ('제형·마무리', r'가볍|가벼|끈적|흡수|잔여|유분|제형|무겁|lightweight|sticky|absorb|texture'),
    'V': ('기대·가격·지속감', r'가격|가성비|효과|기대|지속|소진|빨리 마|cost|price|expensive|lasts'),
    'I': ('자극 경험 언급', r'따갑|트러블|가렵|부었다|자극|irritat|sting|breakout'),
    'D': ('물류·포장', r'배송|파손|사은품이 도착|delivery|shipping|damaged'),
    'N': ('리뉴얼', r'리뉴얼|성분 변경|reformulat|new formula'),
}
POS = re.compile(r'만족|좋|촉촉|부드|빠른 흡수|고르게|재구매|흡수가 빠|love|soothing|not sticky|hydrating|works well', re.I)
NEG = re.compile(r'따갑|트러블이 났|트러블을 겪|막힐|뻑뻑|어려|부족|아쉬|불편|들뜸|밀림|부었다|거칠|부담|sticky|irritat|disappoint|leak|broken', re.I)
CLAUSE = re.compile(r'[.!?;]+|\b(?:but|however|although|though)\b', re.I)


def classify(text):
    topics = [k for k, (_, rx) in THEMES.items() if re.search(rx, text, re.I)]
    pos = bool(POS.search(text)); neg = bool(NEG.search(re.sub(r'not sticky', '', text, flags=re.I)))
    return topics, ('복합' if pos and neg else '긍정' if pos else '부정' if neg else
                    '중립' if re.search(r'보통|평범|무난|average|neutral', text, re.I) else '판단보류')


_vader = None
def vader_tone(body):
    """Fixed VADER thresholds, with contrastive clause polarity for mixed judgments."""
    global _vader
    if _vader is None:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        _vader = SentimentIntensityAnalyzer()
    scores = [_vader.polarity_scores(c)['compound'] for c in CLAUSE.split(body) if c.strip()]
    if any(x >= .35 for x in scores) and any(x <= -.35 for x in scores):
        return '복합'
    score = _vader.polarity_scores(body)['compound']
    return '긍정' if score >= .05 else '부정' if score <= -.05 else '중립'


# Baseline for the review agent's topic list: one keyword pattern per topic.
TOPIC_RULES = {
    'hydration': r'hydrat|moistur|\bdry\b|dryness|dehydrat|plump|보습|촉촉|건조|수분',
    'texture': r'textur|lightweight|\bheavy\b|greasy|\boily (feel|finish|residue)|sticky|tacky|absorb|sinks? in|\bthick\b|\bthin\b|consisten|residue|pill(s|ing)?\b|finish|제형|흡수|끈적|가볍|무겁|유분',
    'irritation': r'irritat|\bsting|\bburn|redness|\brash|break ?out|broke (me )?out|purg|\bitch|react(ion|ed)|자극|따갑|트러블|가렵|붉',
    'efficacy': r'\bwork(s|ed|ing)?\b|result|difference|brighten|fade|dark (spot|circle)|wrinkle|fine line|\bacne\b|pimple|blemish|clear(ed|er|s)? (up|my)|pores?\b|effective|효과|미백|주름|모공|여드름',
    'scent': r'smell|scent|fragran|odou?r|perfume|\b향',
    'packaging': r'packag|bottle|\bpump|dropper|\bjar\b|\btube\b|\bcap\b|\blid\b|container|applicator|용기|펌프|스포이드',
    'value': r'price|expensive|pricey|cheap|worth|money|\bvalue\b|\bcost|\bsize\b|lasts? (a )?(long|forever)|가격|가성비|용량',
    'repurchase': r'repurchas|buy (it |this )?again|re-?buy|another bottle|holy grail|\bstaple\b|keep using|years|재구매|재주문',
    'skin_fit': r'(oily|dry|combination|combo|sensitive|acne.prone|mature|normal) skin|skin type|지성|건성|복합성|민감성',
    'makeup': r'make ?up|foundation|concealer|under (my )?make|화장|메이크업|파운데이션',
    'delivery': r'\bship|deliver|arrived|damaged|\bleak|배송|파손',
}


def clauses(text):
    return [c for c in re.split(r'(?<=[.!?;])\s+|\n+|\s+(?=\b(?:but|however|although|though)\b)', text, flags=re.I) if c.strip()]
