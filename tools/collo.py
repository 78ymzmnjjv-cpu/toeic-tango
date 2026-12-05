#!/usr/bin/env python3
"""Find the pattern each word is used in ("be eligible for ～", "allocate A to B") and pour it into index.html as COLLO.

usage: python3 tools/collo.py [--index index.html] [--sw sw.js] [--extra tools/collo_extra.txt] [--dry-run] [--show N]

Deterministic (no AI, no network): every word's example sentences (EX, the two EX2 sentences and the 言い換え sentence
of LN) are scanned around the **word**. A pattern is kept only when enough sentences agree on it (see RULES below),
so a preposition that just happens to follow the word once ("rose by 15 percent") is not taken for a collocation.
Hand-written lines in --extra (format below, marked "D" in the data) are added for words the scan misses; they must
not override a scanned pattern. Running it twice gives the same result. sw.js gets a new VERSION afterwards.

COLLO line:  key|pattern with **word**|source|how
             source = e0 (EX sentence), e1 / e2 (EX2 sentences), p (言い換え sentence); the sentence shown on the card back
             how    = A (agreed by 2+ sentences), F (fixed phrase: prep + word + prep), D (hand-written in --extra)
             pattern uses ～ for a noun phrase, A / B for two of them, do for a verb.
"""
import argparse
import hashlib
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from merge_data import block, bad_chars  # same block finder and character checks as the other data

PREPS = {'to', 'for', 'with', 'of', 'in', 'on', 'at', 'from', 'about', 'into', 'by', 'as', 'over', 'against',
         'among', 'between', 'toward', 'towards', 'within', 'through', 'without', 'upon', 'onto', 'under'}
# a preposition that starts a time / place / amount adjunct, not a collocation, when followed by one of these
ADJUNCT_NEXT = {'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'january', 'february',
                'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december',
                'today', 'tomorrow', 'yesterday', 'time', 'advance', 'person', 'detail', 'total', 'fact', 'general',
                'particular', 'addition', 'front', 'order', 'least', 'once', 'first', 'last', 'next', 'noon', 'night',
                'midnight', 'weekends', 'all', 'percent', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight',
                'nine', 'ten', 'twelve', 'fifteen', 'twenty', 'thirty', 'forty', 'fifty', 'hundred', 'half', 'several',
                'a few', 'an'}
ADJUNCT_PHRASE = re.compile(r'^(the|this|that|each|every|next|last|a|our) (morning|afternoon|evening|week|weekend|month|year|day|quarter|end|moment|meeting|past|future|area|office|city|world|country|region)\b')
BE = {'be', 'is', 'are', 'was', 'were', 'been', 'being', "'s", 'am', 'remain', 'remains', 'remained', 'become',
      'becomes', 'became', 'stayed', 'remaining', 'seem', 'seems', 'seemed', 'get', 'gets', 'got', 'feel', 'feels', 'felt', 'stay', 'stays'}
ADVS = {'very', 'so', 'too', 'easily', 'fully', 'highly', 'quite', 'not', 'always', 'still', 'also', 'now', 'often',
        'usually', 'currently', 'readily', 'widely', 'generally', 'well', 'completely', 'entirely', 'directly',
        'closely', 'strictly', 'only', 'more', 'most', 'less', 'extremely', 'particularly', 'really', 'conveniently',
        'already', 'never', 'rarely', 'sometimes', 'mainly', 'primarily', 'largely', 'partly', 'solely', 'officially'}
DETS = {'the', 'a', 'an'}
STOP_GAP = {'that', 'which', 'who', 'and', 'or', 'but', 'because', 'if', 'when', 'while', 'so', 'will', 'would',
            'can', 'could', 'should', 'must', 'is', 'are', 'was', 'were', 'has', 'have', 'had', 'to', 'not', 'before',
            'after', 'until', 'since', 'during'}
