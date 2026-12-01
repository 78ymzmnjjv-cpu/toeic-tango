#!/usr/bin/env python3
"""Pour the extra example sentences (EX2) and the word parts (PARTS) into index.html.

usage: python3 tools/merge_data.py [--ex2 FILE ...] [--parts FILE] [--index index.html] [--sw sw.js] [--dry-run]

Each option replaces the whole block it names (running it twice with the same files gives the same result).
Every line is checked first; bad lines are dropped and listed with the reason. Afterwards sw.js gets a new VERSION
(the first 10 hex digits of the SHA-1 of index.html, the same as `shasum index.html | cut -c1-10`).

EX2 line:   key|English with **word**|Japanese with 【word】|wrong1|wrong2|wrong3   (several lines per key are fine)
PARTS:      #id|form|meaning|接頭辞 or 語根 or 接尾辞     (a part)
            key|id,id|how the word is built               (a word; every id must be a defined part)
Lines that are empty or start with // are ignored.
"""
import argparse
import hashlib
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ('接頭辞', '語根', '接尾辞')


def block(src, name):
    """(start, end) of the text between `const NAME = \`` and the closing backtick."""
    head = 'const %s = `' % name
    if src.count(head) != 1:
        sys.exit('index.html: expected exactly one "%s"' % head)
    a = src.index(head) + len(head)
    b = src.index('`;', a)
    return a, b


def raw_keys(src):
    a, b = block(src, 'RAW')
    keys, deck, n = set(), None, 0
    for line in src[a:b].split('\n'):
        line = line.strip()
        if not line:
            continue
        if line[0] == '#':
            deck, n = line[1:].split('|')[0], 0
            continue
        keys.add('%s:%d' % (deck, n))
        n += 1
    return keys


def bad_chars(line):
    if '`' in line:
        return 'バッククォート ` を含む'
    if '${' in line:
        return '${ を含む'
    if '\\' in line:
        return 'バックスラッシュを含む'
    return None


def read_lines(paths):
    for p in paths:
        with open(p, encoding='utf-8') as f:
            for i, line in enumerate(f, 1):
                line = line.strip().lstrip('﻿')
                if line and not line.startswith('//'):
                    yield '%s:%d' % (os.path.basename(p), i), line


def check_ex2(paths, keys):
    good, bad, seen = [], [], set()
    for where, line in read_lines(paths):
        why = bad_chars(line)
        a = [s.strip() for s in line.split('|')]
        if not why and len(a) != 6:
            why = '項目の数が %d（6つ必要）' % len(a)
        if not why:
            k, en, ja, *ws = a
            m = re.search(r'\*\*(.+?)\*\*', en)
            if k not in keys:
                why = 'key %s が RAW にない' % k
            elif en.count('**') != 2 or not m or not m[1].strip():
                why = '英文の ** が1組でない'
            elif ja.count('【') != 1 or ja.count('】') != 1 or not re.search(r'【[^【】]+】', ja):
                why = '和訳の【】が1組でない'
            elif any(not w for w in ws):
                why = '誤答が空'
            elif len({x.lower() for x in [m[1].strip(), *ws]}) != 4:
                why = '誤答3つが互いに違わないか、正解と同じものがある'
            line = '|'.join(a)
            if not why and line in seen:
                why = '同じ行がすでにある'
        if why:
            bad.append((where, why, line))
        else:
            seen.add(line)
            good.append(line)
    return good, bad


