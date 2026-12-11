from gevent import monkey; monkey.patch_all()
from .testutils import BaseTestClass, HttpBinLiveTests

import webtest
import pytest
from mock import patch, MagicMock

from pywb.utils.wbexception import LiveResourceException
from pywb.warcserver.basewarcserver import BaseWarcServer
from pywb.warcserver.handlers import DefaultResourceHandler
from pywb.warcserver.index.aggregator import SimpleAggregator
from pywb.warcserver.index.cdxobject import CDXObject
from pywb.warcserver.index.indexsource import LiveIndexSource
from pywb.warcserver.http import BlockedConnectionError, DefaultAdapters, GuardedConnectionMixin
from pywb.warcserver.http import GuardedHTTPConnectionPool, GuardedHTTPSConnectionPool
from pywb.warcserver.liveurlfilter import LiveUrlFilter, PublicUrlFilter
from pywb.warcserver.resource.responseloader import LiveWebLoader, VideoLoader
from pywb.warcserver.warcserver import WarcServer


# ============================================================================
CALLS = []


def allow_all(url, cdx):
    CALLS.append((url, cdx))
    return True


def block_all(url, cdx):
    CALLS.append((url, cdx))
    return False


def raise_error(url, cdx):
    raise ValueError('filter error')


def block_target(url, cdx):
    CALLS.append((url, cdx))
    return 'blocked.example.com' not in cdx['url']


