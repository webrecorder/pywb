import os
import socket
import subprocess
import sys
import time

import pytest
import yaml

import pywb


COLL = 'test'

# the WARC's pages each write a PASS marker into their #out element from script
WARC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'browser-tests.warc')
SITE = 'https://site.test'
TS_JAN = '20240101000000'

EXPECT_TIMEOUT = 20000

WABAC_SW = os.path.join(os.path.dirname(pywb.__file__), 'static', 'wabacSW.js')


# ============================================================================
@pytest.fixture(scope='session')
def browser_context_args(browser_context_args):
    # a fixed locale and timezone keep the dates shown in the banner stable
    return dict(browser_context_args, locale='en-US', timezone_id='UTC')


@pytest.fixture(scope='session', autouse=True)
def expect_timeout():
    from playwright.sync_api import expect

    expect.set_options(timeout=EXPECT_TIMEOUT)


# ============================================================================
# pywb

@pytest.fixture(scope='session')
def pywb_root(tmp_path_factory):
    """A pywb working directory with the test WARC indexed into a collection."""
    root = str(tmp_path_factory.mktemp('pywb-browser'))

    for args in (['init', COLL], ['add', COLL, WARC]):
        subprocess.run([sys.executable, '-m', 'pywb.manager.manager'] + args, cwd=root, check=True)

    return root


class PywbServer(object):
    START_TIMEOUT = 60

    def __init__(self, root, client_side_replay):
        self.client_side_replay = client_side_replay
        name = 'client-side' if client_side_replay else 'server-side'

        config_file = os.path.join(root, 'config-{0}.yaml'.format(name))
        with open(config_file, 'w') as fh:
            # with locales, pages are also served under a /<locale>/ prefix
            yaml.safe_dump({'framed_replay': True, 'client_side_replay': client_side_replay,
                            'locales': ['en', 'es']}, fh)

        self.log = os.path.join(root, 'server-{0}.log'.format(name))
        self.stderr = open(self.log, 'w')

        self.port = _free_port()
        self.url = 'http://localhost:{0}'.format(self.port)

        self.proc = subprocess.Popen([sys.executable, '-m', 'pywb.apps.cli',
                                      '--bind', 'localhost', '--port', str(self.port)],
                                     cwd=root, env=dict(os.environ, PYWB_CONFIG_FILE=config_file),
                                     stdout=self.stderr, stderr=self.stderr)

        self._wait_until_listening()

    def _wait_until_listening(self):
        # wayback loads the app before it starts listening
        deadline = time.time() + self.START_TIMEOUT
        while time.time() < deadline and self.proc.poll() is None:
            try:
                socket.create_connection(('localhost', self.port), timeout=1).close()
                return
            except OSError:
                time.sleep(0.1)

        self.stop()
        with open(self.log) as fh:
            raise RuntimeError('pywb failed to start:\n' + fh.read())

    def coll_url(self, path='', locale=''):
        return '{0}{1}/{2}/{3}'.format(self.url, '/' + locale if locale else '', COLL, path)

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.stderr.close()


def _free_port():
    with socket.socket() as sock:
        sock.bind(('localhost', 0))
        return sock.getsockname()[1]


@pytest.fixture(scope='session')
def server_side(pywb_root):
    server = PywbServer(pywb_root, client_side_replay=False)
    yield server
    server.stop()


@pytest.fixture(scope='session')
def client_side(pywb_root):
    if not os.path.isfile(WABAC_SW):
        pytest.fail('{0} is missing: it is downloaded by setup.py, so install pywb '
                    '(pip install -e .) before running the browser tests'.format(WABAC_SW),
                    pytrace=False)

    server = PywbServer(pywb_root, client_side_replay=True)
    yield server
    server.stop()


@pytest.fixture(scope='session', params=['server_side', 'client_side'])
def replay_server(request):
    """A pywb server in each replay mode: server-side rewriting, and client-side
    replay through the wabac.js service worker."""
    return request.getfixturevalue(request.param)


@pytest.fixture
def page(page):
    # urls of pages pywb rewrote itself, rather than the service worker: mp_
    # responses that didn't come from the service worker, including requests
    # the service worker passed through to pywb
    page.rewritten_by_pywb = []
    page.context.on('response', lambda resp: page.rewritten_by_pywb.append(resp.url)
                    if 'mp_/' in resp.url and not resp.from_service_worker else None)
    return page


# ============================================================================
# helpers

def replay_frame(page):
    """A locator scope for the replay iframe's document."""
    return page.frame_locator('#replay_iframe')


def expect_out(page, text):
    """Waits for the replayed page in the replay frame to write ``text`` into its #out."""
    from playwright.sync_api import expect

    expect(replay_frame(page).locator('#out')).to_have_text(text)


def assert_replay_mode(page, server):
    """Checks the page was replayed in the server's configured mode, so a
    silent fallback from client-side to server-side replay can't pass."""
    if server.client_side_replay:
        assert not page.rewritten_by_pywb, ('page was rewritten by pywb, not the service worker: '
                                            '{0}'.format(page.rewritten_by_pywb))
    else:
        assert page.rewritten_by_pywb, 'page was not rewritten by pywb'
