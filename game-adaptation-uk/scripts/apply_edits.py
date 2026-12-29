#!/usr/bin/env python3
"""Перевірка і внесення правок редактора.

python3 apply_edits.py <тека перекладу> правки.tsv --check [--show 0]
python3 apply_edits.py <тека перекладу> правки.tsv [--decisions рішення.tsv]

Правки (TSV із заголовком): id, було, стало. Необов’язкові колонки: лінія (файл; потрібна, коли id повторюється в кількох), колонка (uk / uk_f; типово uk), вага, аргумент.
«було» — увесь поточний текст або уривок, що трапляється в ньому рівно раз (так правлять довгі тексти); порожнє — замінити все без звірки.
Скрипт сам: відновлює пробіли й переноси на краях; розносить правку на приховані повтори (ті самі мовець, оригінал, інші мови й попередній переклад)
і на інші рядки з тим самим уривком від 30 знаків (статті, що діляться абзацом);
повторює її в uk_f, якщо той збігався з uk або містить той самий уривок, — інакше нагадує перевірити жіночий варіант.
Рішення координатора: №, рішення (ні / інше), текст, причина. Чого там немає — прийнято.
--show N друкує N правок (0 — усі) як «оригінал / було / стало» для перегляду координатором.
"""
import argparse, collections, csv, glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import tags, shape
from fill import edges
csv.field_size_limit(10**9)

def read(p): return list(csv.DictReader(open(p, encoding='utf-8-sig', newline=''), delimiter='\t'))
def norm(x): return re.sub(r'\\[nrt]|[\W_]+', ' ', (x or '').lower()).strip()

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('folder'); a.add_argument('edits'); a.add_argument('--decisions'); a.add_argument('--check', action='store_true'); a.add_argument('--show', type=int)
    o = a.parse_args(); E = read(o.edits); D = {int(r['№']): r for r in read(o.decisions)} if o.decisions else {}
    T, by, twin, every = {}, collections.defaultdict(list), collections.defaultdict(list), []
    for p in sorted(glob.glob(os.path.join(o.folder, '**', '*.tsv'), recursive=True)):
        raw = open(p, encoding='utf-8-sig', newline='').read(); R = list(csv.reader(raw.splitlines(True), delimiter='\t'))
        if not R or not {'id', 'en', 'uk'} <= set(R[0]): continue
        h = R[0]; ix = {c: h.index(c) for c in h}; lg = [i for c, i in ix.items() if re.fullmatch('[a-z]{2}', c or '') and c not in ('id', 'en', 'uk', 'ru', 'to')]
        T[p] = [R, '\r\n' if '\r\n' in raw[:3000] else '\n', False, ix]
        for q in R[1:]:
            q += [''] * (len(h) - len(q)); by[q[ix['id']]].append((p, q)); every.append((p, q))
            twin[(q[ix['speaker']] if 'speaker' in ix else '', q[ix['en']], q[ix['uk']], q[ix['uk_f']] if 'uk_f' in ix else '') + tuple(norm(q[i]) for i in lg)].append((p, q))
    group = {id(q): g for g in twin.values() if len(g) > 1 for _, q in g}   # приховані повтори — за станом до правок
    named = {(r['id'], r.get('колонка') or 'uk') for r in E}
    bad, warn, c, whole, shown = [], [], collections.Counter(), set(), []
    for i, r in enumerate(E, 1):
        d = D.get(i); col = r.get('колонка') or 'uk'; old, new = r.get('було') or '', r.get('стало') or ''
        if d and d['рішення'] == 'ні': c['відхилено'] += 1; continue
        if d and d['рішення'] == 'інше': new = d['текст']; c['змінено координатором'] += 1
        say = lambda m: bad.append(f'№{i} {r["id"]}: {m}')
        hit = [(p, q) for p, q in by.get(r['id'], []) if not r.get('лінія') or os.path.splitext(os.path.basename(p))[0] == r['лінія']]
        if not hit: say('немає такого id' + (' у цій лінії' if r.get('лінія') else '')); continue
        if len(hit) > 1: say('id є в кількох лініях — додай колонку «лінія»'); continue
        p, q = hit[0]; ix = T[p][3]
        if col not in ('uk', 'uk_f') or col not in ix: say('хибна колонка'); continue
        k, en, cur = ix[col], q[ix['en']], q[ix[col]]
        if not old or cur == old:
            if (r['id'], col) in whole: say('той самий рядок двічі'); continue
            whole.add((r['id'], col)); res = new; part = False
        elif cur.count(old) == 1: res = cur.replace(old, new); part = True
        else: say(('уривок «було» трапляється кілька разів: ' if old in cur else '«було» не збігається з поточним: ') + cur[:70]); continue
        res = edges(res, en) if res else res
        if res == cur: say('нічого не змінено'); continue
        if col == 'uk' and not res.strip(): say('порожнє «стало»'); continue
        if res and tags(en) != tags(res): say('теги не збігаються'); continue
        if res and shape(res)['переноси всередині'] != shape(cur)['переноси всередині'] != -1 and cur.strip(): say('змінилася кількість переносів'); continue
        if '\t' in res.replace('\\t', '\t') and '\t' not in en.replace('\\t', '\t'): say('зайва табуляція'); continue
        if re.search('[ыэъёЫЭЪЁ]', res): say('російська літера'); continue
        same = [(p2, q2) for p2, q2 in group.get(id(q), []) if q2 is not q and (q2[T[p2][3]['id']], col) not in named]
        for p2, q2 in [(p, q)] + same: q2[T[p2][3][col]] = res; T[p2][2] = True
        c['повторів'] += len(same); c['готово до внесення' if o.check else 'внесено'] += 1; shown.append((r['id'], en, cur, res))
        if col == 'uk' and 'uk_f' in ix and q[ix['uk_f']] and (r['id'], 'uk_f') not in named:   # жіночий варіант
            f = q[ix['uk_f']]; g = res if f == cur else f.replace(old, new) if part and f.count(old) == 1 else None
            if g is None: warn.append(f'№{i} {r["id"]}: uk змінено, а uk_f лишився — перевір: {f[:70]}')
            else:
                for p2, q2 in [(p, q)] + same: q2[T[p2][3]['uk_f']] = g
                c['жіночих варіантів'] += 1
        if part and len(old) >= 30:   # той самий уривок в інших рядках: статті, що діляться абзацом
            for p2, q2 in every:
                for c2 in ('uk', 'uk_f'):
                    j = T[p2][3].get(c2)
                    if j is not None and (q2[T[p2][3]['id']], c2) not in named and q2[j].count(old) == 1: q2[j] = q2[j].replace(old, new); T[p2][2] = True; c['той самий уривок в інших рядках'] += 1
    if not o.check:
        for p, (R, nl, ch, _) in T.items():
            if ch:
                with open(p, 'w', encoding='utf-8', newline='') as f: csv.writer(f, delimiter='\t', lineterminator=nl).writerows(R)
    if o.show is not None:
        cut = lambda s: s.replace('\n', '⏎')[:170]
        for n, en, cur, res in shown[:o.show or None]: print(f'{n} | {cut(en)}\n - {cut(cur)}\n + {cut(res)}')
    print(*bad, sep='\n'); print(*['УВАГА ' + w for w in warn], sep='\n'); print(dict(c), '| не внесено:', len(bad)); sys.exit(1 if bad else 0)

if __name__ == '__main__': main()
