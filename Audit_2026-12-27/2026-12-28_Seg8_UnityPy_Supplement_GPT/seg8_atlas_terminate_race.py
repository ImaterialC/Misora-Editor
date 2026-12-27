import sys,io,threading,json
sys.path.insert(0,'/mnt/data/seg8audit/Misora-Editor-main')
from core.mtl_plugins.atlas_supervisor import _WorkerHandle
barrier=threading.Barrier(2)
calls=[]; lock=threading.Lock()
def trace(frame,event,arg):
    if frame.f_code.co_name=='terminate' and event=='line' and frame.f_lineno==403:
        barrier.wait(timeout=2)
    return trace
def kill():
    with lock: calls.append(threading.get_ident())
h=_WorkerHandle(generation=1,identity='test',stdin_file=io.BytesIO(),stdout_file=io.BytesIO(b''),stderr_file=None,kill_fn=kill)
threading.settrace(trace)
ts=[threading.Thread(target=h.terminate) for _ in range(2)]
for t in ts:t.start()
for t in ts:t.join(3)
threading.settrace(None)
print(json.dumps({'kill_fn_calls':len(calls),'threads_alive':[t.is_alive() for t in ts],'closed':h._closed},indent=2))
