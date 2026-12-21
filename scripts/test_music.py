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
    fixture = "eval(function(p,a,c,k,e,d){return p}('var tracks=[{\"track\":1,\"name\":\"Track 1\",\"length\":\"1:00\",\"file\":\"nu.vgmtreasurechest.com/example/1.mp3\"},{\"track\":2,\"name\":\"Track 2\",\"length\":\"1:00\",\"file\":\"nu.vgmtreasurechest.com/example/2.mp3\"}],trackCount=tracks.length;',62,1,''.split('|'),0,{}))"
    assert len(api.unpacked_tracks(fixture)) == 2
    api.close_browser()
    with patch.object(api, 'unpacked_tracks', return_value=[
            dict(name=f'Track {i}', length='1:00', file=f'nu.vgmtreasurechest.com/example/{i}.mp3')
            for i in [1, 2]]):
        album['playlist'] = api.tracks(doc, album, None)
    assert album['playlist'] == [
        ['Track 1', '1:00', 'https://nu.vgmtreasurechest.com/example/1.mp3'],
        ['Track 2', '1:00', 'https://nu.vgmtreasurechest.com/example/2.mp3']]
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
            rows = page.locator('.albums li:visible')
            total = len(build.load_catalog()[0])
            assert rows.count() == total
            assert len(set(page.locator('.albums a').evaluate_all('links => links.map(a => a.href)'))) == total
            assert page.locator('.picks').count() == 0
            page.locator('.picks-link').click()
            assert page.url.endswith(build.PICKS_URL)
            assert page.locator('.picks li').count() == len(build.PICKS)
            page.locator('nav a[href="/list/music.html"]').click()
            page.locator('[data-letter="M"]').click()
            assert 0 < rows.count() < total
            assert all(name.startswith('M') for name in rows.locator('.release').all_text_contents())
            page.select_option('#category', 'indie')
            assert 0 < rows.count() < total
            page.select_option('#category', '')
            for query, n in [('half life', 2), ('هف لایف', 2), ('risk of rain ۲', 1),
                             ('Minecraft', 2), ('ماینکرفت', 2), ('zzzxxxx', 0), ('', total)]:
                field.fill(query)
                assert rows.count() == n, query
            field.fill('Sweden')
            page.locator('#track-results a').first.click()
            page.wait_for_selector('.player:visible')
            assert page.locator('.now strong').inner_text() == 'Sweden'
            page.fill('#track-search', '۱۳')
            assert page.locator('.tracks li:visible .song').inner_text() == 'Wet Hands'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.set_content(build.build_page(album, 'example'), wait_until='networkidle')
            assert page.locator('.player:visible').count() == 1
            assert page.locator('.tracks button').count() == 2
        browser.close()
    server.shutdown()
    print('Passed cover rejection, playlist parsing, player rendering and bilingual search')
