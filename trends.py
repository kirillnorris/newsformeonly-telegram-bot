"""Public signals and optional official APIs. No estimated platform metrics."""
import calendar
from bs4 import BeautifulSoup
import os, time, re, json, html, hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit
from pathlib import Path
import requests, feedparser
ROOT=Path(__file__).parent

def get(url, **kw):
    r=requests.get(url,timeout=18,headers={'User-Agent':'PersonalTrendDigest/2.0'},**kw); r.raise_for_status(); return r

def item(platform, key, title, url, metric=None, unit='', topic=''):
    return dict(platform=platform,key=platform+':'+str(key),title=str(title)[:180],url=url,metric=metric,unit=unit,topic=topic)

SPORT = re.compile(
    r'\b(?:sports?|football\w*|soccer|basketball|baseball|hockey|tennis|boxing|cricket|rugby|'
    r'golf|volleyball|athletics|athlete\w*|wrestling|olympic\w*|grand prix|formula (?:one|1)|'
    r'nba|wnba|nhl|nfl|mlb|fifa|uefa|ufc|mma|champions league|premier league|world cup|'
    r'футбол\w*|баскетбол\w*|спорт\w*|хокке\w*|теннис\w*|волейбол\w*|бейсбол\w*|'
    r'биатлон\w*|бокс(?:а|е|ом|ёр\w*|ер\w*)?|регби|олимпиад\w*|чемпионат\w* мира|'
    r'лига чемпионов|нба|нхл|рпл|кхл|месси|роналду|messi|ronaldo)\b', re.I)
PLATFORM = re.compile(r'youtube|ютуб|ютьюб|тик[ -]?ток|tik[ -]?tok|#?shorts\b', re.I)
BUZZ = re.compile(r'viral|trend|challenge|meme|million views|популяр|миллион\w* просмотр|вирусн|вируся|тренд|челлендж|мем', re.I)
ACTION = re.compile(
    r'\b(?:повторя\w*|показыва\w*|снима\w*|танцу\w*|пародиру\w*|сравнива\w*|'
    r'разыгрыва\w*|переодева\w*|накладыва\w*|монтиру\w*|изобража\w*|'
    r'синхронизиру\w*|превраща\w*|подставля\w*|пытаю\w*|вставля\w*|'
    r'(?:re)?creat(?:e|es|ing)|show(?:s|ing)?|dance|dancing|lip.sync\w*|'
    r'imitat\w*|pretend\w*|reenact\w*|dress(?:es|ing)? up|film(?:s|ing)?|'
    r'parody|overlay\w*|swap\w*|replac\w*|transform\w*|edit(?:s|ing)?)\b', re.I)

GTA = re.compile(
    r'(?:\b(?:g[\W_]*t[\W_]*a|г[\W_]*т[\W_]*а)(?=\b|\d|[ivx]+\b)|'
    r'grand[\W_]*theft[\W_]*auto|гранд[\W_]*тефт[\W_]*авто|'
    r'\b(?:fivem|gtaonline|gtarp|san andreas|vice city|сан[ -]андреас|вайс[ -]сити)\b)', re.I)

def excluded(text):
    return bool(SPORT.search(text) or GTA.search(text))

