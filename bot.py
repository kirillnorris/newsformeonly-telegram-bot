import os, json, hashlib, html, re, time, calendar
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import requests, feedparser
from bs4 import BeautifulSoup
from trends import excluded, news_rank, HARM, SATIRE, ODD

ROOT = Path(__file__).parent
STATE = ROOT / 'state.json'
TOKEN = os.environ['BOT_TOKEN']
CHAT = os.environ['CHAT_ID']
IMPORTANT = re.compile(r'\b(hack(?:ed)?|exploit|bankruptcy|emergency|outage|rate cut|rate hike|security breach|zero.day|ban(?:ned)?|acquisition)\b|взлом|банкрот|экстренн|ключевую ставку|утечк|запрет|критическ', re.I)

def clean(s):
    return ' '.join(BeautifulSoup(s or '', 'html.parser').get_text(' ', strip=True).split())

TOPICS = {
    'Курьёзы': r'(?!)',
    'Telegram и TON': r'\b(?:telegram|телеграм\w*|ton|toncoin|тонкоин\w*|fragment|tonkeeper)\b',
    'Игры и разработка': r'Steam|игровой релиз|демоверси|видеоигр|онлайн игроков|game launch|early access|инди|indie|визуальн\w* новелл|visual novel|godot|ren.?py|unity|unreal engine|геймдизайн|game design|озвучк|анимаци|сценарн\w* инструмент',
    'Тренды для роликов': r'tiktok|тикток|shorts|reels|мем\w*|\bmemes?\b|коротк\w* видео',
}
PRICE = re.compile(r'прогноз цен|технический анализ|price prediction|price analysis|цена ton|курс ton', re.I)

def topic(title, excerpt, origin):
    if excluded(title + " " + excerpt) or PRICE.search(title):
        return None
    if origin in ('Необычные истории', 'Хроника'):
        text = title + ' ' + excerpt
        if HARM.search(text) or SATIRE.search(text): return None
        if origin == 'Необычные истории' or ODD.search(title + ' ' + excerpt[:250]):
            return 'Курьёзы'
    for sample in (title, excerpt[:350]):
        for name, pattern in TOPICS.items():
            if re.search(pattern, sample, re.I):
                return name
    if origin in ('Игры','Игровые издания'): return 'Игры и разработка'
    return 'Telegram и TON' if origin == 'TON и Telegram' else None

def brief(value, title):
    paragraphs = BeautifulSoup(value or '', 'html.parser').get_text(' ', strip=True)
    sentences = re.split(r'(?<=[.!?…])\s+', ' '.join(paragraphs.split()))
    chosen = []
    for s in sentences:
        if len(s) < 28 or title.casefold().strip('.!?') == s.casefold().strip('.!?'):
            continue
        if re.search(r'читать далее|читать полностью|подписывайтесь|click here|read more', s, re.I):
            continue
        if s in chosen:
            continue
        if not chosen and len(s) > 400:
            return s[:395].rsplit(' ', 1)[0] + '…'
        if len(' '.join(chosen + [s])) > 400:
            break
        chosen.append(s)
        if len(chosen) == 2:
            break
    return ' '.join(chosen)

def story(i):
    title = i['title']
    excerpt = brief(i['body'], title)
    label = 'Из текста публикации'
    if not excerpt:
        excerpt = brief(i['summary'], title)
        label = 'По описанию источника'
    if not excerpt:
        excerpt = 'В ленте есть только заголовок.'
        label = 'Источник'
    return (f'<b>{html.escape(i["category"])}</b> · {html.escape(title[:230])}\n'
            f'{label}: {html.escape(excerpt)}\n'
            f'<a href="{html.escape(i["link"], quote=True)}">Открыть оригинал</a>')

