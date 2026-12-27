import sys,json,hashlib,tempfile
from pathlib import Path
sys.path.insert(0,'/mnt/data/seg8audit/Misora-Editor-main')
from core.glossary_v4.desktop import load_directory,GlossaryConfig,GlossarySessionStore,prepare_story_glossary_export,verify_and_restore_response
from core.glossary_v4.desktop_story import build_live_target_snapshots
from core.story_ast import StoryDocument,Record
from dataclasses import replace
root=Path('/mnt/data/seg8audit/glossary')
snap=load_directory(str(root))
out={'digest':snap.digest,'manifest_schema':snap.manifest['schema_version'],'domain_counts':{n:len(snap.domain(n)) for n in ('characters','nicknames','guilds','locations','terms','variants')},'unit_references':len(snap.units['references']),'honorific_slots':len(snap.honorifics.get('suffixes',[]))}
# Symlink root rejection
with tempfile.TemporaryDirectory() as td:
 link=Path(td)/'glossary-link'; link.symlink_to(root,target_is_directory=True)
 try: load_directory(str(link)); out['symlink_directory']='ACCEPT'
 except Exception as e: out['symlink_directory']=type(e).__name__+': '+str(e)
# Actual v4 source XU003 guard
for txt in ['[[G_F_1001]]','ok']:
 doc=StoryDocument([Record(0,'print',['Mira',txt])]); store=GlossarySessionStore()
 try:
  plan=prepare_story_glossary_export(doc,snap,document_lifetime_id='xu003',store=store,locked_indices=set(),header_text='')
  out.setdefault('xu003',{})[txt]={'accepted':True,'masked_contains': '[[G_' in plan.full_payload}
 except Exception as e: out.setdefault('xu003',{})[txt]={'accepted':False,'error':type(e).__name__+': '+str(e)}
# full lifecycle sessions

def export_doc(lifetime, text='ミラ'):
 doc=StoryDocument([Record(0,'print',['Mira',text])]); store=GlossarySessionStore()
 plan=prepare_story_glossary_export(doc,snap,document_lifetime_id=lifetime,store=store,locked_indices=set(),header_text='')
 store.publish_generation(plan.generation)
 live=build_live_target_snapshots(doc,locked_indices=set())
 nonce=plan.generation.generation_nonce
 response=f'GLOSS-SESSION: {nonce}\n@@#1|Mira\nHello'
 return doc,store,plan.generation,live,response

doc,store,gen,live,response=export_doc('life1')
valid=verify_and_restore_response(response,generation=gen,live_targets_by_uid=live)
out['session_valid']={'ok':valid.ok,'candidates':len(valid.candidates)}
wrong=verify_and_restore_response(response.replace(gen.generation_nonce,'badnonce'),generation=gen,live_targets_by_uid=live)
out['session_wrong_nonce']={'ok':wrong.ok,'errors':wrong.hard_errors}
# invalidation + replacement: current store ref must fail host-side identity test; new generation invalidates old nonce
store.clear_all()
out['session_clear_all']={'generation_after_clear':store.get_generation('life1'),'epoch':store.configuration_epoch}
# consume is one-shot and removes lifetime once its sole target applied
doc_c,store_c,gen_c,live_c,response_c=export_doc('life-consume')
store_c.consume_targets('life-consume',gen_c.generation_nonce,{next(iter(gen_c.remaining_target_uids))})
out['session_consumed']={'generation_after_consume':store_c.get_generation('life-consume')}
replay=verify_and_restore_response(response_c,generation=gen_c,live_targets_by_uid=live_c)
out['session_stale_generation_direct_api']={'ok':replay.ok,'errors':replay.hard_errors,'note':'helper takes Generation directly; desktop host separately gates on current store identity'}
# duplicate target and missing sparse block
doc2,s2,g2,l2,r2=export_doc('life2')
dup=f'GLOSS-SESSION: {g2.generation_nonce}\n@@#1|Mira\nOne\n@@#1|Mira\nTwo'
rd=verify_and_restore_response(dup,generation=g2,live_targets_by_uid=l2)
out['duplicate_target']={'ok':rd.ok,'errors':rd.hard_errors}
miss=f'GLOSS-SESSION: {g2.generation_nonce}\n@@#2|Mira\nAbsent'
rm=verify_and_restore_response(miss,generation=g2,live_targets_by_uid=l2)
out['missing_target']={'ok':rm.ok,'errors':rm.hard_errors}
# stale source generation after document mutated
doc2.inject_box(0,None,'changed')
rst=verify_and_restore_response(r2,generation=g2,live_targets_by_uid=build_live_target_snapshots(doc2,locked_indices=set()))
out['stale_doc']={'ok':rst.ok,'errors':rst.hard_errors}
print(json.dumps(out,ensure_ascii=False,indent=2,default=str))
