import re

from warcio.statusandheaders import StatusAndHeaders
from warcio.timeutils import http_date_to_timestamp

from .base_config_test import BaseConfigTest, fmod


SERVER_TIMING_TS_RX = re.compile(r'replay-ts;desc="(\d{14})"')


def get_server_timing(resp):
    """Return a dict of the pywb Server-Timing metrics, e.g. {'replay-ts': '2014...'}"""
    value = resp.headers.get('Server-Timing')
    assert value, 'no Server-Timing header'
    metrics = {}
    for metric in value.split(','):
        name, _, desc = metric.strip().partition(';desc=')
        metrics[name] = desc.strip('"')
    return metrics


# ============================================================================
class TestTimediffEnabled(BaseConfigTest):
    @classmethod
    def setup_class(cls):
        super(TestTimediffEnabled, cls).setup_class('config_test.yaml',
                                                    custom_config={'ui': {'enable_timediff': True}})

    def test_html_has_served_timestamp(self, fmod):
        # request a timestamp that does not exist, so the closest capture is served
        resp = self.get('/pywb/20140127000000{0}/http://www.iana.org/', fmod)
        self._assert_basic_html(resp)

        metrics = get_server_timing(resp)
        served_ts = http_date_to_timestamp(resp.headers['Memento-Datetime'])

        assert metrics['replay-ts'] == served_ts
        assert metrics['replay-ts'] != '20140127000000'
        assert metrics['replay-status'] == '200'
        assert metrics['replay-mime'] == 'text/html'

        # the timestamp in the header is the same as the one given to wombat
        assert 'wbinfo.timestamp = "{0}"'.format(served_ts) in resp.text

    def test_resource_has_served_timestamp(self, fmod):
        resp = self.get('/pywb/20140126201054{0}/http://www.iana.org/_css/2013.1/screen.css', fmod)
        assert resp.status_int == 200

        metrics = get_server_timing(resp)
        assert metrics['replay-ts'] == http_date_to_timestamp(resp.headers['Memento-Datetime'])
        assert metrics['replay-mime'] == 'text/css'

    def test_resource_modifiers_have_served_timestamp(self):
        for mod in ('im_', 'js_', 'cs_', 'id_'):
            resp = self.testapp.get('/pywb/20140126201054{0}/http://www.iana.org/_img/2013.1/iana-logo-homepage.png'.format(mod))
            assert SERVER_TIMING_TS_RX.search(resp.headers['Server-Timing']), mod

    def test_revisit_has_revisit_timestamp(self):
        # this capture of the font is a revisit record
        resp = self.testapp.get('/pywb/20140126201055id_/http://www.iana.org/_css/2013.1/fonts/Inconsolata.otf')
        assert resp.status_int == 200

        metrics = get_server_timing(resp)
        assert metrics['replay-ts'] == '20140126201055'
        assert metrics['replay-mime'] == 'application/octet-stream'

    def test_archived_redirect_has_timestamp(self, fmod):
        resp = self.get('/pywb/2014{0}/http://www.iana.org/domains/example', fmod)
        assert resp.status_code == 302

        metrics = get_server_timing(resp)
        assert SERVER_TIMING_TS_RX.search(resp.headers['Server-Timing'])
        assert metrics['replay-status'] == '302'

    def test_head_insert_keeps_all_timing_entries(self, fmod):
        resp = self.get('/pywb/20140127171238{0}/http://www.iana.org/', fmod)
        assert 'setResourceTimingBufferSize(10000)' in resp.text

    def test_top_frame_enables_banner_button(self):
        resp = self.testapp.get('/pywb/20140127171238/http://www.iana.org/')
        self._assert_basic_html(resp)
        assert 'enableTimediff: "true"' in resp.text

    def test_top_frame_has_no_timestamp_header(self):
        resp = self.testapp.get('/pywb/20140127171238/http://www.iana.org/')
        assert 'Server-Timing' not in resp.headers

    def test_static_files_have_no_timestamp_header(self):
        resp = self.testapp.get('/static/wombat.js')
        assert 'Server-Timing' not in resp.headers

    def test_live_has_no_timestamp_header(self):
        # live web responses are not archival, so they get no timestamp
        status_headers = StatusAndHeaders('200 OK', [('Content-Type', 'text/html')])
        cdx = {'timestamp': '20260101000000', 'is_live': 'true'}
        self.app.rewriterapp._add_timediff_header(cdx, status_headers,
                                                  {'ui': {'enable_timediff': True}})
        assert status_headers.get_header('Server-Timing') is None

    def test_unsafe_mime_is_left_out(self):
        status_headers = StatusAndHeaders('200 OK', [])
        cdx = {'timestamp': '20260101000000'}
        self.app.rewriterapp._add_timediff_header(cdx, status_headers,
                                                  {'ui': {'enable_timediff': True}},
                                                  ('200', 'text/"html"; charset=utf-8'))
        assert status_headers.get_header('Server-Timing') == 'replay-ts;desc="20260101000000", replay-status;desc="200"'

    def test_mime_keeps_archived_type_subtype(self):
        status_headers = StatusAndHeaders('200 OK', [])
        cdx = {'timestamp': '20260101000000'}
        self.app.rewriterapp._add_timediff_header(cdx, status_headers,
                                                  {'ui': {'enable_timediff': True}},
                                                  ('200', 'application/x-javascript; charset=ISO-8859-1'))
        assert 'replay-mime;desc="application/x-javascript"' in status_headers.get_header('Server-Timing')

    def test_mime_is_archived_value_not_rewritten(self):
        # requested as js_, pywb rewrites the Content-Type of this font to
        # text/javascript, but the archived value is application/octet-stream
        resp = self.testapp.get('/pywb/20140126200625js_/http://www.iana.org/_css/2013.1/fonts/OpenSans-Bold.ttf')
        assert resp.headers['Content-Type'] == 'text/javascript'

        metrics = get_server_timing(resp)
        assert metrics['replay-mime'] == 'application/octet-stream'

    def test_mime_strips_parameters_only(self):
        resp = self.testapp.get('/pywb/20140126201054id_/http://www.iana.org/_js/2013.1/iana.js')
        metrics = get_server_timing(resp)
        assert metrics['replay-mime'] == 'application/x-javascript'


