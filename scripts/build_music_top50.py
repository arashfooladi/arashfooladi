"""Build the static personal soundtrack library. Run refresh_seo.py after this."""
from html import escape
from pathlib import Path
from string import Template
import json
import re

from music_editorial import EXTERNAL, NOTES, PICKS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'scripts/data/khinsider-ost-albums.json'
LIBRARY = DATA.with_name('music-library.json')
ORIGINALS = DATA.with_name('music-originals.json')
INDEX = ROOT / 'list/music.html'
TEMPLATES = ROOT / 'scripts/templates'
PLAYER = (TEMPLATES / 'music-player.html.in').read_text()
DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
KINDS = {'Soundtrack': 'موسیقی متن', 'Gamerip': 'گیم‌ریپ', 'Compilation': 'مجموعه'}
BASE = 'https://arashfooladi.ir'
INDEX_URL = '/list/music.html'
PICKS_URL = '/list/music/picks.html'


def fa_number(value):
    return str(value).translate(DIGITS)


def esc(value):
    return escape(str(value), quote=True)


def album_slug(album, used):
    # Existing album URLs must survive spelling corrections and reordering.
    slug = album.get('slug') or Path(album.get('cover', '')).stem
    if not slug or slug.startswith('top-'):
        title = re.sub(r'[^a-z0-9]+', '-', album['album'].casefold()).strip('-') or 'album'
        base = slug = f"ost-{album['rank']:02d}-{title}"
        suffix = 2
        while slug in used:
            slug = f'{base}-{suffix}'
            suffix += 1
    if slug in used or not re.fullmatch('[a-z0-9-]+', slug):
        raise ValueError(f'Invalid or duplicate slug: {slug}')
    used.add(slug)
    return slug


def sort_key(album):
    return album['rank'], album['year'], album['album'].casefold()


def load_catalog():
    used = set()
    albums = {}
    for a in json.loads(ORIGINALS.read_text()) + json.loads(DATA.read_text())['albums']:
        slug = album_slug(a, used)
        cover = ROOT / a['cover'].lstrip('/')
        if not cover.is_file() or not cover.resolve().is_relative_to(ROOT / 'list/images/music'):
            raise ValueError(f'Invalid cover: {cover}')
        if not a.get('playlist') or len(a['playlist']) != a['tracks']:
            raise ValueError(f'Incomplete track list for {slug}')
        albums[slug] = a
    library = json.loads(LIBRARY.read_text())
    assigned = set()
    for category, shelf in library.items():
        if not re.fullmatch('[a-z][a-z0-9-]*', category) or not shelf['games']:
            raise ValueError(f'Invalid category: {category}')
        for game in shelf['games']:
            if not game['albums'] or len(set(game['albums'].values())) != len(game['albums']):
                raise ValueError(f'Missing or ambiguous editions for {game["name"]}')
            for slug in game['albums']:
                if slug not in albums or slug in assigned:
                    raise ValueError(f'Unknown or repeated edition: {slug}')
                assigned.add(slug)
    if used != assigned:
        raise ValueError(f'Assign these albums in {LIBRARY.name}: {sorted(used-assigned)}')
    existing = {p.parent.name for p in (ROOT/'list/music').glob('*/index.html')}
    if existing - used:
        raise ValueError(f'Unlisted album URLs, refusing to remove them: {sorted(existing-used)}')
    return albums, library


def route(slug):
    return f'/list/music/{slug}/'


def document(url, title, description, body):
    current = 'page' if url == INDEX_URL else 'location'
    return f'''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{BASE}{url}">
<link rel="stylesheet" href="/assets/css/fonts.css">
<link rel="stylesheet" href="/assets/css/list.css?v=20261128">
<link rel="stylesheet" href="/assets/css/music.css?v=20261221">
</head>
<body>
<main id="top">
<nav lang="en" dir="ltr" aria-label="List categories">
  <a class="home" href="/list/">Arash’s List</a>
  <a href="/list/music.html" aria-current="{current}">music</a>
  <a href="/list/games.html">games</a>
  <a href="/list/pictures.html">pictures</a>
</nav>
{body.strip()}
</main>
</body>
</html>
'''


