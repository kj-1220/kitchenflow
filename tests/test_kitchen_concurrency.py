import unittest
from unittest.mock import patch
from main import DemoConfig
from workflow import Demo
from toast_data import BY_NAME, BATCH_SPECS, CURRY_TIKKA

class KitchenConcurrencyTests(unittest.TestCase):
    def test_bread_and_meat_have_distinct_oven_resources_and_one_chef(self):
        m = self.kitchen()
        meat = [m.new_task('Tandoor', 25, 2) for _ in range(9)]
        bread = [m.new_task('Tandoor wall', 2, 0) for _ in range(13)]
        m._produce()
        self.assertEqual(sum(t['status'] == 'active' for t in bread), 12)
        for _ in range(10):
            m.minute += 1; m._produce()
            self.assertLessEqual(sum(t['status'] == 'active' for t in meat), 8)
            self.assertTrue(all(w['minutes_used'] <= 1 for w in m.worker_activity))
        self.assertEqual(sum(t['status'] == 'active' for t in meat), 8)
        self.assertEqual(meat[-1]['status'], 'waiting')
        self.assertEqual(sum('tandoor' in w['skills'] for w in m.workers()), 1)

    def test_exclusive_oven_scenario_blocks_bread_while_meat_cooks(self):
        m = self.kitchen(); m.config['_tandoor_overlap'] = False
        m.new_task('Tandoor', 25, 2)
        bread = m.new_task('Tandoor wall', 2, 0)
        m._produce()
        self.assertEqual(bread['status'], 'waiting')

    def test_naan_orders_share_handling_and_fill_real_oven_positions(self):
        model = self.kitchen()
        first = model.add_ticket('Pickup', 8, menu_choices=['Garlic Naan'] * 8)
        second = model.add_ticket('Pickup', 5, menu_choices=['Tandoori Naan'] * 5)
        load = first['dishes'] + second['dishes'][:4]
        model._produce()
        self.assertEqual(load[0]['tasks'][0]['status'], 'active')
        self.assertTrue(all(dish['tasks'][0]['status'] == 'batched' for dish in load[1:]))
        self.assertEqual(second['dishes'][-1]['tasks'][0]['status'], 'waiting')

        late = model.add_ticket('Pickup', 1, menu_choices=['Garlic Naan'])
        model.minute += 1
        model._produce()
        self.assertEqual(late['dishes'][0]['tasks'][0]['status'], 'waiting')
        model.minute += 1
        model._produce()
        self.assertTrue(all(dish['tasks'][1]['status'] == 'active' for dish in load))
        self.assertEqual(late['dishes'][0]['tasks'][1]['status'], 'waiting')

        for _ in range(20):
            model.minute += 1
            model._produce()
            self.assertLessEqual(sum(task.get('positions', 1) for task in model.tasks
                                     if task['station'] == 'Tandoor wall' and task['status'] == 'active'), 12)
            self.assertTrue(all(worker['minutes_used'] <= 1 for worker in model.worker_activity))
        self.assertEqual(sum(task['initial_hands'] for dish in load for task in dish['tasks']), 3)
        self.assertTrue(all(ticket['ready'] is not None for ticket in (first, second, late)))

    def test_combinations_do_not_turn_bread_into_meat(self):
        from workflow import MENUS
        m = self.kitchen()
        index = next(i for i,r in enumerate(MENUS['Indian']) if r[0] == 'Non-Vegetarian Combo Dinner')
        ticket = m.add_ticket('Pickup', 1, menu_choices=[index])
        tasks = ticket['dishes'][0]['tasks']
        self.assertEqual(sum(t['station'] == 'Tandoor' for t in tasks), 1)
        self.assertEqual(sum(t['station'] == 'Tandoor wall' for t in tasks), 1)
        self.assertTrue(all(t.get('positions', 1) == 1 for t in tasks))

    def test_explicit_single_piece_units_and_steamed_food_are_preserved(self):
        self.assertEqual(BY_NAME['Vegetable Samosa (1pc)']['portions'], 1)
        self.assertEqual(BY_NAME['Chicken Steamed Mo:Mo']['steps'][0][0], 'Momo steamer')
        self.assertEqual(BY_NAME['Steamed Basmati Rice']['components'], ['Rice'])

    def test_steamer_shares_seven_servings_and_preserves_handling_and_tickets(self):
        model = self.kitchen()
        chicken = [model.add_ticket('Pickup', 1, menu_choices=['Chicken Steamed Mo:Mo']) for _ in range(8)]
        vegetable = model.add_ticket('Pickup', 1, menu_choices=['Vegetable Steamed Mo:Mo'])
        tasks = [order['dishes'][0]['tasks'][0] for order in chicken]
        model._produce()
        leader = next(task for task in tasks if task['status'] == 'active')
        self.assertEqual(len(leader['batch_members']), 6)
        self.assertEqual(leader['initial_hands'], 14)
        self.assertEqual(sum(task['status'] == 'waiting' for task in tasks), 1)
        self.assertEqual(vegetable['dishes'][0]['tasks'][0]['status'], 'waiting')

        late = model.add_ticket('Pickup', 1, menu_choices=['Chicken Steamed Mo:Mo'])
        for _ in range(70):
            model.minute += 1
            model._produce()
            self.assertTrue(all(worker['minutes_used'] <= 1 for worker in model.worker_activity))
        self.assertTrue(all(task['finished_at'] == leader['finished_at'] for task in tasks
                            if task['id'] in leader['batch_members']))
        self.assertGreater(late['dishes'][0]['tasks'][0]['started_at'], leader['finished_at'])
        self.assertTrue(all(order['ready'] is not None for order in (*chicken, vegetable, late)))

    def test_fryer_load_limit_preserves_each_chili_finish(self):
        model = self.kitchen()
        orders = [model.add_ticket('Pickup', 1, menu_choices=['Chili Fried Chicken Mo:mo']) for _ in range(4)]
        routes = [order['dishes'][0]['tasks'] for order in orders]
        model._produce()
        leader = next(fry for fry, _ in routes if fry['status'] == 'active')
        self.assertEqual(len(leader['batch_members']), 2)
        self.assertEqual(leader['initial_hands'], 6)
        self.assertEqual(sum(fry['status'] == 'waiting' for fry, _ in routes), 1)
        for _ in range(50):
            model.minute += 1
            model._produce()
        for order, (fry, finish) in zip(orders, routes):
            self.assertGreater(finish['started_at'], fry['finished_at'])
            self.assertEqual(order['ready'], order['finish_task']['finished_at'])

    def test_stockout_blocks_only_the_stage_that_needs_the_ingredient(self):
        model = self.kitchen()
        for component in ['Rice', 'Curry base']:
            model.stock[component] = 0
            model.new_task('Stock pot', 1000, 0, component=component)
        ticket = model.add_ticket('Pickup', 1, menu_choices=['Non-Vegetarian Combo Dinner'])
        meat, curry, *_ = ticket['dishes'][0]['tasks']
        for _ in range(40):
            model.minute += 1
            model._produce()
        self.assertEqual(meat['status'], 'done')
        self.assertEqual(curry['status'], 'waiting')
        model.stock['Curry base'] = 1
        for _ in range(10):
            model.minute += 1
            model._produce()
        self.assertEqual(curry['status'], 'done')
        self.assertEqual(model.stock['Curry base'], 0)
        self.assertEqual(ticket['finish_task']['status'], 'waiting')
        self.assertIsNone(ticket['ready'])
        model.stock['Rice'] = 1
        for _ in range(6):
            model.minute += 1
            model._produce()
        self.assertIsNotNone(ticket['ready'])
        self.assertEqual(model.stock['Rice'], 0)

    def test_combo_bread_cooks_while_raw_meat_is_in_the_oven(self):
        model = self.kitchen()
        ticket = model.add_ticket('Pickup', 1, menu_choices=['Non-Vegetarian Combo Dinner'])
        tasks = {t['station']: t for t in ticket['dishes'][0]['tasks']}
        overlap = False
        for _ in range(60):
            model.minute += 1
            model._produce()
            overlap |= tasks['Tandoor']['status'] == 'active' and tasks['Tandoor wall']['status'] == 'active'
            self.assertTrue(all(w['minutes_used'] <= 1 for w in model.worker_activity))
            if ticket['ready'] is not None:
                break
        self.assertTrue(overlap)
        self.assertLess(tasks['Bread finish']['finished_at'], tasks['Curry burner']['finished_at'])
        self.assertGreater(ticket['finish_task']['started_at'], max(t['finished_at'] for t in tasks.values()))

    def test_hot_work_preserves_cooks_needed_for_finishing(self):
        model = Demo(dict(DemoConfig(cuisine='American', daily_covers=0, pickup_orders=0,
                                    delivery_orders=0).model_dump(mode='json'), _fast=True))
        hot = [model.new_task('Grill', 1, 1) for _ in range(3)]
        finish = [model.new_task('Sauce / finish', 1, 1) for _ in range(2)]
        model._produce()
        self.assertTrue(all(t['status'] == 'done' for t in hot + finish))
        self.assertTrue(all(w['minutes_used'] <= 1 for w in model.worker_activity))

    def kitchen(self):
        model = Demo(dict(DemoConfig(cuisine='Indian',daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json'),_fast=True))
        model.tasks.clear()
        return model

    def test_chef_tends_multiple_pans_without_creating_labor(self):
        m=self.kitchen()
        pans=[m.new_task('Curry burner',8,'continuous') for _ in range(4)]
        parallel=False
        for _ in range(25):
            worker={'name':'Curry chef','skills':{'curry'},'remaining':1.0}
            previous=[t['elapsed'] for t in pans]
            m.minute+=1
            with patch.object(m,'workers',return_value=[worker]):m._produce()
            progressed=sum(t['elapsed']<before for t,before in zip(pans,previous))
            parallel |= progressed>1
            self.assertGreaterEqual(worker['remaining'],-1e-8)
        self.assertTrue(parallel)
        self.assertTrue(all(t['status']=='done' for t in pans))

    def test_shared_attention_still_requires_a_chef(self):
        m=self.kitchen();task=m.new_task('Curry burner',8,'continuous')
        m._produce();remaining=task['elapsed']
        with patch.object(m,'workers',return_value=[]):m._produce()
        self.assertEqual(task['elapsed'],remaining)

    def test_long_pot_work_is_inventory_not_per_order(self):
        m=self.kitchen()
        recipe=BY_NAME['Dal Makhani'];component='Cooked black lentils'
        self.assertIn(component,recipe['components'])
        self.assertFalse(any(op[0]=='Stock pot' for op in recipe['steps']))
        self.assertEqual(BATCH_SPECS[component]['yield'],12)
        # Ingredient reservation consumes stock exactly once per dish.
        from workflow import MENUS
        index=next(i for i,r in enumerate(MENUS['Indian']) if r[0]=='Dal Makhani')
        m.stock[component]=12
        m.stock['Curry base']=2
        ticket=m.add_ticket('Pickup',2,menu_choices=[index,index])
        m._produce();self.assertEqual(m.stock[component],10)
        m._produce();self.assertEqual(m.stock[component],10)
        self.assertFalse(any(t['station']=='Stock pot' and t['ticket_id']==ticket['id'] for t in m.tasks))

    def test_morning_prep_consumes_shared_equipment(self):
        m=Demo(dict(DemoConfig(time_range='all_day').model_dump(mode='json'), _fast=True))
        self.assertTrue(m.preopening_batches)
        self.assertTrue(any(m.stock[c]>0 for c in BATCH_SPECS))
        m.stock['Cooked black lentils']=0
        from workflow import MENUS
        index=next(i for i,r in enumerate(MENUS['Indian']) if r[0]=='Dal Makhani')
        m.add_ticket('Pickup',2,menu_choices=[index,index]);m._produce()
        batches=[t for t in m.tasks if t['component']=='Cooked black lentils' and t['status']!='done']
        self.assertEqual(len(batches),1)
        self.assertEqual(batches[0]['batch_yield'],12)

    def test_all_forecast_bulk_inventory_is_ready_at_opening(self):
        model = Demo(DemoConfig(time_range='all_day').model_dump(mode='json'))
        self.assertEqual(model.minute, 600)
        for component in BATCH_SPECS:
            self.assertGreaterEqual(model.stock[component], model.pars[component])
        self.assertFalse(any(t['status'] != 'done' and t['component'] in BATCH_SPECS for t in model.tasks))

    def test_prep_uses_available_support_before_busy_station_chef(self):
        model = self.kitchen()
        model.new_task('Curry burner', 8, 'continuous')
        model.new_task('Stock pot', 10, 2, component='Rice')
        model._produce()
        chef = next(w for w in model.worker_activity if w['role'] == 'Curry chef')
        self.assertTrue(chef['assignments'])
        self.assertTrue(all(a['station'] == 'Curry burner' for a in chef['assignments']))

    def test_menu_order_does_not_make_bread_delay_raw_cooking(self):
        model = self.kitchen()
        from workflow import MENUS
        bread = next(i for i, r in enumerate(MENUS['Indian']) if r[0] == 'Tandoori Naan')
        ticket = model.add_ticket('Pickup', 2, menu_choices=[bread, 'Bone-In Tandoori Chicken'])
        model._produce()
        meat = ticket['dishes'][1]['tasks'][0]
        self.assertEqual(meat['status'], 'active')
        self.assertEqual(ticket['dishes'][0]['tasks'][0]['status'], 'waiting')

    def test_curry_tikka_can_replenish_after_cutoff_using_real_skewer_space(self):
        model = self.kitchen()
        model.minute = model.order_cutoff - 1
        model.stock[CURRY_TIKKA] = 0
        ticket = model.add_ticket('Pickup', 2, menu_choices=['Butter Chicken', 'Chicken Tikka Masala'])
        model.minute += 1
        model._produce()
        batches = [task for task in model.tasks if task['component'] == CURRY_TIKKA]
        self.assertEqual(len(batches), 1)
        batch = batches[0]
        self.assertEqual((batch['station'], batch['positions'], batch['batch_yield']), ('Tandoor', 8, 8))
        self.assertEqual(batch['status'], 'active')
        self.assertTrue(all(dish['tasks'][0]['status'] == 'waiting' for dish in ticket['dishes']))
        for _ in range(50):
            model.minute += 1
            model._produce()
            if ticket['ready'] is not None:
                break
        self.assertIsNotNone(ticket['ready'])
        self.assertEqual(model.stock[CURRY_TIKKA], 6)
        self.assertEqual(model.prep_batches[CURRY_TIKKA] - model.preopening_batches.get(CURRY_TIKKA, 0), 1)

    def test_intake_cutoff_releases_skewers_queued_for_unneeded_prep(self):
        config = DemoConfig(time_range='all_day').model_dump(mode='json')
        model = Demo(dict(config, _fast=True))
        model.minute = model.order_cutoff - 1
        model.stock.update({CURRY_TIKKA: 6, 'Curry base': 22})
        batch = model.new_task('Tandoor', 25, 16, component=CURRY_TIKKA)
        batch.update(positions=8, batch_yield=8)
        ticket = model.add_ticket('Pickup', 2, menu_choices=['Butter Chicken', 'Bone-In Tandoori Chicken'])

        model.minute += 1
        model._produce()

        self.assertNotIn(batch, model.tasks)
        self.assertEqual(ticket['dishes'][1]['tasks'][0]['status'], 'active')
        self.assertFalse(any(task['component'] == 'Curry base' and task['created'] >= model.order_cutoff
                             for task in model.tasks))

    def test_four_curries_share_one_chef_for_the_documented_cook_duration(self):
        model = self.kitchen()
        pans = [model.new_task('Curry burner', 8, 'continuous') for _ in range(4)]
        for _ in range(8):
            model.minute += 1
            model._produce()
            chef = next(w for w in model.worker_activity if w['role'] == 'Curry chef')
            self.assertLessEqual(chef['minutes_used'], 1)
        self.assertTrue(all(t['status'] == 'done' for t in pans))
        self.assertTrue(all(t['initial_elapsed'] == 8 for t in pans))
        self.assertEqual(sum(t['initial_hands'] for t in pans), 8)
