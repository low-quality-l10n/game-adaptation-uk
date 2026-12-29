#!/usr/bin/env python3
"""Стислий текст лінії для перекладу чи вичитки: без повторів, службового й зайвих колонок.

python3 pack.py <файл .tsv> [--mode translate|edit] [--part N] [--glossary ГЛОСАРІЙ.tsv] [--lang pl,de,fr] [--chars 24000] [--log ПРОЧИТАНО.tsv]
                [--only hard] [--grep ВИРАЗ] [--ids ФАЙЛ] [--context 1]

Повтор ховає, лише коли збігаються й усі інші мови: однаковий англійський рядок може означати різне.
--log записує показані рядки до журналу; senses.py --read знайде за ним те, чого ніхто не читав.
Мови бере сам: до трьох наявних, найближчих до української, і серед них хоч одну з «ти / ви».
translate — лише неперекладені рядки; edit — українська першою, далі оригінал.
Без --part друкує тільки кількість частин і обсяг. Формат: id [мовець, коли змінюється] текст ¦ …
«== сцена» — початок сцени; (у дужках) — колонка note: ремарка чи підказка; ‹≤N› — українська довша за всі мови, межа N знаків.

Тематичне коло — лише відібрані рядки (►) із сусідніми репліками для розуміння:
  --only hard   довге речення, три й більше ком чи тире в одному реченні або текст, довший за всі мови
  --grep ВИРАЗ  регулярний вираз в англійській чи українській (лайка, знайдений шаблон помилки)
  --ids ФАЙЛ    id у першій колонці (виписані сталі вислови, скарги гравців)
"""
import argparse, csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import cap, hard, over
csv.field_size_limit(10**9)

# від найближчих до української; російської немає навмисно
NEAR = 'pl cs sk hr sr sl bg de fr es it pt nl ro sv da no fi hu el tr ja ko zh'.split()
TV = {'de', 'fr', 'es', 'it', 'cs', 'sk', 'hr', 'sr', 'sl', 'bg'}   # розрізняють «ти» і «ви»

def pick(have, n=3):
    L = [x for x in NEAR if x in have][:n]
    if len(L) == n and not TV & set(L): L[-1] = next((x for x in NEAR if x in have and x in TV), L[-1])
    return L

