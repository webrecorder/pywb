"""Replay under a localized prefix (/<locale>/<coll>/...), in both replay modes.

The top-level url keeps the locale, but in client-side replay the content must
still be served by the service worker (see ``assert_replay_mode``).
"""

import re

import pytest

pytest.importorskip('playwright')
# pywb only serves the /<locale>/ routes when babel (pywb[i18n]) is installed
pytest.importorskip('babel')

from playwright.sync_api import expect

from .conftest import assert_replay_mode, expect_out, replay_frame, SITE, TS_JAN


pytestmark = pytest.mark.browser


def test_localized_replay(page, replay_server):
    page.goto(replay_server.coll_url(TS_JAN + '/' + SITE + '/', locale='es'))
    expect_out(page, 'PASS home jan')

    replay_frame(page).locator('#second').click()

    expect_out(page, 'PASS second')
    expect(page).to_have_url(re.compile(re.escape(replay_server.coll_url(locale='es')) +
                                        r'\d{14}/' + re.escape(SITE + '/second.html') + '$'))
    assert_replay_mode(page, replay_server)
