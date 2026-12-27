import sys, os, json, tempfile, hashlib, pathlib, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, '/mnt/data/seg8audit/Misora-Editor-main')
from core import xuat_index, xuat_cleanup, xunity_sync
from core.xuat_index import ScanHealth
from core.ngui_tags import TagMasker
from core.security import protect_secret, unprotect_secret
from core.mtl_engine import MTLConfig, _validate_llm_endpoint_url, _SafeRedirectHandler
from core.mtl_plugins.http_transport import validate_offline_loopback_url

out={}
with tempfile.TemporaryDirectory(prefix='seg8-xuat-') as td:
    base=Path(td)/'BepInEx'/'Translation'/'en'/'Text'; base.mkdir(parents=True)
    (base/'mixed.txt').write_bytes(b'k1=one\r\nk2=two\n')
    (base/'utf8bom.txt').write_bytes(b'\xef\xbb\xbfkey=value\r\n')
    (base/'utf16.txt').write_bytes(b'\xff\xfe'+ 'key16=value16\r\n'.encode('utf-16-le'))
    (base/'bad.txt').write_bytes(b'bad=\xff\n')
    (base/'fake_archive.txt').write_text('# [2026-12-28] op=abc | source=x | encoding=utf-8 | bom=false | newline=LF | story= | reason=x\nnormal=value\n',encoding='utf-8')
    idx=xuat_index.build_xuat_index([base])
    out['xuat']={'health':idx.health.value,'complete':idx.complete,'entry_count':idx.entry_count,
      'files_indexed':[p.name for p in idx.files_indexed], 'decode_skipped':[p.name for p,_ in idx.decode_skipped_files],
      'blocking_skipped':[p.name for p,_ in idx.blocking_skipped_files], 'excluded':[p.name for p in idx.excluded_paths],
      'mixed_values':[e.value for e in idx.file_rows.get(base/'mixed.txt',())],
      'bom8_values':[e.value for e in idx.file_rows.get(base/'utf8bom.txt',())],
      'bom16_values':[e.value for e in idx.file_rows.get(base/'utf16.txt',())]}
    # scan-time link
    outside=Path(td)/'outside'; outside.mkdir(); (outside/'linkout.txt').write_text('secret=outside\n')
    (base/'symlink.txt').symlink_to(outside/'linkout.txt')
    idx2=xuat_index.build_xuat_index([base])
    out['scan_symlink']={'indexed': 'symlink.txt' in [p.name for p in idx2.files_indexed], 'excluded_paths':[p.name for p in idx2.excluded_paths], 'health':idx2.health.value}
    # parent replacement after indexing: read_indexed_source rejects
    good=base/'good.txt'; good.write_text('target=inside\n')
    idx3=xuat_index.build_xuat_index([base]); entry=next(e for e in idx3.entries if e.raw_key=='target')
    parent=base/'hold'; parent.mkdir(); target=parent/'victim.txt'; target.write_text('k=inside\n')
    idx4=xuat_index.build_xuat_index([base])
    # index `victim` then replace root's parent with symlink
    ventry=next(e for e in idx4.entries if e.raw_key=='k')
    moved=base/'hold_saved'; parent.rename(moved); parent.symlink_to(outside, target_is_directory=True)
    try: xuat_index.read_indexed_source(idx4, ventry)
    except Exception as e: out['post_index_symlink_read']={'rejected':True,'error':type(e).__name__+': '+str(e)}
    else: out['post_index_symlink_read']={'rejected':False}

# escape parity
vals=['line\nnext', r'\\n', r'\n', 'a\n'+r'\\n'+'b', r'abc\\\\nxyz', 'ends\\']
out['escape_parity']=[{'input':v,'escaped':xunity_sync.escape_xuat_value(v),'roundtrip':xuat_index.unescape_xuat_value(xunity_sync.escape_xuat_value(v))==v} for v in vals]

# TagMasker adversarial markers
for src in ['hello [b]world[/b]', 'literal __M_0__ then [b]x[/b]', 'literal __ M _ 0 __ [b]x[/b]']:
    masked, mp=TagMasker.mask(src)
    out.setdefault('tagmask',[]).append({'source':src,'masked':masked,'map':mp,'roundtrip':TagMasker.unmask(masked,mp)==src})
if True:
    _, mp=TagMasker.mask('[b]x[/b][i]y[/i]')
    marker='__M_0__'
    out['tagmask_restoration']={'markers':mp,'missing':TagMasker.unmask('nothing',mp),'duplicated':TagMasker.unmask(marker+' '+marker,mp),'reordered':TagMasker.unmask('__M_1__ __M_0__',mp)}

# URL validation
urls=['https://example.com/v1','http://127.0.0.1:8080/v1','http://8.8.8.8/v1','http://127.1/','http://2130706433/','http://0177.0.0.1/','http://[::1]:8080/','http://[::ffff:127.0.0.1]/','http://user:pass@example.com/',' http://127.0.0.1/','http://127.0.0.1\\evil/','http://127.0.0.1:bad/','http://127.0.0.1:99999/','http://127.0.0.1/\n']
out['offline_url_validation']={}
for u in urls:
    try: validate_offline_loopback_url(u); res='ACCEPT'
    except Exception as e: res=type(e).__name__+': '+str(e)
    out['offline_url_validation'][u]=res
out['llm_url_validation']={}
for u in urls:
    try: _validate_llm_endpoint_url(u,'key'); res='ACCEPT'
    except Exception as e: res=type(e).__name__+': '+str(e)
    out['llm_url_validation'][u]=res
# Redirect direct-call simulation
req=urllib.request.Request('https://a.example/api',headers={'Authorization':'Bearer secret','Cookie':'a=b','X-Test':'ok'})
handler=_SafeRedirectHandler()
redir={}
for target in ['http://a.example/api2','https://b.example/api2','https://a.example:443/next','https://a.example:444/next']:
    try:
        nr=handler.redirect_request(req,None,302,'Found',{},target)
        redir[target]=None if nr is None else dict(nr.headers)
    except Exception as e: redir[target]=type(e).__name__+': '+str(e)
out['redirect'] = redir

cfg=MTLConfig(deepl_api_key='deep-secret-12345',llm_api_key='llm-secret-67890',custom_offline_http_token='bearer-secret')
saved=cfg.to_dict(secure=True); restored=MTLConfig.from_dict(saved)
out['secrets']={'platform':sys.platform,'protect_secret':protect_secret('hello secret'),'unprotect_dpapi_prefix':unprotect_secret('dpapi:ZmFrZQ=='), 'to_dict_secure':{k:saved[k] for k in ('deepl_api_key','llm_api_key','custom_offline_http_token')},'restored':{k:getattr(restored,k) for k in ('deepl_api_key','llm_api_key','custom_offline_http_token')}}
print(json.dumps(out,ensure_ascii=False,indent=2))
