import logging

import pytest

from pywb.utils.canonicalize import canonicalize
from pywb.warcserver.index.aggregator import SimpleAggregator
from pywb.warcserver.index.fuzzymatcher import FuzzyMatcher
from pywb.warcserver.index.indexsource import BaseIndexSource
from pywb.warcserver.index.query import CDXQuery


NUM_CAPTURES = 1000
SCAN_LIMIT = 50

RULES = """
default_filters:
    fuzzy_search_limit: '100'
    fuzzy_scan_limit: '{0}'
    not_exts: []
    mimes: []
    url_normalize: []

rules:
    - url_prefix: 'com,example)/widget'
      fuzzy_lookup:
          - href
"""

URL = 'http://example.com/widget?href=http://example.org/page'


def widget_url(i):
    return 'http://example.com/widget?href=http://example.org/other{0:04d}'.format(i)


# ============================================================================
class WidgetSource(BaseIndexSource):
    """ NUM_CAPTURES captures under the fuzzy match prefix of URL, and a
    capture matching the fuzzy filter of URL at position 'match_at', if set.
    Counts the captures read.
    """
    def __init__(self, match_at=None):
        self.match_at = match_at
        self.read = 0

    def load_index(self, params):
        # return nothing for exact match to force fuzzy
        if params.get('matchType', 'exact') == 'exact':
            return iter([])

        return self._iter_captures()

    def _iter_captures(self):
        for i in range(NUM_CAPTURES):
            self.read += 1
            url = URL + '&width=100' if i == self.match_at else widget_url(i)
            yield {'urlkey': canonicalize(url), 'url': url}


# ============================================================================
@pytest.fixture
def fuzzy(tmp_path):
    path = tmp_path / 'rules.yaml'
    path.write_text(RULES.format(SCAN_LIMIT))
    return FuzzyMatcher(str(path))


def lookup(fuzzy, source, **params):
    params.update({'url': URL, 'key': canonicalize(URL)})
    cdx_iter, errs = fuzzy(SimpleAggregator({'source': source}), params)
    return list(cdx_iter)


# ============================================================================
def test_default_scan_limit():
    assert FuzzyMatcher().fuzzy_scan_limit == '30000'


def test_no_match_stops_at_scan_limit(fuzzy, caplog):
    source = WidgetSource()
    with caplog.at_level(logging.WARNING, logger='warcserver'):
        assert lookup(fuzzy, source) == []

    # one more capture is read, to know that there are more
    assert source.read == SCAN_LIMIT + 1
    assert 'Index query stopped after reading {0} captures'.format(SCAN_LIMIT) in caplog.text
    assert 'url=http://example.com/widget?' in caplog.text


def test_match_within_scan_limit(fuzzy):
    source = WidgetSource(match_at=SCAN_LIMIT - 1)
    res = lookup(fuzzy, source)

    assert [cdx['url'] for cdx in res] == [URL + '&width=100']
    assert res[0]['is_fuzzy'] == '1'


def test_match_after_scan_limit(fuzzy):
    source = WidgetSource(match_at=SCAN_LIMIT)
    assert lookup(fuzzy, source) == []


def test_request_params_cant_change_scan_limit(fuzzy):
    for scan_limit in ('0', '', str(NUM_CAPTURES)):
        source = WidgetSource()
        assert lookup(fuzzy, source, _scan_limit=scan_limit) == []
        assert source.read == SCAN_LIMIT + 1


def test_no_scan_limit(tmp_path):
    path = tmp_path / 'rules.yaml'
    path.write_text(RULES.replace("    fuzzy_scan_limit: '{0}'\n", ''))
    fuzzy = FuzzyMatcher(str(path))
    assert fuzzy.fuzzy_scan_limit is None

    source = WidgetSource(match_at=NUM_CAPTURES - 1)
    assert [cdx['url'] for cdx in lookup(fuzzy, source)] == [URL + '&width=100']
    assert source.read == NUM_CAPTURES


# ============================================================================
class TestCDXQueryScanLimit(object):
    def query(self, **params):
        params.setdefault('url', URL)
        return CDXQuery(params)

    def test_default(self):
        assert self.query().scan_limit is None

    def test_scan_limit(self):
        assert self.query(_scan_limit='10').scan_limit == 10

    def test_scan_limit_empty(self):
        assert self.query(_scan_limit='').scan_limit is None
        assert self.query(_scan_limit=None).scan_limit is None