def release_name(game, slug):
    """Keep the game visible even when a release is listed by edition only."""
    name, edition = game['name'], game['albums'][slug]
    if name.endswith(' ' + edition):
        return name
    if edition.startswith(name):
        return edition
    if ': ' in name and edition.startswith(name.split(': ')[1]):
        return name.split(': ')[0] + ': ' + edition
    if ' ' in name and edition.startswith(name.split()[-1] + ' '):
        return name.rsplit(' ', 1)[0] + ' ' + edition
    return f'{name} — {edition}'


def album_row(slug, album, game, category, label):
    name = release_name(game, slug)
    search = ' '.join([game['fa'], album['persian'], *game.get('aliases', []),
                       album['album'], album['composer'], album['kind'], label,
                       KINDS.get(album['kind'], '')])
    return f'''<li data-search="{esc(search)}" data-category="{category}">
  <a href="{route(slug)}"><img src="{esc(album['cover'])}" loading="lazy" alt="" width="44" height="44">
    <span class="release">{esc(name)}</span>
    <span>{album['year']}</span><span>{album['tracks']}</span></a>
</li>'''


def build_index(albums, library):
    total = fa_number(len(albums))
    title = 'پخش آنلاین و دانلود موسیقی متن بازی‌ها | آرش فولادی'
    description = (f'آرشیو شخصی آرش فولادی با {total} آلبوم موسیقی بازی‌ها، از دورف فورترس تا ماینکرفت. '
                   'جست‌وجوی آهنگ و آهنگساز، پخش آنلاین و لینک دانلود ترک‌ها از KHInsider.')
    rows = []
    categories = []
    for key, shelf in library.items():
        categories.append(f'<option value="{key}">{esc(shelf["label"])}</option>')
        for game in shelf['games']:
            for slug in game['albums']:
                rows.append((release_name(game, slug).casefold(),
                             album_row(slug, albums[slug], game, key, shelf['label'])))
    initials = sorted({name[0].upper() for name, _ in rows})
    letters = [f'<button type="button" data-letter="{esc(c)}" aria-pressed="false">{esc(c)}</button>'
               for c in initials]
    body = Template((TEMPLATES / 'music-index.html.in').read_text()).substitute(
        total=total, picks_url=PICKS_URL, categories='\n'.join(categories),
        letters='\n'.join(letters), rows='\n'.join(row for _, row in sorted(rows)))
    return document(INDEX_URL, title, description, body)


def build_picks(albums):
    items = []
    for slug, name in PICKS:
        if slug in EXTERNAL:
            _, href = EXTERNAL[slug]
            cover, credit, info = f'/list/images/music/{slug}.jpg', 'KHInsider ↗', ''
        else:
            album = albums[slug]
            href, cover, credit = route(slug), album['cover'], album['composer']
            name = album['album']
            info = f'{album["year"]} · {album["tracks"]} tracks'
        items.append(f'''<li><a href="{esc(href)}"><img src="{esc(cover)}" alt="" width="112" height="112">
  <span><strong>{esc(name)}</strong>{esc(credit)}<small>{info}</small></span></a></li>''')
    body = f'''<header class="picks-heading">
  <h1 dir="ltr" lang="en"><span aria-hidden="true">★</span> Arash’s Picks</h1>
  <p>بعضی بازی‌ها را سال‌هاست تمام کرده‌ام، ولی هنوز به موسیقی‌شان گوش می‌دهم.</p>
</header>
<ol class="picks" dir="ltr" lang="en">{"".join(items)}</ol>
<footer><a href="{INDEX_URL}">همهٔ آلبوم‌ها</a></footer>'''
    return document(PICKS_URL, 'Arash’s Picks | موسیقی‌های محبوب آرش فولادی',
                    'موسیقی بازی‌هایی که هنوز گوش می‌دهم، از دورف فورترس تا گریس. هر آلبوم را برای پخش و دیدن فهرست قطعه‌ها باز کنید.', body)


def track_list(album):
    rows = []
    for i, (name, duration, stream) in enumerate(album['playlist'], 1):
        rows.append(f'<li id="track-{i}"><a href="{esc(album["url"])}" data-stream="{esc(stream)}">'
                    f'<span class="number">{i:02}</span><span class="song">{esc(name)}</span>'
                    f'<span class="time">{esc(duration)}</span></a></li>')
    count = fa_number(len(rows))
    tracks = '\n'.join(rows)
    return f'''<section class="tracklist">
<div class="heading"><h2>پخش آنلاین ترک‌ها <span id="track-count" aria-live="polite">({count})</span></h2>
<input hidden type="search" id="track-search" dir="auto" aria-label="جست‌وجوی نام یا شمارهٔ ترک" placeholder="نام یا شمارهٔ ترک"></div>
{PLAYER}<p id="no-tracks" hidden>ترکی با این نام یا شماره پیدا نشد.</p>
<ol class="tracks" lang="en" dir="ltr">
{tracks}
</ol>
</section>
<script defer src="/assets/js/music.js?v=20261220"></script>'''