# verb pattern "V A prep B": these prepositions only (in / at / on / by / during ... are almost always adjuncts there)
GAP_PREPS = {'to', 'for', 'with', 'from', 'into', 'as', 'about', 'against', 'of', 'on', 'onto', 'toward', 'towards'}
COMMON_VERBS = set('''be have do make take get give go come see know find use work keep let begin seem help show hear
play run move live believe bring happen write provide sit stand lose pay meet include continue set learn change lead
understand watch follow stop create speak read allow add spend grow open walk win offer remember consider appear buy
wait serve die send expect build stay fall cut reach kill remain suggest raise pass sell require report decide pull
attend apply submit complete finish join visit hire contact check review return arrive leave prepare discuss order
receive improve reduce increase hold call ask tell try turn start look feel become put mean need want like close
avoid accept carry share sign enter install register confirm cancel update ship deliver repair replace print save
book renew approve launch attract explain inform remind encourage invite assist support manage operate maintain
ensure obtain purchase select choose compete participate respond reply proceed comply contribute focus rely depend
cover handle meet greet clean drive park fill fix reserve schedule reschedule postpone extend expand announce'''.split())

TOK = re.compile(r"[A-Za-z][A-Za-z'-]*|\d[\d,.]*|[^\sA-Za-z\d]")


def words(src):
    """key -> (english, japanese) for every RAW word, in book order."""
    a, b = block(src, 'RAW')
    out, deck, n = {}, None, 0
    for line in src[a:b].split('\n'):
        line = line.strip()
        if not line:
            continue
        if line[0] == '#':
            deck, n = line[1:].split('|')[0], 0
            continue
        en, ja = line.split('|', 1)
        out['%s:%d' % (deck, n)] = (en.strip(), ja.strip())
        n += 1
    return out


def sentences(src, keys):
    """key -> [(source, english with **word**)] : EX = e0, EX2 = e1, e2.., the 言い換え sentence = p."""
    out = defaultdict(list)
    a, b = block(src, 'EX')
    for line in src[a:b].split('\n'):
        f = line.strip().split('|')
        if len(f) >= 3 and f[0] in keys:
            out[f[0]].append(('e0', f[1].strip()))
    a, b = block(src, 'EX2')
    n = Counter()
    for line in src[a:b].split('\n'):
        f = [x.strip() for x in line.split('|')]
        if len(f) == 6 and f[0] in keys:
            n[f[0]] += 1
            out[f[0]].append(('e%d' % n[f[0]], f[1]))
    a, b = block(src, 'LN')
    for line in src[a:b].split('\n'):
        f = [x.strip() for x in line.split('|')]
        if len(f) == 7 and f[0] == 'P' and f[1] in keys:
            out[f[1]].append(('p', f[2]))
    return out


def split(sent):
    """(tokens before, the marked form, tokens after), lower-cased; None when the sentence has no single **form**.
    A capitalised word after the form (a place or a name: "in Vietnam") becomes "#name" so it counts as an adjunct."""
    m = re.fullmatch(r'(.*?)\*\*(.+?)\*\*(.*)', sent)
    if not m or '**' in m[3]:
        return None
    pre = [t.lower() for t in TOK.findall(m[1])]
    post = ['#name' if t[0].isupper() and t != 'I' else t.lower() for t in TOK.findall(m[3])]
    return pre, m[2].strip(), post


VERB_END = re.compile(r'(する|される|れる|せる|る|う|く|す|つ|ぶ|む|ぐ|ぬ)$')


def verbish(ja):
    """one of the meanings is a verb (提供する, 〜から構成される, 〜とみなす)"""
    return 'する' in ja or any(VERB_END.search(m) and not re.search(r'(ある|いる|ない|できる)$', m) for m in (re.sub(r'（[^）]*）|\([^)]*\)', '', m).strip() for m in re.split(r'[、／,]', ja)))


NOUNISH = DETS | {'our', 'your', 'their', 'his', 'her', 'its', 'my', 'this', 'that', 'these', 'those', 'all', 'each',
                  'every', 'any', 'some', 'many', 'more', 'most', 'one', 'two', 'three', 'several', 'other', 'another',
                  'both', 'no', 'new', 'local', 'us', 'them', 'him', 'me', 'you', 'it', 'everyone', 'customers',
                  'employees', 'staff', 'clients', 'people', 'what', 'how', 'where', 'whom'}


def obj_slot(post, i, verbs):
    """what follows "to" at post[i-1]: 'do' for a bare verb, else '～'."""
    nxt = post[i] if i < len(post) else ''
    if nxt in verbs and nxt not in NOUNISH:
        return 'do'
    if not nxt.isalpha() or nxt in NOUNISH or nxt.endswith('ing') or nxt.endswith('s') and nxt not in verbs:
        return '～'
    return 'do' if nxt in verbs or not nxt.endswith(('tion', 'ment', 'ness', 'ity', 'ance', 'ence')) else '～'


