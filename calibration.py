"""Cache current policy comparisons; service startup never runs a search."""
from hashlib import sha256
from pathlib import Path
import json
from threading import Lock

ROOT = Path(__file__).parent
CACHE = ROOT / 'app' / 'data' / 'calibration'
LOCK = Lock()
FIELDS = ('cuisine', 'service_date', 'seats', 'daily_covers', 'pickup_orders', 'delivery_orders', 'cooks', 'scenario',
          '_tandoor_skewers', '_tandoor_overlap', 'pan_attention')


def identity(config):
    digest = sha256()
    for name in ('calibration.py', 'operating_policy.py', 'workflow.py', 'american.py', 'restaurant.py', 'toast_data.py', 'kitchenflow.py'):
        digest.update((ROOT/name).read_bytes())
    # Include the imported demand/menu evidence, not merely its loader.
    for path in sorted((ROOT/'app'/'data').glob('*.json')):
        digest.update(path.read_bytes())
    # Comparisons always evaluate auto admission against the pressure reference.
    basis = {k: config.get(k) for k in FIELDS}
    basis['intervention'] = 'auto'
    digest.update(json.dumps(basis, sort_keys=True).encode())
    return digest.hexdigest()[:24], basis


def read(config):
    key, _ = identity(config)
    path = CACHE / (key+'.json')
    return json.loads(path.read_text()) if path.exists() else None


def build(config, progress=lambda *args: None):
    from operating_policy import build as search
    return search(config, progress)