def duration_seconds(duration):
    seconds = 0
    for field in duration.split(':'):
        seconds = seconds * 60 + int(field)
    return seconds


def build_page(album, slug, game=None):
    name, fa = album['album'], album['persian']
    edition = game['albums'][slug] if game else name
    count, year = fa_number(album['tracks']), fa_number(album['year'])
    cover = esc(album['cover'])
    # Distinguish editions without losing the bilingual game name or changing URLs.
    label = name if len(name) <= 48 or not game else f'{game["name"]} · {edition}'
    if game and len(game['albums']) > 1 and name == game['name'] and edition != name:
        label += ' · ' + edition
    title = f'{label} | پخش و دانلود موسیقی {fa}'
    if album.get('apple'):
        title = f'پخش و دانلود آلبوم موسیقی {fa} ({name}) | آرش فولادی'
    desc = album.get('description') or (
        f'پخش آنلاین {count} ترک از آلبوم {name} برای بازی {fa}، نسخهٔ {year}. '
        'فهرست آهنگ‌ها، زمان هر قطعه و لینک دانلود از KHInsider.')
    if slug == 'ost-05-pro-evolution-soccer-2013-3d':
        desc = f'پخش آنلاین و دانلود موسیقی PES 2013 نسخهٔ نینتندو 3DS از KHInsider. این گیم‌ریپ {count} ترک دارد و با نسخهٔ کامپیوتر متفاوت است.'
    back = f'<a class="back" href="{INDEX_URL}">موسیقی بازی‌ها</a>'
    source = f'<a href="{esc(album["url"])}" target="_blank" rel="noopener noreferrer">دانلود ترک‌ها از <bdi lang="en">KHInsider</bdi></a>'
    if album.get('apple'):
        source += f' · <a href="{esc(album["apple"])}" lang="en" dir="ltr">Apple Music</a>'
    note = NOTES.get(slug) or album.get('note')
    note_markup = f'<p class="note">{esc(note)}</p>' if note else ''
    release = release_name(game, slug) if game else name
    track_label = KINDS.get(album['kind'], 'آلبوم')
    seconds = sum(duration_seconds(d) for _, d, _ in album['playlist'])
    length = f'{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}'
    body = f'''<header class="album" data-album="{esc(name)}" data-cover="{cover}" data-track-count="{album['tracks']}">
  <img src="{cover}" alt="جلد آلبوم {esc(name)}" width="600" height="600">
  <div>
    <div class="trail">{back}</div>
    <h1 dir="ltr" lang="en">{esc(release)}</h1>
    <p class="credit" lang="en" dir="ltr"><span class="artist">{esc(album["composer"])}</span> · {album["year"]}</p>
    <p class="facts">{esc(fa)} · {track_label} · {count} ترک · <bdi dir="ltr">{length}</bdi></p>
    {note_markup}
    <p class="sources">{source}</p>
  </div>
</header>
{track_list(album)}
<footer><a href="{INDEX_URL}">همهٔ آلبوم‌های موسیقی بازی‌ها</a></footer>'''
    return document(route(slug), title, desc, body)


def main():
    albums, library = load_catalog()
    pages = {INDEX: build_index(albums, library),
             ROOT / PICKS_URL.lstrip('/'): build_picks(albums)}
    search = {}
    for shelf in library.values():
        for game in shelf['games']:
            for slug in game['albums']:
                album = albums[slug]
                path = ROOT / 'list/music' / slug / 'index.html'
                pages[path] = build_page(album, slug, game)
                search[slug] = [row[0] for row in album['playlist']]
    pages[ROOT / 'assets/data/music-tracks.json'] = json.dumps(search, ensure_ascii=False, separators=(',', ':')) + '\n'
    for path, content in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    print(f'Built {len(library)} categories, {len(albums)} albums and {sum(map(len, search.values()))} tracks.')


if __name__ == '__main__':
    main()
