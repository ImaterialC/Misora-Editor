import sys,json,hashlib,traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,'/mnt/data/seg8audit/Misora-Editor-main')
from core.search_engine import ProjectSearchEngine,SearchOptions
import core.search_engine as se
from core.bundle_io import NoTextAssetBundleError
from core.monobehaviour_io import MonoBehaviourNotFoundError
from core.lipsync_others import UnsupportedLipSyncBundleError
from core.story_ast import StoryDocument,Record
from core.mtl_engine import MTLEngine,MTLConfig
from core.glossary_v4.desktop import load_directory,GlossaryConfig,GlossarySessionStore,prepare_story_glossary_export,verify_and_restore_response
from core.glossary_v4.desktop_story import build_live_target_snapshots,scan_story_doc_xu003

out={}
# Search normalization and matching
texts=['e\u0301','é','ＡＢＣ','ﬃ','カ\u3099','ガ','A  B','A\u00a0B','Straße','a--b']
norm={t:ProjectSearchEngine._norm_search_with_spans(t) for t in texts}
out['normalization']={k:{'normalized':v[0],'spans':v[1]} for k,v in norm.items()}
matcher_cases={}
for q,t,opts in [
 ('é','e\u0301',SearchOptions('é')),
 ('ABC','ＡＢＣ',SearchOptions('ABC')),
 ('が','か\u3099',SearchOptions('が')),
 ('ab','A  B',SearchOptions('ab')),
 ('hello','HELLO',SearchOptions('hello')),
 ('^H.*O$','HELLO',SearchOptions('^H.*O$',use_regex=True)),
 ('[','hello',SearchOptions('[',use_regex=True)),
]:
 try: matcher=ProjectSearchEngine._compile_matcher(opts); matcher_cases[q+'|'+repr(t)]=matcher(t)
 except Exception as e: matcher_cases[q+'|'+repr(t)]=type(e).__name__+': '+str(e)
out['matchers']=matcher_cases
# Story->subtitle->lipsync dispatch using the actual search_file method and mocked loaders
sample=Path('/mnt/data/seg8audit/storydata_5012006.unity3d')
engine=ProjectSearchEngine(); opt=SearchOptions('NEEDLE',ignore_whitespace=False)
def run_case(name, story_exc=None, story_doc=None, sub_exc=None, sub_rows=None, lip_exc=None):
 calls=[]; errors=[]; skipped=[]
 def story(path):
  calls.append('story')
  if story_exc: raise story_exc('story failure')
  return story_doc, object(),None,None
 def sub(path):
  calls.append('subtitle')
  if sub_exc: raise sub_exc('subtitle failure')
  return SimpleNamespace(rows=sub_rows or []),object(),None,None
 def lip(path):
  calls.append('lipsync')
  if lip_exc: raise lip_exc('lipsync failure')
  box=SimpleNamespace(clean_text='NEEDLE',text='NEEDLE')
  return SimpleNamespace(meta=SimpleNamespace(asset_name='test'),boxes=[box]),object(),None,None
 with patch.object(se,'load_bundle_story',story),patch.object(se,'load_bundle_subtitle',sub),patch.object(se,'load_bundle_lipsync',lip),patch.object(se,'dispose_unity_env',lambda env:None):
  results=engine.search_file(sample,opt,on_error=lambda p,e:errors.append(e),on_skipped_lipsync=lambda p,e:skipped.append(e))
 return {'calls':calls,'result_types':[r.file_type for r in results],'results':[r.full_text for r in results],'errors':errors,'skipped':skipped}
