import sys,tempfile,json,os
from pathlib import Path
sys.path.insert(0,'/mnt/data/seg8audit/Misora-Editor-main')
from core.xuat_cleanup import CleanupCandidate,capture_source_fingerprints,execute_cleanup
from core import xuat_cleanup

out={}
with tempfile.TemporaryDirectory(prefix='seg8-cleanup-toc-') as td:
    root=Path(td)/'root'; parent=root/'Translation'/'en'/'Text'; parent.mkdir(parents=True)
    src=parent/'a.txt'; original=b'target=inside\nkeep=stay\n'; src.write_bytes(original)
    fps=capture_source_fingerprints([src])
    cand=CleanupCandidate(src,'a.txt',1,'target','inside','inside','applied',True,'test')
    outside=Path(td)/'outside'; outside.mkdir(); outsrc=outside/'a.txt'; outsrc.write_bytes(original)
    saved=parent.with_name('Text_saved'); parent.rename(saved); parent.symlink_to(outside,target_is_directory=True)
    try:
        report=execute_cleanup([cand],fps,Path(td)/'archive',allow_unarchived_deletion=True,safety_backup_enabled=False)
        out['parent_symlink_toc']={'modified':[str(p) for p in report.modified_files], 'errors':[(str(p),e) for p,e in report.errors],
          'outside_after':outsrc.read_bytes().decode(),'original_renamed_after':(saved/'a.txt').read_bytes().decode(),'root_is_symlink':parent.is_symlink()}
    except Exception as e: out['parent_symlink_toc']={'raised':type(e).__name__+': '+str(e),'outside_after':outsrc.read_bytes().decode()}

with tempfile.TemporaryDirectory(prefix='seg8-cleanup-rollback-') as td:
    d=Path(td); p1=d/'a.txt'; p2=d/'b.txt'; p3=d/'c.txt'
    for p in (p1,p2,p3): p.write_text('remove=me\nkeep=yes\n',encoding='utf-8')
    fps=capture_source_fingerprints([p1,p2,p3])
    cands=[CleanupCandidate(p,'x/'+p.name,1,'remove','me','me','applied',True,'test') for p in (p1,p2,p3)]
    real_replace=os.replace; state={'failed':False}
    def sabotage(src,dst):
        if Path(dst)==p2 and not state['failed']:
            state['failed']=True
            real_replace(src,dst)
            raise OSError('injected post-replace failure')
        return real_replace(src,dst)
    xuat_cleanup.os.replace=sabotage
    try:
        report=execute_cleanup(cands,fps,d/'archive',allow_unarchived_deletion=True,safety_backup_enabled=False)
    finally: xuat_cleanup.os.replace=real_replace
    out['batch_rollback']={'modified':[p.name for p in report.modified_files], 'rolled_back':[p.name for p in report.rolled_back_files],
      'untouched':[p.name for p in report.untouched_files], 'errors':[(p.name,e) for p,e in report.errors],
      'contents':{p.name:p.read_text() for p in (p1,p2,p3)}}
print(json.dumps(out,indent=2))
