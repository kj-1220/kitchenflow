import unittest
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
import main
from workflow import Demo


class AutomaticControlTests(unittest.TestCase):
    def setUp(self):
        self.context=TestClient(main.app)
        self.client=self.context.__enter__()
        self.sid=self.client.post('/api/demo',json={'cuisine':'Indian','daily_covers':0,'pickup_orders':0,'delivery_orders':0}).json()['session_id']
        self.model=main.sessions[self.sid]['demo']
        # Fixed policy isolates acknowledgement/retry behavior from deployed thresholds.
        self.model.policy = dict(overload_pct=100, recovery_pct=100, checks=2, pause_pct=100, pause_checks=2)
        self.base=self.model.kitchen_snapshot()

    def tearDown(self):
        self.context.__exit__(None,None,None)

    def check(self, work, pressure=200, dispatch=True, fits=True):
        snapshot=dict(self.base,unfinished_work=work,capacity=dict(self.base['capacity'],pressure_pct=pressure,incoming_pct=pressure,backlog_pct=pressure))
        def minute():self.model.minute+=1
        with patch.object(self.model,'_minute',side_effect=minute),patch.object(self.model,'kitchen_snapshot',return_value=snapshot), patch.object(self.model,'delivery_admission_available',return_value=fits):
            response=self.client.post(f'/api/demo/{self.sid}/step?deliver_notifications={str(dispatch).lower()}',json={})
        self.assertEqual(response.status_code,200)
        return response.json()

    def test_defaults_and_real_state_changes_are_per_app(self):
        self.assertEqual(self.model.config['intervention'],'auto')
        self.check(10,dispatch=False)
        state=self.check(20,dispatch=False)
        self.assertTrue(all(c['state']=='Accepting Orders' for c in state['ordering_controls'].values()))
        payload=self.model.pending_controls[0]['payload']
        response=self.client.post('/api/mock/platforms/DoorDash/status',json={'session_id':self.sid,**payload})
        self.assertEqual(response.status_code,200)
        states=self.model.platform_statuses()
        self.assertEqual(states['DoorDash']['state'],'Busy Mode')
        self.assertEqual(states['Uber Eats']['state'],'Accepting Orders')
        count=len(self.model.control_history)
        self.client.post('/api/mock/platforms/DoorDash/status',json={'session_id':self.sid,**payload})
        self.assertEqual(len(self.model.control_history),count)

    def test_failed_app_update_stays_pending_and_retries(self):
        self.check(10)
        original=httpx.AsyncClient.post
        async def selective(client,url,*args,**kwargs):
            if '/Uber Eats/status' in url:raise httpx.ConnectError('Receiver unavailable')
            return await original(client,url,*args,**kwargs)
        with patch.object(httpx.AsyncClient,'post',new=selective):
            state=self.check(20)
        self.assertEqual(state['ordering_controls']['DoorDash']['state'],'Busy Mode')
        self.assertEqual(state['ordering_controls']['Uber Eats']['state'],'Accepting Orders')
        self.assertTrue(state['ordering_controls']['Uber Eats']['pending'])
        state=self.check(30)
        self.assertEqual(state['ordering_controls']['Uber Eats']['state'],'Busy Mode')
        state=self.check(40,fits=False)
        self.assertTrue(all(c['state']=='Paused' for c in state['ordering_controls'].values()))
        self.check(0,pressure=0)
        state=self.check(0,pressure=0)
        self.assertTrue(all(c['state']=='Accepting Orders' for c in state['ordering_controls'].values()))
        self.assertEqual([r['state'] for r in state['control_history'] if r['platform']=='DoorDash'],['Busy Mode','Paused','Busy Mode','Accepting Orders'])

    def test_reopening_waits_for_a_feasible_schedule(self):
        for work in [10,20,30,40]: self.check(work,fits=work<40)
        self.check(30, pressure=150,fits=False)
        state = self.check(20, pressure=150,fits=False)
        self.assertTrue(all(c['state'] == 'Paused' for c in state['ordering_controls'].values()))
        self.check(10, pressure=80)
        state = self.check(0, pressure=80)
        self.assertTrue(all(c['state'] == 'Accepting Orders' for c in state['ordering_controls'].values()))

    def test_failed_reopening_remains_paused_until_provider_acknowledges(self):
        for work in [10,20,30,40]: self.check(work,fits=work<40)
        self.check(30, pressure=80,fits=False)
        original = httpx.AsyncClient.post
        async def selective(client, url, *args, **kwargs):
            if '/Uber Eats/status' in url: raise httpx.ConnectError('Receiver unavailable')
            return await original(client, url, *args, **kwargs)
        with patch.object(httpx.AsyncClient, 'post', new=selective):
            state = self.check(20, pressure=80)
        self.assertEqual(state['ordering_controls']['DoorDash']['state'], 'Accepting Orders')
        self.assertEqual(state['ordering_controls']['Uber Eats']['state'], 'Paused')
        self.assertTrue(state['ordering_controls']['Uber Eats']['pending'])
        state = self.check(15, pressure=80)
        self.assertEqual(state['ordering_controls']['Uber Eats']['state'], 'Accepting Orders')
        self.assertFalse(state['ordering_controls']['Uber Eats']['pending'])

    def test_order_outcomes_use_applied_provider_state_and_reconcile(self):
        model = self.model
        model.control_target = 'Busy Mode'
        before = dict(model.online_demand)
        for state in ('Accepting Orders', 'Busy Mode', 'Paused'):
            model.platforms['Uber Eats']['order_state'] = state
            model.platforms['Uber Eats']['busy_until'] = model.close_minute if state == 'Busy Mode' else None
            with patch('workflow.sample_poisson', side_effect=[0,0,1,0]), patch('workflow.origin_for', return_value=('Uber Eats','explicit')), patch.object(model, '_produce'), patch.object(model, 'assess_admission', return_value={'accepted': True}):
                model._minute()
        for key, expected in [('attempted',3), ('accepted',2), ('accepted_normal',1), ('accepted_busy',1), ('unavailable',1)]:
            self.assertEqual(model.online_demand[key]-before.get(key,0), expected)

    def test_late_command_cannot_overtake_an_earlier_one(self):
        for work in [10,20,30,40]:self.check(work,dispatch=False,fits=work<40)
        latest=self.model.pending_controls[-1]['payload']
        response=self.client.post('/api/mock/platforms/Uber Eats/status',json={'session_id':self.sid,**latest})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.model.platform_statuses()['Uber Eats']['state'],'Accepting Orders')

    def test_pause_only_blocks_the_app_that_is_paused(self):
        m=self.model
        m.platforms['DoorDash']['order_state']='Paused'
        for provider,accepted in [('DoorDash',0),('Uber Eats',1),('Toast online',1)]:
            before=m.online_demand['accepted']
            with patch('workflow.sample_poisson',side_effect=[0,0,1,0]),patch('workflow.origin_for',return_value=(provider,'explicit')),patch.object(m,'_produce'),patch.object(m,'assess_admission',return_value={'accepted':True}):
                m._minute()
            self.assertEqual(m.online_demand['accepted']-before,accepted)

