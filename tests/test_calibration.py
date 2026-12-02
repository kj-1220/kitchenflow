"""Calibration must alter decisions without altering physical capacity or fitting to flags."""
import unittest
from unittest.mock import patch

import calibration
from main import DemoConfig, calibrated_config
from fastapi import HTTPException
from workflow import Demo


class CalibrationTests(unittest.TestCase):
    def config(self, **kwargs):
        return DemoConfig(cuisine='American', **kwargs).model_dump(mode='json')

    def test_uncached_startup_never_builds_calibration(self):
        from fastapi.testclient import TestClient
        from main import app
        with patch.object(calibration, 'read', return_value=None), patch.object(calibration, 'build', side_effect=AssertionError('Startup must not calibrate')) as build:
            with TestClient(app) as client:
                response = client.post('/api/demo', json={'cuisine': 'American', 'time_range': 'all_day'})
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.json()['calibration'])
            build.assert_not_called()

    def test_fingerprint_tracks_inputs_but_not_playback_seed_or_view(self):
        base = self.config()
        self.assertEqual(calibration.identity(base)[0], calibration.identity(dict(base, seed=123, time_range='dinner'))[0])
        for field, value in [('delivery_orders', 7), ('cooks', 10), ('service_date', '2026-12-10'), ('scenario', 'dinner_rush')]:
            self.assertNotEqual(calibration.identity(base)[0], calibration.identity(dict(base, **{field: value}))[0])



    def test_demand_sensitivity_does_not_add_staff_equipment_or_opening_stock(self):
        c = self.config(time_range='all_day')
        base, varied = Demo(c), Demo(dict(c, _demand_scale=1.4, _online_scale=1.25))
        self.assertEqual(base.specs, varied.specs)
        self.assertEqual(base.workers(), varied.workers())
        self.assertEqual(base.stock, varied.stock)
        self.assertEqual(base.plan, varied.plan)

    def test_fitted_threshold_changes_actual_controller_decision(self):
        c = self.config(daily_covers=0, pickup_orders=0, delivery_orders=0)
        legacy = Demo(c)
        fitted = Demo(dict(c, _calibration=dict(status='calibrated', policy=dict(overload_pct=60, recovery_pct=50, checks=1))))
        for model in (legacy, fitted):
            k = model.kitchen_snapshot()
            k.update(unfinished_work=20)
            k['capacity'].update(pressure_pct=80, incoming_pct=80, backlog_pct=80)
            with patch.object(model, '_minute'), patch.object(model, 'kitchen_snapshot', return_value=k), patch.object(model, 'accepted_deadline_risk', return_value=False):
                model.step()
        self.assertFalse(legacy.overloaded)
        self.assertTrue(fitted.overloaded)
        self.assertEqual(fitted.platform_statuses()['DoorDash']['state'], 'Busy Mode')

    def test_stale_or_wrong_calibration_cannot_start_a_calibrated_service(self):
        c = DemoConfig(cuisine='American', calibration_id='wrong')
        with patch.object(calibration, 'read', return_value=None):
            with self.assertRaises(HTTPException) as error:
                calibrated_config(c)
        self.assertEqual(error.exception.status_code, 409)



    def test_calibrated_playback_and_fast_scheduler_match(self):
        config = self.config(daily_covers=12, pickup_orders=8, delivery_orders=8, time_range='all_day')
        config['_calibration'] = dict(status='calibrated', policy=dict(overload_pct=60, recovery_pct=48, checks=1))
        models = [Demo(config), Demo(dict(config, _fast=True))]
        for model in models:
            for _ in range(200):
                model.step()
                if model.complete:
                    break
        self.assertTrue(all(m.complete for m in models))
        self.assertEqual(models[0].served_tickets, models[1].served_tickets)
        self.assertEqual(models[0].completed_durations, models[1].completed_durations)
        self.assertEqual(models[0].control_history, models[1].control_history)

    def test_comparison_normalizes_intervention_before_running(self):
        from operating_policy import run, baseline_policy
        from unittest.mock import MagicMock
        import workflow
        fake = MagicMock()
        fake.completed_durations = []
        fake.recovery_counts = {}
        fake.served_tickets = 0
        fake.online_demand = __import__('collections').Counter()
        fake.offered_menu_counts = {}
        fake.minute = fake.close_minute = 0
        fake.unseated = 0
        fake.complete = True
        with patch.object(workflow, 'Demo', return_value=fake) as constructor:
            run(self.config(intervention='monitor'), baseline_policy('American'), 42)
        self.assertEqual(constructor.call_args.args[0]['intervention'], 'auto')

    def test_sampler_source_is_fingerprinted(self):
        from pathlib import Path
        read_bytes = Path.read_bytes
        before = calibration.identity(self.config())[0]
        with patch.object(Path, 'read_bytes', lambda path: read_bytes(path) + (b'changed' if path.name == 'kitchenflow.py' else b'')):
            self.assertNotEqual(before, calibration.identity(self.config())[0])
