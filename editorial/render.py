"""Render independently sourced editorial input into daily static Pages files."""
import datetime as dt
import json
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

GROUPS = {"politics": "政治", "market": "株式", "monetary": "金融政策", "ai": "AI",
          "domestic": "国内", "local": "地域・三重", "world": "国際", "security": "セキュリティ"}
ORDER = [("politics-market", "政治と株式", ("politics", "market", "monetary")),
         ("ai-news", "AIニュース", ("ai",)), ("domestic", "国内", ("domestic", "security")),
         ("mie", "三重", ("local",)), ("world", "国際", ("world",))]
def esc(text, lo=1, hi=300):
    if not isinstance(text, str) or not lo <= len(text.strip()) <= hi:
        raise ValueError("text length outside editorial bounds")
    return escape(text.strip())
def https(link):
    u = urlsplit(link)
    if (len(link)>1000 or not link.startswith("https://") or not u.hostname or
        u.username or u.password or re.search(r'[\s\\]', link) or
        re.search(r'/api(?:/v[0-9]+)?/webhooks/', u.path, re.I)):
        raise ValueError("unexpected source URL")
    return escape(link)
def youtube(link, kind):
    host = r'https://(?:www\.)?youtube\.com'
    media = r'[A-Za-z0-9_-]{11}'
    watch = r'/watch\?v='+media
    live = r'/live/'+media
    channel_live = r'/(?:@[A-Za-z0-9._-]{1,40}|channel/UC[A-Za-z0-9_-]{22})/live'
    paths = {'video': watch, 'live': '(?:'+'|'.join((watch, live, channel_live))+')'}
    if kind not in paths or not re.fullmatch(host+paths[kind], link):
        raise ValueError("unexpected YouTube URL")
    return https(link)

def read_data(path):
    raw=json.loads(Path(path).read_text(encoding="utf-8"))
    day=dt.date.fromisoformat(raw["date"])
    if str(day)!=raw["date"]:
        raise ValueError("noncanonical date")
    entries=raw["articles"]
    if not isinstance(entries,list) or len(entries)<3:
        raise ValueError("select at least 3 verified stories")
    keys=set()
    for a in entries:
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,40}', a["slug"]) or a["slug"] in keys or a["slug"]=="index":
            raise ValueError("invalid or duplicate article slug")
        keys.add(a["slug"])
        if a["group"] not in GROUPS:
            raise ValueError("unknown topic")
        esc(a["title"], 3, 105);esc(a["deck"], 10, 190);esc(a["stamp"], 3, 115)
        sources=a["sources"]
        if not 1<=len(sources)<=4 or sources[0].get("language")!="ja" or sources[0].get("free") is not True:
            raise ValueError("Japanese no-login first source required")
        for src in sources:
            esc(src["label"], 3, 130);https(src["url"])
        if not 2<=len(a["parts"])<=5:
            raise ValueError("needs multiple article sections")
        for part in a["parts"]:
            esc(part["heading"], 2, 70)
            if not 1<=len(part["paragraphs"])<=3:
                raise ValueError("unexpected paragraph count")
            for p in part["paragraphs"]:
                esc(p, 14, 480)
    videos=raw.get("videos",[])
    if not isinstance(videos,list):
        raise ValueError("videos must be a list")
    for video in videos:
        esc(video["title"],3,105); esc(video["label"],2,55)
        youtube(video["url"],video["kind"])
    return day, entries, videos

def render(source, out, css):
    day, entries, videos=read_data(source)
    date=day.isoformat()
    day_jp=f"{day.year}年{day.month}月{day.day}日"
    weekday="月火水木金土日"[day.weekday()]
    folder=f"editions/{date}/"
    def shell(body, title, back):
        return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex, nofollow, noarchive">