# ============================================================================
class TestLiveUrlFilter(HttpBinLiveTests, BaseTestClass):
    @classmethod
    def setup_class(cls):
        super(TestLiveUrlFilter, cls).setup_class()

        live_source = SimpleAggregator({'live': LiveIndexSource()})
        app = BaseWarcServer()
        app.add_route('/live', DefaultResourceHandler(live_source))

        cls.testapp = webtest.TestApp(app)

    def setup_method(self):
        del CALLS[:]
        # connections kept alive by earlier tests are not checked again
        DefaultAdapters.live_adapter.poolmanager.clear()

    def teardown_method(self):
        LiveUrlFilter.init(None)

    def test_no_filter(self):
        LiveUrlFilter.init(None)
        assert LiveUrlFilter.is_allowed('http://example.com/') == True

        resp = self.testapp.get('/live/resource?url=http://httpbin.org/get')
        assert resp.headers['Warcserver-Source-Coll'] == 'live'

    def test_config(self):
        WarcServer(config_file=None,
                   custom_config={'live_url_filter': __name__ + ':block_all'})
        assert LiveUrlFilter.func == block_all

        WarcServer(config_file=None, custom_config={})
        assert LiveUrlFilter.func == None

    def test_allow(self):
        LiveUrlFilter.init(__name__ + ':allow_all')

        resp = self.testapp.get('/live/resource?url=http://httpbin.org/get')
        assert resp.headers['Warcserver-Source-Coll'] == 'live'
        assert b'HTTP/1.1 200 OK' in resp.body

        load_url = self.httpbin_local + 'get'
        assert [url for url, cdx in CALLS] == [load_url, load_url]
        assert CALLS[-1][1]['url'] == 'http://httpbin.org/get'
        assert CALLS[-1][1]['is_live'] == 'true'

    def test_block_live_index(self):
        LiveUrlFilter.init(__name__ + ':block_all')

        resp = self.testapp.get('/live/index?url=http://httpbin.org/get&output=json')
        assert resp.text == ''

        # no HEAD request when filtering
        with patch('requests.Session.head') as mock_head:
            resp = self.testapp.get('/live/index?url=http://httpbin.org/get&filter=status:200')
            assert resp.text == ''
            assert not mock_head.called

    def test_block_live_resource(self):
        LiveUrlFilter.init(__name__ + ':block_all')

        with patch.object(LiveWebLoader, '_do_request') as mock_request:
            resp = self.testapp.get('/live/resource?url=http://httpbin.org/get', status=404)
            assert not mock_request.called

        assert 'Warcserver-Source-Coll' not in resp.headers

    def test_filter_error_blocks(self):
        LiveUrlFilter.init(__name__ + ':raise_error')

        assert LiveUrlFilter.is_allowed('http://example.com/') == False

        self.testapp.get('/live/resource?url=http://httpbin.org/get', status=404)

    def test_block_remote_load(self):
        LiveUrlFilter.init(__name__ + ':block_target')

        loader = LiveWebLoader()

        cdx = CDXObject()
        cdx['url'] = 'http://blocked.example.com/'
        cdx['load_url'] = 'http://archive.example.com/web/2020id_/http://blocked.example.com/'

        with patch.object(LiveWebLoader, '_do_request') as mock_request:
            with pytest.raises(LiveResourceException):
                loader._do_request_with_redir_check('GET', cdx['load_url'], None, {}, {}, cdx)

            assert not mock_request.called

        assert CALLS == [(cdx['load_url'], cdx)]

    def _video_load(self):
        loader = VideoLoader()
        loader.ydl = MagicMock()
        loader.ydl.extract_info.return_value = {'formats': []}

        cdx = CDXObject()
        cdx['url'] = 'http://blocked.example.com/'
        cdx['load_url'] = 'http://archive.example.com/web/2020id_/http://blocked.example.com/'
        cdx['timestamp'] = '20200101000000'

        params = {'content_type': VideoLoader.CONTENT_TYPE}
        return loader, cdx, params

    def test_block_video_load(self):
        LiveUrlFilter.init(__name__ + ':block_target')

        loader, cdx, params = self._video_load()

        with pytest.raises(LiveResourceException):
            loader.load_resource(cdx, params)

        assert not loader.ydl.extract_info.called
        assert CALLS == [(cdx['load_url'], cdx)]

    def test_allow_video_load(self):
        LiveUrlFilter.init(__name__ + ':allow_all')

        loader, cdx, params = self._video_load()

        warc_headers, _, _ = loader.load_resource(cdx, params)
        assert warc_headers.get_header('Content-Type') == VideoLoader.CONTENT_TYPE

        loader.ydl.extract_info.assert_called_once_with(cdx['load_url'])
        assert CALLS == [(cdx['load_url'], cdx)]

    # built-in filter, connection checks
    def test_builtin_blocks_before_connecting(self):
        LiveUrlFilter.init(True)

        with patch('urllib3.connection.HTTPConnection._new_conn') as mock_connect:
            resp = self.testapp.get('/live/resource?url=http://httpbin.org/get', status='*')
            assert not mock_connect.called

        assert resp.status_int >= 400
        assert 'Warcserver-Source-Coll' not in resp.headers

    def test_builtin_blocks_rebinding_once_connected(self):
        LiveUrlFilter.init(True)

        checked = []
        is_ip_blocked = GuardedConnectionMixin.is_ip_blocked
        GuardedConnectionMixin.is_ip_blocked = lambda addr: checked.append(addr) or is_ip_blocked(addr)

        # resolves to a public address when checked, connects to localhost
        with patch('pywb.warcserver.http.resolve', return_value=['93.184.215.14']):
            resp = self.testapp.get('/live/resource?url=http://httpbin.org/get', status='*')

        assert resp.status_int >= 400
        assert 'Warcserver-Source-Coll' not in resp.headers

        # checked before and once connected, not retried
        assert len(checked) == 2
        assert checked[0] == '93.184.215.14'
        assert checked[1] in ('127.0.0.1', '::1')

    def test_https_checked_before_tls(self):
        LiveUrlFilter.init(True)

        # the local server is not https: blocked once connected, before the TLS handshake
        url = 'https://localhost:%d/get' % self.httpbin_server.port
        with patch('pywb.warcserver.http.resolve', return_value=['93.184.215.14']):
            with pytest.raises(BlockedConnectionError):
                DefaultAdapters.live_adapter.poolmanager.urlopen('GET', url, retries=False)

    def test_builtin_blocked_live_index_head(self):
        LiveUrlFilter.init(True)

        # the HEAD request for the status is blocked, no status to filter on
        resp = self.testapp.get('/live/index?url=http://httpbin.org/get&filter=status:200')
        assert resp.text == ''

    def test_guard_allows(self):
        GuardedConnectionMixin.is_ip_blocked = lambda addr: False

        resp = self.testapp.get('/live/resource?url=http://httpbin.org/get')
        assert b'HTTP/1.1 200 OK' in resp.body


# ============================================================================
@pytest.mark.parametrize('addr', [
    '93.184.215.14',
    '2606:2800:21f:cb07:6820:80da:af6b:8b2c',
    # IPv4-mapped public address
    '::ffff:93.184.215.14',
    # NAT64 of a public address
    '64:ff9b::5db8:d70e',
])
def test_public_ip_allowed(addr):
    assert PublicUrlFilter().is_ip_blocked(addr) is False


@pytest.mark.parametrize('addr', [
    # private, loopback, link-local, cgnat, unspecified, reserved, multicast, documentation
    '10.0.0.1', '127.0.0.1', '169.254.169.254',
    '100.64.0.1', '0.0.0.0', '240.0.0.1', '224.0.0.1', '192.0.2.1',
    '::1', '::', 'fe80::1', 'fe80::1%eth0', 'fc00::1', 'fec0::1', '2001:db8::1', 'ff02::1', '4000::1',
    # IPv4 embedded in IPv6
    '::ffff:10.0.0.1', '2002:0a00:0001::1', '64:ff9b::a00:1', '64:ff9b:1::a00:1',
    # reserved IPv6 forms embedding a public IPv4 address
    '::5db8:d70e', '::ffff:0:5db8:d70e',
])
def test_non_public_ip_blocked(addr):
    assert PublicUrlFilter().is_ip_blocked(addr) is True


