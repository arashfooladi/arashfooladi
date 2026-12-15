"""Run with uv run --script scripts/import_music.py --self-test."""
from unittest.mock import patch
from threading import Thread
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright


def run(api):
    build = api.build
    album = dict(album='Example', game='Example', rank=51, year=2020, composer='Artist',
                 persian='نمونه', kind='Soundtrack', tracks=2, url='https://downloads.khinsider.com/game-soundtracks/album/example')
    doc = api.BeautifulSoup('<table id="songlist">' + ''.join(
        f'<tr><td><a href="{i}.mp3">Track {i}</a></td><td><a href="{i}.mp3">1:00</a></td></tr>'
        for i in [1, 2]) + '</table>', 'html.parser')
    def detail(url, html):
        return f'<audio src="https://nu.vgmtreasurechest.com/{url[-5:]}"></audio>'
    with patch.object(api, 'fetch', detail), patch.object(api, 'verify') as check:
        album['playlist'] = api.tracks(doc, album, None)
        assert check.call_count == 2
    album['cover'] = '/list/images/music/half-life.webp'
    api.artwork((build.ROOT / album['cover'][1:]).read_bytes())
    try:
        api.artwork((build.ROOT / 'assets/images/social/list-music.png').read_bytes())
    except ValueError:
        pass
    else:
        raise AssertionError('Banner accepted')
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args): pass
        def __init__(self, *args):
            super().__init__(*args, directory=str(build.ROOT))
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium')
        for width in [375, 1280]:
            page = browser.new_page(viewport=dict(width=width, height=800))
            page.goto(f'http://127.0.0.1:{server.server_port}/list/music.html')
            field = page.locator('#album-search')
            cards = page.locator('.albums li:visible')
            total = cards.count()
            for query, n in [('half life', 1), ('هف لایف', 1), ('risk of rain ۲', 1), ('zzzxxxx', 0), ('', total)]:
                field.fill(query)
                assert cards.count() == n, query
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.set_content(build.build_page(album, 'example'), wait_until='networkidle')
            assert page.locator('.player:visible').count() == 1
            assert page.locator('.tracks button').count() == 2
        browser.close()
    server.shutdown()
    print('Passed cover rejection, playlist parsing, player rendering and bilingual search')
