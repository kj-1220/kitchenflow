"""Behavior checks for capacity, recipe routing and notification-only agent flow."""
from unittest.mock import patch
import unittest

import httpx
from fastapi.testclient import TestClient

from main import DemoConfig, app
from workflow import Demo, MENUS, PACKING_HANDOFF_MINUTES, make_plan
from toast_data import CURRY_TIKKA, forecast as toast_forecast


def demo(**overrides):
    return Demo(DemoConfig(**{'cuisine': 'American', **overrides}).model_dump(mode='json'))


def finish(model):
    for _ in range(300):
        if model.step()['complete']:
            break
    else:
        raise AssertionError('Kitchen failed to clear')
    return model.snapshot()


class CapacityTests(unittest.TestCase):
    def test_readiness_projection_preserves_service_and_accounts_for_handoff(self):
        model = demo(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0)
        ticket = model.add_ticket('Delivery', 1, menu_choices=['Chicken Madras'])
        minute = model.minute
        random_state = model.rng.getstate()
        model.estimate_open_tickets()
        estimate = ticket['current_estimate']
        self.assertEqual(model.minute, minute)
        self.assertEqual(model.rng.getstate(), random_state)
        self.assertIsNone(ticket['ready'])
        self.assertIsNone(estimate['delivery_window'])
        for _ in range(200):
            model.minute += 1
            model._produce()
            if ticket['ready'] is not None:
                break
        self.assertEqual(estimate['prep_minutes'], ticket['ready']-ticket['created'])
        self.assertEqual(ticket['finish_task']['status'], 'done')

    def test_zero_demand_does_not_trigger_notifications(self):
        model = demo(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0)
        self.assertFalse(model.preopening_batches)
        state = finish(model)
        self.assertFalse(model.tasks)
        self.assertFalse(any(model.stock.values()))
        self.assertEqual(model.pending, [])
        self.assertFalse(any(event['kind'] == 'NOTIFY' for event in state['events']))
        self.assertTrue(all(p['last_notification'] is None for p in state['platforms'].values()))
        self.assertEqual(state['kitchen']['occupied_seats'], 0)
        self.assertNotIn('labor_share', state['plan'])

    def test_cuisine_changes_recipe_routes_not_just_weights(self):
        american, indian = demo(cuisine='American'), demo(cuisine='Indian')
        self.assertIn('Grill', american.specs)
        self.assertNotIn('Grill', indian.specs)
        self.assertIn('Tandoor', indian.specs)

    def test_indian_bread_tikka_and_ticket_handoff(self):
        model = demo(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0)
        model.stock.update({'Curry base': 2, 'Rice': 2, CURRY_TIKKA: 2})
        # Existing bench work holds bread back while the curry chef can start.
        model.new_task('Naan bench', 10, 10)
        ticket = model.add_ticket('Dine-in', 2, menu_choices=['Chicken Tikka Masala', 'Butter Chicken'])
        names = [d['name'] for d in ticket['dishes']]
        self.assertEqual(names.count('Garlic Naan'), 2)
        for curry in ticket['dishes'][:2]:
            burner, = curry['tasks']
            self.assertEqual(burner['station'], 'Curry burner')
            self.assertEqual(burner['ingredients'][CURRY_TIKKA], 1)
            self.assertEqual(burner['hands'], sum(burner['work_schedule']))
            self.assertLess(burner['hands'], burner['elapsed'])
            self.assertCountEqual(curry['components'], ['Curry base', 'Rice', CURRY_TIKKA])
        for bread in ticket['dishes'][2:]:
            self.assertEqual([t['elapsed'] for t in bread['tasks']], [2, 2, 1])
            self.assertEqual([t['hands'] for t in bread['tasks']], [2, 0, 1])
        finish_task = ticket['finish_task']
        self.assertEqual((finish_task['station'], finish_task['hands']), ('Expo', 1.2))
        self.assertCountEqual(finish_task['dependencies'], [d['tasks'][0]['id'] for d in ticket['dishes'][:2]])
        self.assertEqual(finish_task['ingredients'], {'Rice': 2})
        delivery = model.add_ticket('Delivery', 2, menu_choices=['Vegetable Samosa', 'Chicken Fried Mo:Mo'])
        self.assertEqual([d['tasks'][0]['station'] for d in delivery['dishes']],
                         ['Vegetarian fryer', 'Non-vegetarian fryer'])
        packing = delivery['finish_task']
        self.assertEqual(packing['station'], 'Packing')
        self.assertEqual(packing['elapsed'], PACKING_HANDOFF_MINUTES)
        while (ticket['ready'] is None or delivery['ready'] is None) and model.minute < 19*60:
            model._minute()
            active = sum(t.get('positions', 1) for t in model.tasks
                         if t['station'] == 'Tandoor' and t['status'] == 'active')
            self.assertLessEqual(active, model.specs['Tandoor']['slots'])
        last_bread = max(d['tasks'][-1]['finished_at'] for d in ticket['dishes'][2:])
        self.assertLess(finish_task['finished_at'], last_bread)
        self.assertEqual(ticket['ready'], last_bread)
        self.assertEqual(model.stock['Rice'], 0)
        self.assertEqual(delivery['ready'], packing['finished_at'])
        self.assertGreater(packing['finished_at'], max(d['tasks'][0]['finished_at'] for d in delivery['dishes']))

    def test_one_indian_packer_finishes_three_ready_tickets_in_one_minute(self):
        model = demo(cuisine='Indian', time_range='all_day', daily_covers=0, pickup_orders=0, delivery_orders=0)
        tickets = [model.add_ticket(channel, 1, menu_choices=['Garlic Naan'])
                   for channel in ('Pickup', 'Delivery', 'Pickup', 'Delivery')]
        breads = [ticket['dishes'][0]['tasks'][-1] for ticket in tickets]
        while not all(bread['status'] == 'done' for bread in breads):
            model.minute += 1
            model._produce()
            self.assertLess(model.minute, 610)
        self.assertTrue(all(ticket['finish_task']['status'] == 'waiting' for ticket in tickets))
        self.assertEqual(sum('packing' in worker['skills'] for worker in model.workers()), 1)
        model.minute += 1
        model._produce()
        self.assertEqual(sum(ticket['ready'] == model.minute for ticket in tickets), 3)
        packer = next(worker for worker in model.worker_activity if worker['role'] == 'Packer / runner')
        self.assertEqual(packer['minutes_used'], 1)
        self.assertEqual([task['minutes'] for task in packer['assignments']], [20 / 60] * 3)
        model.minute += 1
        model._produce()
        self.assertTrue(all(ticket['ready'] is not None for ticket in tickets))

    def test_equal_ticket_counts_can_create_different_work(self):
        model = demo()
        burger = model.add_ticket('Pickup', 1, menu_choices=[0])
        salad = model.add_ticket('Pickup', 1, menu_choices=[3])
        burger_tasks = burger['dishes'][0]['tasks']
        salad_tasks = salad['dishes'][0]['tasks']
        self.assertGreater(sum(t['elapsed'] for t in burger_tasks), sum(t['elapsed'] for t in salad_tasks))
        self.assertEqual({t['station'] for t in burger_tasks}, {'Grill', 'Expo'})
        self.assertEqual({t['station'] for t in salad_tasks}, {'Cold', 'Expo'})
        self.assertEqual(burger_tasks[-1]['dependencies'], [burger_tasks[0]['id']])

    def test_equipment_capacity_and_component_counts_remain_valid(self):
        model = demo()
        # Require replenishment explicitly; random admitted lunch demand may
        # fit opening inventory and is not a reliable depletion fixture.
        model.stock['Vegetables'] = 0
        model.add_ticket('Pickup', 1, menu_choices=[0])
        for _ in range(60):
            state = model.step()
            for station in state['kitchen']['stations']:
                self.assertLessEqual(station['cooking'], station['slots'])
            self.assertTrue(all(component['portions'] >= 0 for component in state['kitchen']['components']))
            self.assertLessEqual(state['kitchen']['occupied_seats'], model.config['seats'])
        self.assertTrue(any(model.prep_batches.values()))

    def test_working_cooks_do_not_spend_their_time_twice(self):
        model = demo(cooks=2)
        model.tasks.clear()
        model.tickets.clear()
        model.dishes.clear()
        for _ in range(15):
            model.add_ticket('Pickup', 1, menu_choices=[0])
        for _ in range(5):
            before = sum(t['hands'] for t in model.tasks)
            allowance = len(model.workers())
            model._produce()
            after = sum(t['hands'] for t in model.tasks)
            self.assertLessEqual(before-after, allowance+1e-7)

    def test_seated_guests_continue_occupying_tables_after_food_is_ready(self):
        model = demo()
        for _ in range(20):
            model.step()
            eating = [p for p in model.parties if p['leave_at'] is not None]
            if eating:
                party = eating[0]
                ticket = next(t for t in model.tickets if t['id'] == party['ticket_id'])
                self.assertIsNotNone(ticket['ready'])
                self.assertGreater(party['leave_at'], model.minute)
                self.assertTrue(any(t['party_id'] == party['id'] for t in model.tables))
                break
        else:
            self.fail('No seated party remained to eat after its kitchen ticket completed')

    def test_reproducible_simulation_and_ending_preserves_work(self):
        first = demo()
        state = finish(first)
        self.assertEqual(state, finish(demo()))
        self.assertEqual(state, first.step())
        self.assertGreaterEqual(len(state['timeline']), 60)
        self.assertGreaterEqual(state['kitchen']['minute'], 22*60)
        self.assertEqual(state['kitchen']['open_tickets'], 0)
        self.assertEqual(state['kitchen']['clearance_minutes'], 0)
        self.assertEqual(state['kitchen']['open_tickets'], sum(t['ready'] is None for t in first.tickets))

    def test_indian_intake_and_drain(self):
        model = demo(cuisine='Indian', intervention='pause')
        intake_levels = set()
        saw_throttle = False
        saw_drain = False
        for _ in range(300):
            paused = model.snapshot()['online_intake_pct'] == 0 or model.minute >= model.close_minute
            previous = len(model.tickets)
            state = model.step()
            if paused:
                # Provider pauses do not close direct Toast or in-store intake.
                self.assertTrue(all(t['channel'] == 'Dine-in' or t['provider'] is None or t['channel'] == 'Unknown' for t in model.tickets[previous:]))
            if not state['intake_closed']:
                quote = state['online_quote']
                intake_levels.add(quote['extra_minutes'] if quote else None)
                self.assertEqual(state['online_intake_pct'], 100 if quote else 0)
            saw_throttle |= state['throttled']
            saw_drain |= state['intake_closed'] and not state['complete']
            if state['complete']:
                break
        self.assertEqual(intake_levels, {0, None})
        self.assertEqual(state['online_demand']['attempted'], state['online_demand']['accepted'] + state['online_demand'].get('unavailable', 0))
        self.assertTrue(saw_throttle and saw_drain and state['complete'])
        self.assertGreater(state['open_at_intake_cutoff'], 0)
        self.assertEqual(state['kitchen']['open_tickets'], 0)
        self.assertEqual(state['kitchen']['clearance_minutes'], 0)
        self.assertEqual(state['kitchen']['completed_tickets'], len(model.tickets))

    def test_plan_uses_explicit_targets_and_fixed_staffing(self):
        plan = make_plan(cuisine='American')
        self.assertEqual(plan['history'], [])
        small = make_plan(cuisine='American', daily_covers=150)
        large = make_plan(cuisine='American', daily_covers=350)
        self.assertGreater(large['diners'], small['diners'])
        self.assertEqual(large['dinner_cooks'], small['dinner_cooks'])
        self.assertGreater(plan['labor_hours'], 0)

    def test_resource_overload_and_recovery_are_automatic_and_persistent(self):
        for cuisine in MENUS:
            with self.subTest(cuisine=cuisine):
                # Use a lighter Indian scenario to exercise recovery before its earlier close.
                demand = dict(daily_covers=24, pickup_orders=12, delivery_orders=18) if cuisine == 'Indian' else {}
                model = demo(cuisine=cuisine, **demand)
                state = finish(model)
                states = [item['payload']['state'] for item in model.pending]
                self.assertIn('OVERLOADED', states)
                self.assertIn('NORMAL', states)
                self.assertEqual(state['kitchen']['status'], 'NORMAL')
                for notification in model.pending:
                    index = next(i for i, row in enumerate(model.timeline) if row['time'] == notification['payload']['observed_at'])
                    samples = model.timeline[index-1:index+1]
                    self.assertEqual(len(samples), 2)
                    if notification['payload']['state'] == 'OVERLOADED':
                        for i in (index-1, index):
                            row = model.timeline[i]
                            self.assertGreater(row['pressure_pct'], 100)
                    else:
                        self.assertTrue(all(r['pressure_pct'] <= 100 for r in samples))
                        for i in (index-1, index):
                            self.assertLessEqual(model.timeline[i]['unfinished_work'],
                                                 model.timeline[i-1]['unfinished_work'])

    def test_table_map_matches_guests_tables_and_open_tickets(self):
        model = demo()
        for _ in range(30):
            state = model.step()['kitchen']
            self.assertEqual(sum(t['guests'] for t in state['table_map']), state['occupied_seats'])
            self.assertEqual(sum(t['guests'] > 0 for t in state['table_map']), state['occupied_tables'])
            self.assertEqual(sum(t['seats'] for t in state['table_map']), model.config['seats'])
            open_ids = {t['id'] for t in state['tickets']}
            self.assertTrue(all(t['ticket_id'] in open_ids for t in state['table_map'] if t['state'] == 'In kitchen'))
            deliveries = [t for t in state['tickets'] if t['channel'] == 'Delivery']
            self.assertEqual(len(deliveries),state['open_delivery'])
            self.assertTrue(all(t['provider'] in ('DoorDash','Uber Eats','Grubhub') for t in deliveries))

    def test_visible_targets_anchor_synthetic_demand(self):
        plan = make_plan(cuisine='American', daily_covers=350, pickup_orders=50, delivery_orders=40)
        self.assertEqual(plan['demand_targets'], {'diners':350,'pickup':50,'delivery':40})
        self.assertGreater(plan['diners'],300)
        self.assertAlmostEqual(plan['seat_turns'],plan['diners']/180,places=2)


