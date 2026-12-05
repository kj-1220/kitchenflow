import unittest
from copy import deepcopy
from unittest.mock import patch
from main import DemoConfig
from workflow import Demo, MENUS


class AdmissionSchedulerTests(unittest.TestCase):
    def empty(self):
        return Demo(dict(DemoConfig(time_range='all_day',daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json'),_fast=True))

    def test_forecast_does_not_mutate_the_live_kitchen_or_randomness(self):
        m=self.empty()
        before=deepcopy((m.tasks,m.stock,m.tickets,m.parties,m.arrivals,m.next_id,m.minute,m.recovery_counts))
        random_before=(m.rng.getstate(),m.menu_rng.getstate(),m.offered_menu_rng.getstate(),m.origin_rng.getstate())
        result=m.assess_admission(dict(channel='Delivery',size=1,menu_choices=['Chicken Tikka Masala'],origin='DoorDash'))
        self.assertTrue(result['accepted'])
        self.assertEqual(before,(m.tasks,m.stock,m.tickets,m.parties,m.arrivals,m.next_id,m.minute,m.recovery_counts))
        self.assertEqual(random_before,(m.rng.getstate(),m.menu_rng.getstate(),m.offered_menu_rng.getstate(),m.origin_rng.getstate()))

    def test_pressure_alone_does_not_pause_an_order_that_fits(self):
        m=self.empty()
        state=m.kitchen_snapshot()
        state['capacity'].update(pressure_pct=800,incoming_pct=800,backlog_pct=800)
        with patch.object(m,'_minute'),patch.object(m,'kitchen_snapshot',return_value=state):
            for _ in range(5):m.step()
        self.assertFalse(m.ordering_paused)
        self.assertEqual(m.control_target,'Busy Mode')

    def test_existing_missed_commitment_may_not_be_delayed_further(self):
        m=self.empty()
        baseline={10:dict(ready=700,deadline=690)}
        candidate={10:dict(ready=700,deadline=690),11:dict(ready=680,deadline=720)}
        with patch.object(m,'admission_projection',return_value=(candidate,11)):
            self.assertTrue(m.assess_admission({},baseline)['accepted'])
            candidate[10]['ready']=701
            self.assertFalse(m.assess_admission({},baseline)['accepted'])

    def test_existing_on_time_commitment_cannot_be_made_late(self):
        m=self.empty()
        baseline={10:dict(ready=680,deadline=690)}
        candidate={10:dict(ready=691,deadline=690),11:dict(ready=680,deadline=720)}
        with patch.object(m,'admission_projection',return_value=(candidate,11)):
            self.assertFalse(m.assess_admission({},baseline)['accepted'])

    def test_shared_packing_backlog_is_not_free_capacity(self):
        m=self.empty()
        m.new_task('Packing',120,120)
        before=deepcopy(m.tasks)
        decision=m.assess_admission(dict(channel='Delivery',size=1,menu_choices=['Chicken Tikka Masala'],origin='DoorDash'))
        self.assertFalse(decision['accepted'])
        self.assertEqual(before,m.tasks)

    def test_momo_probe_keeps_one_candidate_per_compatible_load(self):
        model = self.empty()
        names = ('Vegetable Steamed Mo:Mo', 'Chicken Steamed Mo:Mo')
        routes = [next(route for route in MENUS['Indian'] if route[0] == name) for name in names]
        model.new_task('Momo steamer', 52, 0)
        model._produce()
        with patch.dict(MENUS, Indian=routes):
            model.add_ticket('Delivery', 1, menu_choices=[names[1]])
            for _ in range(5):
                model.minute += 1
                model._produce()
            baseline, _ = model.admission_projection()
            def probe(index):
                return model.assess_admission(dict(channel='Delivery', size=1, menu_choices=[index],
                    origin='Admission forecast', classification='menu capacity probe'), baseline)
            self.assertFalse(probe(0)['accepted'])
            self.assertTrue(probe(1)['accepted'])
            self.assertTrue(model.delivery_admission_available(baseline))

    def test_alternate_dispatch_can_fit_a_new_ticket_and_is_applied(self):
        class PackingFixture(Demo):
            def add_ticket(self, channel, size, **kwargs):
                ticket_id = self.uid()
                task = self.new_task('Packing', size, size, ticket_id)
                limit = 7 if size == 3 else 40
                ticket = dict(id=ticket_id, channel=channel, dishes=[], ready=None,
                              created=self.minute, finish_task=task, recovery_required=False,
                              service_limit_minutes=limit, service_limit_at=self.minute + limit)
                self.tickets.append(ticket)
                return ticket

        model = PackingFixture(self.empty().config)
        existing = model.add_ticket('Delivery', 8)
        incoming = dict(channel='Delivery', size=3)
        baseline, _ = model.admission_projection()
        fixed, candidate = model.admission_projection(incoming)
        self.assertFalse(model._compare_admission(baseline, fixed, candidate)['accepted'])

        decision = model.assess_admission(incoming)
        self.assertTrue(decision['accepted'])
        self.assertEqual(model.dispatch_rule, 'current')
        model.apply_dispatch(decision)
        added = model.add_ticket(**incoming)
        for _ in range(11):
            model.minute += 1
            model._produce()
        self.assertEqual(added['ready'], decision['ready_at'])
        self.assertLessEqual(existing['ready'], existing['service_limit_at'])

    def test_seated_parties_are_in_both_forecasts(self):
        m=self.empty()
        m.parties.append(dict(id=999,size=2,arrived=m.minute,ordered_at=m.minute+5,ticket_id=None,
                              leave_at=None,menu_choices=['Chicken Tikka Masala']*2))
        baseline,_=m.admission_projection()
        expanded,added=m.admission_projection(dict(channel='Delivery',size=1,menu_choices=['Chicken Tikka Masala'],origin='DoorDash'))
        self.assertIn(('party',999),baseline)
        self.assertIn(('party',999),expanded)
        self.assertNotIn(added,baseline)
        self.assertIsNone(m.parties[0]['ticket_id'])

    def test_display_forecast_includes_seated_commitments_and_matches_production(self):
        m = Demo(DemoConfig(cuisine='American', time_range='all_day', daily_covers=0,
                            pickup_orders=0, delivery_orders=0).model_dump(mode='json'))
        ticket = m.add_ticket('Pickup', 4, menu_choices=[0]*4)
        for i in range(4):
            table = m.tables[i]
            table['party_id'] = 10000+i
            m.parties.append(dict(id=10000+i, size=4, arrived=m.minute,
                                  table_id=table['id'], ordered_at=m.minute+1,
                                  ticket_id=None, leave_at=None, menu_choices=[0]*4))
        m.estimate_open_tickets()
        predicted = ticket['current_estimate']['prep_minutes']
        baseline, _ = m.admission_projection()
        self.assertEqual(predicted, baseline[ticket['id']]['ready']-ticket['created'])
        for _ in range(90):
            m._minute()
            if ticket['ready'] is not None:
                break
        self.assertEqual(ticket['ready']-ticket['created'], predicted)

    def test_seating_checks_the_same_order_time_it_commits(self):
        m = self.empty()
        party = dict(id=999, size=2, arrived=m.minute, menu_choices=['Chicken Madras']*2)
        m.waitlist.append(party)
        with patch.object(m, 'assess_admission', return_value={'accepted': True}) as assess:
            m._seat_parties()
        proposed = assess.call_args.args[0]
        self.assertEqual(proposed['ordered_at'], party['ordered_at'])
        self.assertEqual(proposed['table_id'], party['table_id'])
        self.assertGreater(party['ordered_at'], m.minute)

    def test_seating_forecast_releases_tables_before_the_party_orders(self):
        model = self.empty()
        for table in model.tables[:-1]:
            party_id = model.uid()
            table['party_id'] = party_id
            model.parties.append(dict(id=party_id, table_id=table['id'], ticket_id=model.uid(),
                                      size=1, leave_at=model.minute + 5))
        for _ in range(2):
            model.new_task('Expo', 55, 55)
        party = dict(id=model.uid(), size=1, arrived=model.minute, ordering_delay=5,
                     menu_choices=['Chicken Madras'])
        model.waitlist.append(party)

        model._seat_parties()

        self.assertIn(party, model.waitlist)
        self.assertEqual(len(model.parties), len(model.tables) - 1)
        for _ in range(70):
            model._minute()
        self.assertEqual(model.served_tickets, 1)
        self.assertEqual(model.recovery_counts['Dine-in'], 0)

    def test_canonical_probe_and_offered_order_use_identical_portions_and_tasks(self):
        import random
        from toast_data import BY_NAME
        from workflow import MENUS
        for name in ('Vegetable Samosa', 'Vegetable Pakora', 'Garlic Naan'):
            recipe = BY_NAME[name]
            probe, actual = self.empty(), self.empty()
            probe.rng = random.Random(123)
            index = next(i for i, r in enumerate(MENUS['Indian']) if r[0] == name)
            a = probe.add_ticket('Delivery', 1, menu_choices=[index], origin='DoorDash')
            b = actual.add_ticket('Delivery', 1, offer={'names': [name]*recipe['portions'], 'seed': 123}, origin='DoorDash')
            def work(ticket):
                return [(d['name'], d['components'], [(t['station'], t['initial_elapsed'], t['initial_hands'])
                        for t in d['tasks']]) for d in ticket['dishes']]
            self.assertEqual(work(a), work(b))
            self.assertEqual(len(a['dishes']), recipe['portions'])