# verbs that take "to do" (intend to do) / "A to do" (remind A to do); after any other word "to do" is a purpose ("kneel to pick up")
TO_DO = set('''intend wish plan hope decide agree refuse hesitate attempt manage fail afford tend aim strive seek expect want
need offer promise choose arrange prepare pledge vow volunteer endeavor struggle hurry rush learn forget remember try
deserve claim pretend opt resolve'''.split())
A_TO_DO = set('''advise encourage remind invite allow require ask urge persuade enable expect instruct permit tell want
prompt force authorize motivate inspire train teach help oblige compel caution warn direct order hire appoint
recommend convince entitle'''.split())
# which prepositions count after which kind of word (others start an adjunct: "rafting on the river", "suite at the hotel")
A_PREPS = {'verb': {'to', 'for', 'with', 'of', 'in', 'on', 'at', 'from', 'about', 'into', 'against', 'as', 'upon'},
           'adj': {'to', 'for', 'with', 'of', 'in', 'on', 'at', 'from', 'about', 'by', 'as', 'against', 'toward', 'towards'},
           'noun': {'to', 'for', 'with', 'of', 'on', 'about', 'in', 'between', 'among', 'against', 'toward', 'towards'}}
# a noun + preposition is kept only when it is a known pattern of that noun (a range of, demand for, access to, ...);
# other pairs ("souvenir for", "podcast about", "value of") are only where the sentence happened to put them
NOUN_OK = {p: set(w.split()) for p, w in {
    'of': 'range variety series number lack shortage assortment selection amount piece fraction portion pile couple '
          'majority quantity knowledge proof awareness copy',
    'for': 'demand request need reason deadline candidate reputation compensation substitute replacement preference '
           'eligibility requirement nomination recognition reward responsibility applicant application qualification',
    'to': 'solution response approach access invitation contribution commitment adjustment exposure admission entry '
          'alternative sequel reply answer damage attention',
    'about': 'complaint concern inquiry information question',
    'on': 'congratulations effect impact emphasis influence restriction tax ban focus',
    'with': 'problem relationship deal',
    'in': 'increase decrease rise drop interest experience decline participation investment',
    'between': 'difference relationship',
}.items()}
# prep + word + prep is kept only for these fixed expressions
FIXED = {'in charge of', 'on behalf of', 'in accordance with', 'in the vicinity of', 'in comparison with',
         'on the premises of', 'at the bottom of', 'in terms of', 'in addition to', 'in favor of', 'in response to',
         'in light of', 'on top of', 'in front of', 'at the end of', 'in exchange for', 'in honor of',
         'in celebration of', 'in place of', 'in advance of', 'on the basis of', 'by means of', 'in spite of',
         'with regard to', 'in the middle of', 'at the top of', 'on account of', 'in keeping with', 'in line with',
         'in collaboration with', 'in conjunction with', 'in contrast to', 'in relation to', 'with respect to'}
NEED = {('adj', 'on'): 3, ('adj', 'at'): 3,
        ('verb', 'at'): 3}  # weaker signals need more sentences (default 2)
# "V A for B" / "V A with B" / "V A on B" only for verbs that take that shape; with others the prep belongs to A
# ("create a logo for the product", "dominate the market for coffee")
V_ONLY = {'for': set('''charge book reserve exchange nominate reimburse praise substitute thank blame pay compensate reward
credit criticize fine apologize mistake trade swap recognize select choose prepare apply ask scold forgive excuse
penalize screen test qualify sign'''.split()),
          'with': set('''share provide supply equip replace stock fill help assist compare combine associate present
furnish treat commemorate credit entrust acquaint familiarize reward trust coordinate consult'''.split()),
          'from': set('''import retrieve select remove prevent unload sweep infer solicit distinguish borrow receive
separate protect exclude translate keep stop ban prohibit discourage derive obtain collect order purchase buy
recover transfer withdraw'''.split()),
          'on': set('''congratulate compliment base focus spend blame impose model concentrate waste brief consult
advise'''.split())}
ADVERB = re.compile(r'^[^、／]*に([、／]|$)')  # the first meaning ends in に: an adverb (directly 直接に), no pattern


def adjunct(post, i):
    """post[i] starts a time / place / amount adjunct ("on Friday", "by 15 percent", "in the morning")"""
    if i >= len(post):
        return True
    t = post[i]
    return t in ADJUNCT_NEXT or t == '#name' or t[0].isdigit() or t[0] in '$¥£' or bool(ADJUNCT_PHRASE.match(' '.join(post[i:i + 2])))


