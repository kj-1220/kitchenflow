"""Scenario inputs, finite batches and user-specified service limits."""
import unittest
from collections import Counter
from main import DemoConfig
from workflow import Demo, PACKING_HANDOFF_MINUTES, make_plan
from american import CATALOG, FRIES, FRIES_BATCH, WEEKLY_TARGETS


class AmericanTests(unittest.TestCase):
    def test_deadline_signal_uses_accepted_commitments_across_channels(self):
        for channel in ('Dine-in', 'Pickup', 'Delivery'):
            model = self.empty()
            self.assertFalse(model.accepted_deadline_risk())
            ticket = model.add_ticket(channel, 1, menu_choices=[0])
            self.assertFalse(model.accepted_deadline_risk())
            if channel == 'Pickup':
                ticket['created'] = model.minute - 88
            else:
                ticket['service_limit_at'] = model.minute + 1
            before = [(t['status'], t['elapsed'], t['hands']) for t in model.tasks]
            self.assertTrue(model.accepted_deadline_risk())
            self.assertEqual(before, [(t['status'], t['elapsed'], t['hands']) for t in model.tasks])
            self.assertIsNone(ticket['ready'])

    def empty(self):
        return Demo(DemoConfig(cuisine='American', daily_covers=0, pickup_orders=0,
                               delivery_orders=0).model_dump(mode='json'))

    def test_weekly_demand_and_fixed_staffing(self):
        for i, expected in enumerate(WEEKLY_TARGETS):
            plan = make_plan('American', service_date=f'2026-12-{7+i:02}')
            self.assertEqual([plan[k] for k in ('diners', 'pickup', 'delivery')], list(expected.values()))
            self.assertEqual(plan['history'], [])
            self.assertEqual((plan['lunch_cooks'], plan['dinner_cooks']), (8, 14))
            for shares in plan['channel_shares'].values():
                self.assertAlmostEqual(sum(shares), 1)
        self.assertGreater(WEEKLY_TARGETS[0]['delivery_orders'], WEEKLY_TARGETS[5]['delivery_orders'])
        self.assertGreater(WEEKLY_TARGETS[5]['daily_covers'], WEEKLY_TARGETS[0]['daily_covers'])

    def test_large_wings_use_mass_limited_baskets_then_finish_and_pack(self):
        model = self.empty()
        index = next(i for i, r in enumerate(CATALOG) if r['name'] == 'Bone-in wings · 18 pieces')
        ticket = model.add_ticket('Pickup', 1, menu_choices=[index])
        tasks = ticket['dishes'][0]['tasks']
        fry = [t for t in tasks if t['station'] == 'Fry']
        sauce = [t for t in tasks if t['station'] == 'Sauce / finish']
        self.assertEqual(len(fry), 1)
        self.assertEqual(len(sauce), 1)
        self.assertEqual(fry[0]['wing_pieces'], 18)
        self.assertEqual(sauce[0]['initial_hands'], 4.5)
        initial = model.stock['Sauce portions']
        for _ in range(100):
            model.minute += 1
            model._produce()
            active = Counter(t['station'] for t in model.tasks if t['status'] == 'active')
            self.assertTrue(all(n <= model.specs[k]['slots'] for k, n in active.items()))
            self.assertTrue(all(w['minutes_used'] <= 1.00001 for w in model.worker_activity))
            if ticket['ready'] is not None:
                break
        self.assertEqual(model.stock['Sauce portions'], initial-3)
        for first, second in zip(fry, sauce):
            self.assertGreater(second['finished_at'], first['finished_at'])
        self.assertEqual(ticket['ready'], ticket['finish_task']['finished_at'])
        self.assertEqual(ticket['finish_task']['station'], 'Packing')
        self.assertNotIn('target_minutes', ticket)
        self.assertNotIn('due_at', ticket)
        self.assertNotIn('service_limit_at', ticket)

    def test_shared_basket_preserves_load_labor_and_separate_finishing(self):
        m = self.empty()
        choices = [4, 6, 4, 7]  # bone-in 6 + 18 fit; another 6 and boneless remain separate
        tickets = [m.add_ticket('Pickup', 1, menu_choices=[i]) for i in choices]
        before = sum(t['hands'] for t in m.tasks)
        m.minute += 1
        m._produce()
        fry = [t for t in m.tasks if t['station'] == 'Fry']
        self.assertEqual(sum(t['status'] == 'active' for t in fry), 3)
        leader = next(t for t in fry if t.get('batch_members'))
        self.assertEqual(leader['batch_pieces'], 24)
        self.assertEqual(len(leader['batch_members']), 1)
        self.assertAlmostEqual(before-sum(t['hands'] for t in m.tasks),
                               sum(w['minutes_used'] for w in m.worker_activity))
        late = m.add_ticket('Pickup', 1, menu_choices=[4])
        for _ in range(60):
            m.minute += 1
            m._produce()
            self.assertTrue(all(w['minutes_used'] <= 1 for w in m.worker_activity))
            self.assertLessEqual(sum(t['status'] == 'active' for t in fry), m.specs['Fry']['slots'])
        self.assertTrue(all(t['ready'] is not None for t in tickets+[late]))
        self.assertNotIn(late['dishes'][0]['tasks'][0]['id'], leader['batch_members'])
        for t in tickets:
            cook, finish = t['dishes'][0]['tasks'][:2]
            self.assertGreater(finish['finished_at'], cook['finished_at'])
        self.assertEqual(m.stock['Sauce portions'], 120-7)

    def test_burgers_and_fries_share_one_fryer_batch(self):
        model = self.empty()
        names = ('Fries', 'Loaded fries', 'Burger & fries')
        indices = [next(i for i, recipe in enumerate(CATALOG) if recipe['name'] == name) for name in names]
        tickets = [model.add_ticket('Pickup', 1, menu_choices=[i]) for i in indices]
        assemblies = [ticket['dishes'][0]['tasks'][-1] for ticket in tickets]
        burger_grill = tickets[-1]['dishes'][0]['tasks'][0]
        for _ in range(12):
            model.minute += 1
            model._produce()
            if all(expo['status'] == 'done' for expo in assemblies):
                break

        batch, = (task for task in model.tasks if task['station'] == 'Fry')
        self.assertEqual(batch['component'], FRIES)
        self.assertEqual(batch['batch_yield'], FRIES_BATCH['yield'])
        self.assertEqual(batch['initial_hands'], FRIES_BATCH['hands'])
        self.assertEqual(model.stock[FRIES], FRIES_BATCH['yield'] - len(tickets))
        self.assertTrue(all(expo['ingredients_reserved'] for expo in assemblies))
        self.assertGreater(assemblies[-1]['started_at'], burger_grill['finished_at'])
        self.assertEqual(batch['finished_at'] - batch['started_at'] + 1, FRIES_BATCH['elapsed'])

        expires_at = batch['finished_at'] + FRIES_BATCH['hold_minutes']
        while model.minute < expires_at:
            self.assertGreater(model.stock[FRIES], 0)
            model.minute += 1
            model._produce()
        self.assertEqual(model.stock[FRIES], 0)
        model.specs['Fry']['slots'] = 1
        blocker = model.new_task('Fry', 3, 0)
        model.minute += 1
        model._produce()
        late = model.add_ticket('Pickup', 1, menu_choices=[indices[0]])
        model.minute += 1
        model._produce()
        self.assertEqual(blocker['status'], 'active')
        self.assertEqual(late['dishes'][0]['tasks'][-1]['status'], 'waiting')
        self.assertTrue(any(task['component'] == FRIES and task['status'] == 'waiting' for task in model.tasks))
        for _ in range(15):
            model.minute += 1
            model._produce()
        self.assertIsNotNone(late['ready'])

    def test_final_packing_uses_one_bench_and_twenty_seconds_per_ticket(self):
        model = self.empty()
        pickup = model.add_ticket('Pickup', 1, menu_choices=[3])
        delivery = model.add_ticket('Delivery', 3, menu_choices=[3] * 3)
        for ticket in (pickup, delivery):
            finish = ticket['finish_task']
            self.assertEqual(finish['initial_hands'], PACKING_HANDOFF_MINUTES)
            self.assertCountEqual(finish['dependencies'], [d['tasks'][-1]['id'] for d in ticket['dishes']])

        model.specs['Packing']['slots'] = 1
        ready = [model.new_task('Packing', PACKING_HANDOFF_MINUTES, PACKING_HANDOFF_MINUTES)
                 for _ in range(4)]
        model.minute += 1
        model._produce()
        self.assertEqual([task['status'] for task in ready], ['done', 'done', 'done', 'waiting'])
        self.assertAlmostEqual(sum(worker['minutes_used'] for worker in model.worker_activity
                                   if worker['role'].startswith('Packer')), 1.0)

    def test_afternoon_prep_builds_vegetable_and_sauce_stock_before_orders(self):
        model = Demo(DemoConfig(cuisine='American', service_date='2026-12-10').model_dump(mode='json'))
        model.minute = 15 * 60
        model.stock.update({'Vegetables': 0, 'Sauce portions': 0})
        for _ in range(60):
            model._produce()
            self.assertLessEqual(sum(task['station'] == 'Prep' and task['status'] == 'active'
                                     for task in model.tasks), 1)
            model.minute += 1
        self.assertEqual(model.stock['Vegetables'], 80)
        self.assertEqual(model.stock['Sauce portions'], 120)
        self.assertEqual(model.prep_batches, {'Vegetables': 2, 'Sauce portions': 2})
        self.assertFalse(model.tickets)

    def test_missed_target_does_not_lock_recovered_resources(self):
        m = self.empty()
        ticket = m.add_ticket('Delivery', 1, menu_choices=[6])
        ticket['service_limit_at'] = m.minute + 1
        m.step(); m.step()
        self.assertTrue(m.current['capacity']['deadline_risk'])
        self.assertFalse(m.current['capacity']['actionable_deadline_risk'])
        self.assertFalse(m.overloaded)
        self.assertEqual(m.control_target, 'Accepting Orders')
        self.assertEqual(ticket['service_limit_at'], 661)

    def test_offered_food_is_independent_of_admission(self):
        models = []
        for policy in ('auto', 'monitor'):
            m = Demo(dict(DemoConfig(cuisine='American', intervention=policy).model_dump(mode='json'), _fast=True))
            # Force refusals in one policy without altering offered arrivals or menus.
            from unittest.mock import patch
            with patch.object(m, 'assess_admission', return_value={'accepted':False,'reason':'Capacity fixture'}):
                for _ in range(72):
                    m.step()
            models.append(m)
        self.assertEqual(models[0].offered_menu_counts, models[1].offered_menu_counts)
        self.assertEqual(models[0].online_demand['attempted'], models[1].online_demand['attempted'])
        self.assertNotEqual(models[0].online_demand['accepted'], models[1].online_demand['accepted'])

    def test_inventory_shortage_replenishes_without_negative_stock(self):
        model = self.empty()
        model.stock['Sauce portions'] = 1
        ticket = model.add_ticket('Delivery', 1, menu_choices=[6])
        model.minute += 1
        model._produce()
        self.assertFalse(ticket['dishes'][0]['reserved'])
        for _ in range(100):
            model.minute += 1
            model._produce()
            self.assertGreaterEqual(model.stock['Sauce portions'], 0)
            if ticket['ready'] is not None:
                break
        self.assertIsNotNone(ticket['ready'])
        self.assertGreater(model.prep_batches['Sauce portions'], 0)

    def test_conditional_limits_measure_breaches_without_losing_tickets(self):
        model = self.empty()
        online = model.add_ticket('Delivery', 1, menu_choices=[3])
        dine = model.add_ticket('Dine-in', 1, menu_choices=[3])
        self.assertTrue(45 <= dine['service_limit_minutes'] <= 75)
        self.assertTrue(60 <= online['service_limit_minutes'] <= 90)
        model.minute = max(dine['service_limit_at'], online['service_limit_at']) + 1
        model.check_service_limits()
        self.assertEqual([r['open_over_limit'] for r in model.service_metrics()], [1, 0, 1])
        for _ in range(50):
            model.minute += 1
            model._produce()
        rows = model.service_metrics()
        self.assertEqual(sum(r['completed'] for r in rows), 2)
        self.assertEqual(sum(r['cancel_comp_required'] for r in rows), 2)
        self.assertEqual(sum(r['open_over_limit'] for r in rows), 0)
        self.assertEqual([t['id'] for t in model.tickets], [online['id'], dine['id']])

    def test_pickup_has_only_the_users_production_guard(self):
        model = self.empty()
        for _ in range(2):
            model.new_task('Packing', 50, 50)
        incoming = dict(channel='Pickup', size=1, menu_choices=[0], origin='Direct online')
        decision = model.assess_admission(incoming)
        self.assertTrue(decision['accepted'])
        self.assertGreater(decision['ready_at'] - model.minute, 35)
        self.assertLess(decision['ready_at'] - model.minute, 90)
        for task in model.tasks:
            if task['station'] == 'Packing':
                task['elapsed'] = 120
                task['hands'] = 120
                task['work_schedule'] = [1] * 120
        self.assertFalse(model.assess_admission(incoming)['accepted'])

    def test_api_limits_and_recipe_catalog(self):
        from fastapi.testclient import TestClient
        from main import app
        with TestClient(app) as client:
            self.assertEqual(client.post('/api/plan', json={'cuisine': 'American', 'seats': 180}).status_code, 200)
            self.assertEqual(len(client.get('/api/config').json()['profiles']['American']['recipes']), 24)
        self.assertEqual(DemoConfig(cuisine='American').scenario, 'expected')

    def test_full_service_fast_and_playback_parity(self):
        config = DemoConfig(cuisine='American').model_dump(mode='json')
        playback = Demo(config)
        fast = Demo(dict(config, _fast=True))
        for model in (playback, fast):
            for _ in range(432):
                model.step()
                if model.complete:
                    break
            self.assertTrue(model.complete)
        self.assertEqual(playback.minute, fast.minute)
        self.assertEqual(playback.completed_durations, fast.completed_durations)
        self.assertEqual(playback.service_metrics(), fast.service_metrics())
        self.assertEqual(playback.control_history, fast.control_history)
        self.assertEqual(playback.stock, fast.stock)

    def test_american_control_starts_at_opening(self):
        model = self.empty()
        self.assertEqual(model.minute, 11*60)
        self.assertEqual(model.total_steps, 132)
        self.assertEqual(model.served_tickets, 0)

    def test_deadlines_preserve_old_online_commitments(self):
        model = self.empty()
        old = model.add_ticket('Delivery', 1, menu_choices=[3])
        model.minute += 40
        new = model.add_ticket('Dine-in', 1, menu_choices=[3])
        self.assertLess(old['service_limit_at'], new['service_limit_at'])
        self.assertEqual(model.tasks[0]['ticket_id'], old['id'])
        model.specs['Cold']['slots'] = 1
        model._produce()
        self.assertEqual(old['dishes'][0]['tasks'][0]['status'], 'active')
        self.assertEqual(new['dishes'][0]['tasks'][0]['status'], 'waiting')

    def test_new_dine_in_can_precede_newer_deadline_without_preemption(self):
        model = self.empty()
        online = model.add_ticket('Delivery', 1, menu_choices=[3])
        dine = model.add_ticket('Dine-in', 1, menu_choices=[3])
        model.specs['Cold']['slots'] = 1
        model._produce()
        self.assertEqual(dine['dishes'][0]['tasks'][0]['status'], 'active')
        self.assertEqual(online['dishes'][0]['tasks'][0]['status'], 'waiting')
        online['service_limit_at'] = model.minute - 1
        model.minute += 1
        model._produce()
        self.assertEqual(dine['dishes'][0]['tasks'][0]['status'], 'active')

    def test_cancel_comp_limit_preserves_work_without_inventing_a_walkout(self):
        model = self.empty()
        ticket = model.add_ticket('Dine-in', 2, menu_choices=[0, 0])
        model.minute = ticket['service_limit_at'] + 1
        model.check_service_limits()
        self.assertTrue(ticket['recovery_required'])
        self.assertIsNone(model.kitchen_snapshot()['service_admission']['walkouts'])
        self.assertIn(ticket, model.tickets)
        for _ in range(100):
            model.minute += 1
            model._produce()
        self.assertIsNotNone(ticket['ready'])
        self.assertEqual(model.recovery_counts['Dine-in'], 1)
        self.assertEqual(model.completed_before_limit['Dine-in'], 0)

    def test_direct_admission_cannot_discard_an_accepted_ticket(self):
        from unittest.mock import patch
        model = self.empty()
        accepted = model.add_ticket('Pickup', 1, menu_choices=[0])
        with patch.object(model, 'assess_admission', return_value={'accepted':False,'reason':'Would delay an accepted commitment'}), patch('workflow.sample_poisson', side_effect=[0,1,0]):
            model._minute()
        self.assertIn(accepted, model.tickets)
        self.assertEqual(model.online_demand['schedule_declined'], 1)
        self.assertEqual(model.online_demand['direct_pickup_refused'], 1)
        self.assertEqual(model.online_demand['attempted'], 1)
        self.assertEqual(model.online_demand['accepted'], 0)

    def test_date_specific_curves_preserve_total_and_have_distinct_dayparts(self):
        from american import demand_curves
        for channel in ('Dine-in', 'Pickup', 'Delivery'):
            self.assertEqual(len({demand_curves(day)[channel][1] for day in range(7)}), 7)
            for day in range(7):
                minutes, hours = demand_curves(day)[channel]
                self.assertAlmostEqual(sum(minutes), 1)
                self.assertAlmostEqual(sum(hours), 1)
                self.assertEqual(minutes[0], 0)
                self.assertTrue(all(value >= 0 for value in minutes))
        monday = demand_curves(0)['Dine-in'][1]
        saturday = demand_curves(5)['Dine-in'][1]
        friday = demand_curves(4)['Dine-in'][1]
        sunday = demand_curves(6)['Dine-in'][1]
        self.assertGreater(sum(saturday[1:5]), sum(monday[1:5]))
        self.assertGreater(sum(i*x for i,x in enumerate(friday)), sum(i*x for i,x in enumerate(sunday)))
        self.assertNotEqual(demand_curves(0)['Pickup'], demand_curves(0)['Delivery'])

    def test_arrival_rates_integrate_to_plan_and_chart_at_every_hour(self):
        from unittest.mock import patch
        for date in range(7, 14):
            model = Demo(DemoConfig(cuisine='American', service_date=f'2026-12-{date:02}').model_dump(mode='json'))
            cutoffs = {'Dine-in': model.seating_cutoff, 'Pickup': model.order_cutoff, 'Delivery': model.order_cutoff}
            calls = []
            hourly = {channel: [0.0]*11 for channel in cutoffs}
            dine_rates = []

            def capture(rng, rate):
                calls.append(rate)
                return 0

            with patch('workflow.sample_poisson', side_effect=capture), patch.object(model, '_produce'):
                for _ in range(660):
                    calls.clear()
                    model._minute()
                    active = [channel for channel, cutoff in cutoffs.items() if model.minute < cutoff]
                    self.assertEqual(len(calls), len(active), model.minute)
                    hour = model.minute//60 - model.profile['open_hour']
                    for channel, rate in zip(active, calls):
                        hourly[channel][hour] += rate
                        if channel == 'Dine-in':
                            dine_rates.append(rate)

            arrivals = model.plan['expected_arrivals']
            totals = {'Dine-in': arrivals['diners']/2.91, 'Pickup': arrivals['pickup'], 'Delivery': arrivals['delivery']}
            for channel, total in totals.items():
                self.assertAlmostEqual(sum(hourly[channel]), total)
                for hour, share in enumerate(model.plan['channel_shares'][channel]):
                    self.assertAlmostEqual(hourly[channel][hour], total*share)
            for hour, share in enumerate(model.plan['hourly_shares']):
                self.assertAlmostEqual(sum(values[hour] for values in hourly.values()), sum(totals.values())*share)
            self.assertLess(abs(dine_rates[59]-dine_rates[58]), .01)

    def test_service_window_describes_actual_playback(self):
        for cuisine, title, start in [('American','Full-Day Service',11),('Indian','Dinner Service',17)]:
            model = Demo(DemoConfig(cuisine=cuisine, daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json'))
            window = model.plan['service_window']
            self.assertEqual(window['title'], title)
            self.assertEqual(window['playback_start_hour'], start)
            self.assertEqual(model.minute, start*60)
            self.assertEqual(model.total_steps*5, (window['close_hour']-start)*60)
