from gevent import monkey; monkey.patch_all(thread=False)

import json
import socket

import pytest
import webtest

from pywb.apps.frontendapp import FrontEndApp
from pywb.utils.geventserver import GeventServer
from pywb.warcserver.test.testutils import BaseTestClass


CDXJ = b'com,example)/ 20140102030405 {"url": "http://example.com/", "mime": "text/html", "status": "200"}\n'

NOT_CAPTURED = 'http://not-captured.example/'

# collections of TestIndexUnavailable
UNAVAILABLE = ['error', 'down', 'down_xml', 'mixed']
NOT_FOUND = ['up', 'missing']


def index_app(environ, start_response):
    # stand-in for a remote cdx server, eg. OutbackCDX
    if environ['PATH_INFO'] == '/error':
        start_response('500 Internal Server Error', [])
        return [b'']

    if environ['PATH_INFO'] == '/missing':
        start_response('404 Not Found', [])
        return [b'']

    start_response('200 OK', [])
    return [CDXJ if 'example.com' in environ['QUERY_STRING'] else b'']


# ============================================================================
class TestIndexUnavailable(BaseTestClass):
    @classmethod
    def setup_class(cls):
        super(TestIndexUnavailable, cls).setup_class()
        cls.server = GeventServer(index_app)
        index = 'cdx+http://localhost:{0}'.format(cls.server.port)

        # bound but not listening, so that connections are refused
        cls.closed_socket = socket.socket()
        cls.closed_socket.bind(('localhost', 0))
        down = 'http://localhost:{0}/index'.format(cls.closed_socket.getsockname()[1])

        colls = {'up': index + '/index',
                 'missing': index + '/missing',
                 'error': index + '/error',
                 'down': 'cdx+' + down,
                 'down_xml': 'xmlquery+' + down,
                 'mixed': {'index_group': {'up': index + '/index', 'down': 'cdx+' + down}},
                 'sequence': {'sequence': [{'name': 'remote', 'index': 'cdx+' + down},
                                           {'name': 'live', 'index': '$live'}]}}

        cls.testapp = webtest.TestApp(FrontEndApp(config_file=None,
                                                  custom_config={'collections': colls}))

    @classmethod
    def teardown_class(cls):
        cls.closed_socket.close()
        cls.server.stop()
        super(TestIndexUnavailable, cls).teardown_class()

    def cdx(self, coll, url, **kwargs):
        return self.testapp.get('/{0}/cdx?output=json&url={1}'.format(coll, url), **kwargs)

    @pytest.mark.parametrize('coll', UNAVAILABLE)
    def test_cdx_unavailable(self, coll):
        resp = self.cdx(coll, NOT_CAPTURED, status=503)
        assert 'max-age' not in resp.headers['Cache-Control']

    @pytest.mark.parametrize('coll', UNAVAILABLE)
    def test_timemap_unavailable(self, coll):
        self.testapp.get('/{0}/timemap/link/{1}'.format(coll, NOT_CAPTURED), status=503)

    @pytest.mark.parametrize('coll', UNAVAILABLE)
    def test_replay_unavailable(self, coll):
        resp = self.testapp.get('/{0}/2014mp_/{1}'.format(coll, NOT_CAPTURED), status=503)
        assert 'could not be found' not in resp.text

    def test_sequence_does_not_list_live_capture(self):
        resp = self.cdx('sequence', NOT_CAPTURED, status=503)
        assert 'max-age' not in resp.headers['Cache-Control']

        self.testapp.get('/sequence/timemap/link/' + NOT_CAPTURED, status=503)

    @pytest.mark.parametrize('coll', NOT_FOUND)
    def test_not_found(self, coll):
        resp = self.cdx(coll, NOT_CAPTURED, status=200)
        assert resp.text == ''
        assert 'max-age' in resp.headers['Cache-Control']

        self.testapp.get('/{0}/timemap/link/{1}'.format(coll, NOT_CAPTURED), status=404)

        resp = self.testapp.get('/{0}/2014mp_/{1}'.format(coll, NOT_CAPTURED), status=404)
        assert 'could not be found' in resp.text

    @pytest.mark.parametrize('coll', ['up', 'mixed'])
    def test_captures_found(self, coll):
        resp = self.cdx(coll, 'http://example.com/', status=200)
        assert json.loads(resp.text)['timestamp'] == '20140102030405'
