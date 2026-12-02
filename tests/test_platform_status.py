import unittest
from fastapi.testclient import TestClient
from main import app, DemoConfig
from workflow import Demo


class PlatformStatusTests(unittest.TestCase):
    def test_selected_period_preserves_full_day_kitchen_and_applied_states(self):
        with TestClient(app) as client:
            full = client.post('/api/demo', json={'cuisine': 'American', 'time_range': 'all_day'}).json()
            sid = full['session_id']
            for period, target in [('afternoon', 840), ('dinner', 1020)]:
                while full['kitchen']['minute'] < target:
                    full = client.post(f'/api/demo/{sid}/step', json={}).json()
                selected = client.post('/api/demo', json={'cuisine': 'American', 'time_range': period}).json()
                self.assertEqual(selected['kitchen'], full['kitchen'])
                self.assertEqual(selected['ordering_controls'], full['ordering_controls'])
                self.assertEqual(selected['pending_controls'], full['pending_controls'])

    def test_busy_requires_explicit_timing(self):
        with TestClient(app) as client:
            result = client.post('/api/demo', json={'cuisine': 'Indian', 'intervention': 'busy'})
            self.assertEqual(result.status_code, 422)

    def test_busy_expiry_recovery_and_closure(self):
        model = Demo(DemoConfig(cuisine='Indian', intervention='busy', busy_extra_minutes=10,
                                busy_duration_minutes=30, daily_covers=0,
                                pickup_orders=0, delivery_orders=0).model_dump(mode='json'))
        self.assertTrue(all(c['state'] == 'Accepting Orders' for c in model.platform_statuses().values()))
        model.platforms['DoorDash']['busy_until'] = model.minute + 30
        controls = model.platform_statuses()
        self.assertEqual(controls['DoorDash']['state'], 'Busy Mode')
        self.assertEqual(controls['DoorDash']['extra_minutes'], 10)
        self.assertEqual(controls['Uber Eats']['state'], 'Accepting Orders')
        self.assertEqual(controls['Grubhub']['effect'], 'Delivery ETA')
        model.minute += 30
        self.assertEqual(model.platform_statuses()['DoorDash']['state'], 'Accepting Orders')
        model.ordering_paused = True
        self.assertEqual(model.platform_statuses()['DoorDash']['state'], 'Paused')
        model.minute = model.close_minute
        self.assertTrue(all(c['state'] == 'Closed' for c in model.platform_statuses().values()))

    def test_busy_applied_only_after_receiver_update_and_cleared_on_recovery(self):
        import main
        with TestClient(app) as client:
            response = client.post('/api/demo', json={'cuisine':'Indian', 'intervention':'busy',
                'busy_extra_minutes':10, 'busy_duration_minutes':30})
            sid = response.json()['session_id']
            for _ in range(60):
                state = client.post(f'/api/demo/{sid}/step?deliver_notifications=false',json={}).json()
                if state['pending_notifications']:
                    break
            self.assertTrue(state['pending_notifications'])
            self.assertTrue(all(c['state']=='Accepting Orders' for c in state['ordering_controls'].values()))
            state = client.post(f'/api/demo/{sid}/step',json={}).json()
            self.assertTrue(all(c['state']=='Busy Mode' for c in state['ordering_controls'].values()))
            # Send a matching pending recovery event to exercise the receiver's reversal.
            model = main.sessions[sid]
            if isinstance(model, dict): model = model['demo']
            payload = dict(next(e['details'] for e in reversed(state['events']) if e['kind']=='NOTIFY'))
            payload.update(state='NORMAL', notification_id='recovery-test')
            model.pending.append({'payload':payload,'remaining':['DoorDash']})
            result = client.post('/api/mock/platforms/DoorDash/notifications',json={'session_id':sid,**payload})
            self.assertEqual(result.status_code,200)
            self.assertEqual(model.platform_statuses()['DoorDash']['state'],'Accepting Orders')

    def test_automatic_policy_waits_then_pauses_and_recovers(self):
        from unittest.mock import patch
        model = Demo(DemoConfig(cuisine='Indian',intervention='auto',daily_covers=0,
                                pickup_orders=0,delivery_orders=0).model_dump(mode='json'))
        model.policy = dict(overload_pct=100, recovery_pct=100, checks=2, pause_pct=100, pause_checks=2)
        base = model.kitchen_snapshot()
        def tick(): model.minute += 1
        for i in range(4):
            snapshot = dict(base,unfinished_work=10*(i+1),capacity=dict(base['capacity'],pressure_pct=200,incoming_pct=200,backlog_pct=200))
            with patch.object(model,'_minute',side_effect=tick),patch.object(model,'kitchen_snapshot',return_value=snapshot), patch.object(model,'delivery_admission_available',return_value=i<3):
                model.step()
            self.assertEqual(model.ordering_paused,i==3)
        for i in range(2):
            snapshot = dict(base,unfinished_work=0,capacity=dict(base['capacity'],pressure_pct=0,incoming_pct=0,backlog_pct=0))
            with patch.object(model,'_minute',side_effect=tick),patch.object(model,'kitchen_snapshot',return_value=snapshot),patch.object(model,'delivery_admission_available',return_value=True):
                model.step()
        self.assertFalse(model.ordering_paused)
        self.assertFalse(model.overloaded)
