# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4", "requests", "pillow", "markdown-it-py==4.0.0", "playwright"]
# ///
"""uv run scripts/import_music.py --help"""
import argparse
import atexit
import concurrent.futures
import hashlib
from html import unescape
import json
import re
import subprocess
import sys
import threading
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps
from playwright.sync_api import Error as PlaywrightError, sync_playwright

import build_music_top50 as build

ROOT = build.ROOT
CACHE = Path.home() / '.cache/arash-music'
thread_local = threading.local()
_playwright = None
_browser = None
_page = None


def browser_page():
    global _playwright, _browser, _page
    if _page is None:
        _playwright = sync_playwright().start()
        _browser = _playwright.chromium.launch(executable_path='/usr/bin/chromium', headless=True)
        context = _browser.new_context(user_agent=(
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
            'Chrome/133.0.0.0 Safari/537.36'
        ))
        _page = context.new_page()
    return _page


def close_browser():
    global _playwright, _browser, _page
    if _browser:
        _browser.close()
    if _playwright:
        _playwright.stop()
    _playwright = _browser = _page = None


atexit.register(close_browser)


def request_session():
    value = getattr(thread_local, 'session', None)
    if value is None:
        value = requests.Session()
        value.trust_env = False
        thread_local.session = value
    return value


def fetch(url, html=False):
    path = CACHE / (hashlib.sha256(url.encode()).hexdigest() + '.html')
    if html and path.exists():
        return path.read_bytes()
    if html and (urlsplit(url).hostname or '').endswith('khinsider.com'):
        page = browser_page()
        selector = 'a[href*="vgmtreasurechest.com"][href$=".mp3"]' if urlsplit(url).path.endswith('.mp3') else '#songlist tr'
        last_error = None
        for attempt in range(3):
            try:
                response = page.goto(url, wait_until='commit', timeout=45000)
                if response is None or response.status >= 400:
                    raise ValueError(f'KHInsider returned {response.status if response else "no response"}')
                page.wait_for_selector(selector, timeout=30000)
                raw = page.content().encode('utf-8')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                return raw
            except (PlaywrightError, ValueError) as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
        raise ValueError(f'Could not fetch KHInsider page after 3 tries: {url} ({last_error})')
    time.sleep(.45)
    response = request_session().get(url, timeout=(10, 90))
    response.raise_for_status()
    if html and (b'songlist' in response.content or b'vgmtreasurechest.com' in response.content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    return response.content


def verify(url):
    host = urlsplit(url).hostname or ''
    if not (host == 'vgmtreasurechest.com' or host.endswith('.vgmtreasurechest.com')) or not url.startswith('https://'):
        raise ValueError('Unexpected stream host ' + host)
    check_session = request_session()
    last_error = None
    for attempt in range(3):
        try:
            with check_session.get(url, stream=True, headers={'Range': 'bytes=0-4095'},
                                   timeout=(10, 25)) as response:
                response.raise_for_status()
                data = next(response.iter_content(4096), b'')
                if data.startswith(b'ID3') or any(data[i] == 255 and data[i+1] & 224 == 224
                                                   for i in range(len(data)-1)):
                    return
                raise ValueError('No MP3 header ' + url)
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise last_error


def artwork(data, min_size=400):
    image = ImageOps.exif_transpose(Image.open(BytesIO(data)))
    if min(image.size) < min_size or not .55 <= image.width/image.height <= 1.8:
        raise ValueError(f'Need square front artwork, got {image.size}')
    output = BytesIO()
    ImageOps.fit(image.convert('RGB'), (600, 600)).save(output, 'WEBP', quality=89)
    return output.getvalue()


def unpacked_tracks(raw):
    text = raw.decode('utf-8', 'replace') if isinstance(raw, bytes) else raw
    packed = re.search(
        r"eval\(function\(p,a,c,k,e,d\).*?return p\}\('((?:\\.|[^'\\])*)',"
        r"(\d+),(\d+),'((?:\\.|[^'\\])*)'\.split\('\|'\),\d+,\{\}\)\)",
        text, re.S)
    if not packed:
        raise ValueError('KHInsider player data not found in album HTML')
    expression = packed.group(0)[5:-1]
    source = browser_page().evaluate('(expression) => eval("(" + expression + ")")', expression)
    match = re.search(r'\btracks\s*=\s*(\[.*?\])\s*,\s*trackCount\b', source, re.S)
    if not match:
        raise ValueError('Could not decode KHInsider player track list')
    result = json.loads(re.sub(r',\s*([}\]])', r'\1', match.group(1)))
    if not isinstance(result, list) or not result:
        raise ValueError('KHInsider player track list is empty')
    return result


def cover_candidates(doc, url):
    candidates = []
    slug = unquote(urlsplit(url).path.rstrip('/').rsplit('/', 1)[-1]).casefold()
    for image in doc.select('#pageContent img[src*="/soundtracks/"], .albumImage img, .albumImages img'):
        link = image.find_parent('a')
        source = (image.get('src') or '').casefold()
        excluded = re.search('back|disc|banner|tray', source, re.I) or (
            'booklet' in source and 'front' not in source)
        if slug not in source or excluded:
            continue
        targets = []
        original = link.get('href') if link else None
        if original and Path(urlsplit(original).path).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'):
            targets.append(original)
        thumbnail = image.get('src')
        if thumbnail and thumbnail not in targets:
            targets.append(thumbnail)
        preferred = 0 if re.search(r'front|cover|album.?art|artwork', source) else 1
        for target in targets:
            thumb = 1 if '/thumbs/' in urlsplit(target).path.casefold() else 0
            candidates.append(((preferred, thumb), urljoin(url, target)))
    return [src for _, src in sorted(set(candidates))]


def find_cover(doc, url, custom):
    if custom:
        return artwork(custom.read_bytes())
    return download_cover(cover_candidates(doc, url))


def related_cover(album, albums):
    for other in albums:
        if other is album or other.get('game') != album.get('game') or not other.get('cover'):
            continue
        path = ROOT / other['cover'].lstrip('/')
        if path.is_file():
            return path
    return None


def download_cover(candidates, fallback=None):
    last_error = None
    targets = []
    for src in candidates:
        parts = urlsplit(src)
        if parts.hostname in {'jetta.vgmtreasurechest.com', 'lambda.vgmtreasurechest.com'}:
            targets.append(urlunsplit((parts.scheme, 'vgmtreasurechest.com', parts.path,
                                       parts.query, parts.fragment)))
            if not fallback:
                targets.append(src)
        else:
            targets.append(src)
    for src in dict.fromkeys(targets):
        try:
            minimum = 100 if '/thumbs/' in urlsplit(src).path.casefold() else 400
            return artwork(fetch(src), min_size=minimum)
        except (ValueError, OSError, requests.RequestException) as exc:
            last_error = exc
            continue
    if fallback:
        return artwork(fallback.read_bytes())
    raise ValueError(f'No usable front cover. Supply --cover FILE ({last_error})')


def tracks(doc, album, saved):
    rows = []
    for row in doc.select('#songlist tr'):
        links = row.select('a[href*=".mp3"]')
        if not links:
            continue
        name = links[0].get_text(strip=True)
        duration = next((a.get_text(strip=True) for a in links if re.fullmatch(
            r'(?:\d+:)?\d+:\d\d', a.get_text(strip=True))), None)
        if not name or not duration:
            raise ValueError('Missing title or time')
        rows.append((name, duration, urljoin(album['url'], links[0]['href'])))
    if len(rows) != album['tracks']:
        raise ValueError(f"Expected {album['tracks']} tracks, found {len(rows)}")
    try:
        encoded = unpacked_tracks(doc.decode('utf-8', 'replace') if isinstance(doc, bytes) else str(doc))
    except ValueError:
        if not saved:
            raise
        encoded = []
        for i, (name, duration, _) in enumerate(rows, 1):
            raw = (saved / f'{i}.html').read_bytes()
            detail = BeautifulSoup(raw, 'html.parser')
            urls = [tag.get('src') or tag.get('href') for tag in detail.select('audio[src], source[src], a[href]')]
            stream = next((u for u in urls if u and 'vgmtreasurechest.com/' in u
                           and urlsplit(u).path.lower().endswith('.mp3')), None)
            if not stream:
                raise ValueError(f'No MP3 for track {i}')
            encoded.append(dict(name=name, length=duration, file=stream))
    if len(encoded) != len(rows):
        raise ValueError(f'Player has {len(encoded)} tracks but album table has {len(rows)}')
    result = []
    for i, ((name, duration, _), source) in enumerate(zip(rows, encoded), 1):
        if source.get('name') and unescape(source['name']) != name:
            raise ValueError(f'Track {i} title mismatch: {name!r} / {unescape(source["name"])!r}')
        if source.get('length') != duration:
            raise ValueError(f'Track {i} duration mismatch: {duration!r} / {source.get("length")!r}')
        path = source.get('file', '')
        stream = path if path.startswith('https://') else 'https://' + path.lstrip('/')
        if not urlsplit(stream).hostname or not urlsplit(stream).path.lower().endswith('.mp3'):
            raise ValueError(f'No MP3 for track {i}')
        result.append([name, duration, stream])
    if len({r[2] for r in result}) != len(rows):
        raise ValueError('Duplicate streams')
    return result


def main():
    parser = argparse.ArgumentParser(description='Import checked KHInsider albums or repair the current archive')
    parser.add_argument('slug', nargs='?', default='', help='KHInsider URL, last URL component, or all')
    parser.add_argument('--cover', type=Path, help='square front image')
    parser.add_argument('--saved', type=Path, help='directory with album.html and 1.html, 2.html etc.')
    parser.add_argument('--test', action='store_true', help='verify without writing site files')
    parser.add_argument('--force', action='store_true', help='refresh previously imported albums')
    parser.add_argument('--fa', help='Persian name for a new album')
    parser.add_argument('--artist', help='verified musician credit')
    parser.add_argument('--note', help='short Persian album note')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        import test_music
        return test_music.run(sys.modules[__name__])
    if args.slug == 'all' and (args.saved or args.cover):
        parser.error('Use overrides with one album')
    data = json.loads(build.DATA.read_text())
    if args.slug.startswith('https://downloads.khinsider.com/game-soundtracks/album/') and not any(
            a['url'] == args.slug for a in data['albums']):
        if not (args.fa and args.artist and args.note):
            parser.error('New albums need --fa, --artist and --note')
        raw = (args.saved / 'album.html').read_bytes() if args.saved else fetch(args.slug, True)
        doc = BeautifulSoup(raw, 'html.parser')
        info = doc.get_text(' ', strip=True)
        year = re.search(r'Year:\s*(\d{4})', info)
        count = re.search(r'Number of Files:\s*(\d+)', info)
        heading = doc.select_one('#pageContent h2, h2')
        if not (year and count and heading):
            parser.error('Album metadata missing')
        name = heading.get_text(strip=True)
        data['albums'].append(dict(rank=max(a['rank'] for a in data['albums']) + 1,
            game=name, album=name, persian=args.fa, composer=args.artist, note=args.note,
            url=args.slug, year=int(year[1]), tracks=int(count[1]), kind='Soundtrack'))
    matched = False
    changed = []
    failures = 0
    pending = []
    used = set()
    for a in sorted(data['albums'], key=build.sort_key):
        slug = build.album_slug(a, used)
        key = a['url'].split('/')[-1]
        if args.slug not in ('all', key, slug, a['url']):
            continue
        matched = True
        if args.artist:
            a['composer'] = args.artist
        if args.note:
            a['note'] = args.note
        if a.get('playlist') and not args.force:
            if args.test:
                artwork((ROOT / a['cover'][1:]).read_bytes())
                pending.append(dict(album=a, slug=slug, playlist=a['playlist'],
                                    local_cover=True, cover=None, failed=False))
            continue
        try:
            raw = (args.saved / 'album.html').read_bytes() if args.saved else fetch(a['url'], True)
            doc = BeautifulSoup(raw, 'html.parser')
            playlist = tracks(doc, a, args.saved)
            custom_cover = args.cover
            if custom_cover is None and a.get('cover_override'):
                custom_cover = ROOT / a['cover'].lstrip('/')
            candidates = [] if custom_cover else cover_candidates(doc, a['url'])
            if custom_cover is None and not candidates:
                raise ValueError('No front artwork found. Supply --cover FILE')
            pending.append(dict(album=a, slug=slug, playlist=playlist,
                                candidates=candidates, custom_cover=custom_cover,
                                fallback_cover=None if custom_cover else related_cover(a, data['albums']),
                                local_cover=False, cover=None, failed=False))
            print(key, len(playlist), 'prepared', flush=True)
        except (ValueError, OSError, requests.RequestException) as exc:
            failures += 1
            print(key, exc, file=sys.stderr)

    if pending:
        jobs = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            for item in pending:
                album = item['album']
                if not item['local_cover']:
                    if item['custom_cover']:
                        jobs[pool.submit(artwork, item['custom_cover'].read_bytes())] = (item, 'cover')
                    else:
                        jobs[pool.submit(download_cover, item['candidates'],
                                         item['fallback_cover'])] = (item, 'cover')
                for _, _, stream in item['playlist']:
                    jobs[pool.submit(verify, stream)] = (item, 'stream')
            for number, future in enumerate(concurrent.futures.as_completed(jobs), 1):
                item, kind = jobs[future]
                try:
                    result = future.result()
                    if kind == 'cover':
                        item['cover'] = result
                except Exception as exc:
                    item['failed'] = True
                    item.setdefault('errors', []).append(str(exc))
                if number % 100 == 0 or number == len(jobs):
                    print(f'Checked {number}/{len(jobs)} assets', flush=True)

    for item in pending:
        a = item['album']
        key = a['url'].rstrip('/').rsplit('/', 1)[-1]
        if item['failed'] or (not item['local_cover'] and item['cover'] is None):
            failures += 1
            print(key, '; '.join(item.get('errors', ['asset validation failed'])), file=sys.stderr)
            continue
        print(key, len(item['playlist']), 'verified', flush=True)
        if not args.test and not item['local_cover']:
            a.update(playlist=item['playlist'], cover=f'/list/images/music/{item["slug"]}.webp')
            (ROOT / a['cover'][1:]).write_bytes(item['cover'])
            changed.append('/list/music/' + item['slug'] + '/')
    if not matched:
        parser.error('Add the album metadata to scripts/data/khinsider-ost-albums.json first')
    if changed:
        build.DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
        build.main()
        def run(script, *args):
            subprocess.run([sys.executable, ROOT / 'scripts' / script, *args], check=True)
        run('refresh_seo.py')
        run('generate_social_images.py', '--browser-path', '/usr/bin/chromium',
            '--route', '/list/music.html', *[v for route in changed for v in ('--route', route)])
        run('check_seo.py')
    close_browser()
    if failures:
        sys.exit(f'{failures} failed')


if __name__ == '__main__':
    main()