class APITests(unittest.TestCase):
    def setUp(self):
        self.context = TestClient(app)
        self.client = self.context.__enter__()

    def tearDown(self):
        self.context.__exit__(None, None, None)

    def test_rejects_policy_and_configuration_errors(self):
        invalid = [dict(response='pause_orders'), dict(cuisine='Unknown'), dict(overload_minutes=20),
                   dict(daily_covers=-1), dict(delivery_orders=-1),
                   dict(cuisine='American', seats=50), dict(cooks=1)]
        for config in invalid:
            self.assertEqual(self.client.post('/api/demo', json=config).status_code, 422)
        self.assertEqual(self.client.get('/api/demo/missing').status_code, 404)

    def test_real_local_api_requests_reach_mock_receivers(self):
        start = self.client.post('/api/demo', json={})
        self.assertEqual(start.status_code, 200)
        sid = start.json()['session_id']
        for _ in range(60):
            state = self.client.post(f'/api/demo/{sid}/step', json={}).json()
        self.assertEqual(state['pending_notifications'], 0)
        self.assertEqual(set(state['platforms']), {'DoorDash','Uber Eats','Grubhub'})
        for platform in state['platforms'].values():
            self.assertEqual(platform['last_notification'], 'NORMAL')
            self.assertGreaterEqual(len(platform['notification_ids']), 2)
            self.assertNotIn('prep_minutes', platform)
            self.assertNotIn('accepting_orders', platform)
        calls = [e for e in state['events'] if e['kind'] == 'API']
        receipts = [e for e in state['events'] if e['kind'] == 'ACK']
        self.assertEqual(len(calls), len(receipts))
        self.assertTrue(all(e['details']['intervention'] is None for e in receipts))
        received = self.client.get(f'/api/demo/{sid}/platforms').json()
        self.assertEqual(received['platforms'], state['platforms'])

    def test_failed_delivery_is_not_acknowledged_and_is_retried(self):
        sid = self.client.post('/api/demo', json={'time_range':'all_day'}).json()['session_id']
        with patch('main.httpx.AsyncClient.post', side_effect=httpx.ConnectError('Test receiver unavailable')):
            for _ in range(60):
                state = self.client.post(f'/api/demo/{sid}/step', json={}).json()
                if state['pending_notifications']:
                    break
        self.assertGreater(state['pending_notifications'], 0)
        self.assertFalse(any(e['kind'] == 'ACK' for e in state['events']))
        retried = self.client.post(f'/api/demo/{sid}/step', json={}).json()
        self.assertEqual(retried['pending_notifications'], 0)
        self.assertTrue(any(e['kind'] == 'ACK' for e in retried['events']))

    def test_restaurant_profiles_and_closed_service(self):
        self.assertEqual(self.client.get('/api/config').json()['cuisines'], ['American', 'Indian'])
        for path in ('/api/plan', '/api/demo'):
            for retired in ('Mexican', 'Italian', 'Chinese'):
                self.assertEqual(self.client.post(path, json={'cuisine': retired}).status_code, 422)
        indian = {'cuisine': 'Indian'}
        saturday = self.client.post('/api/demo', json={**indian, 'service_date': '2026-11-14'}).json()
        self.assertEqual(saturday['config']['seats'], 50)
        self.assertEqual(saturday['plan']['demand_targets'], {k: toast_forecast('2026-11-14')[k] for k in ('diners', 'pickup', 'delivery')})
        self.assertEqual(saturday['total_steps'], 48)
        self.assertEqual(saturday['kitchen']['cooks'], 3)
        self.assertEqual(saturday['config']['intervention'], 'auto')
        self.assertEqual(saturday['plan']['toast']['orders'], 7237)
        self.assertNotIn('forecast_sales', saturday['plan'])
        monday = self.client.post('/api/plan', json={**indian, 'service_date': '2026-11-16', 'pickup_orders': 0}).json()
        self.assertEqual(monday['demand_targets'], {'diners': toast_forecast('2026-11-16')['diners'], 'pickup': 0, 'delivery': toast_forecast('2026-11-16')['delivery']})
        tuesday = {**indian, 'service_date': '2026-11-17', 'daily_covers': 85}
        closed = self.client.post('/api/plan', json=tuesday).json()
        self.assertTrue(closed['closed'])
        self.assertEqual(closed['labor_hours'], 0)
        self.assertEqual(self.client.post('/api/demo', json=tuesday).status_code, 422)
        self.assertEqual(self.client.post('/api/demo', json={**tuesday, 'cuisine': 'American'}).status_code, 200)

    def test_sessions_are_isolated_and_plan_loads(self):
        first = self.client.post('/api/demo', json={}).json()
        second = self.client.post('/api/demo', json={}).json()
        self.client.post(f'/api/demo/{first["session_id"]}/step', json={})
        unchanged = self.client.get(f'/api/demo/{second["session_id"]}').json()
        self.assertEqual(unchanged['step'], 0)
        self.assertEqual(self.client.post('/api/plan', json={}).status_code, 200)
        self.assertEqual(self.client.get('/').status_code, 200)


if __name__ == '__main__':
    unittest.main()
