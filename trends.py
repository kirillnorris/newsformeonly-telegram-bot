"""Public signals and optional official APIs. No estimated platform metrics."""
import os, time, re, json, html, hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from pathlib import Path
import requests, feedparser
ROOT=Path(__file__).parent

def get(url, **kw):
    r=requests.get(url,timeout=18,headers={'User-Agent':'PersonalTrendDigest/2.0'},**kw); r.raise_for_status(); return r

def item(platform, key, title, url, metric=None, unit='', topic=''):
    return dict(platform=platform,key=platform+':'+str(key),title=str(title)[:180],url=url,metric=metric,unit=unit,topic=topic)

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
    return [item('YouTube '+region,v['id'],v['snippet']['title'],'https://www.youtube.com/watch?v='+v['id'],int(v['statistics']['viewCount']) if 'viewCount' in v['statistics'] else None,'просмотры','видео') for v in d['items']]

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
    return [item('СМИ '+region,e.get('id',e.title),e.title,e.link,topic=topic) for e in f.entries[:8]]

def collect(cfg):
    tasks=[('Steam',steam),('Reddit',reddit),('GitHub',github),('Twitch',twitch)]
    for r in cfg['regions']:
        tasks.extend([('Google '+r,lambda r=r:google(r)),('YouTube '+r,lambda r=r:youtube(r))])
        for q,t in [('TikTok viral trend meme' if r!='RU' else 'Тикток вирусный тренд мем','TikTok (СМИ)'),('viral indie game Steam' if r!='RU' else 'популярная инди игра Steam','игры'),('viral meme YouTube Shorts','мемы и Shorts'),('crypto trending token TON','крипто')]:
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
    items=collect(cfg); steam_names([i for i in items if i['platform']=='Steam'],state.setdefault('names',{})); results=analyze(items,state,now)
    alerts=state.setdefault('alerts',{}); daily=state.setdefault('daily',{}); local=datetime.fromtimestamp(now,ZoneInfo(cfg['timezone'])); day=local.date().isoformat()
    if state.get('daily_date')!=day: daily.clear(); state['daily_date']=day
    for i in results:
        if i['key'] not in daily or i['score']>daily[i['key']]['score']: daily[i['key']]=i
    save()
    candidates=[i for i in results if (i['growth'] is not None and i['growth']>=cfg['growth_percent'] and i['metric']>=cfg['min_metric'] or i['new'] and i['score']>=cfg['new_score']) and now-alerts.get(i['key'],0)>86400]
    for i in candidates[:cfg['max_alerts']]:
        send('🔥 <b>Сигнал тренда</b>\n\n'+render(i)); alerts[i['key']]=now; save()
    if local.hour>=cfg['daily_hour'] and state.get('sent_day')!=day and daily:
        top=sorted(daily.values(),key=lambda i:i['score'],reverse=True)[:10]
        # Two short messages; record each part to avoid duplicate on retry.
        parts=state.setdefault('daily_parts',{})
        for n in range(0,len(top),5):
            key=day+':'+str(n)
            if key in parts: continue
            send('📊 <b>Топ трендов дня</b> ('+str(n//5+1)+')\n\n'+'\n\n'.join(f'{j+1}. '+render(i) for j,i in enumerate(top[n:n+5],n))); parts[key]=True; save()
        state['sent_day']=day; state['daily_parts']={}; save()
    state['alerts']={k:v for k,v in alerts.items() if now-v<7*86400}; save()
