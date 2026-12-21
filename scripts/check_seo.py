"""Check static SEO metadata and local references without packages or network access.

Run `python3 scripts/check_seo.py` before publishing. This is a local consistency
check, not a search ranking, rich-result eligibility, or production HTTP audit.
"""

from collections import Counter
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
import sys
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

BASE = 'https://arashfooladi.ir'
ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.route = '/' + path.relative_to(ROOT).as_posix().removesuffix('index.html')
        self.url = BASE + self.route
        self.meta = {}
        self.links = []
        self.refs = []
        self.anchors = []
        self.in_header = False
        self.header_links = None
        self.images_without_alt = 0
        self.refreshes = []
        self.project_links = []
        self.song_count = 0
        self.album_track_count = 0
        self.streams = []
        self.ids = []
        self.h1 = []
        self.title = ''
        self.lang = None
        self.direction = None
        self.capture = None
        self.json_text = []
        self.feed(path.read_text(encoding='utf-8'))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'html':
            self.lang, self.direction = attrs.get('lang'), attrs.get('dir')
        if tag == 'meta':
            key = attrs.get('name', attrs.get('property', ''))
            self.meta.setdefault(key, []).append(attrs.get('content', ''))
            if attrs.get('http-equiv', '').lower() == 'refresh':
                self.refreshes.append(attrs.get('content', ''))
        if tag == 'link':
            self.links.append(attrs)
        if tag == 'header' and 'site-header' in attrs.get('class', '').split():
            self.in_header = True
            self.header_links = []
        if tag == 'a' and attrs.get('href'):
            self.anchors.append(urljoin(self.url, attrs['href']))
            if self.in_header:
                self.header_links.append(self.anchors[-1])
        if tag == 'span' and attrs.get('class') == 'song':
            self.song_count += 1
        if tag == 'header' and 'album' in attrs.get('class', '').split():
            self.album_track_count = int(attrs.get('data-track-count', '0'))
        if tag == 'a' and 'data-stream' in attrs:
            self.streams.append(attrs['data-stream'])
        if tag == 'img' and attrs.get('alt') is None:
            self.images_without_alt += 1
        if tag == 'a' and set(attrs.get('class', '').split()) & {'work-entry', 'site-snippet'}:
            self.project_links.append(urljoin(self.url, attrs.get('href', '')))
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        for field in ('href', 'src', 'poster'):
            if attrs.get(field):
                self.refs.append(attrs[field])
        if attrs.get('srcset'):
            self.refs.extend(item.strip().split()[0] for item in attrs['srcset'].split(','))
        if tag in ('h1', 'title'):
            self.capture = tag
            if tag == 'h1':
                self.h1.append('')
        if tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.capture = 'json'
            self.json_text.append('')

    def handle_data(self, text):
        if self.capture == 'title':
            self.title += text
        elif self.capture == 'h1':
            self.h1[-1] += text
        elif self.capture == 'json':
            self.json_text[-1] += text

    def handle_endtag(self, tag):
        if tag == 'header':
            self.in_header = False
        if tag == self.capture or (tag == 'script' and self.capture == 'json'):
            self.capture = None

    def value(self, name):
        return self.meta.get(name, [''])[0]


