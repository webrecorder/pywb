"""Replay in a real browser, in both server-side and client-side replay modes.

Each test opens a framed replay url and waits for the replayed page to write
its PASS marker into #out, then checks the page was replayed in the server's
configured mode (see ``assert_replay_mode``).
"""

import pytest

pytest.importorskip('playwright')

from playwright.sync_api import expect

from .conftest import assert_replay_mode, expect_out, replay_frame, replay_frame_url, SITE, TS_JAN


pytestmark = pytest.mark.browser


def test_replay_page(page, replay_server):
    url = replay_server.coll_url(TS_JAN + '/' + SITE + '/second.html#frag')
    page.goto(url)

    expect_out(page, 'PASS second')
    assert_replay_mode(page, replay_server)
    assert replay_frame_url(page) == replay_server.coll_url(TS_JAN + 'mp_/' + SITE + '/second.html#frag')
    expect(page).to_have_url(url)


def test_replay_follows_hash_changes(page, replay_server):
    url = replay_server.coll_url(TS_JAN + '/' + SITE + '/second.html')
    page.goto(url)
    expect_out(page, 'PASS second')

    page.evaluate("location.hash = '#outer'")
    page.wait_for_function("document.querySelector('#replay_iframe').contentWindow.location.hash === '#outer'")

    replay_frame(page).locator(':root').evaluate("() => location.hash = '#inner'")
    expect(page).to_have_url(url + '#inner')
