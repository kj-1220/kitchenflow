"""Regenerate bounded automatic kitchen checks without tuning model inputs."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from main import DemoConfig
from calibration import read
from workflow import Demo, clock


class CheckedService(Demo):
    max_chef_tasks = 0

    def _produce(self):
        super()._produce()
        for worker in self.worker_activity:
            assert worker['minutes_used'] <= 1.00001
            if 'chef' in worker['role'].lower():
                self.max_chef_tasks = max(self.max_chef_tasks, len(worker['assignments']))
        assert all(n >= 0 for n in self.stock.values())


def validate():
    rows = []
    for day in ['2026-12-07', '2026-12-14']:
        for seed in range(40, 50):
            config = DemoConfig(service_date=day, seed=seed).model_dump(mode='json')
            model = CheckedService(dict(config, _fast=True, _calibration=read(config)))
            for _ in range(432):
                model.step()
                if model.complete:
                    break
            rows.append({'date': day, 'seed': seed, 'complete': model.complete,
                         'policy': model.policy, 'policy_status': 'scheduler_admission' if model.schedule_admission else 'pressure_reference',
                         'backlog_at_intake_cutoff': model.open_at_intake_cutoff,
                         'backlog_at_closing': model.open_at_close,
                         'clearance': clock(model.minute) if model.complete else None,
                         'minutes_after_close': model.minute-model.close_minute if model.complete else None,
                         'cancel_comp_required': sum(model.recovery_counts.values()),
                         'completed_before_cancel_comp_limit': sum(model.completed_before_limit.values()),
                         'accepted': model.served_tickets+sum(t['ready'] is None for t in model.tickets),
                         'unavailable': model.online_demand['unavailable'],
                         'online_demand': dict(model.online_demand), 'unseated_guests': model.unseated,
                         'admission_refusals': dict(model.admission_refusals),
                         'max_chef_tasks_per_minute': model.max_chef_tasks,
                         'app_changes': len(model.control_history),
                         'mean_ready_minutes': round(sum(model.completed_durations)/max(1,len(model.completed_durations)), 1),
                         'max_ready_minutes': max(model.completed_durations, default=0),
                         'tickets_at_least_90_minutes': sum(d >= 90 for d in model.completed_durations),
                         'preparation_minutes': model.preparation_minutes})
    (ROOT/'docs/automatic_kitchen_validation.json').write_text(json.dumps(rows, indent=2)+'\n')
    assert all(r['complete'] for r in rows), 'Incomplete services recorded; inspect the results.'
    print(f"{len(rows)} full services completed; {min(r['minutes_after_close'] for r in rows)}–{max(r['minutes_after_close'] for r in rows)} minutes after closing.")


if __name__ == '__main__':
    validate()
