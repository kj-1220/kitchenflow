import unittest
from operating_policy import BASELINE
from main import DemoConfig
from workflow import Demo
from unittest.mock import patch


class LegacyPressureComparisonTests(unittest.TestCase):
 def test_indian_pause_requires_one_additional_check_above_twice_capacity(self):
  c=DemoConfig(cuisine='Indian',daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json')
  m=Demo(dict(c,_legacy_admission=True,_fast=True,_calibration={'status':'selected_tradeoff','policy':dict(BASELINE,pause_pct=200,pause_checks=1)}))
  work=0
  def step(pressure):
   nonlocal work
   work+=10;k=m.kitchen_snapshot();k['unfinished_work']=work;k['capacity'].update(pressure_pct=pressure,incoming_pct=pressure,backlog_pct=pressure)
   with patch.object(m,'_minute'),patch.object(m,'kitchen_snapshot',return_value=k),patch.object(m,'accepted_deadline_risk',return_value=False):m.step()
  step(150);step(150)
  self.assertEqual(m.platform_statuses()['DoorDash']['state'],'Busy Mode')
  step(200)
  self.assertEqual(m.platform_statuses()['DoorDash']['state'],'Busy Mode')
  step(201)
  self.assertEqual(m.platform_statuses()['DoorDash']['state'],'Paused')

 def test_pause_has_a_separate_pressure_threshold(self):
  c=DemoConfig(cuisine='American',daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json')
  m=Demo(dict(c,_legacy_admission=True,_calibration={'status':'selected','policy':dict(BASELINE,pause_pct=250)}))
  work=0
  def step(pressure):
   nonlocal work
   work+=10;k=m.kitchen_snapshot();k['unfinished_work']=work;k['capacity'].update(pressure_pct=pressure,incoming_pct=pressure,backlog_pct=pressure)
   with patch.object(m,'_minute'),patch.object(m,'kitchen_snapshot',return_value=k),patch.object(m,'accepted_deadline_risk',return_value=False):m.step()
  for _ in range(6):step(150)
  self.assertEqual(m.platform_statuses()['DoorDash']['state'],'Busy Mode')
  step(300);step(300)
  self.assertEqual(m.platform_statuses()['DoorDash']['state'],'Paused')