MINOR = re.compile(r'покажут что-то|показал\w* (?:один |новый )?скриншот|очередной слух|easter egg|пасхалк|tiny detail|minor detail|мелк\w+ детал|незаметн\w+ детал|фанат\w* (?:обнаруж|замети|наш[её]л)|fan spots|player discovers|опечатк|исправил\w* одну ошибку', re.I)
PREVIEW = re.compile(r'в разработке|разрабатыва|разработчик\w* (?:рассказ|показа)|дневник разработ|тизер|геймплейн\w* (?:трейлер|ролик)|анонсир|представили игру|ожидаем\w* игр|скриншот|анонс\b|выйдет|devlog|in development|upcoming|teaser|first look|announc|will launch|release date|gameplay trailer', re.I)
DEMAND = re.compile(r'\d[\d .,]*(?:k|m|тыс\w*|млн|миллион\w*|million)?\s*(?:wishlists?|списк\w* желаемого|добавлен\w* в желаемое)|most.wishlisted|лидер\w* (?:списка|чарта) желаемого|самых ожидаемых.{0,20}(?:steam|стим)|рекорд\w* (?:демо|фестиваля)', re.I)
PLAYABLE = re.compile(r'уже доступ|вышл[аои]|состоялся релиз|запустил\w*|выпустил\w*|теперь доступ|релиз состоялся|стала бесплатной|out now|available now|has launched|has released|now available', re.I)
IMPACT = re.compile(r'рекорд|миллион|пик\w* онлайн|копий|побил\w*|крупн\w* обновлен|record|concurrent players|copies sold|million views|major update', re.I)
HARM = re.compile(r'уби[тйл]|погиб|смерт|ранен|пострадал|травм|насили|похищен|стрельб|пожар|killed|dead\b|death|injur|murder|shooting|assault|abuse|kidnap', re.I)
SATIRE = re.compile(r'сатир|выдуманн|первоапрельск|satire|fictional story|april fool', re.I)
ODD = re.compile(r'курь[её]з|по ошибке|перепутал|застрял|сам вызвал полицию|неудачн\w* (?:ограб|краж)|пытал\w* ограбить.{0,60} но|оставил\w* паспорт|вернул\w* украденн|вор вернул|наш[её]л.{0,30}через \d+ лет|mistakenly|accidentally|got stuck|wrong house|called police on himself|escaped .{0,30}(?:zoo|farm)', re.I)

def news_rank(title, excerpt, games):
    if MINOR.search(title):
        return None
    text = title + ' ' + excerpt[:500]
    preview = bool(games and PREVIEW.search(title) and not PLAYABLE.search(title))
    if preview and not DEMAND.search(text):
        return None
    return (3 * bool(IMPACT.search(text)) + 2 * bool(PLAYABLE.search(title)) - int(preview), preview)

def allowed_signal(i):
    if excluded(' '.join(str(i.get(k, '')) for k in ('title','description','url','topic'))):
        return False
    if i['platform'] == 'GitHub' or MINOR.search(i['title']):
        return False
    if i['topic'] == 'игры' and PREVIEW.search(i['title']) and not PLAYABLE.search(i['title']):
        return False
    return not (i['platform'] == 'Steam' and i['title'].startswith('Steam App '))

def popular_games():
    data = get('https://store.steampowered.com/api/featuredcategories',
               params={'cc':'us','l':'russian'}).json()
    games = []
    for row in data.get('top_sellers', {}).get('items', [])[:15]:
        if row.get('type') != 0 or excluded(row['name']):
            continue
        game = item('Steam Store', row['id'], row['name'],
                    f"https://store.steampowered.com/app/{row['id']}/", topic='игры')
        game['description'] = 'Игра вошла в подборку лидеров продаж американской витрины Steam.'
        games.append(game)
    return games

def popular_videos():
    # A time-bounded community chart. Score is a Reddit metric, not YouTube views.
    posts = get('https://www.reddit.com/r/videos/top.json',
                params={'t':'day','limit':50}).json()['data']['children']
    results = []
    for post in posts:
        p = post['data']
        url = p.get('url_overridden_by_dest', '')
        if urlsplit(url).hostname not in {'youtu.be','youtube.com','www.youtube.com','m.youtube.com'}:
            continue
        score = p.get('score', 0)
        if p.get('over_18') or score < 100:
            continue
        entry = item('YouTube · Reddit', p['id'], p['title'], url, score, 'баллы Reddit', 'популярные видео')
        entry['description'] = ('За сутки ролик попал в топ сообщества r/videos. '
                                f'Оценка публикации на момент проверки — {score} баллов Reddit.')
        results.append(entry)
    return results