# story empty success; subtitle is NOT considered
out['fallback_story_empty']=run_case('story-empty',story_doc=StoryDocument())
# story non-empty should be preferred
story_good=StoryDocument([Record(0,'print',['Mira','NEEDLE'])])
out['fallback_story_found']=run_case('story-found',story_doc=story_good)
# only NoTextAsset advances to subtitle
row=SimpleNamespace(text='NEEDLE',start_time=0.0,end_time=1.0)
out['fallback_subtitle']=run_case('subtitle',story_exc=NoTextAssetBundleError,sub_rows=[row])
# Subtitle empty success doesn't advance
out['fallback_subtitle_empty']=run_case('subtitle-empty',story_exc=NoTextAssetBundleError,sub_rows=[])
# only MonoBehaviourNotFound advances subtitle->lipsync
out['fallback_lipsync']=run_case('lipsync',story_exc=NoTextAssetBundleError,sub_exc=MonoBehaviourNotFoundError)
# generic story error blocks fallback
out['fallback_story_exception']=run_case('story-error',story_exc=ValueError)
# generic subtitle error blocks lipsync
out['fallback_subtitle_exception']=run_case('subtitle-error',story_exc=NoTextAssetBundleError,sub_exc=ValueError)
# lipsync unsupported skipped
out['fallback_lipsync_unsupported']=run_case('lipsync-unsupported',story_exc=NoTextAssetBundleError,sub_exc=MonoBehaviourNotFoundError,lip_exc=UnsupportedLipSyncBundleError)
# TagMasker through real MTL pipeline with stub provider response
cfg=MTLConfig(active_engine='Google',protect_tags=True,use_xuat_cache=False)
e=MTLEngine(cfg)
e._translate_google=lambda masked,cfg: masked.replace('__M_0__','').replace('__M_1__','')
try: out['tagmask_pipeline_missing']=e.translate('[b]Hello[/b]')
except Exception as ex: out['tagmask_pipeline_missing']=type(ex).__name__+': '+str(ex)
e2=MTLEngine(cfg)
e2._translate_google=lambda masked,cfg: masked+' __M_0__ __M_0__'
out['tagmask_pipeline_duplicate']=e2.translate('[b]Hello[/b]')
# Real glossary directory compatibility
root=Path('/mnt/data/seg8audit/glossary')
try:
 snap=load_directory(str(root)); out['glossary_load']={'ok':True,'digest':snap.digest,'domains':sorted(snap.domains.keys()) if hasattr(snap,'domains') else None,'types':str(type(snap))}
except Exception as ex: out['glossary_load']={'ok':False,'error':type(ex).__name__+': '+str(ex)}
# Path validation: JSON file, symlink directory, relative path
for v in [str(root),str(root/'manifest.json'),'glossary']:
 try: GlossaryConfig(enabled=True,glossary_dir=v).validate(); outcome='ACCEPT'
 except Exception as ex: outcome=type(ex).__name__+': '+str(ex)
 out.setdefault('glossary_config_validate',{})[v]=outcome
# actual story document and nonce/session negative tests using real glossary snapshot
if out['glossary_load']['ok']:
 doc=StoryDocument([Record(0,'print',['Mira','ミラ'])])
 store=GlossarySessionStore()
 try:
  plan=prepare_story_glossary_export(doc,snap,document_lifetime_id='doc1',store=store,locked_indices=set(),header_text='')
  gen=plan.generation; store.publish_generation(gen); live=build_live_target_snapshots(doc,locked_indices=set())
  good=f'GLOSS-SESSION: {gen.generation_nonce}\n@@#1|Mira\nHello'
  def check(label,payload,live_now=live):
   v=verify_and_restore_response(payload,generation=gen,live_targets_by_uid=live_now)
   return {'ok':v.ok,'hard_errors':v.hard_errors,'candidate_count':len(v.candidates)}
  out['glossary_sessions']={'nonce_valid':check('valid',good),'wrong_nonce':check('wrong',good.replace(gen.generation_nonce,'wrong')),
    'expired_or_invalidated':None,'modified_doc':None,'duplicate_blocks':None,'missing_blocks':None}
  store.invalidate_document('doc1')
  out['glossary_sessions']['expired_or_invalidated']=check('invalidated',good)
  plan2=prepare_story_glossary_export(doc,snap,document_lifetime_id='doc2',store=store,locked_indices=set(),header_text='')
  gen2=plan2.generation; live2=build_live_target_snapshots(doc,locked_indices=set())
  dup=f'GLOSS-SESSION: {gen2.generation_nonce}\n@@#1|Mira\nHello\n@@#1|Mira\nAgain'
  out['glossary_sessions']['duplicate_blocks']=check('duplicate',dup,live2) if gen2 is gen else {'ok':verify_and_restore_response(dup,generation=gen2,live_targets_by_uid=live2).ok,'hard_errors':verify_and_restore_response(dup,generation=gen2,live_targets_by_uid=live2).hard_errors}
  miss=f'GLOSS-SESSION: {gen2.generation_nonce}\n'
  r=verify_and_restore_response(miss,generation=gen2,live_targets_by_uid=live2)
  out['glossary_sessions']['missing_targets']={'ok':r.ok,'hard_errors':r.hard_errors}
  doc.inject_box(0,None,'changed')
  mod=f'GLOSS-SESSION: {gen2.generation_nonce}\n@@#1|Mira\nHello'
  r=verify_and_restore_response(mod,generation=gen2,live_targets_by_uid=build_live_target_snapshots(doc,locked_indices=set()))
  out['glossary_sessions']['modified_generation']={'ok':r.ok,'hard_errors':r.hard_errors}
 except Exception as ex: out['glossary_sessions_error']=type(ex).__name__+': '+str(ex)
print(json.dumps(out,ensure_ascii=False,indent=2,default=str))
