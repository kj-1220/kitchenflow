import unittest
from unittest.mock import patch
from main import DemoConfig
from workflow import Demo
from toast_data import BY_NAME, BATCH_SPECS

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

    def test_stockout_blocks_only_the_stage_that_needs_the_ingredient(self):
        model = self.kitchen()
        for component in ['Rice', 'Curry base']:
            model.stock[component] = 0
            model.new_task('Stock pot', 1000, 0, component=component)
        ticket = model.add_ticket('Pickup', 1, menu_choices=['Chicken Tikka Masala'])
        meat, curry = ticket['dishes'][0]['tasks']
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
        ticket=m.add_ticket('Pickup',2,menu_choices=[index,index])
        m._produce();self.assertEqual(m.stock[component],10)
        m._produce();self.assertEqual(m.stock[component],10)
        self.assertFalse(any(t['station']=='Stock pot' and t['ticket_id']==ticket['id'] for t in m.tasks))

    def test_morning_prep_consumes_shared_equipment(self):
        m=self.kitchen()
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
        ticket = model.add_ticket('Pickup', 2, menu_choices=[bread, 'Chicken Tikka Masala'])
        model._produce()
        meat = ticket['dishes'][1]['tasks'][0]
        self.assertEqual(meat['status'], 'active')
        self.assertEqual(ticket['dishes'][0]['tasks'][0]['status'], 'waiting')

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
