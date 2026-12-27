"""Mandatory UnityPy runtime smoke test; refuses to fake success when unavailable."""
import importlib.util
import json
import platform
import sys
from pathlib import Path

root = Path('/mnt/data/seg8audit')
samples = sorted(root.glob('*.unity3d'))
result = {
    'python': sys.version,
    'executable': sys.executable,
    'platform': platform.platform(),
    'samples': [p.name for p in samples],
    'unitypy_spec': bool(importlib.util.find_spec('UnityPy')),
    'unitypy_version': None,
    'loads': [],
}
try:
    import UnityPy
except Exception as exc:
    result['import_error'] = f'{type(exc).__name__}: {exc}'
    result['unitypy_load_executed'] = False
else:
    result['unitypy_version'] = getattr(UnityPy, '__version__', 'unknown')
    result['unitypy_load_executed'] = True
    for path in samples:
        row = {'filename': path.name}
        try:
            env = UnityPy.load(str(path))
            objects = list(env.objects)
            row['load'] = 'OK'
            row['object_count'] = len(objects)
            row['types'] = sorted({getattr(getattr(obj, 'type', None), 'name', str(getattr(obj, 'type', None))) for obj in objects})
            row['objects'] = [
                {'type': getattr(getattr(obj, 'type', None), 'name', None), 'path_id': getattr(obj, 'path_id', None)}
                for obj in objects
            ]
        except Exception as exc:
            row['load'] = 'ERROR'
            row['error'] = f'{type(exc).__name__}: {exc}'
        result['loads'].append(row)
print(json.dumps(result, indent=2, ensure_ascii=False))
