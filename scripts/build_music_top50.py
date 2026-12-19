"""Add verified KHInsider editions to the existing music album archive."""

from html import escape
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'scripts/data/khinsider-ost-albums.json'
INDEX = ROOT / 'list/music.html'
DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
KINDS = {
    'Soundtrack': 'موسیقی متن',
    'Gamerip': 'گیم‌ریپ',
    'Compilation': 'گردآوری',
}
EXISTING = [
    {
        'url': '/list/music/half-life/', 'image': '/list/images/music/half-life.webp',
        'title': 'Half-Life', 'game': 'هف‌لایف', 'tracks': 27,
    },
    {
        'url': '/list/music/dwarf-fortress/', 'image': '/list/images/music/dwarf-fortress.webp',
        'title': 'Dwarf Fortress', 'game': 'دورف فورترس', 'tracks': 18,
    },
    {
        'url': '/list/music/balatro/', 'image': '/list/images/music/balatro.webp',
        'title': 'Balatro', 'game': 'بالاترو', 'tracks': 5,
    },
    {
        'url': '/list/music/risk-of-rain-2/', 'image': '/list/images/music/risk-of-rain-2.webp',
        'title': 'Risk of Rain 2', 'game': 'ریسک آو رین ۲', 'tracks': 24,
    },
]


def fa_number(value):
    return str(value).translate(DIGITS)


def esc(value):
    return escape(str(value), quote=True)


def album_slug(album, used):
    title = re.sub(r'[^a-z0-9]+', '-', album['album'].casefold()).strip('-') or 'album'
    slug = f"ost-{album['rank']:02d}-{title}"
    base = slug
    suffix = 2
    while slug in used:
        slug = f'{base}-{suffix}'
        suffix += 1
    used.add(slug)
    return slug


def entry_copy(album):
    facts = []
    if album['year']:
        facts.append(fa_number(album['year']))
    facts.append(f"{fa_number(album['tracks'])} ترک")
    if album['rank'] == 5:
        facts.insert(0, 'نسخهٔ 3DS')
    return ' · '.join(facts)


def sort_key(album):
    return album['rank'], album['year'], album['album'].casefold()


def player(album):
    if not album.get('playlist'):
        return ''
    template = (ROOT / 'list/music/half-life/index.html').read_text()
    controls = template[template.index('<div class="player"'):template.index('<ol class="tracks"')]
    rows = []
    for i, (name, duration, stream) in enumerate(album['playlist'], 1):
        rows.append(f'<li><a href="{esc(album["url"])}" data-stream="{esc(stream)}">'
                    f'<span class="number">{i:02}</span><span class="song">{esc(name)}</span>'
                    f'<span class="time">{esc(duration)}</span></a></li>')
    return (f'<section><h2>پخش آنلاین ترک‌ها <span>({fa_number(len(rows))})</span></h2>'
            + controls + '<ol class="tracks" lang="en" dir="ltr">' + chr(10).join(rows)
            + '</ol></section><script defer src="/assets/js/music.js?v=albums"></script>')


def build_page(album, slug):
    game = esc(album['game'])
    persian = esc(album['persian'])
    title = esc(album['album'])
    kind = KINDS.get(album['kind'], 'آلبوم')
    year = fa_number(album['year']) if album['year'] else 'نامشخص'
    tracks = fa_number(album['tracks'])
    cover = album.get("cover") or f"/list/images/music/top-{album['rank']}.webp"
    canonical = f'https://arashfooladi.ir/list/music/{slug}/'
    action = 'پخش و دانلود' if album.get('playlist') else 'دانلود'
    page_title = f'{album["album"]} | {action} آلبوم {album["persian"]} ({tracks} ترک)'
    if len(page_title) > 85:
        page_title = f'{album["album"]} | {action} آلبوم'
    playback = 'پخش آنلاین و لینک دانلود' if album.get('playlist') else 'لینک دانلود'
    description = (
        f'آلبوم «{album["album"]}» از موسیقی بازی {album["persian"]}؛ '
        f'نسخهٔ {year} با {tracks} ترک. {playback} ترک‌ها از KHInsider.'
    )
    if album['rank'] == 5:
        description = (
            f'نسخهٔ 3DS بازی PES 2013 در KHInsider؛ گیم‌ریپ {year} با {tracks} ترک. '
            f'{playback} ترک‌های نسخهٔ 3DS.'
        )
    note = (
        f'نسخهٔ {year} از {kind} «<bdi lang="en" dir="ltr">{title}</bdi>» '
        f'برای <bdi lang="en" dir="ltr">{game}</bdi>؛ {tracks} ترک.'
    )
    if album['rank'] == 5:
        note = (
            f'این گیم‌ریپ فقط برای نسخهٔ 3DS بازی <bdi lang="en" dir="ltr">{game}</bdi> است؛ '
            'فهرست آن، موسیقی نسخهٔ اصلی PES 2013 را پوشش نمی‌دهد.'
        )
    if album.get('playlist'):
        note = esc(album.get('note') or f"موسیقی بازی {album['persian']}، نسخهٔ {year} با {tracks} ترک.") if album['rank'] != 5 else note
        title_credit = f'{title} · <span class="artist">{esc(album["composer"])}</span> · {album["year"]}'
    else:
        title_credit = f'{title} · {year} · {tracks} tracks'
    return f'''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{canonical}">
<link rel="stylesheet" href="/assets/css/fonts.css">
<link rel="stylesheet" href="/assets/css/list.css?v=20261128">
<link rel="stylesheet" href="/assets/css/music.css?v=20261219">
</head>
<body>
<main>
<nav lang="en" dir="ltr" aria-label="List categories">
  <a class="home" href="/list/">Arash's List</a>
  <a href="/list/music.html" aria-current="location">music</a>
  <a href="/list/games.html">games</a>
  <a href="/list/pictures.html">pictures</a>
</nav>
<header class="album" data-album="{title}" data-cover="{cover}" data-track-count="{album['tracks']}">
  <img src="{cover}" alt="تصویر بازی {persian}" width="600" height="600">
  <div>
    <a class="back" href="/list/music.html">بازگشت به آرشیو موسیقی</a>
    <h1>موسیقی بازی {persian}</h1>
    <p class="credit" lang="en" dir="ltr">{title_credit}</p>
    <p class="note">{note}</p>
    <p class="sources"><a href="{esc(album['url'])}" target="_blank" rel="noopener noreferrer">دانلود ترک‌ها از <bdi lang="en">KHInsider</bdi></a></p>
  </div>
</header>
{player(album)}
<footer><a href="/list/music.html">بازگشت به آرشیو موسیقی</a></footer>
</main>
</body>
</html>
'''


