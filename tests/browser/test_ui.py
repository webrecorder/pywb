import re

import pytest

pytest.importorskip('playwright')

from playwright.sync_api import expect

from .conftest import expect_out, replay_frame, replay_frame_url, SITE, TS_JAN


pytestmark = pytest.mark.browser


def test_calendar_opens_capture(page, server_side):
    page.goto(server_side.coll_url('*/' + SITE + '/#frag'))

    expect(page.get_by_text('All-time (2 captures)')).to_be_visible()

    january = page.locator('.calendar-month', has=page.get_by_role('heading', name='January (1)'))
    january.locator('.day:has(.size)').click()
    page.locator('.timeline-linear .link').first.click()

    expect(page).to_have_url(server_side.coll_url(TS_JAN + '/' + SITE + '/#frag'))
    expect_out(page, 'PASS home jan')
    assert replay_frame_url(page) == server_side.coll_url(TS_JAN + 'mp_/' + SITE + '/#frag')


def test_search_goes_to_calendar(page, server_side):
    page.goto(server_side.coll_url('*/' + SITE + '/'))
    expect(page.get_by_text('All-time (2 captures)')).to_be_visible()

    search = page.get_by_role('textbox', name='Search for archival capture of URL')
    search.fill(SITE + '/second.html')
    search.press('Enter')

    expect(page).to_have_url(server_side.coll_url('*/' + SITE + '/second.html'))
    expect(page.get_by_text('All-time (1 capture)')).to_be_visible()


def test_banner_follows_replay_frame(page, replay_server):
    page.goto(replay_server.coll_url(TS_JAN + '/' + SITE + '/'))

    banner = page.locator('#second-navbar')
    expect_out(page, 'PASS home jan')
    expect(banner).to_contain_text('Current Capture: Home Page')
    expect(banner).to_contain_text('1/1/2024')

    # following a link in the replayed page updates the banner and the top-level url
    replay_frame(page).locator('#second').click()

    expect_out(page, 'PASS second')
    expect(banner).to_contain_text('Current Capture: Second Page')
    expect(page).to_have_url(re.compile(re.escape('/' + SITE + '/second.html') + '$'))


def test_collection_search_opens_capture(page, server_side):
    page.goto(server_side.coll_url())

    search = page.get_by_role('searchbox', name='URL')
    search.fill(SITE + '/#frag')
    search.press('Enter')

    january = page.locator('.calendar-month', has=page.get_by_role('heading', name='January (1)'))
    january.locator('.day:has(.size)').click()
    page.locator('.timeline-linear .link').first.click()

    expect(page).to_have_url(server_side.coll_url(TS_JAN + '/' + SITE + '/#frag'))
    expect_out(page, 'PASS home jan')
    assert replay_frame_url(page) == server_side.coll_url(TS_JAN + 'mp_/' + SITE + '/#frag')