def discussed_videos():
    query = {'tags':'story', 'restrictSearchableAttributes':'url',
             'numericFilters':f'created_at_i>{int(time.time())-3*86400},points>=50',
             'hitsPerPage':30}
    results = []
    for host in ('youtube.com', 'youtu.be'):
        hits = get('https://hn.algolia.com/api/v1/search', params=dict(query, query=host)).json()['hits']
        for post in hits:
            url = post.get('url') or ''
            if urlsplit(url).hostname not in {'youtu.be','youtube.com','www.youtube.com','m.youtube.com'}:
                continue
            if '/watch?' not in url and '/shorts/' not in url and urlsplit(url).hostname != 'youtu.be':
                continue
            entry = item('YouTube · Hacker News', post['objectID'], post['title'], url,
                         post['points'], 'баллы Hacker News', 'популярные видео')
            entry['description'] = (f"Видео обсуждают на Hacker News. За публикацию за последние три дня "
                                    f"поставили {post['points']} баллов; комментариев: {post.get('num_comments') or 0}.")
            results.append(entry)
    return results

def diverse(items, limit):
    groups = {}
    for i in items:
        group = ('игры' if i['topic'] == 'игры' else
                 'видео' if i['topic'] in ('популярные видео','видеотренд') else 'остальное')
        groups.setdefault(group, []).append(i)
    selected = []
    while len(selected) < limit and any(groups.values()):
        for group in ('игры', 'видео', 'остальное'):
            if groups.get(group) and len(selected) < limit:
                selected.append(groups[group].pop(0))
    return selected

def describe_video(title, body, chart_video=False):
    soup = BeautifulSoup(body or '', 'html.parser')
    for el in soup.select('script,style,footer,aside'):
        el.decompose()
    text = ' '.join(soup.stripped_strings)
    context = title + ' ' + text[:1600]
    if excluded(context) or (not chart_video and not (PLATFORM.search(context) and BUZZ.search(context))):
        return ''
    for sentence in re.split(r'(?<=[.!?…])\s+|\n+', text) + [title]:
        sentence = ' '.join(sentence.split())
        if 28 <= len(sentence) <= 360 and ACTION.search(sentence) and not re.search(
                r'https?://|subscribe|подписывай|click here', sentence, re.I):
            return sentence
    return ''

def editorial(feed_url):
    feed = feedparser.parse(get(feed_url).content)
    found = []
    for e in feed.entries[:45]:
        date = e.get('published_parsed') or e.get('updated_parsed')
        if not date or time.time() - calendar.timegm(date) > 7 * 86400:
            continue
        title, url = e.get('title', ''), e.get('link', '')
        if not url.startswith(('https://', 'http://')):
            continue
        body = next((p.value for p in e.get('content', []) if p.get('value')), e.get('summary', ''))
        description = describe_video(title, body)
        if description:
            text = title + ' ' + BeautifulSoup(body, 'html.parser').get_text(' ',strip=True)[:1600]
            platform = 'TikTok' if re.search(r'tik[ -]?tok|тик[ -]?ток', text, re.I) else 'YouTube'
            found.append(dict(item(platform, url, title, url, topic='видеотренд'), description=description))
    return found

def steam():
    data=get('https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/').json()
    ranks=data['response']['ranks'][:40]
    # Steam chart peak is not current online; keep the exact metric label.
    return [item('Steam',r['appid'],f"Steam App {r['appid']}",f"https://store.steampowered.com/app/{r['appid']}/",r.get('peak_in_game'),'пиковый онлайн по Steam Charts','игры') for r in ranks]

def steam_names(items, cache):
    missing=[i for i in items if i['key'] not in cache][:12]
    def lookup(i):
        app=i['key'].split(':')[1]
        try: return i['key'],get('https://store.steampowered.com/api/appdetails',params={'appids':app,'filters':'basic'}).json()[app]['data']['name']
        except Exception: return i['key'],None
    with ThreadPoolExecutor(max_workers=4) as pool:
        for k,v in pool.map(lookup,missing):
            if v: cache[k]=v
    for i in items: i['title']=cache.get(i['key'],i['title'])