def main():
    errors = []

    def check(condition, message):
        if not condition:
            errors.append(message)

    pages = {path: Page(path) for path in sorted(ROOT.rglob('*.html'))
             if not any(part.startswith('.') for part in path.relative_to(ROOT).parts)}
    indexable = {}
    articles = {}
    page_nodes = {}
    titles, descriptions = [], []
    references = 0
    robots = RobotFileParser()
    robots_text = (ROOT / 'robots.txt').read_text(encoding='utf-8')
    robots.parse(robots_text.splitlines())
    for path, page in pages.items():
        label = path.relative_to(ROOT).as_posix()
        check(page.images_without_alt == 0, f'{label}: every image needs an alt attribute')
        for identity, count in Counter(page.ids).items():
            check(count == 1, f'{label}: duplicate id {identity!r}')
        for ref in page.refs:
            url = urlsplit(urljoin(page.url, ref))
            if url.scheme not in ('http', 'https') or url.netloc != urlsplit(BASE).netloc:
                continue
            target = (ROOT / unquote(url.path).lstrip('/')).resolve()
            if target.is_dir():
                target /= 'index.html'
            references += 1
            check(target.is_relative_to(ROOT) and target.is_file(), f'{label}: missing local reference {ref}')
            if target in pages and url.fragment:
                check(unquote(url.fragment) in pages[target].ids, f'{label}: missing fragment {ref}')
        if page.header_links is not None:
            check(BASE + '/list/' in page.header_links, f'{label}: missing archive link in main navigation')
        if page.refreshes or 'noindex' in page.value('robots'):
            if page.refreshes:
                canonicals = [link.get('href') for link in page.links if link.get('rel') == 'canonical']
                destination = re.fullmatch(r'0;\s*url=(.+)', page.refreshes[0], re.I)
                check(len(page.refreshes) == 1 and destination is not None
                      and canonicals == [destination[1]] and destination[1] in page.anchors
                      and destination[1] != page.url, f'{label}: redirect, fallback and canonical disagree')
                if destination and destination[1].startswith('https://bamfa.ir/'):
                    expected = '/' if page.route in ('/projects/', '/project-three/') else page.route
                    check(destination[1] == 'https://bamfa.ir' + expected, f'{label}: incorrect Bamfa destination')
            continue
        indexable[page.url] = page
        expected_language = ('fa', 'rtl')
        check((page.lang, page.direction) == expected_language, f'{label}: unexpected language or direction')
        check(len(page.h1) == 1 and bool(page.h1[0].strip()), f'{label}: expected one nonempty h1')
        check(bool(page.title.strip()), f'{label}: missing title')
        check(bool(page.value('viewport')), f'{label}: missing viewport')
        canonical = [link.get('href') for link in page.links if link.get('rel') == 'canonical']
        check(canonical == [page.url], f'{label}: canonical must be exactly {page.url}')
        check('noindex' not in page.value('robots') and 'index' in page.value('robots'), f'{label}: indexing is not enabled')
        check(robots.can_fetch('Googlebot', page.url), f'{label}: robots.txt blocks canonical page')
        for name in ('description', 'og:title', 'og:description', 'og:url', 'og:image', 'og:image:alt',
                     'twitter:card', 'twitter:title', 'twitter:description', 'twitter:image', 'twitter:image:alt'):
            check(len(page.meta.get(name, [])) == 1 and bool(page.value(name).strip()), f'{label}: missing or duplicate {name}')
        for name, expected in (('og:title', page.title), ('twitter:title', page.title),
                               ('og:description', page.value('description')), ('twitter:description', page.value('description')),
                               ('og:url', page.url), ('twitter:image', page.value('og:image'))):
            check(page.value(name) == expected, f'{label}: inconsistent {name}')
        image = ROOT / urlsplit(page.value('og:image')).path.lstrip('/')
        if image.is_file():
            data = image.read_bytes()
            check(data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) >= 24
                  and struct.unpack('>II', data[16:24]) == (1200, 630), f'{label}: share image must be a 1200 x 630 PNG')
        else:
            check(False, f'{label}: share image does not exist')
        titles.append(page.title)
        descriptions.append(page.value('description'))
        try:
            check(len(page.json_text) == 1, f'{label}: expected one JSON-LD graph')
            graph = json.loads(page.json_text[0])['@graph']
            nodes = {node['@id']: node for node in graph}
            check(len(nodes) == len(graph), f'{label}: duplicate nodes in the structured-data graph')
            page_nodes[page.url] = nodes
            entity = nodes[page.url + '#webpage']
            modified = date.fromisoformat(entity['dateModified'])
            check(entity['url'] == page.url, f'{label}: structured-data page URL differs from canonical')
            check(entity['name'] == page.title and entity['description'] == page.value('description'), f'{label}: stale structured-data copy')
            author = nodes[BASE + '/#arash-fooladi']
            check(author['@type'] == 'Person' and author['url'] == BASE + '/', f'{label}: missing author identity')
            for key in ('mainEntity', 'primaryImageOfPage', 'breadcrumb'):
                if key in entity:
                    check(entity[key]['@id'] in nodes, f'{label}: unresolved {key}')
            if page.route.startswith('/list/'):
                check(entity['author']['@id'] == author['@id'], f'{label}: missing archive editor')
                if entity['@type'] in ('CollectionPage', 'ImageGallery'):
                    children = entity['hasPart']
                    check(children and all(part['@id'].removesuffix('#webpage') in page.anchors for part in children),
                          f'{label}: collection members need visible links')
                else:
                    subject = nodes[entity['mainEntity']['@id']]
                    check(subject['@type'] in ('MusicAlbum', 'MusicRecording', 'ImageObject', 'VideoGame'),
                          f'{label}: missing specific archive subject')
                    check(author['@id'] not in json.dumps(subject, ensure_ascii=False),
                          f'{label}: archive editor incorrectly credited for the original work')
                    if subject['@type'] == 'MusicRecording':
                        check(subject['byArtist']['name'] and subject['inAlbum']['name'], f'{label}: missing music credit')
                    if subject['@type'] == 'VideoGame':
                        check(subject['creator']['name'], f'{label}: missing game developer')
            if page.route.startswith('/list/music/') and page.route.endswith('/'):
                album = nodes[entity['mainEntity']['@id']]
                check(album['@type'] == 'MusicAlbum', f'{label}: missing MusicAlbum structured data')
                expected_tracks = page.song_count or page.album_track_count
                if expected_tracks:
                    check(album['numTracks'] == expected_tracks,
                          f'{label}: album metadata must match its declared track count')
                if page.song_count:
                    check(album.get('creditText') and all(artist.get('name') for artist in album.get('byArtist', [])),
                          f'{label}: missing musician credit')
                    check(album.get('duration') and album.get('description') == entity['description'],
                          f'{label}: missing album duration or stale description')
                    check(all(f'track-{i}' in page.ids for i in range(1, page.song_count + 1)),
                          f'{label}: broken track anchors')
                    if 'track' in album:
                        check(len(album['track']) == page.song_count and all(
                            t['url'] == f'{page.url}#track-{i}' and t['name'] and t['duration']
                            for i, t in enumerate(album['track'], 1)), f'{label}: invalid linked track list')
                if page.streams:
                    check(len(set(page.streams)) == len(page.streams) == page.song_count,
                          f'{label}: missing or duplicate audio streams')
            if page.route.startswith('/services/') and page.route != '/services/':
                service = nodes[entity['mainEntity']['@id']]
                check(service['@type'] == 'Service' and service['provider']['@id'] == author['@id'],
                      f'{label}: service must identify its provider')
            for listing in (node for node in graph if node['@type'] == 'ItemList'):
                items = listing['itemListElement']
                check([item['url'] for item in items] == page.project_links,
                      f'{label}: structured project list differs from visible cards or their order')
                check(listing['numberOfItems'] == len(page.project_links),
                      f'{label}: structured project count differs from visible cards')
                check([item['position'] for item in items] == list(range(1, len(items) + 1)),
                      f'{label}: project list positions must be sequential')
            article = nodes.get(page.url + '#article')
            if article:
                articles[page.url] = (page, article)
                published = date.fromisoformat(article['datePublished'])
                check(modified >= published, f'{label}: modification date precedes publication')
                check(page.value('article:published_time') == article['datePublished'], f'{label}: publication dates disagree')
                check(page.value('article:modified_time') == entity['dateModified'], f'{label}: modification dates disagree')
                check(article['author']['@id'] in nodes, f'{label}: unresolved author')
                check(article['isPartOf']['@id'] == BASE + '/journal/#blog', f'{label}: missing journal association')
                check(page.value('article:section') == article.get('articleSection', ''),
                      f'{label}: article category differs between metadata and structured data')
        except (ValueError, KeyError, IndexError, TypeError) as error:
            check(False, f'{label}: invalid or incomplete structured data ({error})')
    for label, values in (('title', titles), ('description', descriptions)):
        for value, count in Counter(values).items():
            check(count == 1, f'Duplicate {label}: {value}')

    reached = set()
    check(BASE + '/' in indexable, 'Homepage must be indexable')
    pending = [BASE + '/'] if BASE + '/' in indexable else []
    while pending:
        url = pending.pop()
        if url in reached:
            continue
        reached.add(url)
        for href in indexable[url].anchors:
            target = urlsplit(href)._replace(query='', fragment='').geturl()
            if target in indexable and target not in reached:
                pending.append(target)
    check(reached == set(indexable), f'Pages unreachable through internal links: {sorted(set(indexable) - reached)}')

    sitemap = ET.parse(ROOT / 'sitemap.xml')
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    entries = sitemap.findall('s:url', ns)
    urls = [entry.findtext('s:loc', namespaces=ns) for entry in entries]
    check(len(urls) == len(set(urls)), 'Sitemap contains duplicate URLs')
    check(set(urls) == set(indexable), 'Sitemap does not match indexable canonical pages')
    for entry in entries:
        url = entry.findtext('s:loc', namespaces=ns)
        entity = page_nodes.get(url, {}).get(str(url) + '#webpage', {})
        if 'dateModified' in entity:
            modified = entity['dateModified']
            check(entry.findtext('s:lastmod', namespaces=ns) == modified, f'Sitemap date differs for {url}')
    check(f'{BASE}/sitemap.xml' in (robots.site_maps() or []), 'robots.txt does not advertise the sitemap')

    items = ET.parse(ROOT / 'feed.xml').findall('channel/item')
    feed_urls = [item.findtext('link') for item in items]
    check(len(feed_urls) == len(set(feed_urls)) and set(feed_urls) == set(articles), 'RSS does not cover each published article exactly once')
    for item in items:
        url = item.findtext('link')
        if url in articles:
            page, article = articles[url]
            check(item.findtext('title') == article['headline'], f'RSS title differs for {url}')
            check(item.findtext('description') == page.value('description'), f'RSS description differs for {url}')
            check(parsedate_to_datetime(item.findtext('pubDate')).date().isoformat() == article['datePublished'], f'RSS publication date differs for {url}')
            check(item.findtext('category') == article.get('articleSection'), f'RSS category differs for {url}')
    for path in (ROOT / 'assets/css').rglob('*.css'):
        for ref in re.findall(r'url\([\'\"]?([^\s)\'\"]+)', path.read_text()):
            url = urlsplit(urljoin(BASE + '/' + path.relative_to(ROOT).as_posix(), ref))
            if url.netloc == urlsplit(BASE).netloc:
                check((ROOT / url.path.lstrip('/')).is_file(), f'{path.name}: missing CSS asset {ref}')
    if errors:
        print('\n'.join('FAIL: ' + error for error in errors), file=sys.stderr)
        print(f'{len(errors)} SEO check(s) failed.', file=sys.stderr)
        return 1
    print(f'Passed: {len(indexable)} canonical pages, {references} local references, structured data, share images, sitemap and {len(items)} RSS articles.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
