#!/usr/bin/env python3
"""Слова, яких немає в українському словнику: одруківки, вигадані форми, русизми.

pip install pymorphy3 pymorphy3-dicts-uk
python3 lexicon.py <тека або файл .tsv> [--glossary ГЛОСАРІЙ.tsv] [--out СЛОВНИК-ПЕРЕВІРКА.tsv]

Слово поза словником — не завжди помилка (імена, терміни гри), але кожне треба побачити очима.
"""
import argparse, collections, csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import TAG, files
try: import pymorphy3
except ImportError: sys.exit('Спершу: pip install pymorphy3 pymorphy3-dicts-uk')
W = re.compile(r"[А-Яа-яҐґЄєІіЇї][А-Яа-яҐґЄєІіЇї’'-]*")

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('--glossary'); a.add_argument('--out', default='СЛОВНИК-ПЕРЕВІРКА.tsv')
    o = a.parse_args(); M = pymorphy3.MorphAnalyzer(lang='uk')
    known = set()
    if o.glossary:
        for w in W.findall(open(o.glossary, encoding='utf-8-sig').read()): known.add(w.lower().replace("'", '’'))
    ok = lambda w: w in known or M.word_is_known(w.replace('’', "'")) or M.word_is_known(w)
    cnt, ex, name = collections.Counter(), {}, collections.Counter()
    for f in files(o.path):
        line = os.path.splitext(os.path.basename(f))[0]
        for r in csv.DictReader(open(f, encoding='utf-8-sig', newline=''), delimiter='\t'):
            if (r.get('kind') or '') == 'skip': continue
            for c in ('uk', 'uk_f'):
                t = TAG.sub(' ', (r.get(c) or '').replace('\\n', ' '))
                for m in W.finditer(t):
                    w = m.group().strip("-'’"); k = w.lower().replace("'", '’')
                    if len(k) < 2: continue
                    cnt[k] += 1; ex.setdefault(k, f'{line} {r["id"]}: {t[max(0, m.start()-40):m.end()+40].strip()}')
                    s = t[:m.start()].rstrip()
                    if w[0].isupper() and s and s[-1] not in '.!?…:»—"(-': name[k] += 1
    out = []
    for k, n in cnt.items():
        if ok(k): continue
        parts = [p for p in k.split('-') if p]
        kind = 'складне' if len(parts) > 1 and all(ok(p) for p in parts) else 'власна назва?' if name[k] else 'НЕМАЄ'
        out.append((kind, k, n, ex[k].replace('\n', ' ')))
    out.sort(key=lambda x: (x[0] != 'НЕМАЄ', x[0], -x[2]))
    with open(o.out, 'w', encoding='utf-8', newline='') as h:
        w = csv.writer(h, delimiter='\t', lineterminator='\n'); w.writerow(['вид', 'слово', 'скільки', 'приклад']); w.writerows(out)
    print('Різних слів:', len(cnt), '| поза словником:', dict(collections.Counter(x[0] for x in out)), '→', o.out)

if __name__ == '__main__': main()