def topic_url(region, title):
    params = {'geo': region, 'q': title, 'date': 'now 7-d', 'hl': 'ru'}
    return 'https://trends.google.com/trends/explore?' + urlencode(params)

def google(region):
    f=feedparser.parse(get('https://trends.google.com/trending/rss',params={'geo':region}).content)
    return [item('Google '+region,e.title.casefold(),e.title,topic_url(region, e.title),topic='поиск') for e in f.entries[:25]]

def youtube(region):
    key=os.getenv('YOUTUBE_API_KEY')
    if not key: return []
    d=get('https://www.googleapis.com/youtube/v3/videos',params={'key':key,'part':'snippet,statistics','chart':'mostPopular','regionCode':region,'maxResults':25}).json()
    results = []
    for video in d['items']:
        snippet = video['snippet']
        title = snippet['title']
        desc = snippet.get('description', '')
        if snippet.get('categoryId') == '17' or excluded(title+' '+desc[:1200]):
            continue
        description = describe_video(title, desc, chart_video=True)
        if not description:
            continue
        count = video['statistics'].get('viewCount')
        entry = item('YouTube '+region, video['id'], title,
                     'https://www.youtube.com/watch?v='+video['id'],
                     int(count) if count else None, 'просмотры', 'видеотренд')
        results.append(dict(entry, description=description))
    return results


def twitch():
    cid,secret=os.getenv('TWITCH_CLIENT_ID'),os.getenv('TWITCH_CLIENT_SECRET')
    if not cid or not secret: return []
    r=requests.post('https://id.twitch.tv/oauth2/token',data={'client_id':cid,'client_secret':secret,'grant_type':'client_credentials'},timeout=18); r.raise_for_status()
    headers={'Client-ID':cid,'Authorization':'Bearer '+r.json()['access_token']}
    r=requests.get('https://api.twitch.tv/helix/games/top',headers=headers,params={'first':30},timeout=18); r.raise_for_status()
    return [item('Twitch',v['id'],v['name'],'https://www.twitch.tv/directory/category/'+v['name'].lower().replace(' ','-'),topic='игры') for v in r.json()['data']]

def reddit():
    f=feedparser.parse(get('https://www.reddit.com/r/gaming+Games+OutOfTheLoop+memes/hot/.rss').content)
    return [item('Reddit',e.get('id',e.title),e.title,e.link,topic='обсуждения') for e in f.entries[:25]]

def github():
    from datetime import timedelta, timezone
    date=(datetime.now(timezone.utc)-timedelta(days=7)).date().isoformat()
    d=get('https://api.github.com/search/repositories',params={'q':'created:>='+date,'sort':'stars','order':'desc','per_page':20}).json()
    return [item('GitHub',v['id'],v['full_name'],v['html_url'],v['stargazers_count'],'звёзды','технологии') for v in d['items']]

def media(query, topic, region):
    lang='ru' if region=='RU' else 'en'; ceid=region+':'+lang
    f=feedparser.parse(get('https://news.google.com/rss/search',params={'q':query+' when:1d','hl':lang,'gl':region,'ceid':ceid}).content)
    results = []
    for e in f.entries[:15]:
        if not e.get('title') or not e.get('link'): continue
        entry = item('СМИ '+region, e.get('id', e.link), e.title, e.link, topic=topic)
        if topic in ('TikTok', 'YouTube'):
            desc = describe_video(e.title, e.get('summary', ''))
            if not desc: continue
            entry.update(platform=topic, topic='видеотренд', description=desc, key=topic+':'+e.link)
        results.append(entry)
    return results


