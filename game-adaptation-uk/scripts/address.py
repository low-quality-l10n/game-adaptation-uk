#!/usr/bin/env python3
"""Стрибки «ти / ви» між парами персонажів у всій грі.

python3 address.py <тека або файл .tsv> [--pairs ПАРИ.tsv] [--except ВИНЯТКИ.tsv] [--limit 5]

Потрібні колонки id, speaker, to (до кого), uk; бажано scene. Без to адресата видно лише зі звертання, тож заповни to хоча б для головних персонажів.
ПАРИ.tsv: хто, до кого, форма (ти / ви), сцени-винятки через кому (де зміст виправдовує іншу форму). ВИНЯТКИ.tsv: id, причина (звертання до кількох людей, цитата).
З ПАРАМИ друкує рядки не за таблицею; без них — пари, де змішано обидві форми. Код виходу 1, якщо щось знайдено.
"""
import argparse, collections, csv, glob, os, re, sys
csv.field_size_limit(10**9)
W = r"(?<![\w’'])(?:%s)(?![\w’'])"
TY = re.compile(W % r"ти|тебе|тобі|тобою|тв(?:ій|оя|оє|ої|ого|оєму|оїм|оїх|оїми|оєю|ою)|\w{2,}(?:єш|еш|иш|їш)(?:ся)?", re.I)
VY = re.compile(W % r"ви|вас|вам|вами|ваш\w*|\w{2,}(?:єте|ете|ите|їте|йте|іть)(?:ся)?", re.I)
NOT = {'навіть', 'лише', 'мить', 'лиш', 'дещо', 'інше'}

def rows(p):
    for f in [p] if os.path.isfile(p) else sorted(glob.glob(os.path.join(p, '**', '*.tsv'), recursive=True)):
        for r in csv.DictReader(open(f, encoding='utf-8-sig', newline=''), delimiter='\t'):
            if r.get('uk') and r.get('speaker') and r.get('to'): yield os.path.basename(f)[:-4], r

def form(s):
    hit = lambda p: any(m.group().lower() not in NOT for m in p.finditer(s))
    t, v = hit(TY), hit(VY)
    return 'ти' if t and not v else 'ви' if v and not t else 'обидві' if t else ''

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('--pairs'); a.add_argument('--except', dest='ex'); a.add_argument('--limit', type=int, default=5)
    a = a.parse_args()
    table = lambda p: list(csv.reader(open(p, encoding='utf-8-sig', newline=''), delimiter='\t')) if p else []
    want = {(r[0], r[1]): r[2] for r in table(a.pairs) if len(r) > 2}; skip = {r[0] for r in table(a.ex) if r}
    free = {(r[0], r[1], x.strip()) for r in table(a.pairs) if len(r) > 3 for x in r[3].split(',') if x.strip()}
    P = collections.defaultdict(lambda: collections.defaultdict(list)); seen = 0
    for f, r in rows(a.path):
        seen += 1; k = form(r['uk'])
        if k and r['id'] not in skip and (r['speaker'], r['to'], r.get('scene') or '') not in free: P[r['speaker'], r['to']][k].append((f, r.get('scene') or '', r['id'], r['uk'][:110].replace('\n', ' ')))
    if not seen: sys.exit('Немає рядків із заповненими speaker і to — перевіряти нічого.')
    bad = 0
    for p, F in sorted(P.items()):
        w = want.get(p)
        if w: show = [k for k in F if k != w]
        elif not want and len(F) > 1: show = sorted(F, key=lambda k: len(F[k]))[:-1]
        else: show = []
        if not show: continue
        bad += 1; print(f'{p[0]} → {p[1]}: ' + ', '.join(f'{k} {len(v)}' for k, v in F.items()) + (f'; у таблиці «{w}»' if w else ''))
        for k in show:
            for x in F[k][:a.limit]: print('   ', k, '|', *x)
    print('Пар зі стрибками:', bad); sys.exit(1 if bad else 0)

if __name__ == '__main__': main()