def check_parts(paths, keys):
    rows = list(read_lines(paths))
    parts, words, bad, done = [], [], [], set()
    ids = set()
    for where, line in rows:  # parts first, wherever they are in the file
        if not line.startswith('#'):
            continue
        a = [s.strip() for s in line.split('|')]
        pid = a[0][1:]
        why = bad_chars(line)
        if not why and len(a) != 4:
            why = 'パーツ行の項目の数が %d（4つ必要）' % len(a)
        elif not why and not re.fullmatch(r'[\w-]+', pid, re.ASCII):
            why = 'パーツ id は英数字・_・- だけ'
        elif not why and (not a[1] or not a[2]):
            why = '表記か意味が空'
        elif not why and a[3] not in KINDS:
            why = '種類は 接頭辞／語根／接尾辞 のどれか'
        elif not why and pid in ids:
            why = 'パーツ id %s が二重' % pid
        if why:
            bad.append((where, why, line))
        else:
            ids.add(pid)
            parts.append('|'.join(a))
    for where, line in rows:
        if line.startswith('#'):
            continue
        a = [s.strip() for s in line.split('|')]
        why = bad_chars(line)
        if not why and len(a) != 3:
            why = '語の行の項目の数が %d（3つ必要）' % len(a)
        if not why:
            k, plist, note = a
            pl = [p.strip() for p in plist.split(',') if p.strip()]
            if k not in keys:
                why = 'key %s が RAW にない' % k
            elif k in done:
                why = 'key %s が二重' % k
            elif not pl:
                why = 'パーツ id がない'
            elif any(p not in ids for p in pl):
                why = '未定義のパーツ id: ' + ','.join(p for p in pl if p not in ids)
            elif not note:
                why = '成り立ちの説明が空'
        if why:
            bad.append((where, why, line))
        else:
            done.add(k)
            words.append('%s|%s|%s' % (k, ','.join(dict.fromkeys(pl)), note))
    return parts + words, bad


def report(name, good, bad):
    print('%s: %d 行を入れます、%d 行を捨てました' % (name, len(good), len(bad)))
    for why, n in Counter(w for _, w, _ in bad).most_common():
        print('  %s: %d 行' % (why, n))
    for where, why, line in bad[:30]:
        print('  - %s  %s  | %s' % (where, why, line[:90]))
    if len(bad) > 30:
        print('  …ほか %d 行' % (len(bad) - 30))


def main():
    ap = argparse.ArgumentParser(description='EX2 と PARTS を index.html に流し込む')
    ap.add_argument('--ex2', nargs='+', metavar='FILE', help='追加の例文のファイル（複数可）')
    ap.add_argument('--parts', metavar='FILE', help='語のパーツのファイル')
    ap.add_argument('--index', default=os.path.join(HERE, 'index.html'))
    ap.add_argument('--sw', default=os.path.join(HERE, 'sw.js'))
    ap.add_argument('--dry-run', action='store_true', help='検査だけして書き換えない')
    o = ap.parse_args()
    if not o.ex2 and not o.parts:
        ap.error('--ex2 か --parts を指定してください')
    with open(o.index, encoding='utf-8') as f:
        src = f.read()
    keys = raw_keys(src)
    plan = []
    if o.ex2:
        good, bad = check_ex2(o.ex2, keys)
        report('EX2', good, bad)
        print('  語の数: %d' % len({l.split('|')[0] for l in good}))
        plan.append(('EX2', good))
    if o.parts:
        good, bad = check_parts([o.parts], keys)
        report('PARTS', good, bad)
        plan.append(('PARTS', good))
    if o.dry_run:
        print('（--dry-run: 書き換えていません）')
        return
    for name, lines in plan:
        a, b = block(src, name)
        src = src[:a] + ''.join(l + '\n' for l in lines) + src[b:]
    with open(o.index, 'w', encoding='utf-8') as f:
        f.write(src)
    ver = hashlib.sha1(src.encode('utf-8')).hexdigest()[:10]
    with open(o.sw, encoding='utf-8') as f:
        sw = f.read()
    sw2, n = re.subn(r"const VERSION = '[^']*';", "const VERSION = '%s';" % ver, sw)
    if n != 1:
        sys.exit('sw.js: VERSION の行が見つかりません')
    with open(o.sw, 'w', encoding='utf-8') as f:
        f.write(sw2)
    print('index.html を書き換えました。sw.js の VERSION = %s' % ver)


if __name__ == '__main__':
    main()
