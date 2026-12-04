"""Guard: the Windows download button is the GitHub Setup.exe, and the Microsoft Store badge stays a separate link.

Static checks with the standard library only, so they run without a browser or server.
test_pages.py also checks the live hrefs after script.js has run.
"""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from store_link import STORE_URL

SITE = Path(__file__).resolve().parent.parent
RELEASE_PAGE = 'https://github.com/UmutYLCN/blackboard-sync/releases/latest'


class WindowsLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = {}
        self.windows_version_labels = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a' and attrs.get('id') in ('download-windows', 'download-windows-store'):
            self.hrefs.setdefault(attrs['id'], []).append(attrs.get('href'))
        if attrs.get('data-version') == 'windows':
            self.windows_version_labels += 1


@pytest.mark.parametrize('page', ['index.html', 'tr/index.html'])
def test_windows_button_links_to_github_and_the_store_badge_to_the_store(page):
    parser = WindowsLinks()
    parser.feed((SITE / page).read_text(encoding='utf-8'))
    assert parser.hrefs == {'download-windows': [RELEASE_PAGE], 'download-windows-store': [STORE_URL]}, page
    # script.js fills this label (and the href) from the latest release, as for macOS.
    assert parser.windows_version_labels == 1, f'{page}: the Windows button needs its data-version label'


def test_script_resolves_the_setup_exe_but_never_the_store_badge():
    script = (SITE / 'script.js').read_text(encoding='utf-8')
    assert re.search(r'''id:\s*['"`]windows['"`]''', script) and '-Setup.exe' in script
    assert 'download-windows-store' not in script and 'apps.microsoft.com' not in script


def test_worker_does_not_rewrite_the_pages():
    worker = (SITE / 'worker' / 'index.js').read_text(encoding='utf-8')
    assert 'HTMLRewriter' not in worker
    assert 'download-windows' not in worker
    # The Worker sees only the short links, the /stats.json counter and the video;
    # pages are served as static assets.
    config = (SITE / 'wrangler.jsonc').read_text(encoding='utf-8')
    routes = json.loads(re.search(r'"run_worker_first"\s*:\s*(\[[^\]]*\])', config).group(1))
    assert set(routes) <= {'/mac', '/mac/', '/windows', '/windows/', '/stats.json', '/assets/*.mp4'}, routes


def test_worker_sends_windows_to_the_setup_asset_and_falls_back_to_the_store():
    worker = (SITE / 'worker' / 'index.js').read_text(encoding='utf-8')
    assert re.search(r'windows:\s*\[[^\]]*-Setup', worker)
    assert STORE_URL.split('?')[0] in worker


@pytest.mark.parametrize('page,badge', [('index.html', 'microsoft-store-badge-en.svg'),
                                        ('tr/index.html', 'microsoft-store-badge-tr.svg')])
def test_store_link_shows_the_official_store_badge(page, badge):
    html = (SITE / page).read_text(encoding='utf-8')
    button = re.search(r'<a [^>]*id="download-windows-store"[^>]*>(.*?)</a>', html, re.S).group(1)
    assert f'src="/assets/{badge}"' in button, f'{page}: the Store link must show {badge}'
    assert (SITE / 'assets' / badge).is_file(), f'missing site/assets/{badge}'
