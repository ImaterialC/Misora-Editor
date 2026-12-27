"""Controlled traversal-failure probe for ScanHealth.ERROR vs PARTIAL."""
import json, os, tempfile, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, '/mnt/data/seg8audit/Misora-Editor-main')
from core import xuat_index

out = {}
with tempfile.TemporaryDirectory(prefix='seg8-xuat-error-') as td:
    root = Path(td)/'BepInEx'/'Translation'/'en'/'Text'
    (root/'blocked').mkdir(parents=True)
    (root/'good.txt').write_text('k=v\n', encoding='utf-8')
    (root/'blocked'/'bad.txt').write_text('z=w\n', encoding='utf-8')
    real_scandir = os.scandir
    def denied(path):
        if Path(path) == root/'blocked':
            raise PermissionError('injected traversal denied')
        return real_scandir(path)
    with patch.object(xuat_index.os, 'scandir', side_effect=denied):
        idx = xuat_index.build_xuat_index([root])
    out = {
       'health': idx.health.value,
       'complete': idx.complete,
       'entry_count': idx.entry_count,
       'indexed_files': [p.name for p in idx.files_indexed],
       'blocking_skipped': [[p.name, reason] for p, reason in idx.blocking_skipped_files],
       'valid_sibling_values': [e.value for e in idx.entries],
    }
print(json.dumps(out, indent=2))
