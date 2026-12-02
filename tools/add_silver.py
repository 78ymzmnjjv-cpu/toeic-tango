#!/usr/bin/env python3
"""Add the 銀のフレーズ words that are not already in the app (decks sv1..sv5) to index.html.

usage: python3 tools/add_silver.py [--dry-run]

Reads tools/silver/in_sv*.txt (key|word|hint) and tools/silver/out_sv*.txt (R/E/C/X/P/S/F/H/T lines, see
tools/silver/SPEC.md). Every line is checked with the same rules the app uses when it reads the data; bad lines are
dropped and listed. A word is added only when its R and E lines are good (the other kinds are optional per word).
Running it again replaces the earlier sv lines, so the result is the same. sw.js gets a new VERSION.
A word's key is its position in its deck, so the run stops (writes nothing) unless every input word has R and E:
never drop or reorder words in in_sv*.txt once people have records; only add new words at the end of a deck.
"""
import glob
import hashlib
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SV = os.path.join(HERE, 'tools', 'silver')
DECKS = [('sv1', '銀 001–100', '銀のフレーズ・金にない語'), ('sv2', '銀 101–200', '銀のフレーズ・金にない語'),
         ('sv3', '銀 201–300', '銀のフレーズ・金にない語'), ('sv4', '銀 301–600', '銀のフレーズ・金にない語'),
         ('sv5', '銀 601–1000', '銀のフレーズ・金にない語')]


def block(src, name):
    head = 'const %s = `' % name
    if src.count(head) != 1:
        sys.exit('index.html: expected exactly one "%s"' % head)
    a = src.index(head) + len(head)
    return a, src.index('`;', a)


def bad_chars(s):
    return '`' in s or '${' in s or '\\' in s


def uniq_lower(xs):
    return len({x.lower() for x in xs}) == len(xs)


def check(kind, a, word):
    """a = fields after the kind letter (a[0] is the key). Returns the reason it is bad, or None."""
    n = {'R': 2, 'E': 3, 'C': 4, 'X': 6, 'P': 6, 'S': 4, 'F': 4, 'H': 2, 'T': 3}[kind]
    if len(a) != n:
        return '項目の数 %d（%d 必要）' % (len(a), n)
    if any(not x for x in a) and kind != 'S':
        return '空の項目'
    if kind in 'EX':
        en, ja = a[1], a[2]
        m = re.search(r'\*\*(.+?)\*\*', en)
        if en.count('**') != 2 or not m or not m[1].strip():
            return '英文の ** が1組でない'
        if ja.count('【') != 1 or ja.count('】') != 1 or not re.search(r'【[^【】]+】', ja):
            return '和訳の【】が1組でない'
        if kind == 'X' and not uniq_lower([m[1].strip(), *a[3:]]):
            return '誤答が重なる'
    if kind == 'C' and not uniq_lower(a[1:]):
        return '誤答が重なる'
    if kind == 'P':
        m = re.match(r'^(.*?)\*\*(.+?)\*\*(.*)$', a[1])
        if not m or a[1].count('**') != 2 or not uniq_lower([m[2], *a[2:]]):
            return '** か選択肢の重なり'
    if kind == 'S' and not all(a[1:]):
        return '空の項目（ない時は -）'
    if kind == 'F':
        m = re.match(r'^(.*?)\{(.+?)\}(.*)$', a[1])
        if not m or m[2].strip().lower() == a[2].lower():
            return '{} がないか正解と同じ'
    return None


