#!/usr/bin/env python3
"""Автоперевірка перекладу гри.

python3 check.py <тека або файл .tsv> [--stop СТОП-ЛИСТ.tsv] [--lang fr,de] [--except ВИНЯТКИ.tsv] [--limit 8]

Таблиця: id, speaker, en, uk, uk_f, kind (dialog / ui / text / skip) і колонки інших офіційних мов: fr, de, pl, es…
За ними перевіряється й форматування: пробіли на краях, переноси, особливі знаки.
ВИНЯТКИ.tsv (лінія, id, причина) — рядки, де збіг зі стоп-листом хибний.
ПОМИЛКА — треба виправити до збірки; УВАГА — переглянути очима. Код виходу 1, якщо є помилки.
Для реплік позначає паузи (три крапки), яких не стільки чи які не там, де в оригіналі.
Наприкінці — діагноз читабельності: довжина проти інших мов, частка важких фраз і прикметні слова, яких забагато
(група «прикметне слово» у стоп-листі; далі — pack.py --only hard і --grep).
"""
import argparse, collections, csv, glob, os, re, sys
csv.field_size_limit(10**9)
TAG = re.compile(r'<[^<>]*>|\{[^{}]*\}|\$\d+|%[A-Z_]{2,}|%[sdif]\b|%\d+\$[sdif]|&\w+;')
# Знаки, що зазвичай щось означають для гри: переноси, табуляції, нерозривні пробіли, маркери, стрілки, ™, символи шрифту з кнопками.
PLAIN = re.compile(r'''[\w\s.,:;!?…'"’‘“”„«»()\[\]/\\%&+$№#°¿¡·ʼ`´=—–‐‑-]''')
BR = re.compile(r'<br\s*/?>', re.I)
SHOWN = re.compile(r'<[^<>]*>|\{[^{}]*\}')

def files(p):
    return [p] if os.path.isfile(p) else sorted(glob.glob(os.path.join(p, '**', '*.tsv'), recursive=True))

def load_stop(p):
    out = []
    for r in csv.DictReader(open(p, encoding='utf-8-sig', newline=''), delimiter='\t'):
        if not r.get('шаблон'): continue
        fl = 0 if r.get('регістр') else re.I
        try:
            out.append((r['група'], r['неправильно'], r['правильно'], re.compile(r['шаблон'], fl),
                        re.compile(r['умова_en'], re.I) if r.get('умова_en') else None))
        except re.error as e:
            print('хибний шаблон у стоп-листі:', r['неправильно'], e, file=sys.stderr)
    return out

def tags(s):
    """Теги без <br>: перенос порівнює shape()."""
    return sorted(t for t in TAG.findall(s) if not BR.fullmatch(t))

def shape(s):
    """Форматування рядка: краї, переноси, особливі знаки."""
    s = s.replace('\\r', '\r').replace('\\n', '\n').replace('\\t', '\t').replace('\r\n', '\n')
    edge = lambda x: re.match(r'\s*', x).group()
    body = TAG.sub(' ', s); inner = s.strip(); nl, br = inner.count('\n'), len(BR.findall(inner))
    return {'пробіли чи переноси на початку': edge(s), 'пробіли чи переноси в кінці': edge(s[::-1])[::-1],
            'переноси всередині': nl + br, 'спосіб переносу': ' і '.join(['\\n'] * bool(nl) + ['<br>'] * bool(br)) or 'немає', 'табуляції': s.count('\t'), 'нерозривні пробіли': s.count('\u00a0'),
            'особливі знаки': ''.join(sorted(c for c in body if not PLAIN.match(c)))}

def compare_shape(v, en, others):
    """Порівнює форматування з англійською та іншими офіційними мовами. Повертає (рівень, що, подробиці)."""
    show = lambda x: repr(x) if isinstance(x, str) else str(x)
    u, e, os_ = shape(v), shape(en), [shape(x) for x in others if x and x.strip()]
    for k in u:
        if k == 'спосіб переносу' and u['переноси всередині'] != e['переноси всередині']: continue
        rest = [x[k] for x in os_]; agree = len(rest) > 1 and len(set(rest)) == 1
        info = f'українська {show(u[k])}, англійська {show(e[k])}' + (f', інші мови {" / ".join(sorted({show(x) for x in rest}))}' if rest else '')
        if u[k] == e[k]:
            if agree and rest[0] != e[k]: yield 'УВАГА', f'{k}: інші мови одностайно роблять інакше, ніж англійська', info
        elif k == 'нерозривні пробіли': yield 'УВАГА', f'{k}: не як в оригіналі', info
        elif u[k] in rest: 
            if not agree: yield 'УВАГА', f'{k}: не як в англійській, але так роблять інші мови', info
        else: yield ('ПОМИЛКА' if all(x == e[k] for x in rest) else 'УВАГА'), f'{k}: не як в оригіналі', info