def collect(cfg):
    tasks=[('Популярные видео',popular_videos),('Обсуждаемые видео',discussed_videos),('Steam',steam),('Лидеры продаж Steam',popular_games),('Reddit',reddit),('Twitch',twitch)]
    for feed in ('https://www.tubefilter.com/feed/', 'https://lifehacker.ru/feed/', 'https://dtf.ru/rss'):
        tasks.append((feed, lambda feed=feed: editorial(feed)))
    for r in cfg['regions']:
        tasks.append(('YouTube '+r,lambda r=r:youtube(r)))
        queries = [
            ('TikTok (тренд OR челлендж OR повторяют)' if r=='RU' else 'TikTok (viral OR challenge) creators', 'TikTok'),
            ('YouTube Shorts (тренд OR мем OR повторяют)' if r=='RU' else 'YouTube Shorts (trend OR meme OR challenge)', 'YouTube'),
            ('популярная инди игра Steam' if r=='RU' else 'viral indie game Steam', 'игры'),
            ('Steam (рекорд OR онлайн OR демоверсия)' if r=='RU' else 'Steam (breakout OR "concurrent players")', 'игры'),
            ('YouTube (клип OR короткометражка OR анимация) (просмотры OR вирусный)' if r=='RU' else 'YouTube (animation OR "music video" OR short film) viral', 'YouTube'),
            ('TON Telegram', 'крипто')]
        for q,t in queries:
            tasks.append((t+' '+r,lambda q=q,t=t,r=r:media(q,t,r)))
    def safe(task):
        try:
            result=task[1](); print(task[0],len(result)); return result
        except Exception as e: print('Trend source unavailable:',task[0],type(e).__name__); return []
    with ThreadPoolExecutor(max_workers=8) as pool: return [i for batch in pool.map(safe,tasks) for i in batch]

def normalized(s):
    return re.sub(r'[^\w]+',' ',s.casefold()).strip()

def analyze(items,state,now):
    history=state.setdefault('history',{}); results=[]; seen=set()
    for i in items:
        k=i['key']; m=i['metric']
        if k in seen: continue
        seen.add(k)
        h=history.setdefault(k,{'samples':[],'first':now}); samples=h['samples']; old=[s for s in samples if 1200<=now-s[0]<=90000 and s[1] is not None]
        baseline=min(old,key=lambda s:abs(now-s[0]-86400)) if old else None
        growth=None; hours=None
        if m is not None and baseline and baseline[1]>0:
            growth=(m/baseline[1]-1)*100; hours=(now-baseline[0])/3600
        new=not samples
        samples.append([now,m]); h['samples']=[s for s in samples if now-s[0]<=172800][-100:]; h['last']=now
        # Heuristic, not probability. First observation alone is not growth.
        score=35 if new else 15
        if growth is not None and growth>0: score+=min(50,growth/2)
        if m is not None and m>=100: score+=10
        i.update(score=min(100,round(score)),growth=growth,hours=hours,new=new)
        results.append(i)
    # Only exact normalized titles across independent platforms; no invented semantic matches.
    for i in results:
        matches={j['platform'].split()[0] for j in results if normalized(j['title'])==normalized(i['title'])}
        if len(matches)>1: i['score']=min(100,i['score']+15); i['cross']=sorted(matches)
    state['history']={k:v for k,v in history.items() if now-v.get('last',0)<7*86400}
    return sorted(results,key=lambda i:i['score'],reverse=True)

