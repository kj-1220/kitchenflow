import unittest
from main import DemoConfig
from workflow import Demo

class ClosingCutoffs(unittest.TestCase):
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
