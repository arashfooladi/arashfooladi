# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4", "requests", "pillow", "markdown-it-py==4.0.0", "playwright"]
# ///
"""uv run scripts/import_music.py --help"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

import build_music_top50 as build

ROOT = build.ROOT
CACHE = Path.home() / '.cache/arash-music'
session = requests.Session()


def fetch(url, html=False):
    path = CACHE / (hashlib.sha256(url.encode()).hexdigest() + '.html')
    if html and path.exists():
        return path.read_bytes()
    time.sleep(.45)
    response = session.get(url, timeout=(10, 25))
    response.raise_for_status()
    if html and (b'songlist' in response.content or b'vgmtreasurechest.com' in response.content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    return response.content


def verify(url):
    host = urlsplit(url).hostname or ''
    if not host.endswith('.vgmtreasurechest.com') or not url.startswith('https://'):
        raise ValueError('Unexpected stream host ' + host)
    with session.get(url, stream=True, headers={'Range': 'bytes=0-4095'}, timeout=15) as response:
        response.raise_for_status()
        data = next(response.iter_content(4096), b'')
        if not (data.startswith(b'ID3') or any(data[i] == 255 and data[i+1] & 224 == 224
                                               for i in range(len(data)-1))):
            raise ValueError('No MP3 header ' + url)


def artwork(data):
    image = ImageOps.exif_transpose(Image.open(BytesIO(data)))
    if min(image.size) < 400 or not .9 <= image.width/image.height <= 1.1:
        raise ValueError(f'Need square front artwork, got {image.size}')
    output = BytesIO()
    ImageOps.fit(image.convert('RGB'), (600, 600)).save(output, 'WEBP', quality=89)
    return output.getvalue()


def find_cover(doc, url, custom):
    if custom:
        return artwork(custom.read_bytes())
    candidates = []
    for image in doc.select('.albumImage img, .albumImages img, img[src*="/soundtracks/"]'):
        link = image.find_parent('a')
        src = link.get('href') if link else image.get('src')
        if src and not re.search('back|disc|booklet|banner|tray', src, re.I):
            candidates.append(urljoin(url, src))
    for src in sorted(set(candidates), key=lambda s: ('front' not in s.lower(), s)):
        try:
            return artwork(fetch(src))
        except (ValueError, OSError):
            continue
    raise ValueError('No square front cover. Supply --cover FILE')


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
    result = []
    for i, (name, duration, page) in enumerate(rows, 1):
        raw = (saved / f'{i}.html').read_bytes() if saved else fetch(page, True)
        detail = BeautifulSoup(raw, 'html.parser')
        urls = [tag.get('src') or tag.get('href') for tag in detail.select('audio[src], source[src], a[href]')]
        stream = next((u for u in urls if u and 'vgmtreasurechest.com/' in u
                       and urlsplit(u).path.lower().endswith('.mp3')), None)
        if not stream:
            raise ValueError(f'No MP3 for track {i}')
        verify(stream)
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
                for _, _, stream in a['playlist']:
                    verify(stream)
                artwork((ROOT / a['cover'][1:]).read_bytes())
            continue
        try:
            raw = (args.saved / 'album.html').read_bytes() if args.saved else fetch(a['url'], True)
            doc = BeautifulSoup(raw, 'html.parser')
            cover = find_cover(doc, a['url'], args.cover)
            playlist = tracks(doc, a, args.saved)
            print(key, len(playlist), 'verified', flush=True)
            if not args.test:
                a.update(playlist=playlist, cover=f'/list/images/music/{slug}.webp')
                (ROOT / a['cover'][1:]).write_bytes(cover)
                changed.append('/list/music/' + slug + '/')
        except (ValueError, OSError) as exc:
            failures += 1
            print(key, exc, file=sys.stderr)
            if isinstance(exc, requests.RequestException) and (exc.response is None or exc.response.status_code in (403,429)):
                break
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
    if failures:
        sys.exit(f'{failures} failed')


if __name__ == '__main__':
    main()
