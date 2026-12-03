"""Audit kitchen time/resource accounting without changing production assumptions.

Run from the project root with the application's dependencies installed.
"""
from collections import Counter
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from main import DemoConfig
from workflow import BY_NAME, Demo, clock


def audit_service(service_date, seed):
    totals = Counter()
    worker_time = Counter()
    starts = {}
    original = Demo._produce

    def checked(model):
        if getattr(model, '_admission_projection', False):
            return original(model)
        before = {t['id']: (t['hands'], t['elapsed'], t['status']) for t in model.tasks}
        stock_before = dict(model.stock)
        reserved_before = {t['id'] for t in model.tasks if t.get('ingredients_reserved')}
        original(model)
        tasks = {t['id']: t for t in model.tasks}
        used = Counter()
        skills = {w['name']: w['skills'] for w in model.workers()}
        for worker in model.worker_activity:
            spent = sum(a['minutes'] for a in worker['assignments'])
            assert 0 <= spent <= 1+1e-8, ('worker budget', worker)
            assert abs(spent-worker['minutes_used']) < .0001
            for assignment in worker['assignments']:
                task = tasks[assignment['task_id']]
                group = 'curry' if task.get('borrowed') else model.specs[task['station']]['group']
                assert group in skills[worker['role']], ('skill assignment', worker['role'], group)
                used[task['id']] += assignment['minutes']
            worker_time[worker['role']] += spent
        occupied = Counter()
        for task in tasks.values():
            old_hands, old_elapsed, old_status = before.get(task['id'], (task['initial_hands'], task['initial_elapsed'], 'waiting'))
            if old_status == 'waiting' and task.get('naan_batch') and (leader_id := task.get('batch_leader')):
                leader = tasks[leader_id]
                assert task['id'] in leader['batch_members']
                assert leader['station'] == task['station']
                assert leader['started_at'] == task['started_at'] == model.minute
                assert (old_hands, old_elapsed) == (leader['initial_hands'], leader['initial_elapsed'])
                old_hands = old_elapsed = 0  # The shared handling step is charged to the leader.
            if old_status == 'waiting' and task.get('indian_load_limit') and task.get('started_at') == model.minute:
                if leader_id := task.get('batch_leader'):
                    assert task['id'] in tasks[leader_id]['batch_members']
                    old_hands = old_elapsed = 0
                elif members := task.get('batch_members'):
                    old_hands += sum(before[member][0] for member in members)
                    old_elapsed = task['initial_elapsed']
            assert abs(old_hands-task['hands']-used[task['id']]) < 1e-7, ('labor conservation', task)
            assert -1e-8 <= old_elapsed-task['elapsed'] <= 1+1e-8, ('elapsed time', task)
            assert task['hands'] >= -1e-8 and task['elapsed'] >= 0
            if task['status'] != 'waiting':
                starts.setdefault(task['id'], model.minute)
                for dep in task['dependencies']:
                    assert tasks[dep]['status'] == 'done'
                    if task['elapsed'] < old_elapsed:
                        assert tasks[dep]['finished_at'] < model.minute
            if task['status'] == 'active':
                occupied[task['station']] += task.get('positions', 1)
            if task['status'] == 'done':
                assert task['hands'] <= 1e-8 and task['elapsed'] == 0
                assert task['finished_at']-starts[task['id']]+1 >= math.ceil(task['initial_elapsed'])
        for station, count in occupied.items():
            assert count <= model.specs[station]['slots'], ('equipment capacity', station)
        assert all(value >= 0 for value in model.stock.values())
        consumed = sum((Counter(t.get('ingredients', {})) for t in model.tasks
                        if t.get('ingredients_reserved') and t['id'] not in reserved_before), Counter())
        produced = Counter()
        for task in model.tasks:
            if task['component'] and task['status']=='done' and before.get(task['id'], (0,0,'waiting'))[2]!='done':
                produced[task['component']] += task['batch_yield']
        for component, count in model.stock.items():
            assert count == stock_before[component]+produced[component]-consumed[component], ('inventory conservation',component)
        for ticket in model.tickets:
            if ticket['ready'] is not None:
                assert all(d['done'] for d in ticket['dishes'])
                tasks = [task for dish in ticket['dishes'] for task in dish['tasks']]
                if finish := ticket.get('finish_task'):
                    tasks.append(finish)
                assert all(task['status'] == 'done' for task in tasks)
                assert ticket['ready'] == max(task['finished_at'] for task in tasks)
        totals['minutes_checked'] += 1
        totals['task_checks'] += len(tasks)

    config = DemoConfig(cuisine='Indian', service_date=service_date, seed=seed).model_dump(mode='json')
    # Keep completed tasks for conservation auditing; projection copies are irrelevant
    # to actual production and would otherwise be counted as additional real work.
    with patch.object(Demo, '_produce', new=checked), patch.object(Demo, 'estimate_open_tickets'), patch.object(Demo, 'accepted_deadline_risk', return_value=False):
        model = Demo(config)
        for _ in range(432):
            model.step()
            if model.complete:
                break
    assert model.complete
    return {'date': service_date, 'seed': seed, 'cleared_at': clock(model.minute),
            'accepted_tickets': model.served_tickets, **totals,
            'hands_on_minutes_by_role': {k: round(v, 2) for k,v in worker_time.items()}}


def isolated_dish(name):
    model = Demo(DemoConfig(cuisine='Indian', daily_covers=0,pickup_orders=0,delivery_orders=0).model_dump(mode='json'))
    model.stock.update(Counter(BY_NAME[name]['components']))
    ticket = model.add_ticket('Pickup', 1, menu_choices=[name])
    stages = [{'station': t['station'], 'equipment_minutes': round(t['initial_elapsed'],2),
               'hands_on_minutes': round(t['initial_hands'],2)} for t in ticket['dishes'][0]['tasks']]
    for _ in range(300):
        model.minute += 1
        model._produce()
        if ticket['ready'] is not None: break
    assert ticket['ready'] is not None
    return {'dish': name, 'service_stages': stages,
            'packing_minutes': round(ticket['finish_task']['initial_elapsed'],2),
            'ready_after_minutes': ticket['ready']-ticket['created'],
            'prepared_components': ticket['dishes'][0]['components']}


def attention_sensitivity():
    rows=[]
    for attention in [.25, .5, .75]:
        for seed in [40,42,44]:
            config=DemoConfig(cuisine='Indian',seed=seed).model_dump(mode='json')
            model=Demo(dict(config,_fast=True,pan_attention=attention))
            for _ in range(432):
                model.step()
                if model.complete:break
            assert model.complete
            rows.append({'attention_seconds_per_pan_per_minute':60*attention,'seed':seed,
                         'completed_tickets':model.served_tickets,'unavailable_orders':model.online_demand['unavailable'],
                         'mean_ticket_ready_minutes':round(sum(model.completed_durations)/max(1,len(model.completed_durations)),1),
                         'clearance_minutes_after_close':model.minute-model.close_minute})
    return rows


if __name__ == '__main__':
    result={'accounting': [audit_service(day,seed) for day in ['2026-12-07','2026-12-14'] for seed in [40,42,44]],
            'isolated_dishes': [isolated_dish(name) for name in ['Garlic Naan','Chicken Madras','Bone-In Tandoori Chicken','Chicken Tikka Masala','Dal Makhani']],
            'attention_sensitivity':attention_sensitivity(),
            'limits':'Attention times, batches and equipment footprints are estimates. This audits accounting, not externally measured restaurant productivity.'}
    (ROOT/'docs/productivity_audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
