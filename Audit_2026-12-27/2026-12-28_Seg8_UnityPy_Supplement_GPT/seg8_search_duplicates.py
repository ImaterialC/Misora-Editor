"""Duplicate occurrence characterization using production search_file and StoryDocument."""
import json, sys
sys.path.insert(0, '/mnt/data/seg8audit/Misora-Editor-main')
from core.story_ast import StoryDocument, Record
from core.search_engine import ProjectSearchEngine, SearchOptions

doc = StoryDocument([
    Record(6, 'print', ['P', 'DUPLICATE']),
    Record(10, 'touch', []),
    Record(6, 'print', ['P', 'DUPLICATE']),
])
rows = ProjectSearchEngine().search_file(
    'fixture.unity3d', SearchOptions(query='DUPLICATE', ignore_whitespace=False), doc=doc
)
print(json.dumps({
    'box_count': len(doc.boxes),
    'result_count': len(rows),
    'results': [
        {'box_index': x.box_index, 'line_number': x.line_number, 'full_text': x.full_text,
         'source_span': [x.start_pos, x.end_pos]}
        for x in rows
    ],
}, indent=2))
