"""Guard localized support and terms pages and their footer links.

Static checks with the standard library only, so they run without a browser or server.
"""
from html.parser import HTMLParser
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent
ISSUES = 'https://github.com/UmutYLCN/blackboard-sync/issues'
LOCALES = {'en': '', 'tr': '/tr'}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.footer = False
        self.footer_hrefs = []
        self.hrefs = []
        self.lang = None
        self.has_h1 = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'html':
            self.lang = attrs.get('lang')
        if tag == 'footer':
            self.footer = True
        if tag == 'h1':
            self.has_h1 = True
        if tag == 'a' and attrs.get('href'):
            self.hrefs.append(attrs['href'])
            if self.footer:
                self.footer_hrefs.append(attrs['href'])

    def handle_endtag(self, tag):
        if tag == 'footer':
            self.footer = False


def parse(page):
    parser = Links()
    parser.feed((SITE / page).read_text(encoding='utf-8'))
    return parser


@pytest.mark.parametrize('lang,prefix', LOCALES.items())
@pytest.mark.parametrize('name', ['support', 'terms'])
def test_page_exists_and_links_out(lang, prefix, name):
    page = f'{prefix}/{name}.html'.lstrip('/')
    parser = parse(page)
    assert parser.lang == lang and parser.has_h1
    for href in (f'{prefix}/privacy', ISSUES, f'/{name}', f'/tr/{name}'):
        assert href in parser.hrefs, f'{page} must link to {href}'
    text = (SITE / page).read_text(encoding='utf-8')
    assert '@' not in text.replace('@media', ''), f'{page} must not show an email address'
    assert '<script' not in text and 'style=' not in text, f'{page} must stay CSP-safe'


@pytest.mark.parametrize('prefix', LOCALES.values())
@pytest.mark.parametrize('name', ['index', 'privacy', 'support', 'terms'])
def test_footer_links_to_support_and_terms(prefix, name):
    page = f'{prefix}/{name}.html'.lstrip('/')
    footer = parse(page).footer_hrefs
    for href in (f'{prefix}/support', f'{prefix}/terms'):
        assert href in footer, f'{page}: footer must link to {href}'
