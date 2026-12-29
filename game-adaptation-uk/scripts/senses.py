#!/usr/bin/env python3
"""Помилки значення: де українська розходиться з іншими офіційними мовами.

python3 senses.py <тека або файл .tsv> [--prev ТЕКА_ПОПЕРЕДНЬОЇ_ЧАСТИНИ] [--read ПРОЧИТАНО.tsv] [--out ЗНАЧЕННЯ.tsv] [--min 0.35]

Види:
  ПЕРЕНЕСЕНО   текст той самий, що в попередній частині, а дві й більше інших мов відтоді змінилися (--prev)
  АНГЛІЙСЬКА   рядок не перекладено, хоча інші мови його переклали
  НЕ ЧИТАНО    рядка немає в журналі pack.py --log (--read)
  ПОВТОР       однакові англійська й українська, але інші мови різні: можливо, це різні речі
  РІЗНОБІЙ     англійська й інші мови однакові, а українська різна
  ЗНАЧЕННЯ     слова інших мов у цьому проєкті зазвичай перекладають інакше (число — наскільки, до 1)
Це підказка для очей, а не вирок: більшість «ЗНАЧЕННЯ» й «ПОВТОР» — правильні вільні переклади.
Добре ловить короткі рядки й погано — речення понад 15 слів: їх треба читати поруч з іншими мовами.
"""
import argparse, collections, csv, glob, math, os, re, sys
csv.field_size_limit(10**9)
TAG = re.compile(r'<[^<>]*>|\{[^{}]*\}|\[[^\]]*\]|\\[nrt]|\d+')
WORD = re.compile(r"[^\W\d_]+(?:[’'][^\W\d_]+)*")

def files(p): return [p] if os.path.isfile(p) else sorted(glob.glob(os.path.join(p, '**', '*.tsv'), recursive=True))
def norm(s): return re.sub(r'\\[nrt]|<br\s*/?>|[\W_]+', ' ', (s or '').lower()).strip()
def stems(s):
    w = (x.replace('’', '').replace("'", '') for x in WORD.findall(TAG.sub(' ', s or '').lower()))
    return {x[:5] for x in w if len(x) > 2}

def load(p):
    out = []
    for f in files(p):
        for r in csv.DictReader(open(f, encoding='utf-8-sig', newline=''), delimiter='\t'):
            if r.get('id') and norm(r.get('en')) and (r.get('kind') or '') != 'skip': r['_l'] = os.path.splitext(os.path.basename(f))[0]; out.append(r)
    return out

def lexicon(R, L):
    """Для кожної основи іншої мови — українські основи, які трапляються поруч із нею частіше за випадок."""
    U, C, J, N, seen = collections.Counter(), {l: collections.Counter() for l in L}, {l: collections.defaultdict(collections.Counter) for l in L}, 0, set()
    for r in R:
        u = stems(r['uk'])
        if not u or len(u) > 60 or (r['en'], r['uk']) in seen or r['uk'] == r['en']: continue
        seen.add((r['en'], r['uk'])); N += 1; U.update(u)
        for l in L:
            for x in stems(r.get(l)): C[l][x] += 1; J[l][x].update(u)
    B = {l: {} for l in L}
    for l in L:
        for x, c in J[l].items():
            n = C[l][x]
            if n < 4: continue
            best = sorted(((k * math.log(k * N / (n * U[u])), u, k / n) for u, k in c.items() if k > 1 and k * N / (n * U[u]) > 5 and (k / n >= .03 or k > 3)), reverse=True)
            sure = sum(p for _, _, p in best[:6])
            if sure >= .25: B[l][x] = ({u for _, u, _ in best[:14]}, min(1, sure) * math.log(N / n))
    return B

def score(uk, r, L, B):
    u, S = stems(uk), []
    for l in L:
        w = [(B[l][x][1], bool(B[l][x][0] & u)) for x in stems(r.get(l)) if x in B[l]]
        if w: S.append(sum(a for a, ok in w if not ok) / sum(a for a, _ in w))
    return sum(S) / len(S) if len(S) > 1 else 0

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('--prev'); a.add_argument('--read'); a.add_argument('--out', default='ЗНАЧЕННЯ.tsv'); a.add_argument('--min', type=float, default=.35)
    o = a.parse_args(); R = load(o.path); P = load(o.prev) if o.prev else []
    L = sorted({c for r in R[:2000] for c in r if re.fullmatch('[a-z]{2}', c or '') and c not in ('en', 'uk', 'ru', 'id', 'to') and (r[c] or '').strip()})
    if len(L) < 2: sys.exit(f'Інших мов у таблиці {len(L)}: значення перевірити нічим. Витягни ще дві-три.')
    T = [r for r in R if norm(r['uk'])]; out = []; add = lambda k, r, w: out.append((k, r['_l'], r['id'], r['uk'], r['en'], ' ¦ '.join(f'{l}: {r.get(l) or ""}' for l in L), w))
    sig = lambda r: tuple(norm(r.get(l)) for l in L); far = lambda x, y: sum(bool(p) and bool(q) and p != q for p, q in zip(x, y)) > 1
    old = {r['id']: r for r in P}
    for r in T:
        q = old.get(r['id'])
        if q and norm(q['en']) == norm(r['en']) and norm(q['uk']) == norm(r['uk']) and far(sig(q), sig(r)): add('ПЕРЕНЕСЕНО', r, 'було ' + ' ¦ '.join(f'{l}: {q.get(l) or ""}' for l in L))
        if r['uk'] == r['en'] and norm(TAG.sub(' ', r['en'])) and sum(bool(x) and x != norm(r['en']) for x in sig(r)) > 1: add('АНГЛІЙСЬКА', r, '')
    if o.read:
        seen = {(x[0], x[1], x[2]) for x in csv.reader(open(o.read, encoding='utf-8'), delimiter='\t') if len(x) > 2}
        for r in T:
            if (r['_l'], r['id'], 'edit') not in seen: add('НЕ ЧИТАНО', r, '')
    G, H = collections.defaultdict(dict), collections.defaultdict(dict)
    for r in T: G[r['en'], r['uk']].setdefault(sig(r), r); H[(r['en'], r.get('speaker')) + sig(r)].setdefault(norm(r['uk']), r)
    for g in G.values():
        s = list(g)
        if len(s) > 1 and any(far(s[0], x) for x in s[1:]): [add('ПОВТОР', r, '') for r in g.values()]
    for g in H.values():
        if len(g) > 1: [add('РІЗНОБІЙ', r, '') for r in g.values()]
    B = lexicon(T + [r for r in P if norm(r['uk'])], L); was = set(); V = []
    for r in T:
        k = (r['en'], r['uk']) + sig(r)
        if k in was or r['uk'] == r['en']: continue
        was.add(k); s = score(r['uk'], r, L, B)
        if s >= o.min: V.append((s, r))
    for s, r in sorted(V, key=lambda x: -x[0]): add('ЗНАЧЕННЯ', r, f'{s:.2f}')
    with open(o.out, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, delimiter='\t', lineterminator='\n'); w.writerow(['вид', 'лінія', 'id', 'uk', 'en', 'інші мови', 'подробиці']); w.writerows(out)
    print(f'рядків {len(T)}, мови {", ".join(L)}:', dict(collections.Counter(x[0] for x in out)), '→', o.out)
    sys.exit(1 if any(x[0] in ('ПЕРЕНЕСЕНО', 'АНГЛІЙСЬКА', 'НЕ ЧИТАНО') for x in out) else 0)

if __name__ == '__main__': main()
