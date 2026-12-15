"""Build the Persian game OST index from the checked KHInsider source list."""

import json
from html import escape
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'scripts/data/khinsider-top50.json'
DEST = ROOT / 'list/songs.html'
DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
KINDS = {'Soundtrack': 'موسیقی متن', 'Gamerip': 'گیم‌ریپ', 'Compilation': 'گردآوری'}


def fa_number(value):
    return str(value).translate(DIGITS)


def esc(value):
    return escape(str(value), quote=True)


data = json.loads(DATA.read_text(encoding='utf-8'))['albums']
data.sort(key=lambda album: album['rank'])
groups = []
for rank, entries in groupby(data, key=lambda album: album['rank']):
    albums = list(entries)
    first = albums[0]
    groups.append((rank, first, albums))

rows = []
for rank, game, albums in groups:
    partial = rank == 5
    partial_note = (
        '<p class="ost-partial">فقط نسخهٔ 3DS؛ این فهرست جایگزین موسیقی متن نسخهٔ اصلی PES 2013 نیست.</p>'
        if partial else ''
    )
    links = []
    for album in albums:
        kind = KINDS.get(album['kind'], 'آلبوم')
        edition = ' · '.join(filter(None, [fa_number(album['year']) if album['year'] else '', kind,
                                          f"{fa_number(album['tracks'])} ترک"]))
        links.append(f'''<li class="ost-album">
  <a class="work-entry" href="{esc(album['url'])}" target="_blank" rel="noopener noreferrer"
     data-album-title="{esc(album['album'])}" data-tracks="{album['tracks']}"
     data-kind="{esc(album['kind'])}" data-year="{album['year']}">
    <span class="ost-album-copy">
      <strong class="ost-album-title" lang="en" dir="ltr">{esc(album['album'])}</strong>
      <span class="ost-album-meta">{edition}</span>
    </span>
    <span class="ost-album-action">پخش در KHInsider</span>
  </a>
</li>''')
    rows.append(f'''<li class="ost-game{' ost-game-partial' if partial else ''}">
  <details>
    <summary>
      <span class="ost-rank" aria-label="رتبهٔ {fa_number(rank)}">{fa_number(rank)}</span>
      <span class="ost-game-copy">
        <strong lang="en" dir="ltr">{esc(game['game'])}</strong>
        <span>{esc(game['persian'])} · {fa_number(len(albums))} آلبوم</span>
      </span>
      <span class="ost-expand" aria-hidden="true"></span>
    </summary>
    {partial_note}
    <ul class="ost-albums">\n    {'\n    '.join(links)}\n    </ul>
  </details>
</li>''')

page = f'''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>آرشیو موسیقی بازی‌ها در KHInsider | آرش فولادی</title>
<meta name="description" content="فهرست فارسی موسیقی متن بازی‌های منتخب با پیوند مستقیم به آلبوم‌های قابل پخش در KHInsider؛ شامل ۳۹ بازی و نسخه‌های موجود هر آلبوم.">
<link rel="canonical" href="https://arashfooladi.ir/list/songs.html">
<link rel="stylesheet" href="/assets/css/fonts.css">
<link rel="stylesheet" href="/assets/css/list.css?v=20261128">
<link rel="stylesheet" href="/assets/css/music.css?v=top50">
</head>
<body>
<main class="songs-archive">
<nav lang="en" dir="ltr" aria-label="List categories">
  <a class="home" href="/list/">Arash's List</a>
  <a href="/list/music.html" aria-current="location">music</a>
  <a href="/list/games.html">games</a>
  <a href="/list/pictures.html">pictures</a>
</nav>
<header class="heading">
  <h1>موسیقی متن بازی‌ها</h1>
  <span>{fa_number(len(groups))} بازی · {fa_number(len(data))} آلبوم</span>
</header>
<p class="songs-intro">فهرست بازی‌های منتخب همراه با نسخه‌های موسیقی موجود در KHInsider. برای پخش، آلبوم در صفحهٔ منبع باز می‌شود.</p>
<ol class="ost-list" aria-label="بازی‌ها به ترتیب رتبه در فهرست">
  {'\n  '.join(rows)}
</ol>
<footer><a href="/list/music.html">بازگشت به آرشیو موسیقی</a></footer>
</main>
</body>
</html>
'''
DEST.write_text(page, encoding='utf-8')
print(f'Built {DEST.relative_to(ROOT)} with {len(groups)} games and {len(data)} KHInsider albums.')
