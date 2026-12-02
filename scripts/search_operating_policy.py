"""Compare capacity policies without selecting an arbitrary service-time target."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import DemoConfig
from operating_policy import build

if __name__ == '__main__':
    cuisine = sys.argv[1] if len(sys.argv) > 1 else 'Indian'
    report = build(DemoConfig(cuisine=cuisine).model_dump(mode='json'),
                   lambda n, total: print(f'{n}/{total} services', flush=True))
    from calibration import CACHE
    print('Comparison saved to', CACHE/(report['id']+'.json'))
    print(report['explanation'])
