"""Evidence mapping and detailed Monte Carlo behavior, not restaurant validation."""
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from experiments import execute, run_trial
from main import DemoConfig, app
from scripts.import_toast import classify
from toast_data import DATA, CATALOG, BY_NAME, forecast, origin_for
from workflow import Demo, MENUS
import random


class ToastTests(unittest.TestCase):
    def test_policy_comparisons_preserve_offered_baskets(self):
        config = DemoConfig(cuisine='Indian', time_range='all_day').model_dump(mode='json')
        offers = []
        for pause in (100, 1000000):
            m = Demo(dict(config, _fast=True, _calibration={'status': 'research', 'policy':
                         dict(overload_pct=100, recovery_pct=100, checks=2, pause_pct=pause)}))
            for _ in range(132):
                m.step()
            offers.append((dict(m.offered_menu_counts), m.online_demand['attempted']))
        self.assertEqual(offers[0], offers[1])

    def test_offered_recipe_times_do_not_depend_on_other_accepted_orders(self):
        config = DemoConfig(cuisine='Indian',daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json')
        offer = {'names': ['Butter Chicken', 'Garlic Naan'], 'seed': 876}
        stages = []
        for extra in (False, True):
            m = Demo(dict(config, _fast=True))
            if extra:
                m.add_ticket('Pickup', 4)
            ticket = m.add_ticket('Pickup', 2, offer=offer)
            stages.append([(t['station'], t['initial_elapsed'], t['initial_hands'])
                           for d in ticket['dishes'] for t in d['tasks']])
        self.assertEqual(stages[0], stages[1])

    def test_import_reconciles_and_keeps_ambiguity(self):
        self.assertEqual(DATA['nonvoid_orders'], 7237)
        self.assertEqual(sum(r['count'] for r in DATA['channels']), 7237)
        self.assertEqual(sum(r['quantity'] for r in CATALOG), DATA['item_quantity'])
        self.assertEqual(len(CATALOG), 184)
        self.assertEqual(DATA['classifications']['unresolved'], 26)
        self.assertEqual(DATA['classifications']['inferred from table'], 1282)
        text = Path('app/data/toast_profile.json').read_text()
        for field in ('Order Id', 'Payment Id', 'Email', 'Phone', 'Tab Name', 'Server'):
            self.assertNotIn('"'+field+'"', text)

    def test_origin_and_service_are_independent(self):
        row = {'Dining Options': 'DoorDash - Takeout', 'Order Source': 'API', 'Table': ''}
        self.assertEqual(classify(row), ('Pickup', 'DoorDash', 'explicit'))
        row.update({'Dining Options': 'Online Ordering - Delivery', 'Order Source': 'Online'})
        self.assertEqual(classify(row), ('Delivery', 'Toast online', 'explicit'))
        row.update({'Dining Options': '', 'Order Source': 'In Store', 'Table': ''})
        self.assertEqual(classify(row), ('Unknown', 'In-store', 'unresolved'))
        row['Table'] = '8'
        self.assertEqual(classify(row), ('Dine-in', 'In-store', 'inferred from table'))
        rng = random.Random(3)
        self.assertNotIn('Grubhub', {origin_for(rng, 5, 18, 'Delivery')[0] for _ in range(500)})

    def test_catalog_respects_document_and_covers_all_sales(self):
        self.assertEqual(BY_NAME['Bone-In Tandoori Chicken']['steps'][0][1], (20, 30))
        from toast_data import CURRY_TIKKA, CURRY_TIKKA_DISHES
        for name in CURRY_TIKKA_DISHES:
            self.assertEqual(BY_NAME[name]['steps'], [('Curry burner', (5, 8), 'continuous')])
            self.assertIn(CURRY_TIKKA, BY_NAME[name]['components'])
        self.assertEqual(BY_NAME['Chicken Makhani']['steps'][-1][2], 'continuous')
        self.assertEqual(BY_NAME['Garlic Naan']['steps'], [('Naan bench', 2, 2), ('Tandoor wall', 2, 0), ('Bread finish', 1, 1)])
        self.assertEqual(BY_NAME['Vegetable Samosa']['steps'][0][0], 'Vegetarian fryer')
        self.assertEqual(BY_NAME['Chicken Samosa']['steps'][0][0], 'Non-vegetarian fryer')
        for recipe in CATALOG:
            self.assertTrue(recipe['steps'])
            self.assertTrue(recipe['basis'])

    def test_combo_included_bread_is_not_added_twice(self):
        m = Demo(dict(DemoConfig(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0).model_dump(mode='json'), _fast=True))
        index = next(i for i, r in enumerate(MENUS['Indian']) if r[0] == 'Vegetarian Combo Dinner')
        t = m.add_ticket('Dine-in', 1, menu_choices=[index])
        self.assertEqual(len(t['dishes']), 1)
        self.assertEqual(sum(task['station'] == 'Naan bench' for task in t['dishes'][0]['tasks']), 1)

    def test_weekday_data_and_defaults(self):
        d = forecast('2026-12-07')
        self.assertAlmostEqual(sum(d['hourly_shares']), 1)
        for shares in d['channel_shares'].values():
            self.assertAlmostEqual(sum(shares), 1)
        cfg = DemoConfig(cuisine='Indian')
        self.assertEqual(cfg.daily_covers, d['diners'])
        self.assertEqual(cfg.scenario, 'expected')
        self.assertEqual(cfg.intervention, 'auto')

    def test_required_interventions_and_passive_cooking(self):
        m = Demo(dict(DemoConfig(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0).model_dump(mode='json'), _fast=True))
        m.tasks.clear()
        active = m.new_task('Curry burner', 5, 'continuous')
        passive = m.new_task('Tandoor', 5, 2)
        m._produce()
        self.assertEqual(passive['hands'], 1)  # unloading is still owed
        previous = active['elapsed']
        with patch.object(m, 'workers', return_value=[]):
            m._produce()
        self.assertEqual(active['elapsed'], previous)
        self.assertEqual(passive['elapsed'], 3)
        with patch.object(m, 'workers', return_value=[]):
            for _ in range(5):
                m._produce()
        self.assertEqual(passive['status'], 'active')
        self.assertGreater(passive['elapsed'], 0)
        m._produce()
        self.assertEqual(passive['status'], 'done')

    def test_origin_is_retained_in_ticket_and_notification(self):
        m = Demo(dict(DemoConfig(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0).model_dump(mode='json'), _fast=True))
        m.policy = dict(overload_pct=100, recovery_pct=100, checks=2, pause_pct=100, pause_checks=2)
        t = m.add_ticket('Pickup', 1, menu_choices=['Chicken Tikka Masala'], origin='DoorDash', classification='explicit')
        self.assertEqual(t['provider'], 'DoorDash')
        snapshot = m.kitchen_snapshot()['tickets'][0]
        self.assertEqual((snapshot['origin'], snapshot['channel']), ('DoorDash', 'Pickup'))
        for _ in range(3):
            m.add_ticket('Delivery', 5, menu_choices=['Chicken Tikka Masala']*5, origin='Uber Eats', classification='explicit')
            m.step()
        self.assertTrue(m.pending)
        payload = m.pending[0]['payload']
        self.assertEqual(sum(payload['orders_by_origin'].values()), payload['open_tickets'])
        self.assertIn('DoorDash', payload['orders_by_origin'])
        self.assertFalse(m.ordering_paused)

    def test_experiment_reproducibility_and_cancellation(self):
        config = DemoConfig(cuisine='Indian').model_dump(mode='json')
        self.assertEqual(run_trial(config, 42), run_trial(config, 42))
        job = {'cancel': True}
        execute(job, config, 10)
        self.assertEqual(job['status'], 'cancelled')

    def test_fast_scheduler_matches_unoptimized_completed_work(self):
        config = DemoConfig(cuisine='Indian', daily_covers=0, pickup_orders=0, delivery_orders=0).model_dump(mode='json')
        normal, fast = Demo(config), Demo(dict(config, _fast=True))
        for m in (normal, fast):
            m.add_ticket('Pickup', 2, menu_choices=['Chicken Tikka Masala', 'Chicken Madras'], origin='Toast online', classification='explicit')
            for _ in range(100):
                m.minute += 1
                m._produce()
        self.assertEqual(normal.completed_durations, fast.completed_durations)
        self.assertEqual(normal.served_tickets, fast.served_tickets)
        self.assertEqual(normal.stock, fast.stock)

    def test_api_catalog_documentation_and_closed_experiment(self):
        with TestClient(app) as client:
            recipes = client.get('/api/config').json()['profiles']['Indian']['recipes']
            self.assertEqual(len(recipes), 184)
            self.assertEqual(client.get('/documentation').status_code, 200)
            self.assertEqual(client.post('/api/experiments', json={'cuisine': 'Indian', 'service_date': '2026-11-17'}).status_code, 422)
            self.assertEqual(client.post('/api/experiments', json={'runs': 10001}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
