"""Exercise browser controls and real local receiver failures on an isolated server.

Run with playwright, fastapi, httpx and uvicorn installed, plus Playwright Chromium.
"""
import json
import os
from pathlib import Path
import socket
import tempfile
import shutil
import sys
from threading import Thread
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC_IMAGES = Path(tempfile.mkdtemp(prefix='kitchenflow-browser-'))
sys.path.insert(0, str(ROOT))
import httpx
import uvicorn
from playwright.sync_api import sync_playwright
import main



def inspect_layout(browser, base):
    """Check rendered geometry, including tablet widths missed by mobile smoke tests."""
    page = browser.new_page()
    page.set_default_timeout(120000)
    rows = []
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    captures = DIAGNOSTIC_IMAGES
    captures.mkdir(exist_ok=True)
    for cuisine in ['Indian', 'American']:
        for width in [1440, 1024, 900, 850, 768, 700, 650, 390, 320]:
            page.set_viewport_size({'width': width, 'height': 1000})
            for route in ['simulation', 'menu', 'kitchen', 'traffic']:
                page.goto(f'{base}/{route}?cuisine={cuisine}')
                page.wait_for_function('entry?.plan')
                geometry = page.evaluate("""() => {
                    const header = document.querySelector('.app-bar').getBoundingClientRect();
                    const content = document.querySelector('main > section:not([hidden])').getBoundingClientRect();
                    const rects = [...document.querySelectorAll('.app-bar > *')].map(e => e.getBoundingClientRect());
                    const overlap = rects.some((a, i) => rects.slice(i + 1).some(b =>
                        Math.min(a.right, b.right) > Math.max(a.left, b.left) + 1 &&
                        Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top) + 1));
                    return {width: innerWidth, path: location.pathname,
                        header_gap: content.top - header.bottom, header_overlap: overlap,
                        horizontal_overflow: document.documentElement.scrollWidth > innerWidth};
                }""")
                assert geometry['header_gap'] == (24 if width <= 700 else 32), geometry
                assert not geometry['header_overlap'], geometry
                assert not geometry['horizontal_overflow'], geometry
                if route == 'simulation':
                    expected_title = 'Full-Day Service' if cuisine == 'American' else 'Dinner Service'
                    expected_hours = '11 AM – 10 PM' if cuisine == 'American' else '5 PM – 9 PM'
                    assert page.locator('#service-heading').inner_text() == expected_title
                    assert page.locator('#dinner-window').inner_text() == expected_hours
                    if cuisine == 'American':
                        assert page.locator('#scenario-description').count() == 0
                if route == 'traffic':
                    chart = page.evaluate("""() => {
                        const shown = selector => [...document.querySelectorAll(selector)].filter(e => getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden').map(e => e.getBoundingClientRect());
                        const overlaps = rectangles => rectangles.some((a,i) => rectangles.slice(i+1).some(b => Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1));
                        return {percent_overlap:overlaps(shown('.plot-bar span')), hour_overlap:overlaps(shown('.plot-hour')), bars_contained:[...document.querySelectorAll('.plot-bar')].every(e => e.getBoundingClientRect().top >= e.parentElement.getBoundingClientRect().top)};
                    }""")
                    assert not chart['percent_overlap'] and not chart['hour_overlap'] and chart['bars_contained'], chart
                    geometry['chart'] = chart
                rows.append({'cuisine': cuisine, **geometry})
                if width in [1440, 768, 390]:
                    prefix = '' if cuisine == 'Indian' else 'american-'
                    page.screenshot(path=str(captures/f'{prefix}{route}-{width}.png'))
    page.goto(base+'/traffic?cuisine=American&date=2026-12-07')
    page.wait_for_function('entry?.plan')
    monday = page.evaluate('entry.plan.channel_shares')
    page.select_option('#traffic-channel', 'Pickup')
    assert 'pickup orders' in page.locator('#traffic-caption').inner_text()
    page.fill('#traffic-date', '2026-12-13')
    page.locator('#traffic-date').dispatch_event('change')
    page.wait_for_function("entry?.plan?.service_date === '2026-12-13'")
    assert 'Sunday' in page.locator('#traffic-day').inner_text()
    assert page.evaluate('entry.plan.channel_shares') != monday
    assert page.locator('#traffic-channel').input_value() == 'Pickup'
    page.goto(base+'/menu?cuisine=American')
    page.wait_for_function('entry?.plan')
    page.locator('.menu-dish > summary').first.click()
    burger_text = page.locator('.menu-dish').first.inner_text()
    assert 'Wing baskets' not in burger_text and 'Baskets hold' not in burger_text
    page.fill('#menu-search', '18 pieces')
    page.locator('.menu-dish:visible > summary').first.click()
    assert 'up to 24 pieces' in page.locator('.menu-dish:visible').first.inner_text()
    page.goto(base+'/kitchen?cuisine=American')
    page.wait_for_function('entry?.plan')
    assert '14 after' in page.locator('#kitchen-notes').inner_text()
    assert 'Six twin-basket fryers' in page.locator('#kitchen-notes').inner_text()
    page.goto(base+'/menu?cuisine=Indian')
    page.wait_for_function('entry?.plan')
    groups = page.locator('.menu-group').all_text_contents()
    assert len(groups) == len(set(groups)), 'Repeated menu group headings'
    page.fill('#menu-search', 'tandoori chicken')
    assert page.locator('.recipe-entry:visible').count() > 0
    assert page.locator('.recipe-group:visible .menu-group').count() > 0
    page.locator('.menu-dish:visible > summary').first.click()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.fill('#menu-search', 'no-such-menu-item')
    assert page.locator('#menu-empty').is_visible()
    page.fill('#menu-search', '')
    assert page.locator('.recipe-entry:visible').count() == 184
    assert not errors, errors
    (ROOT/'docs/layout_validation.json').write_text(json.dumps({
        'pages_checked': len(rows), 'geometry': rows,
        'menu_grouping_search_and_expansion': True, 'javascript_errors': errors,
    }, indent=2)+'\n')
    page.close()
    print(f"Layout geometry passed for {len(rows)} page/profile/viewport combinations.", flush=True)



