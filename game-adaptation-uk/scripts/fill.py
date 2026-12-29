#!/usr/bin/env python3
"""Вносить переклад у таблицю лінії й заповнює повтори.

python3 fill.py <файл лінії .tsv> <нове.tsv> [--force]

нове.tsv: id, uk, uk_f (uk_f можна не давати). Пробіли на краях, загублені проти оригіналу, відновлює.
Повтором вважає рядок, у якого збігаються англійська, мовець і всі інші мови.
Уже перекладене не змінює без --force.
"""
import argparse, csv, re, sys
csv.field_size_limit(10**9)
SP = r'(?:\s|\\n)*'

def edges(uk, en):
    if not uk: return uk
    core = re.sub(rf'^{SP}|{SP}$', '', uk)
    return re.match(SP, en).group() + core + re.search(rf'{SP}$', en).group()

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('new'); a.add_argument('--force', action='store_true')
    o = a.parse_args(); raw = open(o.path, encoding='utf-8-sig', newline='').read()
    T = list(csv.reader(raw.splitlines(True), delimiter='\t')); h = T[0]
    if 'uk_f' not in h: h.append('uk_f'); [q.append('') for q in T[1:]]
    ix = {c: h.index(c) for c in ('id', 'en', 'uk', 'uk_f')}; sp = h.index('speaker') if 'speaker' in h else None
    N = {r['id']: r for r in csv.DictReader(open(o.new, encoding='utf-8-sig', newline=''), delimiter='\t')}
    done, rep, same, used = 0, 0, {}, set()
    lg = [i for i, c in enumerate(h) if re.fullmatch('[a-z]{2}', c or '') and c not in ('id', 'en', 'uk', 'ru', 'to')]
    who = lambda q: (q[sp] if sp is not None else '',) + tuple(re.sub(r'\\[nrt]|[\W_]+', ' ', q[i].lower()).strip() for i in lg)   # різні переклади іншими мовами — різне значення
    for q in T[1:]:
        r = N.get(q[ix['id']])
        if not r or not (r.get('uk') or '').strip(): continue
        used.add(q[ix['id']])
        if q[ix['uk']].strip() and not o.force: continue
        q[ix['uk']], q[ix['uk_f']] = edges(r['uk'], q[ix['en']]), edges(r.get('uk_f') or '', q[ix['en']])
        same[q[ix['en']], who(q)] = (q[ix['uk']], q[ix['uk_f']]); done += 1
    for q in T[1:]:
        v = same.get((q[ix['en']], who(q)))
        if v and not q[ix['uk']].strip(): q[ix['uk']], q[ix['uk_f']] = v; rep += 1
    with open(o.path, 'w', encoding='utf-8', newline='') as f: csv.writer(f, delimiter='\t', lineterminator='\r\n' if '\r\n' in raw[:3000] else '\n').writerows(T)
    lost = [k for k in N if k not in used]
    print(f'внесено {done}, повторів {rep}, лишилося {sum(1 for q in T[1:] if q[ix["en"]].strip() and not q[ix["uk"]].strip())}' + (f'; немає такого id або порожньо: {", ".join(lost[:15])}' if lost else ''))
    sys.exit(1 if lost else 0)

if __name__ == '__main__': main()