def vis(s): return len(SHOWN.sub('', (s or '').replace('\\n', ' ')))

def cap(r, langs):
    """Найдовший із текстів англійською та іншими мовами: межа для українського."""
    return max(vis(r.get(x)) for x in ['en', *langs])

def over(r, langs):
    """Українська помітно довша за всі мови (потрібні хоч дві інші)."""
    return len(langs) > 1 and vis(r.get('uk')) > cap(r, langs) + 2

PAUSE = re.compile(r'\.{3}|…|[?!]\.\.')
def pauses(t):
    """Відносні місця пауз (три крапки) в рядку."""
    t = (t or '').strip(); return [m.start() / max(1, len(t)) for m in PAUSE.finditer(t)]

def pause_issue(r, langs):
    """Пауз не стільки, як в оригіналі, або вони помітно не там. Мовчить, коли так само роблять дві інші мови."""
    if '--' in r['uk'] and '---' not in r['uk'] and sum('--' not in r[x] for x in langs if (r.get(x) or '').strip()) >= 2:
        return 'знак «--»: інші мови дають тут три крапки або тире'
    pe, pu = pauses(r['en']), pauses(r['uk'])
    other = [pauses(r.get(x)) for x in langs if (r.get(x) or '').strip()]
    if len(pe) != len(pu):
        if sum(len(p) == len(pu) for p in other) >= 2: return ''
        return f'пауз (...) {len(pu)}, в оригіналі {len(pe)}'
    if len(r['uk']) >= 25 and any(abs(a - b) > 0.3 for a, b in zip(pe, pu)): return 'пауза не там, де в оригіналі'
    return ''