def render(i):
    esc=html.escape
    if i.get('description'):
        title = esc(i['title'])
        description = esc(i['description'])
        label = {'игры':'Популярная игра', 'популярные видео':'Популярное видео'}.get(i['topic'],'Тренд видео')
        heading = esc(i['platform']) + ' · ' + label
        if i['description'] != i['title']:
            heading += ' · ' + title
        return (f'<b>{heading}</b>\n{description}\n'
                f'<a href="{esc(i["url"],quote=True)}">Открыть источник</a>')
    if i['platform'].startswith('Google '):
        region = i['platform'].split()[-1]
        url = html.escape(topic_url(region, i['title']), quote=True)
        country = {'US': 'США', 'RU': 'России'}.get(region, region)
        return (f"<b>{esc(i['title'])}</b>\n"
                f"Запрос попал в список популярных поисковых тем в {esc(country)}.\n"
                f'<a href="{url}">Посмотреть интерес к запросу за неделю</a>')
    lines=[f"<b>{esc(i['platform'])}</b> · <a href=\"{esc(i['url'],quote=True)}\">{esc(i['title'])}</a>",f"Индекс сигнала: {i['score']}/100 (эвристика)"]
    if i['metric'] is not None: lines.append(f"{i['unit']}: {i['metric']:,}")
    if i['growth'] is not None: lines.append(f"Изменение за {i['hours']:.1f} ч: {i['growth']:+.1f}%")
    else: lines.append('Динамика пока не измерена; сигнал подборки')
    if i.get('cross'): lines.append('Совпадение заголовка: '+esc(', '.join(i['cross'])))
    if i['topic']=='TikTok (СМИ)': lines.append('Косвенный сигнал СМИ, не статистика TikTok')
    lines.append('💡 Идея: объяснить, почему '+('эта игра привлекла внимание' if i['topic']=='игры' else 'эта тема обсуждается')+', за 30 секунд.')
    return '\n'.join(lines)

def run(send):
    cfg=json.loads((ROOT/'trends_config.json').read_text()); path=ROOT/'trends_state.json'; state=json.loads(path.read_text()); now=time.time()
    def save():
        tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(state,ensure_ascii=False,separators=(',',':'))); tmp.replace(path)
    items=collect(cfg); steam_names([i for i in items if i['platform']=='Steam'],state.setdefault('names',{})); results=analyze([i for i in items if allowed_signal(i)],state,now)
    alerts=state.setdefault('alerts',{}); daily=state.setdefault('daily',{}); local=datetime.fromtimestamp(now,ZoneInfo(cfg['timezone'])); day=local.date().isoformat()
    if state.get('daily_date')!=day: daily.clear(); state['daily_date']=day
    for key, old in list(daily.items()):
        if not allowed_signal(old) or (old['platform'].startswith(('Google ', 'YouTube ')) or old['topic'] in ('TikTok (СМИ)', 'мемы и Shorts')) and not old.get('description'):
            del daily[key]
    results.sort(key=lambda i: bool(i.get('description')), reverse=True)
    for i in results:
        if i['key'] not in daily or i['score']>daily[i['key']]['score']: daily[i['key']]=i
    save()
    candidates=[i for i in results if (i.get('description') and i['key'] not in alerts or i['growth'] is not None and i['growth']>=cfg['growth_percent'] and i['metric']>=cfg['min_metric'] or i['new'] and i['score']>=cfg['new_score']) and now-alerts.get(i['key'],0)>86400]
    for i in diverse(candidates, cfg['max_alerts']):
        send('🔥 <b>Сигнал тренда</b>\n\n'+render(i)); alerts[i['key']]=now; save()
    if local.hour>=cfg['daily_hour'] and state.get('sent_day')!=day and daily:
        top=diverse(sorted(daily.values(),key=lambda i:(bool(i.get('description')),i['score']),reverse=True), 10)
        # Two short messages; record each part to avoid duplicate on retry.
        parts=state.setdefault('daily_parts',{})
        for n in range(0,len(top),5):
            key=day+':'+str(n)
            if key in parts: continue
            send('📊 <b>Топ трендов дня</b> ('+str(n//5+1)+')\n\n'+'\n\n'.join(f'{j+1}. '+render(i) for j,i in enumerate(top[n:n+5],n))); parts[key]=True; save()
        state['sent_day']=day; state['daily_parts']={}; save()
    if os.getenv('GITHUB_EVENT_NAME') == 'schedule' and not state.get('schedule_confirmed'):
        send('✅ Автоматическая проверка новостей по расписанию завершена.')
        state['schedule_confirmed'] = True
    state['alerts']={k:v for k,v in alerts.items() if now-v<7*86400}; save()