def main():
    dry = '--dry-run' in sys.argv
    words = {}
    for p in sorted(glob.glob(os.path.join(SV, 'in_sv*.txt'))):
        for line in open(p, encoding='utf-8'):
            if line.strip():
                f = line.rstrip('\n').split('|')
                if len(f) != 3 or not re.fullmatch(r'sv\d+:\d+', f[0]) or not f[1].strip():
                    sys.exit('%s: 入力の行が key|word|hint の形でない: %s' % (os.path.basename(p), line.strip()))
                words[f[0]] = f[1].strip()
    rec, bad = defaultdict(lambda: defaultdict(list)), []
    for p in sorted(glob.glob(os.path.join(SV, 'out_sv*.txt'))):
        for i, line in enumerate(open(p, encoding='utf-8'), 1):
            line = line.strip().lstrip('﻿')
            if not line or line.startswith('//'):
                continue
            f = [s.strip() for s in line.split('|')]
            kind, a = f[0], f[1:]
            where = '%s:%d' % (os.path.basename(p), i)
            if kind not in 'RECXPSFHT' or len(kind) != 1 or not a:
                bad.append((where, '種類が不明', line)); continue
            if a[0] not in words:
                bad.append((where, 'key が入力にない', line)); continue
            why = '使えない文字' if bad_chars(line) else check(kind, a, words[a[0]])
            if why:
                bad.append((where, why, line)); continue
            rec[a[0]][kind].append(a)

    with open(os.path.join(HERE, 'index.html'), encoding='utf-8') as fh:
        src = fh.read()
    a, b = block(src, 'PARTS')
    part_ids = {l.split('|')[0][1:] for l in src[a:b].split('\n') if l.startswith('#')}

    keep = [k for k in words if rec[k]['R'] and rec[k]['E']]
    missing = [k for k in words if k not in keep]
    # keys are positions inside a deck, so a missing word would shift every later word onto another word's record
    if not keep or (missing and not dry):
        sys.exit('中止：R と E がそろっていない語があります（%d 語）。key がずれるので書き換えません: %s' % (
            len(missing), ', '.join('%s(%s)' % (k, words[k]) for k in missing[:20])))
    for d, _, _ in DECKS:
        ks = sorted((int(k.split(':')[1]) for k in words if k.split(':')[0] == d))
        if ks != list(range(len(ks))):
            sys.exit('中止：%s の番号が 0 から連続していません' % d)
    # renumber per deck so keys stay dense (key = deck:index into RAW)
    out = defaultdict(list)
    newkey = {}
    for d, _, _ in DECKS:
        ks = [k for k in keep if k.split(':')[0] == d]
        for i, k in enumerate(ks):
            newkey[k] = '%s:%d' % (d, i)
    raw = ''
    for d, name, sub in DECKS:
        ks = [k for k in keep if k.split(':')[0] == d]
        raw += '#%s|%s|%s\n' % (d, name, sub)
        for k in ks:
            raw += '%s|%s\n' % (words[k], rec[k]['R'][0][1])
    cnt = Counter()
    for k in keep:
        nk, r = newkey[k], rec[k]
        e = r['E'][0]
        out['EX'].append('%s|%s|%s' % (nk, e[1], e[2]))
        if r['C']:
            out['CZ'].append('|'.join([nk, *r['C'][0][1:]]))
        for x in r['X'][:2]:
            out['EX2'].append('|'.join([nk, *x[1:]]))
        for kind in 'PSFH':
            if r[kind]:
                out['LN'].append('|'.join([kind, nk, *r[kind][0][1:]])); cnt[kind] += 1
        if r['T']:
            ids = [s.strip() for s in r['T'][0][1].split(',') if s.strip()]
            if ids and all(i in part_ids for i in ids):
                out['PARTS'].append('%s|%s|%s' % (nk, ','.join(dict.fromkeys(ids)), r['T'][0][2])); cnt['T'] += 1
            else:
                bad.append(('T', '未定義のパーツ id', '|'.join(r['T'][0])))
        cnt['X'] += len(r['X'][:2]); cnt['C'] += bool(r['C'])

    print('語: %d / %d を入れます' % (len(keep), len(words)))
    if missing:
        print('  R か E がなくて入れない語:', ', '.join('%s(%s)' % (k, words[k]) for k in missing))
    print('  例文 %d・穴埋め %d・追加の例文 %d・言い換え %d・音 %d・間違い探し %d・ヒント %d・パーツ %d' % (
        len(keep), cnt['C'], cnt['X'], cnt['P'], cnt['S'], cnt['F'], cnt['H'], cnt['T']))
    print('捨てた行: %d' % len(bad))
    for why, n in Counter(w for _, w, _ in bad).most_common():
        print('  %s: %d' % (why, n))
    for where, why, line in bad[:40]:
        print('  - %s %s | %s' % (where, why, line[:100]))
    if dry:
        print('（--dry-run: 書き換えていません）'); return
    swp = os.path.join(HERE, 'sw.js')
    sw = open(swp, encoding='utf-8').read()
    if len(re.findall(r"const VERSION = '[^']*';", sw)) != 1:
        sys.exit('sw.js: VERSION の行が見つかりません（何も書き換えていません）')

    def strip_sv(text, is_raw=False):
        if is_raw:
            i = text.find('\n#sv1|')
            return text if i < 0 else text[:i + 1]
        return ''.join(l + '\n' for l in text.split('\n')
                       if l.strip() and not re.match(r'^([A-Z]\|)?sv\d:', l.strip()))

    a, b = block(src, 'RAW')
    body = strip_sv(src[a:b], True)
    if not body.endswith('\n'):
        body += '\n'
    src = src[:a] + body + raw + src[b:]
    for name in ('EX', 'CZ', 'EX2', 'LN', 'PARTS'):
        a, b = block(src, name)
        body = src[a:b]
        lead = '\n' if body.startswith('\n') else ''
        src = src[:a] + lead + strip_sv(body) + ''.join(l + '\n' for l in out[name]) + src[b:]
    # SVORDER: the whole silver book (tools/silver/words.txt, 1000 words) in its own order, as keys. A word the app
    # already had keeps that key (first deck that has it), the others are the sv keys written above.
    a, b = block(src, 'RAW')
    first, deck, n = {}, None, 0
    for line in src[a:b].split('\n'):
        line = line.strip()
        if not line:
            continue
        if line[0] == '#':
            deck, n = line[1:].split('|')[0], 0
            continue
        first.setdefault(line.split('|')[0].strip().lower(), '%s:%d' % (deck, n))
        n += 1
    book = [w.strip() for w in open(os.path.join(SV, 'words.txt'), encoding='utf-8') if w.strip()]
    lost = [w for w in book if w.lower() not in first]
    if lost:
        sys.exit('中止：銀の語が RAW に見つかりません: %s' % ', '.join(lost[:20]))
    order = [first[w.lower()] for w in book]
    a, b = block(src, 'SVORDER')
    src = src[:a] + '\n' + ''.join(','.join(order[i:i + 20]) + '\n' for i in range(0, len(order), 20)) + src[b:]
    print('銀の本の順: %d 語（うち sv の語 %d）' % (len(order), sum(k.startswith('sv') for k in order)))
    with open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8') as fh:
        fh.write(src)
    ver = hashlib.sha1(src.encode('utf-8')).hexdigest()[:10]
    sw2, n = re.subn(r"const VERSION = '[^']*';", "const VERSION = '%s';" % ver, sw)
    if n != 1:
        sys.exit('sw.js: VERSION の行が見つかりません')
    open(swp, 'w', encoding='utf-8').write(sw2)
    print('index.html を書き換え、sw.js の VERSION を %s にしました' % ver)


if __name__ == '__main__':
    main()