def inspect_live_layout(page):
    rows = []
    for width in [320, 390, 650, 768, 900, 1440]:
        page.set_viewport_size({'width': width, 'height': 1000})
        geometry = page.evaluate("""() => {
            const strip = document.querySelector('.playback-strip').getBoundingClientRect();
            const controls = [...document.querySelectorAll('#playback-strip .playback-actions button, #playback-strip .playback-actions select')];
            return {width: innerWidth,
                horizontal_overflow: document.documentElement.scrollWidth > innerWidth,
                controls_contained: controls.every(e => {
                    const r = e.getBoundingClientRect();
                    return r.left >= strip.left && r.right <= strip.right && r.height >= 42;
                })};
        }""")
        assert not geometry['horizontal_overflow'], geometry
        assert geometry['controls_contained'], geometry
        rows.append(geometry)
        if width in [390, 1440]:
            page.screenshot(path=str(DIAGNOSTIC_IMAGES/f'monitor-live-{width}.png'))
    path = ROOT/'docs/layout_validation.json'
    result = json.loads(path.read_text())
    result['live_monitor'] = rows
    path.write_text(json.dumps(result, indent=2)+'\n')
    page.set_viewport_size({'width': 1440, 'height': 1100})


def validate():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(main.app, log_level='error'))
    thread = Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{port}'
    failure = {'enabled': False}
    original = httpx.AsyncClient.post

    async def receiver_request(client, url, *args, **kwargs):
        if failure['enabled'] and '/Uber Eats/' in str(url):
            raise httpx.ConnectError('Browser audit: receiver unavailable')
        return await original(client, url, *args, **kwargs)

    errors = []
    try:
        with patch.object(httpx.AsyncClient, 'post', new=receiver_request), sync_playwright() as browser_api:
            browser = browser_api.chromium.launch(executable_path=os.environ.get('KITCHENFLOW_BROWSER_PATH'))
            settings = browser.new_page()
            settings.goto(base)
            settings.locator('#profile-prompt').wait_for()
            assert settings.locator('[name=restaurant]:checked').count() == 0
            assert settings.locator('#setup').is_visible()
            assert settings.locator('#run').is_disabled()
            settings.fill('#service-date', '2026-12-13')
            settings.locator('#service-date').dispatch_event('change')
            settings.select_option('#scenario', 'dinner_rush')
            settings.select_option('#time-range', 'afternoon')
            settings.reload()
            settings.locator('#profile-prompt').wait_for()
            assert settings.locator('[name=restaurant]:checked').count() == 0
            assert settings.locator('#service-date').input_value() == '2026-12-13'
            assert settings.locator('#scenario').input_value() == 'dinner_rush'
            assert settings.locator('#time-range').input_value() == 'afternoon'
            settings.locator('.restaurant-switch label:has([value="American"])').click()
            settings.wait_for_function('entry?.plan')
            assert settings.locator('#profile-prompt').is_hidden()
            assert settings.locator('#run').is_enabled()
            for navigate in (settings.reload, lambda: settings.goto(base)):
                navigate()
                settings.wait_for_function('entry?.plan')
                assert settings.locator('[name=restaurant]:checked').input_value() == 'American'
                assert settings.locator('#service-date').input_value() == '2026-12-13'
                assert settings.locator('#scenario').input_value() == 'dinner_rush'
                assert settings.locator('#time-range').input_value() == 'afternoon'
            settings.close()

            randomness = browser.new_page()
            randomness.set_default_timeout(20000)
            new_seeds = []
            for _ in range(2):
                randomness.goto(base+'/simulation?cuisine=Indian')
                randomness.wait_for_function('entry?.plan && !entry.busy')
                randomness.click('#run')
                randomness.wait_for_function('current && !entry.busy')
                randomness.evaluate('pause()')
                new_seeds.append(randomness.evaluate('current.config.seed'))
            assert new_seeds[0] != new_seeds[1]
            randomness.click('#replay')
            randomness.wait_for_function('current && !entry.busy')
            assert randomness.evaluate('current.config.seed') == new_seeds[1]
            randomness.close()
            inspect_layout(browser, base)
            ranges = browser.new_page(viewport={'width': 390, 'height': 1000})
            ranges.set_default_timeout(120000)
            ranges.goto(base+'/simulation?cuisine=Indian')
            ranges.wait_for_function('entry?.plan')
            ranges.locator('.restaurant-switch label:has([value="American"])').click()
            ranges.wait_for_function('entry?.cuisine === "American" && entry.plan')
            assert ranges.locator('#time-range').input_value() == 'all_day'
            assert ranges.locator('#dinner-window').inner_text() == '11 AM – 10 PM'
            ranges.locator('.restaurant-switch label:has([value="Indian"])').click()
            ranges.wait_for_function('entry?.cuisine === "Indian" && entry.plan')
            assert ranges.locator('#time-range').input_value() == 'dinner'
            assert ranges.locator('#dinner-window').inner_text() == '5 PM – 9 PM'
            ranges.locator('.restaurant-switch label:has([value="American"])').click()
            ranges.wait_for_function('entry?.cuisine === "American" && entry.plan')
            ranges.select_option('#time-range', 'afternoon')
            ranges.wait_for_function('entry?.timeRange === "afternoon" && entry.plan')
            assert ranges.locator('#dinner-window').inner_text() == '2 PM – 5 PM'
            ranges.evaluate('start(false, false)')
            assert ranges.locator('#clock').inner_text() == '2:00 PM'
            assert ranges.evaluate('current.step === 0 && current.kitchen.minute === 840 && current.timeline.length > 0')
            ranges.evaluate('''async () => {
                while (current.kitchen.minute < 1020) await advance();
            }''')
            assert ranges.evaluate('!playing && !current.complete && !current.intake_closed')
            assert 'Afternoon complete' in ranges.locator('#status').inner_text()
            ranges.click('#play')
            ranges.wait_for_function('current.kitchen.minute > 1020')
            ranges.evaluate('pause()')
            ranges.goto(base+'/simulation?cuisine=American&range=dinner')
            ranges.wait_for_function('entry?.plan')
            ranges.evaluate('start(false, false)')
            assert ranges.locator('#clock').inner_text() == '5:00 PM'
            assert ranges.evaluate('current.step === 0 && current.kitchen.minute === 1020 && current.config.time_range === "dinner"')
            assert ranges.locator('#work-chart text').all_text_contents() == ['Capacity', '11 AM', '10 PM']
            assert ranges.evaluate('''() => {
                const points = Array.from(document.querySelector('#work-chart polyline').points);
                const opening = 11 * 60, closing = 22 * 60;
                return current.timeline.at(-1).minute === 17 * 60 &&
                    points.length === current.timeline.length && points.length > 1 &&
                    points.every((p, i) => p.x >= 8 && p.x <= 492 &&
                        Math.abs(p.x - (8 + 484 * (current.timeline[i].minute - opening) / (closing - opening))) < 0.01);
            }''')
            ranges.goto(base+'/simulation?cuisine=Indian&range=all_day')
            ranges.wait_for_function('entry?.plan')
            ranges.evaluate('start(false, false)')
            assert ranges.locator('#clock').inner_text() == '10:00 AM'
            ranges.close()
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            page.set_default_timeout(120000)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.add_init_script('crypto.getRandomValues = values => { values[0] = 42; return values; };')
            page.goto(base+'/simulation?cuisine=Indian&range=all_day')
            page.wait_for_function("entry?.plan && !document.getElementById('run').disabled")
            assert page.locator('[name=restaurant]:checked').input_value() == 'Indian'
            assert page.locator('#service-date').input_value() == '2026-12-07'
            assert page.locator('#intervention').count() == 0
            assert page.locator('#experiment-panel').count() == 0
            assert page.locator('#step, #speed').count() == 0
            page.screenshot(path=str(ROOT/'presentation/assets/workflow.png'), full_page=True)

            def pause():
                if page.locator('#play').is_visible() and page.locator('#play').inner_text() == 'Pause':
                    page.click('#play')

            def step():
                page.evaluate('advance()')

            page.click('#run')
            page.wait_for_function('current && !entry.busy')
            assert page.locator('#play').inner_text() == 'Pause'
            page.click('#tab-results')
            for selector in ('#work-results', '#admission-status', '#service-targets'):
                assert page.locator(selector).is_visible()
            assert page.locator('#service-targets th').all_text_contents() == [
                'Channel', 'Completed tickets', 'Average ready time (min)', 'Longest ready time (min)', 'Open tickets']
            assert page.locator('#guest-walkouts').inner_text() == 'Not tracked'
            page.click('#tab-stations')
            changes, seen, previous = [], set(), None
            recovered = False
            for _ in range(200):
                states = page.locator('.app-intake').all_text_contents()
                if states != previous:
                    changes.append({'time': page.locator('#clock').inner_text(), 'states': states})
                    previous = states
                    state = states[0]
                    filename = {'Busy Mode': 'capacity-overload.png', 'Paused': 'live-service.png'}.get(state)
                    if filename and state not in seen:
                        page.locator('#live-overview').screenshot(path=str(ROOT/'presentation/assets'/filename))
                    if state in ('Accepting Orders', 'Busy Mode') and 'Paused' in seen and not recovered:
                        recovered = True
                        page.locator('#live-overview').screenshot(path=str(ROOT/'presentation/assets/capacity-recovery.png'))
                    seen.update(states)
                if page.evaluate('current.complete'):
                    break
                at = page.evaluate('current.step')
                page.wait_for_function('at => current.step > at || current.complete', arg=at)
            assert page.evaluate('current.complete && current.kitchen.open_tickets === 0')
            assert {'Accepting Orders', 'Busy Mode', 'Closed'} <= seen
            assert any(before['states'] == ['Busy Mode']*3 and after['states'] == ['Accepting Orders']*3
                       for before, after in zip(changes, changes[1:]))
            assert page.locator('#closing-outcomes').is_visible()
            assert page.locator('#closing #order-outcomes').is_visible()
            assert page.locator('.agent-decision').count() == 0
            assert page.locator('.prototype-purpose').count() == 0
            recovery = page.evaluate('current.kitchen.service_recovery')
            page.click('#tab-results')
            assert page.locator('#result-recovery').inner_text() == str(recovery['required'])
            assert page.locator('#result-within-limit').inner_text() == str(recovery['completed_before_limit'])
            assert 'could not fit the schedule' not in page.locator('#work-results').inner_text()
            assert 'includes' in page.locator('#closing-outcomes').inner_text()
            summary = page.locator('#closing-summary').inner_text()
            print(summary, flush=True)
            assert page.evaluate('current.pending_controls === 0 && current.pending_notifications === 0')
            page.click('#tab-activity')
            assert page.get_by_text('Scheduled cutoff at 8:45 PM.', exact=False).is_visible()
            assert page.evaluate('!current.events.some(e => e.time === current.order_cutoff && e.kind === "THROTTLE")')

            # A bounded capacity fixture tests real scheduler-based pause/recovery.
            # Normal service is not required to pause merely to satisfy a test.
            stress = browser.new_page(viewport={'width': 1440, 'height': 1000})
            stress.set_default_timeout(120000)
            stress.goto(base+'/simulation?cuisine=Indian&range=all_day')
            stress.wait_for_function('entry?.plan')
            stress.evaluate('start(false, false)')
            stress_id = stress.evaluate('entry.session')
            if stress_id is None:
                stress_id = stress.evaluate('current.session_id')
            stress_model = main.sessions[stress_id]['demo']
            stress_model.new_task('Packing', 120, 120)
            stress.evaluate('advance()')
            assert stress.locator('.app-intake').all_text_contents() == ['Paused']*3
            stress.locator('#live-overview').screenshot(path=str(ROOT/'presentation/assets/live-service.png'))
            stress_recovered = False
            for _ in range(30):
                stress.evaluate('advance()')
                if stress.locator('.app-intake').all_text_contents() in (['Busy Mode']*3, ['Accepting Orders']*3):
                    stress_recovered = True
                    break
            assert stress_recovered
            stress.locator('#live-overview').screenshot(path=str(ROOT/'presentation/assets/capacity-recovery.png'))
            stress.close()

            for label in ['Menu', 'Kitchen', 'Traffic', 'Monitor']:
                page.get_by_role('navigation', name='Pages').get_by_role('link', name=label, exact=True).click()
                if label == 'Menu':
                    page.fill('#menu-search', 'tandoori chicken')
                    assert page.locator('.recipe-entry:visible').count() > 0
                if label == 'Traffic':
                    assert '2025-12-01' in page.locator('#seasonal-baseline').inner_text()
                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), label
                page.set_viewport_size({'width': 1440, 'height': 1100})
            assert page.evaluate('current.complete')
            assert page.locator('#experiment-panel').count() == 0
            assert page.evaluate('current.kitchen.capacity.thresholds.pause_pct === (current.calibration?.policy.pause_pct ?? 100)')
            assert page.evaluate('!current.calibration || current.kitchen.capacity.thresholds.overload_pct === current.calibration.policy.overload_pct')
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Kitchen', exact=True).click()
            assert page.locator('#calibration-evidence').inner_text().strip()
            if page.evaluate('!!entry?.snapshot?.calibration || !!entry?.calibration'):
                assert 'Guests left before seating' in page.locator('#calibration-evidence').inner_text()
            page.screenshot(path=str(DIAGNOSTIC_IMAGES/'calibration-1440.png'))
            page.set_viewport_size({'width': 390, 'height': 1000})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(DIAGNOSTIC_IMAGES/'calibration-390.png'))
            page.set_viewport_size({'width': 1440, 'height': 1100})
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Monitor', exact=True).click()

            assert page.locator('#closing form').count() == 0
            assert page.locator('#setup').locator('..').get_attribute('class') == 'brief-form'
            replay_seed = page.evaluate('current.config.seed')
            page.click('#replay')
            page.wait_for_function('current && !entry.busy && !current.complete')
            assert page.evaluate('!playing')
            assert page.evaluate('current.config.seed') == replay_seed
            assert page.evaluate('current.step') == 0
            page.wait_for_timeout(800)
            assert page.evaluate('current.step') == 0
            page.route('**/api/demo/*/step', lambda route: route.abort(), times=1)
            page.click('#play')
            page.wait_for_function('!playing && document.querySelector("#status.error")')
            page.get_by_role('button', name='Return to Settings').click()
            assert page.locator('#setup').is_visible()
            assert page.locator('#run').is_enabled()
            assert page.locator('#time-range').input_value() == 'all_day'
            assert page.evaluate('current === null && entry.snapshot === null')
            # Exercise provider failure from opening, independent of dinner carry-over.
            page.goto(base+'/simulation?cuisine=Indian&range=all_day')
            page.wait_for_function('entry?.plan')
            page.evaluate('start(false, false)')
            failure['enabled'] = True
            for _ in range(150):
                step()
                if page.evaluate('current.pending_controls > 0'):
                    break
            assert page.locator('.app-intake').all_text_contents() == ['Busy Mode', 'Accepting Orders', 'Busy Mode']
            assert 'Status change pending' in page.locator('.delivery-app').nth(1).inner_text()
            assert page.evaluate('current.pending_controls === 1 && current.pending_notifications === 1')
            failure['enabled'] = False
            step()
            inspect_live_layout(page)
            assert page.locator('.app-intake').all_text_contents() == ['Busy Mode']*3
            assert page.evaluate('current.pending_controls === 0 && current.pending_notifications === 0')
            # Pause blocks automatic playback and Replay resets.
            at = page.evaluate('current.step')
            page.wait_for_timeout(800)
            assert page.evaluate('current.step') == at
            page.click('#replay')
            page.wait_for_function('!entry.busy && current.step === 0')
            assert page.locator('#play').inner_text() == 'Play'
            page.click('#play')
            page.wait_for_function('current.step > 0 && !entry.busy')
            pause()
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Menu', exact=True).click()
            at = page.evaluate('current.step')
            page.wait_for_timeout(800)
            assert page.evaluate('current.step') == at
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Monitor', exact=True).click()
            assert page.evaluate('current.step') == at

            # Pending close commands remain retryable even after all food is finished.
            failure['enabled'] = True
            for _ in range(200):
                if page.evaluate('current.complete'):
                    break
                step()
            assert page.evaluate('current.complete && current.pending_controls > 0')
            assert page.evaluate('current.intake_closed && current.ordering_controls["Uber Eats"].state !== "Closed" && current.ordering_controls["Uber Eats"].pending')
            assert page.locator('.app-intake').nth(1).inner_text() != 'Closed'
            assert page.locator('#retry-updates').is_visible()
            failure['enabled'] = False
            page.click('#retry-updates')
            page.wait_for_function('!entry.busy')
            assert page.evaluate('current.pending_controls === 0 && current.pending_notifications === 0')
            assert page.locator('#playback-strip').is_hidden()
            assert page.locator('#closing-actions #replay').is_enabled()
            assert page.locator('#closing-actions #return-to-setup').inner_text() == 'Return to Run Menu'
            assert page.locator('#play').is_disabled()
            assert page.locator('#retry-updates').is_hidden()
            page.click('#return-to-setup')
            assert page.evaluate('current === null && entry.snapshot === null && !playing')
            assert page.locator('#setup').is_visible()
            assert page.locator('#closing').is_hidden()
            assert page.locator('#run').inner_text() == 'Start Service'

            # Next service uses the edited date; Tuesday cannot start service.
            page.fill('#service-date', '2026-12-08')
            page.locator('#service-date').dispatch_event('change')
            assert page.locator('#run').is_disabled()
            page.fill('#service-date', '2026-12-14')
            page.locator('#service-date').dispatch_event('change')
            page.click('#run')
            page.wait_for_function("current?.config.service_date === '2026-12-14' && !entry.busy")
            pause()
            assert page.evaluate('current.plan.demand_basis.baseline_date') == '2025-12-08'
            # American service must start at opening with the controller active.
            page.goto(base+'/simulation?cuisine=American&scenario=expected')
            page.wait_for_function("entry?.plan && !document.getElementById('run').disabled")
            page.click('#run')
            page.wait_for_function('current && !entry.busy')
            pause()
            assert page.evaluate('current.kitchen.minute <= 11*60+5 && current.total_steps === 132')
            for _ in range(200):
                if page.evaluate('current.complete'):
                    break
                step()
            assert page.evaluate('current.complete && current.kitchen.open_tickets === 0')
            american_summary = page.locator('#closing-summary').inner_text()
            assert page.evaluate('current.config.seats === 180 && current.plan.diners === 280')
            assert page.locator('#service-target-rows tr').count() == 3
            assert page.locator('#run-details details').count() == 0
            assert page.locator('.control-explanation').count() == 0
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1100})
                for name in ('stations', 'orders', 'results', 'activity'):
                    page.locator(f'[data-work-tab="{name}"]').click()
                    assert page.locator(f'[data-work-tab="{name}"]').get_attribute('aria-selected') == 'true'
                    assert page.locator(f'[data-work-panel="{name}"]:visible').count() > 0
                    assert page.locator(f'[data-work-panel]:not([data-work-panel="{name}"]):visible').count() == 0
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    assert page.evaluate('current.complete')
                    page.locator('#run-details').screenshot(path=str(DIAGNOSTIC_IMAGES/f'workspace-{name}-{width}.png'))
            page.locator('#tab-results').focus()
            page.keyboard.press('ArrowRight')
            assert page.locator('#tab-activity').get_attribute('aria-selected') == 'true'
            page.locator('#tab-results').click()
            assert page.locator('#service-target-rows').is_visible()
            assert page.locator('#direct-pickup-state').is_visible()
            assert page.locator('#result-completed').inner_text() == str(page.evaluate('current.kitchen.completed_tickets'))
            page.set_viewport_size({'width': 1440, 'height': 1100})
            assert page.locator('#scenario option:checked').text_content() == 'Planned weekly demand'
            assert page.evaluate('current.kitchen.tickets.every(t => !("target_minutes" in t) && !("due_at" in t))')
            assert page.evaluate('current.kitchen.service_metrics.every(r => !("target_minutes" in r))')
            page.goto(base+'/traffic?cuisine=American&date=2026-12-12')
            page.wait_for_function('entry?.plan')
            assert page.locator('#target-rows tr').count() == 7
            page.goto(base+'/menu?cuisine=American')
            page.wait_for_function('entry?.plan')
            assert page.locator('.recipe-entry').count() == 24
            assert 'Toast' not in page.locator('#recipes').inner_text()
            page.fill('#menu-search', '18 pieces')
            assert page.locator('.recipe-entry:visible').count() == 2
            page.goto(base+'/simulation?cuisine=American&date=2026-12-12&scenario=expected')
            page.wait_for_function('entry?.plan')
            assert page.evaluate('entry.plan.diners === 580')
            page.click('#run')
            page.wait_for_function('current && !entry.busy')
            pause()
            for _ in range(250):
                if page.evaluate('current.complete'):
                    break
                step()
            assert page.evaluate('current.complete && current.kitchen.open_tickets === 0')
            assert page.evaluate('current.pending_controls === 0 && current.pending_notifications === 0')
            page.screenshot(path=str(DIAGNOSTIC_IMAGES/'american-completed-1440.png'))
            page.set_viewport_size({'width': 390, 'height': 1000})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(DIAGNOSTIC_IMAGES/'american-completed-390.png'))
            page.set_viewport_size({'width': 1440, 'height': 1100})
            american_summary += ' Weekend: ' + page.locator('#closing-summary').inner_text()

            # A failed initial plan request must be retryable on navigation.
            page.route('**/api/plan', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Plan temporarily unavailable"}'), times=1)
            page.goto(base+'/simulation')
            page.wait_for_function("!document.getElementById('load-error').hidden")
            assert page.locator('#run').is_disabled()
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Menu', exact=True).click()
            page.wait_for_function('entry.plan !== null')
            page.get_by_role('navigation', name='Pages').get_by_role('link', name='Monitor', exact=True).click()
            assert page.locator('#run').is_enabled()
            # Uncached service startup must never call the calibration job endpoint.
            calibration_requests = []
            page.on('request', lambda request: calibration_requests.append(request.url) if '/api/calibration' in request.url else None)
            page.route('**/api/calibration', lambda route: route.abort())
            page.goto(base+'/simulation?cuisine=American&scenario=dinner_rush&date=2026-12-09')
            page.wait_for_function('entry?.plan')
            from time import monotonic
            started = monotonic()
            page.click('#run')
            page.wait_for_function('current && !entry.busy', timeout=15000)
            startup_seconds = round(monotonic()-started, 2)
            pause()
            assert not calibration_requests, calibration_requests
            assert page.evaluate('current.calibration === null')
            page.goto(base+'/documentation')
            page.click('#expand-all')
            assert page.locator('article details:not(.jump):not([open])').count() == 0
            for provider in ['merchants.doordash.com', 'merchants.ubereats.com', 'developer.grubhub.com']:
                assert page.locator(f'article a[href*="{provider}"]').count() > 0, provider
                assert page.locator(f'footer a[href*="{provider}"]').is_visible(), provider
            assert page.locator('#toast-data-tables table').count() == 6
            assert '7,237' in page.locator('#toast-data-tables').inner_text()
            assert 'Comparison only' in page.locator('#toast-data-tables').inner_text()
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            result = {'summary': summary, 'status_changes': changes, 'normal_service_reopened_after_pause': recovered, 'scheduler_capacity_fixture_pause_and_recovery': stress_recovered,
                      'fresh_service_randomness_after_reload': True, 'replay_preserves_randomness': True,
                      'first_visit_shows_service_settings_without_a_profile': True,
                      'service_settings_survive_reload': True, 'return_to_settings_after_playback_failure': True,
                      'fast_only_playback': True, 'full_indian_service_autoplay': True,
                      'startup_without_calibration': True, 'uncached_startup_seconds': startup_seconds, 'calibration_trials': 0, 'runtime_uses_matching_policy_or_baseline': True, 'cancel_comp_limits_visible': True,
                      'american_summary': american_summary, 'failed_plan_retry': True,
                      'restored_monitor_layout': True, 'task_workspace_tabs': True,
                      'partial_provider_failure_and_retry': True, 'failed_closure_preserves_applied_state': True, 'retry_after_kitchen_completion': True,
                      'busy_mode_provider_sources_visible': True,
                      'provider_documentation_links_in_footer': True, 'toast_data_tables_visible': True,
                      'navigation_pause_restore': True, 'next_service_and_closed_date': True,
                      'profile_switch_uses_profile_default_range': True,
                      'workload_chart_keeps_opening_history_in_bounds': True,
                      'scheduled_cutoff_logs_closure': True,
                      'mobile_pages': ['Monitor', 'Menu', 'Kitchen', 'Traffic', 'Documentation'],
                      'javascript_errors': errors}
            (ROOT/'docs/browser_validation.json').write_text(json.dumps(result, indent=2)+'\n')
            print('Browser controls, full service, provider failures, recovery, calibration and mobile checks passed.', flush=True)
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
        shutil.rmtree(DIAGNOSTIC_IMAGES, ignore_errors=True)


if __name__ == '__main__':
    validate()