# verbs that send their object somewhere: "V the noun to X" is their pattern, not the noun's
GIVE = set('''send bring give attach hand deliver submit take sell return show offer lend mail forward pass apply add
move ship transfer carry email fax post assign distribute present report'''.split())
IRREG = {'brought': 'bring', 'sent': 'send', 'sold': 'sell', 'gave': 'give', 'took': 'take', 'given': 'give',
         'taken': 'take', 'shown': 'show', 'lent': 'lend', 'paid': 'pay', 'made': 'make', 'chose': 'choose'}


def verb_lemma(t):
    if t in IRREG:
        return IRREG[t]
    for suf, rep in (('ies', 'y'), ('ied', 'y'), ('ed', ''), ('ed', 'e'), ('es', ''), ('s', ''), ('ing', ''), ('ing', 'e')):
        if t.endswith(suf) and (t[:-len(suf)] + rep) in GIVE | V_ONLY['for']:
            return t[:-len(suf)] + rep
    return t


VCTX = set('''to will would can could should must may might please not also i we you they he she it who that which and
or did does do often always usually never sometimes quickly carefully easily help let 'll still just has have had
is are was were be been am 're 've'''.split())


def verb_use(pre, form, en):
    """the word is used as a verb in this sentence ("The courier will charge", "Farmers apply"), not as a noun
    ("A small charge applies", "an award for")"""
    j = len(pre) - 1
    while j >= 0 and pre[j] in ADVS:
        j -= 1
    if j < 0:
        return True  # sentence start: an imperative
    p = pre[j]
    if p in VCTX:
        return True
    if p in NOUNISH or p in {'of', 'for', 'with', 'in', 'on', 'at', 'from', 'by', 'about', "'s"}:
        return False
    lf = form.lower()
    return (p.endswith('s') and len(p) > 3) or (lf != en.lower() and lf.endswith(('ed', 'es')))


def meanings(ja):
    return [re.sub(r'（[^）]*）|\([^)]*\)', '', m).strip() for m in re.split(r'[、／,]', ja) if m.strip()]


def verb_only(ja):
    """every meaning is a verb (belong 属する): the word is a verb whatever stands before it"""
    return all('する' in m or VERB_END.search(m) and not re.search(r'(ある|いる|ない|できる)$', m) for m in meanings(ja))


def adj_only(ja):
    """every meaning is an adjective / participle (related 関連した, eligible 資格のある)"""
    return all(re.search(r'(な|い|した|された|の|ある|的)$', m) for m in meanings(ja))


