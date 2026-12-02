import unittest
from unittest.mock import patch
from toast_data import DATA, aggregate, forecast
from main import DemoConfig
from experiments import run_trial


class SeasonalDemandTests(unittest.TestCase):
    def test_project_date_uses_first_december_monday(self):
        result = forecast('2026-12-07')
        self.assertEqual(result['basis']['baseline_date'], '2025-12-01')
        self.assertEqual(result['basis']['comparison_dates'], ['2025-12-08'])
        self.assertEqual([result[k] for k in ('diners','pickup','delivery')], [28,13,59])
        baseline = aggregate([('2025-12-01', DATA['days']['2025-12-01'])])
        for key in ('hourly_shares','channel_shares','party_sizes','bins','mean_sales'):
            self.assertEqual(result[key], baseline[key])
        self.assertEqual(result['basis']['growth_pct'], 0)

    def test_second_monday_uses_second_prior_year_monday(self):
        self.assertEqual(forecast('2026-12-14')['basis']['baseline_date'], '2025-12-08')

    def test_missing_exact_date_is_labeled(self):
        result = forecast('2026-12-21')
        self.assertEqual(result['basis']['baseline_date'], '2025-12-08')
        self.assertIn('Fallback:', result['basis']['method'])
        self.assertIsNone(forecast('2026-01-05')['basis']['baseline_date'])
        self.assertIn('Fallback:', forecast('2026-01-05')['basis']['method'])

    def test_experiment_preserves_baseline_and_explicit_overrides(self):
        config = DemoConfig(cuisine='Indian', daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json')
        result = run_trial(config,42)
        self.assertEqual(result['historical_date_sampled'],'2025-12-01')
        self.assertEqual(result['accepted'],0)
        from workflow import Demo
        with patch('experiments.Demo', wraps=Demo) as construct:
            run_trial(DemoConfig(cuisine='Indian').model_dump(mode='json'),43,cancel=lambda:True)
        used=construct.call_args.args[0]
        self.assertEqual([used[k] for k in ('daily_covers','pickup_orders','delivery_orders')],[28,13,59])