def test_blocked_networks():
    is_ip_blocked = PublicUrlFilter({'blocked_networks': ['93.184.215.0/24', '2606:2800:21f::/48']}).is_ip_blocked

    assert is_ip_blocked('93.184.215.14') is True
    assert is_ip_blocked('::ffff:93.184.215.14') is True
    assert is_ip_blocked('2606:2800:21f:cb07::1') is True
    assert is_ip_blocked('207.241.237.3') is False


def test_allowed_networks():
    is_ip_blocked = PublicUrlFilter({'allowed_networks': ['10.20.0.0/16', 'fd00:1::/32', '198.51.100.7'],
                                     'blocked_networks': '198.51.100.0/24'}).is_ip_blocked

    assert is_ip_blocked('10.20.1.1') is False
    assert is_ip_blocked('::ffff:10.20.1.1') is False
    assert is_ip_blocked('fd00:1::1') is False

    # allowed_networks takes precedence
    assert is_ip_blocked('198.51.100.7') is False
    assert is_ip_blocked('198.51.100.8') is True

    assert is_ip_blocked('10.21.0.1') is True
    assert is_ip_blocked('127.0.0.1') is True


def test_blocked_domains():
    is_url_allowed = PublicUrlFilter({'blocked_domains': ['internal.example.org', '.Other.Example.']})
    live = {'is_live': 'true'}

    for url in ['http://internal.example.org/', 'https://INTERNAL.example.org./',
                'http://www.internal.example.org:8080/', 'http://user:pass@sub.internal.example.org/',
                'http://other.example/']:
        assert is_url_allowed(url, live) is False, url

    for url in ['http://www.notinternal.example.org/', 'http://internal.example.org.example.com/',
                'http://10.0.0.1/']:
        assert is_url_allowed(url, live) is True, url

    # loads from remote archives are not checked
    assert is_url_allowed('http://internal.example.org/web/2020id_/http://example.com/',
                          {'url': 'http://example.com/'}) is True


def test_init_builtin():
    try:
        LiveUrlFilter.init({'blocked_domains': ['internal.example.org']})
        assert isinstance(LiveUrlFilter.func, PublicUrlFilter)
        assert GuardedConnectionMixin.is_ip_blocked == LiveUrlFilter.func.is_ip_blocked
        assert LiveUrlFilter.is_allowed('http://internal.example.org/', {'is_live': 'true'}) is False

        LiveUrlFilter.init(True)
        assert LiveUrlFilter.func.blocked_domains == []

        # a custom filter does not check connections
        LiveUrlFilter.init(__name__ + ':allow_all')
        assert GuardedConnectionMixin.is_ip_blocked is None

        LiveUrlFilter.init(True)
        LiveUrlFilter.init(None)
        assert LiveUrlFilter.func is None
        assert GuardedConnectionMixin.is_ip_blocked is None

        with pytest.raises(TypeError):
            LiveUrlFilter.init(['internal.example.org'])
    finally:
        LiveUrlFilter.init(None)


def test_config_builtin():
    orig_adapters = (DefaultAdapters.live_adapter, DefaultAdapters.remote_adapter)
    try:
        WarcServer(config_file=None, custom_config={'live_url_filter': True,
                                                    'certificates': {'cert_reqs': 'CERT_REQUIRED'}})
        assert isinstance(LiveUrlFilter.func, PublicUrlFilter)
        assert GuardedConnectionMixin.is_ip_blocked == LiveUrlFilter.func.is_ip_blocked

        # adapters created for the certificates config are guarded too
        assert DefaultAdapters.live_adapter is not orig_adapters[0]
        test_only_live_adapter_guarded()
        assert DefaultAdapters.live_adapter.poolmanager.pool_classes_by_scheme['https'] == GuardedHTTPSConnectionPool
    finally:
        DefaultAdapters.live_adapter, DefaultAdapters.remote_adapter = orig_adapters
        LiveUrlFilter.init(None)


def test_options():
    is_url_allowed = PublicUrlFilter({'blocked_domains': 'corp', 'blocked_networks': '93.184.215.0/24'})
    assert is_url_allowed.blocked_domains == ['corp']
    assert [str(network) for network in is_url_allowed.blocked_networks] == ['93.184.215.0/24']

    with pytest.raises(ValueError):
        PublicUrlFilter({'blocked_domain': ['internal.example.org']})


def test_only_live_adapter_guarded():
    assert DefaultAdapters.live_adapter.poolmanager.pool_classes_by_scheme['http'] == GuardedHTTPConnectionPool
    assert DefaultAdapters.remote_adapter.poolmanager.pool_classes_by_scheme['http'] != GuardedHTTPConnectionPool