def fetch(task):
    category, url = task
    try:
        r = requests.get(url, timeout=20, headers={'User-Agent':'PersonalNewsDigest/1.0'})
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        if not feed.entries: print('Empty feed:', url)
        out = []
        for e in feed.entries[:65]:
            title, link = clean(e.get('title')), e.get('link','')
            if not title or not link.startswith(('https://','http://')): continue
            stamp = e.get('published_parsed') or e.get('updated_parsed')
            ts = calendar.timegm(stamp) if stamp else 0
            window = 7 if category in ('Хроника', 'Необычные истории') else 3
            if not ts or ts < time.time()-window*86400: continue
            key = hashlib.sha256(re.sub(r'\W+', '', title.casefold()).encode()).hexdigest()
            summary = clean(e.get('summary'))
            body = max((part.get('value', '') for part in e.get('content', [])), key=len, default='')
            chosen = topic(title, summary + " " + clean(body)[:600], category)
            if not chosen or excluded(link + ' ' + clean(body)):
                continue
            rank = news_rank(title, summary + ' ' + clean(body)[:500], chosen=='Игры и разработка')
            if rank is not None:
                out.append(dict(key=key, title=title, link=link, category=chosen, ts=ts,
                                summary=summary, body=body, rank=rank[0], preview=rank[1]))
        return out
    except Exception as exc:
        print('Feed failed:', url, type(exc).__name__)
        return []

def send(message):
    for attempt in range(3):
        try:
            r = requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage',json={'chat_id':CHAT,'text':message,'parse_mode':'HTML','link_preview_options':{'is_disabled':True}},timeout=25)
        except requests.RequestException:
            raise RuntimeError('Telegram connection failed') from None
        if r.status_code == 429:
            time.sleep(min(60,r.json().get('parameters',{}).get('retry_after',5))); continue
        if not r.ok or not r.json().get('ok'): raise RuntimeError(f'Telegram error {r.status_code}')
        time.sleep(1.1); return
    raise RuntimeError('Telegram rate limit')

def save(seen):
    cutoff = time.time()-14*86400
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps({k:v for k,v in seen.items() if v>=cutoff},indent=2),encoding='utf-8'); tmp.replace(STATE)

def main():
    seen = json.loads(STATE.read_text()) if STATE.exists() else {}
    sources = json.loads((ROOT/'sources.json').read_text())
    sources['Русские ленты'] = ['https://dtf.ru/rss', 'https://3dnews.ru/news/rss']
    sources['Игровые издания'] = ['https://stopgame.ru/rss/news.xml','https://gameworldobserver.com/feed']
    sources['Необычные истории'] = ['https://www.npr.org/rss/rss.php?id=1146','https://feeds.skynews.com/feeds/rss/strange.xml']
    odd_query = urlencode({'q':'("курьёз" OR "перепутал" OR "неудачное ограбление" OR "сам вызвал полицию" OR "застрял") when:7d', 'hl':'ru', 'gl':'RU', 'ceid':'RU:ru'})
    sources['Хроника'] = ['https://lenta.ru/rss/news','https://www.m24.ru/rss.xml',
                         'https://news.google.com/rss/search?' + odd_query]
    tasks = [(c,u) for c,urls in sources.items() for u in urls]
    with ThreadPoolExecutor(max_workers=8) as pool: batches = list(pool.map(fetch,tasks))
    items = sorted((i for batch in batches for i in batch),key=lambda i:(i['rank'],i['ts']),reverse=True)
    unique = {}
    for i in items:
        if i['key'] not in seen: unique.setdefault(i['key'],i)
    fresh = list(unique.values())
    preview_key = 'last-game-preview'
    preview = next((i for i in fresh if i['preview']), None) if time.time()-seen.get(preview_key,0)>=86400 else None
    fresh = [i for i in fresh if not i['preview'] or i is preview]
    urgent = [i for i in fresh if not i['preview'] and i['category']!='Курьёзы' and IMPORTANT.search(i['title'])][:5]
    for i in urgent:
        send('⚡ <b>Важная новость</b>\n\n'+story(i))
        seen[i['key']]=time.time(); save(seen)
    rest = [i for i in fresh if i['key'] not in seen]
    # Round-robin categories to avoid one busy feed dominating the digest.
    groups = {c:[i for i in rest if i['category']==c] for c in TOPICS}
    selected=[]
    while any(groups.values()) and len(selected)<18:
        for group in groups.values():
            if group and len(selected)<18: selected.append(group.pop(0))
    for start in range(0,len(selected),2):
        batch=selected[start:start+2]
        send('📰 <b>Сводка новостей</b>\n\n'+'\n\n'.join(story(i) for i in batch))
        for i in batch:
            seen[i['key']]=time.time()
            if i['preview']: seen[preview_key]=time.time()
        save(seen)
    print(f'Fetched {len(items)}; sent {len(urgent)+len(selected)}')

if __name__=='__main__':
    main()
    from trends import run
    run(send)