# ============================================================================
class TestTimediffDisabled(BaseConfigTest):
    @classmethod
    def setup_class(cls):
        super(TestTimediffDisabled, cls).setup_class('config_test.yaml')

    def test_no_timestamp_header(self, fmod):
        resp = self.get('/pywb/20140127171238{0}/http://www.iana.org/', fmod)
        self._assert_basic_html(resp)
        assert 'Server-Timing' not in resp.headers
        assert 'setResourceTimingBufferSize' not in resp.text

    def test_resource_no_timestamp_header(self):
        resp = self.testapp.get('/pywb/20140126201054im_/http://www.iana.org/_img/2013.1/iana-logo-homepage.png')
        assert 'Server-Timing' not in resp.headers

    def test_top_frame_banner_button_off(self):
        resp = self.testapp.get('/pywb/20140127171238/http://www.iana.org/')
        assert 'enableTimediff: ""' in resp.text


# ============================================================================
class TestTimediffSetFalse(BaseConfigTest):
    @classmethod
    def setup_class(cls):
        super(TestTimediffSetFalse, cls).setup_class('config_test.yaml',
                                                     custom_config={'ui': {'enable_timediff': False}})

    def test_off_when_set_to_false(self, fmod):
        resp = self.get('/pywb/20140127171238{0}/http://www.iana.org/', fmod)
        assert 'Server-Timing' not in resp.headers

        resp = self.testapp.get('/pywb/20140127171238/http://www.iana.org/')
        assert 'enableTimediff: ""' in resp.text
