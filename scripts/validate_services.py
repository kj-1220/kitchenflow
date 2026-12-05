"""Check batch inventory and finite resources across full Indian services."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from main import DemoConfig
from operating_policy import COMPARISON_SEEDS
from toast_data import CURRY_TIKKA
from workflow import Demo, clock


class CheckedService(Demo):
    max_chef_tasks = 0

    def _produce(self):
        super()._produce()
        assert all(worker['minutes_used'] <= 1.00001 for worker in self.worker_activity)
        assert all(n >= 0 for n in self.stock.values())
        if not getattr(self, '_admission_projection', False):
            occupied = Counter()
            for task in self.tasks:
                if task['status'] == 'active':
                    occupied[task['station']] += task.get('positions', 1)
            assert all(count <= self.specs[station]['slots'] for station, count in occupied.items())
            for worker in self.worker_activity:
                if 'chef' in worker['role'].lower():
                    self.max_chef_tasks = max(self.max_chef_tasks, len(worker['assignments']))


def run_case(case):
    day, scenario, seed = case
    config = DemoConfig(service_date=day, seed=seed, scenario=scenario, time_range='all_day').model_dump(mode='json')
    model = CheckedService(dict(config, _fast=True))
    for _ in range(432):
        model.step()
        if model.complete:
            break
    demand = model.online_demand
    assert demand['attempted'] == demand['accepted'] + demand['unavailable']
    assert demand['unavailable'] == sum(demand[cause] for cause in ('schedule_declined', 'provider_unavailable', 'closed'))
    assert model.guest_arrivals == model.guests_seated_total + model.unseated
    assert model.complete, case
    durations = sorted(model.completed_durations)
    return dict(date=day, scenario=scenario, seed=seed,
                complete=model.complete, completed=model.served_tickets, completed_dine_in=len(model.channel_durations['Dine-in']),
                guest_arrivals=model.guest_arrivals, unseated_guests=model.unseated,
                online_demand=dict(demand), admission_refusals=dict(model.admission_refusals),
                backlog_at_intake_cutoff=model.open_at_intake_cutoff, backlog_at_closing=model.open_at_close,
                clearance=clock(model.minute), minutes_after_close=model.minute-model.close_minute,
                last_ticket_ready=clock(model.last_ticket_ready) if model.last_ticket_ready is not None else None,
                last_ticket_minutes_after_close=max(0, (model.last_ticket_ready or 0)-model.close_minute),
                cancel_comp_required=sum(model.recovery_counts.values()),
                completed_before_cancel_comp_limit=sum(model.completed_before_limit.values()),
                max_ready_minutes=max(durations, default=0),
                mean_ready_minutes=round(sum(durations)/len(durations), 2) if durations else 0,
                p90_ready_minutes=durations[int((len(durations)-1)*.9)] if durations else 0,
                tickets_at_least_90_minutes=sum(d >= 90 for d in durations),
                max_chef_tasks_per_minute=model.max_chef_tasks, preparation_minutes=model.preparation_minutes,
                curry_tikka_batches=model.prep_batches[CURRY_TIKKA],
                opening_curry_tikka_batches=model.preopening_batches.get(CURRY_TIKKA, 0),
                curry_tikka_portions_remaining=model.stock[CURRY_TIKKA])


def validate():
    expected = [(day, 'expected', seed) for day in ('2026-12-07', '2026-12-14') for seed in COMPARISON_SEEDS]
    stress = [('2026-12-07', 'dinner_rush', seed) for seed in COMPARISON_SEEDS[:2]]
    # Select these cases by offered volume, including a case with 82 online
    # attempts and 29 dine-in guests. Their service results are not fit targets.
    heavy = [('2026-12-07', 'expected', seed) for seed in (1080, 1087)]
    cases = expected + stress + heavy
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = []
        for case, result in zip(cases, pool.map(run_case, cases)):
            results.append(result)
            print(*case, result['completed'], result['online_demand'].get('unavailable', 0), result['clearance'], flush=True)
    output = dict(method='Full Indian services using finite curry tikka batches. '
                         'Worker minutes, equipment positions, stock and order accounting checked.',
                  cases=results)
    (ROOT/'docs/automatic_kitchen_validation.json').write_text(json.dumps(output, indent=2)+'\n')
    print(f'{len(results)} full services completed. Resource and accounting checks passed.', flush=True)


if __name__ == '__main__':
    validate()