def candidates(key, en, ja, sents, verbs):
    """every pattern each sentence suggests: [(kind, data, source, form)]"""
    out = []
    single = ' ' not in en
    v = verbish(ja)
    if ADVERB.match(ja):
        return out
    for srcn, sent in sents:
        sp = split(sent)
        if not sp:
            continue
        pre, form, post = sp
        if form[0].isdigit() or form[0].isupper() and pre:  # a name inside the sentence
            continue
        nxt = post[0] if post else ''
        prev = pre[-1] if pre else ''
        if nxt == '-' or prev == '-':  # part of a compound (Tokyo-based)
            continue
        # F: prep (+ the) + word + prep : "in accordance with", "on behalf of", "on the premises of"
        p0, art = prev, ''
        if p0 == 'the' and len(pre) >= 2:
            art, p0 = p0, pre[-2]
        if p0 in {'in', 'on', 'at', 'by', 'under', 'with', 'for'} and nxt in {'of', 'with', 'to'} and single \
                and not (nxt == 'to' and obj_slot(post, 1, verbs) == 'do') and not adjunct(post, 1):
            strong = not art and p0 in {'in', 'on', 'by', 'under', 'at'} and nxt in {'of', 'with'}
            out.append(('F', ('%s%s **%s** %s ～' % (p0, ' the' if art else '', form, nxt), strong, ' '.join(post[:3])), srcn, form))
            continue
        j = len(pre) - 1
        while j >= 0 and pre[j] in ADVS:
            j -= 1
        lf, le = form.lower(), en.lower()
        passive = lf != le and lf.endswith(('ed', 'en', 'wn', 'ld', 'ht', 'id', 'un'))
        ing = lf.endswith('ing') and not le.endswith('ing')  # "is reaching for": progressive, not an adjective
        be = j >= 0 and pre[j] in BE and not ing  # after be: an adjective or a passive participle
        vu = v and (verb_only(ja) or verb_use(pre, form, en))
        kind = 'adj' if be or adj_only(ja) else 'verb' if vu else 'noun'
        if kind == 'noun' and nxt in {'to', 'for'}:  # "attach your resume to", "sent the bill to": the prep belongs to the verb
            j2 = len(pre) - 1
            while j2 >= 0 and len(pre) - j2 <= 3 and (pre[j2] in NOUNISH or pre[j2] in ADVS):
                j2 -= 1
            if j2 >= 0 and len(pre) - 1 - j2 <= 2 and verb_lemma(pre[j2]) in (GIVE if nxt == 'to' else V_ONLY['for']):
                continue
        # A: word + prep (be in front for adjectives / participles)
        if nxt in PREPS:
            if nxt not in A_PREPS[kind] or adjunct(post, 1) or (be and passive and nxt in {'by', 'on', 'at'}):
                continue
            slot = '～'
            if nxt == 'to':
                slot = obj_slot(post, 1, verbs)
                if slot == 'do' and not (kind == 'adj' or le in TO_DO or lf in TO_DO):
                    continue
            out.append(('A', (be, nxt, slot, kind, prev in {'a', 'an'}, be and j > 0 and pre[j - 1] == 'it', ' '.join(post[:3])), srcn, form))
            continue
        # V: verb + A + prep + B  ("allocate A to B", "remind A of B", "advise A to do")
        if vu and not be and single and nxt.isalpha() and nxt not in STOP_GAP and nxt not in PREPS:
            for g in range(1, min(5, len(post))):
                t = post[g]
                if not t[0].isalpha() or (t in STOP_GAP and t != 'to') or (t in verbs and t not in GAP_PREPS):
                    break
                if t in PREPS:
                    if t in GAP_PREPS and not (t == 'of' and g > 1) and not adjunct(post, g + 1):
                        slot = 'do' if t == 'to' and obj_slot(post, g + 1, verbs) == 'do' else 'B'
                        if slot == 'do' and le not in A_TO_DO:
                            break
                        if t in V_ONLY and le not in V_ONLY[t]:
                            break
                        out.append(('V', (t, slot, ' '.join(post[:g + 2])), srcn, form))
                    break
    return out


SLOTS = {'～', 'A', 'B', 'do'}


def is_verb_pattern(pat, en, ja):
    """the pattern uses the word as a verb (allocate A to B, refer to ～, hope to do)"""
    t = pat.replace('**', '').split()
    if t[0] in {'be', 'it', 'a', 'an'} or t[0] in PREPS:
        return False
    if 'A' in t:
        return True
    w = re.search(r'\*\*(.+?)\*\*', pat)[1].lower()
    rest = pat.split('**')[2].split()
    prep = rest[0] if rest else ''
    return (verb_only(ja) or verbish(ja)) and w not in NOUN_OK.get(prep, ()) and not adj_only(ja)


def example_ok(pat, sent, en, ja, verbs):
    """the example sentence really shows the pattern: its fixed words in order around the marked word (adjacent where
    the pattern has no slot between them, 1-4 words for A), "to do" / "to ～" as in the pattern, "it" before an "it is"
    pattern, and for a verb pattern the word used as a verb in that sentence"""
    sp = split(sent)
    if not sp:
        return False
    pre, form, post = sp
    a, w, b = pat.split('**')
    pt, qt = a.split(), b.split()
    if is_verb_pattern(pat, en, ja) and not (verb_only(ja) or verb_use(pre, form, en)):
        return False
    # before the word: "it is" / "be" / "a(n)" loosely (inflected be, adverbs, adjectives between), fixed words adjacent
    if pt[:2] == ['it', 'is']:
        if 'it' not in pre[-4:]:
            return False
    elif pt and pt[0] not in {'be', 'a', 'an'}:
        fixed = pt
        if pre[-len(fixed):] != fixed:
            return False
    # after the word
    i = 0
    for n, t in enumerate(qt):
        if t in {'～', 'B'}:
            continue
        if t == 'do':
            if obj_slot(post, i, verbs) != 'do':
                return False
            continue
        if t == 'A':
            for g in range(1, 5):  # the object: 1-4 words, no punctuation, then the next fixed word
                if i + g > len(post) or not post[i + g - 1][0].isalpha() and post[i + g - 1] != '#name':
                    return False
                if i + g < len(post) and n + 1 < len(qt) and post[i + g] == qt[n + 1]:
                    i += g
                    break
            else:
                return False
            continue
        if i >= len(post) or post[i] != t.lower():
            return False
        i += 1
        if n + 1 < len(qt) and qt[n + 1] == '～' and t == 'to' and obj_slot(post, i, verbs) == 'do':
            return False  # "to ～" in the pattern but "to + verb" in the sentence
    return True


