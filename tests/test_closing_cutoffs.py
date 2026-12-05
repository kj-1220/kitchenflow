import unittest
from unittest.mock import patch
from main import DemoConfig
from workflow import Demo

class ClosingCutoffs(unittest.TestCase):
    def test_cutoffs_stop_new_demand_generation(self):
        model = Demo(DemoConfig(cuisine='American', daily_covers=0, pickup_orders=0,
                                delivery_orders=0).model_dump(mode='json'))
        model.minute = model.seating_cutoff - 1
        model.guest_arrivals = 2
        model.waitlist.append({'arrived': model.seating_cutoff - 1, 'size': 2})
        with patch('workflow.sample_poisson', side_effect=[1, 0]) as sample:
            with patch.object(model, 'assess_admission', return_value={'accepted': False, 'reason': 'Fixture'}):
                model._minute()
                model.minute = model.order_cutoff - 1
                model._minute()

        demand = model.snapshot()['online_demand']
        guests = model.kitchen_snapshot()['service_admission']
        self.assertEqual(sample.call_count, 2)
        self.assertEqual(demand['attempted'], 1)
        self.assertEqual(demand['unavailable'], 1)
        self.assertNotIn('closed', demand)
        self.assertEqual(demand['direct_pickup_refused'], 1)
        self.assertEqual(guests['guest_arrivals'], 2)
        self.assertEqual(guests['unseated_guests'], 2)

    def test_both_restaurants_stop_seating_and_orders_and_finish_accepted_work(self):
        for cuisine in ('Indian', 'American'):
            with self.subTest(cuisine=cuisine):
                config = DemoConfig(cuisine=cuisine, time_range='all_day', scenario='dinner_rush').model_dump(mode='json')
                config['_fast'] = True
                model = Demo(config)
                self.assertEqual(model.policy['pause_pct'], 100 if cuisine == 'Indian' else 250)
                seated = accepted = None
                for _ in range(432):
                    state = model.step()
                    if model.minute >= model.seating_cutoff:
                        if seated is None: seated = model.guests_seated_total
                        self.assertEqual(seated, model.guests_seated_total)
                    if model.minute >= model.order_cutoff:
                        if accepted is None: accepted = model.served_tickets + state['kitchen']['open_tickets']
                        self.assertEqual(accepted, model.served_tickets + state['kitchen']['open_tickets'])
                        self.assertTrue(state['intake_closed'])
                        self.assertTrue(all(v['state'] == 'Closed' for v in state['ordering_controls'].values()))
                    if state['complete']: break
                self.assertTrue(state['complete'])
                self.assertTrue(all(t['created'] < model.order_cutoff for t in model.tickets))
                self.assertTrue(all(t['ready'] is not None for t in model.tickets))
                self.assertEqual(model.served_tickets, accepted)
