"""Replay in a real browser, in both server-side and client-side replay modes.

Each test opens a framed replay url and waits for the replayed page to write
its PASS marker into #out, then checks the page was replayed in the server's
configured mode (see ``assert_replay_mode``).
"""

import pytest

pytest.importorskip('playwright')

from .conftest import assert_replay_mode, expect_out, SITE, TS_JAN


pytestmark = pytest.mark.browser


def test_replay_page(page, replay_server):
    page.goto(replay_server.coll_url(TS_JAN + '/' + SITE + '/second.html'))

    expect_out(page, 'PASS second')
    assert_replay_mode(page, replay_server)