def rows(p): return list(csv.DictReader(open(p, encoding='utf-8-sig', newline=''), delimiter='\t'))
def flat(s): return (s or '').replace('\r', '').replace('\n', '\\n').replace('\t', '\\t')
def norm(x): return re.sub(r'\\[nrt]|[\W_]+', ' ', (x or '').lower()).strip()

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('--mode', choices=['translate', 'edit'], default='translate')
    a.add_argument('--chars', type=int, default=24000); a.add_argument('--part', type=int)
    a.add_argument('--lang', default=''); a.add_argument('--glossary'); a.add_argument('--log')
    a.add_argument('--only', choices=['hard']); a.add_argument('--grep'); a.add_argument('--ids'); a.add_argument('--context', type=int, default=1)
    o = a.parse_args(); seen, out = set(), []; data = rows(o.path); edit = o.mode == 'edit'
    have = {c for c in (data[0] if data else {}) if re.fullmatch('[a-z]{2}', c or '') and any((r.get(c) or '').strip() for r in data)}
    other = sorted(have - {'id', 'en', 'uk', 'ru', 'to'}); langs = [x for x in o.lang.split(',') if x and x != 'ru'] or pick(set(other))
    if len(langs) < 2: print(f'УВАГА: інших мов у таблиці {len(langs)}. Без двох-трьох рід, «ти / ви» і значення вгадуються навмання.', file=sys.stderr)
    hidden = {}
    for r in data:
        en = r['en'] or ''
        if (r.get('kind') or '') == 'skip' or not en.strip(): continue
        if not edit and (r['uk'] or '').strip(): continue
        if edit and not (r['uk'] or '').strip(): continue
        key = (en, r.get('speaker')) + ((r['uk'], r.get('uk_f')) if edit else ()) + tuple(norm(r.get(x)) for x in other)
        if key in seen: hidden[key].append(r['id']); continue
        hidden[key] = [r['id']]; r['_ids'] = hidden[key]
        seen.add(key); out.append(r)
    theme = bool(o.only or o.grep or o.ids)
    if theme:   # тематичне коло: позначені рядки й сусіди з тієї самої сцени
        ids = {x.split('\t')[0].strip() for x in open(o.ids, encoding='utf-8-sig')} if o.ids else set(); g = re.compile(o.grep, re.I) if o.grep else None
        hit = lambda r: (o.only and edit and (hard(r['uk']) or over(r, other))) or (g and g.search(f"{r['en']}\n{r['uk']}\n{r.get('uk_f') or ''}")) or bool(ids & set(r['_ids']))
        mark = [i for i, r in enumerate(out) if hit(r)]; keep = set(mark)
        for i in mark:
            for j in range(i - o.context, i + o.context + 1):
                if 0 <= j < len(out) and (out[j].get('scene') or '') == (out[i].get('scene') or '') and (out[i].get('scene') or abs(i - j) == 0): keep.add(j)
        for i in keep: out[i]['_n'] = i; out[i]['_ctx'] = i not in set(mark)
        out = [out[i] for i in sorted(keep)]
    parts, size = [[]], 0
    for r in out:   # ділимо за обсягом, щоб частина вміщалася в один показ
        k = 12 + (len(r['uk' if edit else 'en'] or '') if r.get('_ctx') else sum(len(r.get(c) or '') + 6 for c in ['en', *langs] + (['uk', 'uk_f'] if edit else [])))
        if size + k > o.chars and parts[-1]: parts.append([]); size = 0
        parts[-1].append(r); size += k
    if not o.part:
        todo = [r for r in out if not r.get('_ctx')]
        print(f'рядків {len(todo)}, частин {len(parts)}, слів {sum(len((r["en"] or "").split()) for r in todo)}, мови: en, {", ".join(langs) or "немає"}'); return
    part = parts[o.part - 1]
    if o.glossary:
        text = ' '.join(r['en'] for r in part).lower(); found = []
        for t in rows(o.glossary):
            w = (t.get('оригінал') or '').strip()
            if w and re.search(r'(?<!\w)' + re.escape(w.lower()), text): found.append(f'{w} = {t.get("переклад") or ""}')
        if found: print('ТЕРМІНИ: ' + '; '.join(found))
    if o.log:
        line = os.path.splitext(os.path.basename(o.path))[0]
        with open(o.log, 'a', encoding='utf-8', newline='') as f: csv.writer(f, delimiter='\t', lineterminator='\n').writerows((line, i, o.mode) for r in part if not r.get('_ctx') for i in r['_ids'])
    who, scene, last = '', None, None
    for r in part:
        sc = r.get('scene') or ''
        if sc != scene: print(f'\n== {sc}' if sc else ''); scene, who, last = sc, '', None
        if theme and last is not None and r['_n'] > last + 1: print('…')
        last = r.get('_n')
        if (r.get('note') or '').strip(): print('(' + flat(r['note']).strip('() ') + ')')
        sp = r.get('speaker') or ''; head = r['id'] + (f' [{sp}]' if sp != who else ''); who = sp
        if r.get('_ctx'): print('  ' + head, flat(r['uk' if edit else 'en'])[:200]); continue
        if (r.get('kind') or '') == 'ui' and not edit: head += f' <{len(r["en"])}>'
        if edit and over(r, other): head += f' ‹≤{cap(r, other)}›'
        cell = [flat(r['uk'])] + ([f'♀ {flat(r["uk_f"])}'] if r.get('uk_f') else []) if edit else []
        print(('► ' if theme else '') + head, ' ¦ '.join(cell + [flat(r['en'])] + [f'{x}: {flat(r.get(x))}' + (f' ♀ {flat(r[x + "_f"])}' if r.get(x + '_f') else '') for x in langs if r.get(x)]))

if __name__ == '__main__': main()