class PlaybackExperimentParityTests(unittest.TestCase):
    def test_dinner_carries_the_same_controlled_work_as_all_day(self):
        config = main.DemoConfig().model_dump(mode='json')
        dinner = Demo(dict(config, _fast=True))
        all_day = Demo(dict(config, time_range='all_day', _fast=True))
        while all_day.minute < dinner.minute:
            all_day.step()
        self.assertEqual(dinner.online_demand, all_day.online_demand)
        self.assertEqual(dinner.completed_durations, all_day.completed_durations)
        self.assertEqual(dinner.control_history, all_day.control_history)
        self.assertEqual(dinner.stock, all_day.stock)

    def test_automatic_playback_and_fast_trials_match(self):
        config=main.DemoConfig(cuisine='Indian').model_dump(mode='json')
        playback=Demo(config)
        playback.external_platform_control=True
        fast=Demo(dict(config,_fast=True))
        for model in (playback,fast):
            for _ in range(200):
                model.step()
                if model.external_platform_control:
                    for command in model.pending_controls:
                        for provider in list(command['remaining']):
                            model.apply_platform_control(provider,command['payload'])
                if model.complete:break
            self.assertTrue(model.complete)
        self.assertEqual(playback.minute,fast.minute)
        self.assertEqual(playback.completed_durations,fast.completed_durations)
        self.assertEqual(playback.online_demand,fast.online_demand)
        self.assertEqual(playback.control_history,fast.control_history)
        self.assertEqual(playback.stock,fast.stock)

