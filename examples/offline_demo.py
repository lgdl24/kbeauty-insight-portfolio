"""Reproduce the core design without contacting a store, YouTube, or AI API.

All numbers and reviews are synthetic. Outputs are local only.
"""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from tests import _release
from briefing import generate
from pipeline import merge

def main():
    # Repeated observations should be idempotent; a failed refresh retains last-good data.
    batch = dict(source='wiki', items=[dict(item='Collagen', status='OK',
        fetched_at='2026-12-02', rows=[dict(topic='Collagen', day='2026-12-02', views=100)])])
    first = merge({}, [batch])
    repeat = merge(first, [batch])
    failed = merge(repeat, [dict(source='wiki', items=[dict(item='Collagen',
        status='ERROR', fetched_at='2026-12-09', rows=[])])])
    assert len(repeat['wiki']) == 1 and failed['wiki'] == first['wiki']
    with TemporaryDirectory(prefix='kbeauty-synthetic-') as folder:
        state = Path(folder)
        run = generate(state, _release(), {}, {}, provider='off')
        result = json.loads((state / 'briefing.json').read_text())
        # Expose only the generated numerical facts and template text, never raw reviews.
        print(json.dumps(dict(origin='SYNTHETIC_FIXTURE',
            merge_checks={'deduplicated': True, 'last_good_retained': True},
            cards=[{k:c[k] for k in ('rule','facts','summary','writer')} for c in result['cards']],
            run={k:run[k] for k in ('found','template','ai')}), ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