def hard(uk):
    """Фраза, яку важко сприйняти з першого разу: довге речення або три й більше ком, тире, двокрапок в одному реченні."""
    return any(len(x) > 105 or len(re.findall('[,;:—–]', x)) >= 3 for x in re.split(r'(?<=[.!?…])\s+|\\n|\n', SHOWN.sub('', uk or '')))

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('path'); a.add_argument('--limit', type=int, default=8)
    a.add_argument('--stop', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'stop-list.tsv'))
    a.add_argument('--lang', default='', help='колонки інших офіційних мов; без цього беруться всі дволітерні колонки')
    a.add_argument('--except', dest='exc', help='таблиця винятків для стоп-листа')
    o = a.parse_args(); stop = load_stop(o.stop);
    exc = {(r['лінія'], r['id']) for r in csv.DictReader(open(o.exc, encoding='utf-8-sig', newline=''), delimiter='\t')} if o.exc else set()
    langs = [x for x in o.lang.split(',') if x]
    auto = not o.lang
    found = []; same = collections.defaultdict(lambda: collections.defaultdict(list)); n = 0; st = collections.Counter(); words = collections.Counter()
    for f in files(o.path):
        line = os.path.splitext(os.path.basename(f))[0]
        rd = csv.DictReader(open(f, encoding='utf-8-sig', newline=''), delimiter='\t')
        miss = {'id', 'en', 'uk'} - set(rd.fieldnames or [])
        if auto: langs = [x for x in rd.fieldnames or [] if re.fullmatch('[a-z]{2}', x) and x not in ('id', 'en', 'uk', 'ru', 'to')]
        if auto and len(langs) < 2: found.append(('УВАГА', 'замало інших мов у таблиці: рід, «ти / ви» і форматування не звірити', line, '', f'є: {", ".join(langs) or "жодної"}'))
        if miss: sys.exit(f'{f}: немає колонок {", ".join(sorted(miss))}')
        for r in rd:
            kind = (r.get('kind') or '').strip(); en = r['en'] or ''
            if kind == 'skip' or not en.strip(): continue
            n += 1
            add = lambda lv, what, frag='': found.append((lv, what, line, r['id'], frag.replace('\n', '⏎')[:110]))
            if not (r['uk'] or '').strip(): add('ПОМИЛКА', 'не перекладено', en); continue
            if r['uk'] == en and re.search(r'[A-Za-z]{3,}.*\s.*[A-Za-z]{3,}', TAG.sub(' ', en)): add('УВАГА', 'лишилося як в оригіналі', en)
            for c in ('uk', 'uk_f'):
                v = r.get(c) or ''
                if not v: continue
                if tags(en) != tags(v):
                    like = any(tags(r.get(x) or '') == tags(v) for x in langs if (r.get(x) or '').strip())
                    add('УВАГА' if like else 'ПОМИЛКА', 'теги не як в англійській, але як в іншій мові' if like else 'теги не збігаються', v)
                for lv, what, info in compare_shape(v, en, [r.get(x) for x in langs]): add(lv, what, f'{info} | {v}')
                t = TAG.sub(' ', v)
                if re.search('[ыэъёЫЭЪЁ]', t): add('ПОМИЛКА', 'російська літера', t)
                if re.search(r'[а-яіїєґА-ЯІЇЄҐ][a-zA-Z]|[a-zA-Z][а-яіїєґА-ЯІЇЄҐ]', re.sub(r'\\[nrt]', ' ', t)): add('ПОМИЛКА', 'латинка всередині слова', t)
                if '"' in t: add('ПОМИЛКА', 'прямі лапки замість «»', t)
                if re.search(r"[а-яіїєґ]['`´][а-яіїєґ]", t, re.I): add('ПОМИЛКА', 'апостроф не ’', t)
                if '  ' in v.strip() and '  ' not in en: add('УВАГА', 'подвійний пробіл', v)
                for g, bad, good, p, cond in ([] if (line, r['id']) in exc else stop):
                    if cond and not cond.search(en): continue
                    if g == 'прикметне слово': words[bad] += len(p.findall(t)) if c == 'uk' else 0; continue
                    m = p.search(t)
                    if m:
                        lv = 'УВАГА' if g in ('перевірити очима', 'небажано') else 'ПОМИЛКА'
                        add(lv, f'{g}: {bad} → {good}', t[max(0, m.start()-35):m.end()+35])
            if kind == 'ui':
                top = max(vis(en) + 4, cap(r, langs))
                if vis(r['uk']) > top: add('УВАГА', 'задовгий напис', f'{vis(r["uk"])} зн. проти {vis(en)}: {r["uk"]}')
            else:
                st['рядків'] += 1; st['en'] += vis(en); st['uk'] += vis(r['uk']); st['важких'] += hard(r['uk'])
                for x in langs:
                    if (r.get(x) or '').strip(): st[x] += vis(r[x]); st['en:' + x] += vis(en)
                w = pause_issue(r, langs)
                if w: add('УВАГА', 'паузи не як в оригіналі', f'{w} | {r["uk"]}')
                if over(r, langs): st['довших'] += 1; add('УВАГА', 'довше за всі інші мови', f'{vis(r["uk"])} зн., межа {cap(r, langs)}: {r["uk"]}')
            if not r.get('uk_f') and any(r.get(x + '_f') for x in langs): add('УВАГА', 'інші мови мають жіночий варіант, українська ні', r['uk'])
            same[(en, r.get('speaker') or '')][r['uk']].append(f'{line} {r["id"]}')
    for (en, sp), d in same.items():
        if len(d) > 1: found.append(('УВАГА', 'однаковий оригінал, різний переклад', '', '', f'{en[:50]} → ' + ' | '.join(f'{k[:40]} ({v[0]})' for k, v in list(d.items())[:3])))
    by = collections.Counter((x[0], x[1]) for x in found)
    for (lv, what), k in sorted(by.items(), key=lambda x: (x[0][0] != 'ПОМИЛКА', -x[1])):
        print(f'{lv}  {k:5}  {what}')
        for x in [y for y in found if (y[0], y[1]) == (lv, what)][:o.limit]: print('      ', x[2], x[3], '|', x[4])
    e = sum(1 for x in found if x[0] == 'ПОМИЛКА')
    if st['en']:
        k = st['рядків']; print(f'\nДовжина до англійської: українська {st["uk"]/st["en"]:.2f}' + ''.join(f', {x} {st[x]/st["en:"+x]:.2f}' for x in langs if st['en:' + x]) + f' | довших за всі мови {100*st["довших"]/k:.1f} % | важких фраз {100*st["важких"]/k:.1f} %')
    often = [f'{w} ×{k}' for w, k in words.most_common() if k >= max(5, n // 1000)][:12]
    if often: print('Прикметні слова, яких забагато: ' + ', '.join(often))
    print(f'Рядків: {n}. Помилок: {e}. Увага: {len(found)-e}.'); sys.exit(1 if e else 0)

if __name__ == '__main__': main()