def dict_form(en, form):
    return en if ' ' not in en else form


def build(key, en, ja, sents, verbs):
    """the one pattern for this word, or None: (pattern, source, how)"""
    cs = candidates(key, en, ja, sents, verbs)
    # F: a fixed phrase; one sentence is enough for the strong shape (in / on / by + word + of / with / to), else 2
    fs = Counter(pat for pat, _ in dict.fromkeys((p[0], p[2]) for k, p, _, _ in cs if k == 'F'))  # same continuation counts once (ordered: same result every run)
    for pat, n in fs.most_common():
        if pat.replace('**', '').replace(' ～', '').lower() not in FIXED:
            continue
        strong = any(k == 'F' and p[0] == pat and p[1] for k, p, _, _ in cs)
        if n >= 2 or strong:
            src = pick(pat, [s for k, p, s, _ in cs if k == 'F' and p[0] == pat], en, ja, sents, verbs)
            if src:
                return pat, src, 'F'
    # A and V: enough sentences must agree on the preposition
    best = None
    for kind in ('A', 'V'):
        # sentences that go on with the same words count once ("arrange a taxi to the airport" twice is one example)
        c = Counter(g for g, _ in dict.fromkeys((((p[3], p[1]) if kind == 'A' else ('verb', p[0])), p[-1]) for k, p, _, _ in cs if k == kind))
        for (wk, prep), n in c.most_common():
            if n < NEED.get((wk, prep), 2) or (wk == 'noun' and en.lower() not in NOUN_OK.get(prep, ())):
                continue
            hits = [(p, s, f) for k, p, s, f in cs if k == kind and ((p[3], p[1]) if kind == 'A' else ('verb', p[0])) == (wk, prep)]
            if not best or n > best[0]:
                best = (n, kind, prep, hits)
            break
    if not best:
        return None
    n, kind, prep, hits = best
    if kind == 'A':
        be = sum(1 for p, _, _ in hits if p[0]) * 2 >= len(hits)  # "be convenient for" even if one sentence had no be
        slots = [p[2] for p, _, _ in hits]
        slot = '～' if '～' in slots else 'do'  # "to change" can be either; one clear noun ("to inspection") decides
        form = Counter(f.lower() for _, _, f in hits).most_common(1)[0][0]
        w = form if be else dict_form(en, form)
        a = not be and hits[0][0][3] == 'noun' and sum(1 for p, _, _ in hits if p[4]) * 2 >= len(hits)  # "a range of"
        art = ('an ' if w[0].lower() in 'aeiou' else 'a ') if a else ''
        it = be and sum(1 for p, _, _ in hits if p[5]) * 2 >= len(hits)  # "It is possible to do", not "be possible to do"
        # try the majority shape first, then the plainer ones; keep the first that a sentence really shows
        tries = ['%s**%s** %s %s' % (h, w, prep, sl) for h in dict.fromkeys(['it is ' if it else 'be ' if be else art,
                 'be ' if be else art]) for sl in dict.fromkeys([slot, 'do' if slot == '～' else '～'])]
    else:
        slot = Counter(p[1] for p, _, _ in hits).most_common(1)[0][0]
        tries = ['**%s** A %s %s' % (dict_form(en, hits[0][2]), prep, slot)]
    for pat in tries:
        src = pick(pat, [s for _, s, _ in hits], en, ja, sents, verbs)
        if src:
            return pat, src, 'A'
    return None


def pick(pat, srcs, en, ja, sents, verbs):
    """the first of these sentences that really shows the pattern (example_ok), or None"""
    text = dict(sents)
    # only e0 / e1 / e2: the app shows a 言い換え ("p") source as e0, the one with a Japanese line
    return next((s for s in dict.fromkeys(srcs) if s != 'p' and example_ok(pat, text[s], en, ja, verbs)), None)