class AuditRegressionTests(unittest.TestCase):
    def test_defaults_and_date_validation(self):
        with TestClient(main.app) as client:
            plan = client.post('/api/plan', json={}).json()
            self.assertEqual(plan['cuisine'], 'Indian')
            self.assertEqual(plan['demand_basis']['baseline_date'], '2025-12-01')
            self.assertNotIn('forecast_sales', plan)
            self.assertEqual(client.post('/api/plan', json={'service_date': '0001-01-01'}).status_code, 422)
            config = client.get('/api/config').json()
            self.assertEqual(config['profiles']['Indian']['hourly_shares'], plan['hourly_shares'])

    def test_american_delivery_checks_origin_before_acceptance(self):
        model = Demo(main.DemoConfig(cuisine='American', daily_covers=0, pickup_orders=0,
                                    delivery_orders=0).model_dump(mode='json'))
        model.platforms['DoorDash']['order_state'] = 'Paused'
        with patch('workflow.sample_poisson', side_effect=[0, 0, 1]), \
             patch.object(model.origin_rng, 'choice', return_value='DoorDash'), patch.object(model, '_produce'), patch.object(model, 'assess_admission', return_value={'accepted': True}):
            model._minute()
        self.assertEqual(model.online_demand['unavailable'], 1)
        self.assertEqual(model.online_demand['accepted'], 0)

    def test_notifications_are_ordered_independent_and_require_receiver_evidence(self):
        with TestClient(main.app) as client:
            sid = client.post('/api/demo', json={'daily_covers': 0, 'pickup_orders': 0, 'delivery_orders': 0}).json()['session_id']
            model = main.sessions[sid]['demo']
            for index, state in enumerate(['OVERLOADED', 'NORMAL']):
                model.pending.append({'payload': {'notification_id': str(index), 'state': state,
                    'observed_at': '5:00 PM', 'clearance_minutes': 0, 'open_tickets': 0, 'cooks': 3,
                    'resource_pressure_pct': 0, 'orders_by_origin': {}, 'orders_by_service': {}},
                    'remaining': list(main.PLATFORM_NAMES)})
            response = client.post('/api/mock/platforms/DoorDash/notifications',
                json={'session_id': sid, **model.pending[-1]['payload']})
            self.assertEqual(response.status_code, 409)
            original = httpx.AsyncClient.post
            async def selective(connection, url, **kwargs):
                if '/Uber Eats/notifications' in url:
                    return httpx.Response(200, request=httpx.Request('POST', 'http://testserver'), json={
                        'acknowledged': True, 'platform': 'Uber Eats', **kwargs['json']})
                return await original(connection, url, **kwargs)
            with patch.object(httpx.AsyncClient, 'post', new=selective):
                state = client.post(f'/api/demo/{sid}/step').json()
            self.assertEqual(state['platforms']['DoorDash']['last_notification'], 'NORMAL')
            self.assertEqual(state['platforms']['Grubhub']['last_notification'], 'NORMAL')
            self.assertIsNone(state['platforms']['Uber Eats']['last_notification'])
            self.assertEqual(state['pending_notifications'], 2)
            state = client.post(f'/api/demo/{sid}/step').json()
            self.assertEqual(state['pending_notifications'], 0)

    def test_readiness_is_in_the_same_step_snapshot(self):
        model = Demo(main.DemoConfig(daily_covers=0, pickup_orders=0, delivery_orders=0).model_dump(mode='json'))
        ticket = model.add_ticket('Pickup', 1, menu_choices=['Chicken Tikka Masala'])
        snapshot = model.step()
        visible = next(t for t in snapshot['kitchen']['tickets'] if t['id'] == ticket['id'])
        self.assertIsNotNone(visible['current_estimate'])
        self.assertEqual(visible['current_estimate'], ticket['current_estimate'])

    def test_failed_closure_keeps_applied_provider_state_and_local_intake_closed(self):
        model = Demo(main.DemoConfig(time_range='all_day', daily_covers=0,
                                    pickup_orders=0, delivery_orders=0).model_dump(mode='json'))
        model.external_platform_control = True
        model.minute = model.order_cutoff-5
        with patch.object(model, '_minute', side_effect=lambda: setattr(model, 'minute', model.minute+1)):
            state = model.step()
        self.assertTrue(state['intake_closed'])
        self.assertEqual(state['ordering_controls']['DoorDash']['state'], 'Accepting Orders')
        self.assertTrue(state['ordering_controls']['DoorDash']['pending'])
        command = model.pending_controls[-1]['payload']
        model.apply_platform_control('DoorDash', command)
        self.assertEqual(model.platform_statuses()['DoorDash']['state'], 'Closed')
        self.assertEqual(model.platform_statuses()['Uber Eats']['state'], 'Accepting Orders')