def main():
    albums = json.loads(DATA.read_text(encoding='utf-8'))['albums']
    albums.sort(key=sort_key)
    used = set()
    cards = []
    for entry in EXISTING:
        cards.append(f'''  <li><a href="{entry['url']}"><img src="{entry['image']}" alt="تصویر بازی {esc(entry['game'])}" width="600" height="600">
    <strong dir="ltr" lang="en">{esc(entry['title'])}</strong>
    <span>{esc(entry['game'])}<small>{fa_number(entry['tracks'])} ترک</small></span></a></li>''')

    expected_pages = set()
    for album in albums:
        slug = album_slug(album, used)
        cover = album.get("cover") or f"/list/images/music/top-{album['rank']}.webp"
        if not (ROOT / cover.lstrip('/')).is_file():
            raise FileNotFoundError(f'Missing local cover: {cover}')
        route = f'/list/music/{slug}/'
        expected_pages.add(route)
        cards.append(f'''  <li><a href="{route}"><img src="{cover}" alt="تصویر بازی {esc(album['persian'])}" width="600" height="600" loading="lazy" decoding="async">
    <strong dir="ltr" lang="en">{esc(album['album'])}</strong>
    <span>{esc(album['persian'])}<small>{entry_copy(album)}</small></span></a></li>''')
        page = ROOT / 'list/music' / slug / 'index.html'
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(build_page(album, slug), encoding='utf-8')

    index = INDEX.read_text(encoding='utf-8')
    index = re.sub(r'<title>.*?</title>', '<title>پخش آنلاین و دانلود موسیقی متن بازی‌ها | آرش فولادی</title>', index, count=1)
    index = re.sub(
        r'<meta name="description" content="[^"]*">',
        f'<meta name="description" content="آرشیو {fa_number(len(EXISTING) + len(albums))} آلبوم موسیقی متن بازی‌ها، از هف‌لایف تا ماینکرفت. نام بازی را به فارسی یا انگلیسی جست‌وجو کنید و به پخش آنلاین و لینک دانلود ترک‌ها دسترسی داشته باشید.">',
        index, count=1,
    )
    index = re.sub(
        r'(<header class="heading">\s*<h1>.*?</h1>\s*)<span aria-live="polite">.*?</span>(\s*</header>)',
        rf'\g<1><span aria-live="polite">{fa_number(len(EXISTING) + len(albums))} آلبوم</span>\g<2>',
        index, count=1, flags=re.S,
    )
    grid = '<ul class="albums">\n' + '\n'.join(cards) + '\n</ul>'
    index, count = re.subn(r'<ul class="albums">.*?</ul>', lambda _: grid, index, count=1, flags=re.S)
    if count != 1:
        raise ValueError('Could not locate the existing music album grid')
    INDEX.write_text(index, encoding='utf-8')

    for page in (ROOT / 'list/music').glob('ost-*/index.html'):
        route = '/list/music/' + page.parent.name + '/'
        if route not in expected_pages:
            page.unlink()
            try:
                page.parent.rmdir()
            except OSError:
                pass
    print(f'Added {len(albums)} KHInsider editions to {INDEX.relative_to(ROOT)}; total album cards: {len(EXISTING) + len(albums)}.')


if __name__ == '__main__':
    main()
