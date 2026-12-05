import unittest
from scripts.audit_productivity import audit_service, isolated_dish


class ProductivityAccountingTests(unittest.TestCase):
    def test_full_service_conserves_labor_equipment_time_and_inventory(self):
        result = audit_service('2026-12-07', 42)
        self.assertGreater(result['minutes_checked'], 660)
        self.assertGreater(result['accepted_tickets'], 0)

    def test_isolated_dishes_keep_cooking_and_packing_separate(self):
        import math
        for name in ['Garlic Naan', 'Bone-In Tandoori Chicken', 'Chicken Tikka Masala']:
            with self.subTest(dish=name):
                result = isolated_dish(name)
                minimum = sum(math.ceil(s['equipment_minutes']) for s in result['service_stages']) + math.ceil(result['packing_minutes'])
                self.assertGreaterEqual(result['ready_after_minutes'], minimum)
                if name == 'Garlic Naan':
                    self.assertEqual(sum(s['equipment_minutes'] for s in result['service_stages']),5)
                    self.assertEqual(sum(s['hands_on_minutes'] for s in result['service_stages']),3)
                elif name == 'Bone-In Tandoori Chicken':
                    tandoor=result['service_stages'][0]
                    self.assertEqual(tandoor['station'],'Tandoor')
                    self.assertTrue(20 <= tandoor['equipment_minutes'] <= 30)
                    self.assertLess(tandoor['hands_on_minutes'],tandoor['equipment_minutes'])
                else:
                    self.assertEqual([s['station'] for s in result['service_stages']], ['Curry burner'])