def read_extra(path, keys, done):
    out, bad = {}, []
    if not path or not os.path.exists(path):
        return out, bad
    with open(path, encoding='utf-8') as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('//'):
                continue
            a = [x.strip() for x in line.split('|')]
            why = bad_chars(line)
            if not why and len(a) != 3:
                why = '項目の数が %d（3つ必要）' % len(a)
            elif not why and a[0] not in keys:
                why = 'key が RAW にない'
            elif not why and a[0] in done:
                why = '自動で見つかった型がある（手書きで上書きしない）'
            elif not why and a[1].count('**') != 2:
                why = '型の ** が1組でない'
            elif not why and not re.fullmatch(r'e\d|p', a[2]):
                why = '出どころは e0 / e1 / e2 / p'
            if why:
                bad.append(('%s:%d' % (os.path.basename(path), i), why, line))
            else:
                out[a[0]] = (a[1], a[2], 'D')
    return out, bad


def main():
    ap = argparse.ArgumentParser(description='例文から「よく出る組み合わせ」を取り出して COLLO に入れる')
    ap.add_argument('--index', default=os.path.join(HERE, 'index.html'))
    ap.add_argument('--sw', default=os.path.join(HERE, 'sw.js'))
    ap.add_argument('--extra', default=os.path.join(HERE, 'tools', 'collo_extra.txt'))
    ap.add_argument('--dry-run', action='store_true', help='数えて見せるだけで書き換えない')
    ap.add_argument('--show', type=int, default=0, help='無作為に N 件を表示（毎回同じ並び）')
    ap.add_argument('--check', action='store_true', help='いま index.html にある COLLO の例文を検査するだけ')
    o = ap.parse_args()
    with open(o.index, encoding='utf-8') as f:
        src = f.read()
    ws = words(src)
    sents = sentences(src, ws)
    verbs = COMMON_VERBS | {en.lower() for en, ja in ws.values() if ' ' not in en and verbish(ja)}
    if o.check:
        a, b = block(src, 'COLLO')
        rows = [l.split('|') for l in src[a:b].split('\n') if l]
        shown = lambda r: dict(sents.get(r[0], [])).get('e0' if r[2] == 'p' else r[2], '')  # what the app shows
        bad = [r for r in rows if not example_ok(r[1], shown(r), *ws[r[0]], verbs)]
        print('COLLO の例文検査: %d 行中 %d 行が型を含まない' % (len(rows), len(bad)))
        for r in bad:
            print('  %s  %s  [%s] %s' % (r[0], r[1].replace('**', ''), r[2], shown(r)))
        return
    got = {}
    for k, (en, ja) in ws.items():
        r = build(k, en, ja, sents.get(k, []), verbs)
        if r:
            got[k] = r
    extra, bad = read_extra(o.extra, ws, got)
    for k, (pat, sn, how) in list(extra.items()):  # the sentence named must exist and show the word
        word = re.search(r'\*\*(.+?)\*\*', pat)[1].lower()
        sent = next((t for n, t in sents.get(k, []) if n == sn), '')
        if word not in sent.lower().replace('**', ''):
            bad.append((o.extra, '出どころ %s の文に %s がない' % (sn, word), '%s|%s|%s' % (k, pat, sn)))
            del extra[k]
    got.update(extra)
    lines = []
    for k in ws:  # book order
        if k in got:
            pat, s, how = got[k]
            line = '%s|%s|%s|%s' % (k, pat, s, how)
            if bad_chars(line):
                continue
            lines.append(line)
    kinds = Counter(l.rsplit('|', 1)[1] for l in lines)
    print('COLLO: %d / %d 語に型（2文以上で一致 A %d・決まった言い方 F %d・手書き D %d）' % (
        len(lines), len(ws), kinds['A'], kinds['F'], kinds['D']))
    for where, why, line in bad:
        print('  捨てた手書き行 %s  %s  | %s' % (where, why, line[:80]))
    if o.show:
        import random
        rnd = random.Random(20261205)
        for l in rnd.sample(lines, min(o.show, len(lines))):
            k = l.split('|')[0]
            print('  %-8s %-22s %s' % (k, ws[k][0], l.split('|')[1]))
    if o.dry_run:
        print('（--dry-run: 書き換えていません）')
        return
    a, b = block(src, 'COLLO')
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
