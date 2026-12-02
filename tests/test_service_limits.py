import unittest
from main import DemoConfig
from workflow import Demo, MENUS


class ServiceLimitTests(unittest.TestCase):
    def empty(self, cuisine='Indian'):
        return Demo(dict(DemoConfig(cuisine=cuisine, time_range='all_day', daily_covers=0,
                                   pickup_orders=0, delivery_orders=0).model_dump(mode='json'), _fast=True))

    def test_ranges_and_no_invented_pickup_rule(self):
        for cuisine in ('Indian', 'American'):
            m = self.empty(cuisine)
            for channel, low, high in [('Dine-in',45,75), ('Delivery',60,90)]:
                for i in range(len(MENUS[cuisine])):
                    t=m.add_ticket(channel, 1, menu_choices=[i])
                    self.assertLessEqual(low, t['service_limit_minutes'])
                    self.assertLessEqual(t['service_limit_minutes'], high)
            self.assertNotIn('service_limit_at',m.add_ticket('Pickup',1,menu_choices=[0]))

    def test_seated_tables_and_preparation_affect_dine_in_limit(self):
        m=self.empty()
        durations=[sum(max(step[1]) if isinstance(step[1], tuple) else step[1] for step in operations) for _,operations,_ in MENUS['Indian']]
        quick=durations.index(min(durations)); slow=durations.index(max(durations))
        a=m.add_ticket('Dine-in',1,menu_choices=[quick])
        b=m.add_ticket('Dine-in',1,menu_choices=[slow])
        self.assertGreater(b['service_limit_minutes'],a['service_limit_minutes'])
        for table in m.tables: table['party_id']=999
        c=m.add_ticket('Dine-in',1,menu_choices=[slow])
        self.assertGreater(c['service_limit_minutes'],b['service_limit_minutes'])
        self.assertLess(a['service_limit_basis']['preparation_minutes'],b['service_limit_basis']['preparation_minutes'])

    def test_delivery_hour_changes_limit_without_changing_recipe(self):
        m=self.empty()
        rates=m.plan['channel_shares']['Delivery']
        limits=[]
        for index in (rates.index(min(rates)),rates.index(max(rates))):
            m.minute=(m.profile['open_hour']+index)*60
            limits.append(m.add_ticket('Delivery',1,menu_choices=[0])['service_limit_minutes'])
        self.assertGreater(limits[1],limits[0])

    def test_limit_is_fixed_failure_once_and_cooking_retained(self):
        m=self.empty()
        t=m.add_ticket('Delivery',1,menu_choices=[0]); original=t['service_limit_at']
        tasks=list(m.tasks)
        m.minute=original
        m.check_service_limits()
        self.assertFalse(t['recovery_required'])
        m.minute+=1
        m.check_service_limits();m.check_service_limits()
        self.assertEqual(m.recovery_counts['Delivery'],1)
        self.assertEqual(t['service_limit_at'],original)
        self.assertTrue(all(task in m.tasks for task in tasks))
        for _ in range(200):
            m.minute+=1;m._produce()
            if t['ready'] is not None:break
        self.assertIsNotNone(t['ready'])
        self.assertEqual(m.completed_before_limit['Delivery'],0)
        self.assertEqual(m.kitchen_snapshot()['service_recovery']['required'],1)