<meta name="referrer" content="no-referrer"><meta name="edition-date" content="{date}"><title>{title}</title><style>{css}</style></head><body>
<header class="mast"><div class="topline"><a class="brand" href="{back}">今日の朝刊</a><time datetime="{date}">{date.replace('-','.')} {weekday}</time></div></header>
<main>{body}<footer>{day_jp}号 · 時刻は日本時間。本文と写真は転載していません。</footer></main></body></html>"""
    def ref(a,prefix):
        return prefix+a["slug"]+".html"
    def category(a):
        return f'<span class="category">{GROUPS[a["group"]]}</span>'
    top=entries[0]
    def front(prefix,home):
        views=[]
        jumps=[]
        for section_id,label,kinds in ORDER:
            filtered=[a for a in entries[1:] if a["group"] in kinds]
            if filtered:
                links=''.join(f'<a class="headline" href="{ref(a,prefix)}">{category(a)}<span class="headline-title">{esc(a["title"])}</span></a>' for a in filtered)
                jumps.append(f'<a href="#{section_id}">{label}</a>')
                views.append(f'<section id="{section_id}" class="topic"><div class="index-heading"><h2>{label}</h2></div><div class="headlines">{links}</div></section>')
        if videos:
            seen=set()
            rows=[]
            for v in videos:
                if v["url"] in seen:
                    continue
                seen.add(v["url"])
                mark="ライブ・配信枠" if v["kind"]=="live" else "動画"
                rows.append(f'<a class="headline" href="{youtube(v["url"],v["kind"])}" rel="noreferrer"><span class="category">{mark}</span><span class="headline-title">{esc(v["title"])}<small class="video-source">{esc(v["label"])} · YouTube ↗</small></span></a>')
            jumps.append('<a href="#news-video">動画で見る</a>')
            views.append('<section id="news-video" class="topic"><div class="index-heading"><h2>動画で見る</h2></div><div class="headlines">'+''.join(rows)+'</div></section>')
        nav='<nav class="jumps" aria-label="記事の目次">'+''.join(jumps)+'</nav>'
        body=f"""<div class="front-heading"><h1>朝の見出し</h1><div>{len(entries)}本<span>{day_jp}号</span></div></div>
{nav}
<section class="feature"><div class="feature-copy"><h2><a href="{ref(top,prefix)}">{esc(top["title"])}</a></h2>
<p>{esc(top["deck"])}</p><a class="read" href="{ref(top,prefix)}">記事を読む</a></div>
<figure class="measure"><figcaption>{category(top)}</figcaption><div class="measure-note">{esc(top["stamp"])}</div></figure></section>
{''.join(views)}"""
        if prefix:
            body+=f'<p class="after"><a href="{folder}index.html">この号の保存用リンク</a></p>'
        return shell(body,f"朝の見出し｜{day_jp}",home)
    def article(a):
        parts=''.join(f'<section class="part"><h2>{esc(part["heading"])}</h2>'+''.join(f'<p>{esc(p,14,480)}</p>' for p in part["paragraphs"])+'</section>' for part in a["parts"])
        links=''.join(f'<li><a href="{https(s["url"])}">{esc(s["label"])}{"（英語）" if s["language"]=="en" else ""}<span aria-hidden="true">↗</span></a></li>' for s in a["sources"])
        page=f"""<article class="story" aria-labelledby="article-title"><a class="back" href="index.html">← 目次に戻る</a>
<div class="story-kicker">{category(a)}</div><h1 class="story-title" id="article-title">{esc(a["title"])}</h1><div class="meta">{esc(a["stamp"])}</div>
<div class="summary">{parts}</div><aside aria-label="出典"><h2>出典</h2><ul>{links}</ul></aside>
<div class="after"><a class="back" href="index.html">← 目次に戻る</a></div></article>"""
        return shell(page,esc(a["title"])+"｜朝の見出し","index.html")
    def put(path,content):
        target=out/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(content,encoding="utf-8")
    for a in entries:
        put(ref(a,folder),article(a))
    put(folder+"index.html",front("","index.html"))
    put("index.html",front(folder,folder+"index.html"))
    print(f"Rendered {len(entries)} isolated articles for {date}")
if __name__=="__main__":
    if len(sys.argv)!=3:
        sys.exit("render.py issue.json output-dir")
    render(sys.argv[1],Path(sys.argv[2]),Path(__file__).with_name("daily.css").read_text(encoding="utf-8"))
