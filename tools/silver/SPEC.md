# Data spec for new TOEIC words (Japanese learner, TOEIC 300–600 level)

Input file: one word per line, `key|word|hint`. hint (may be empty) is the phrase from the source book showing the sense to teach — teach THAT sense first.

Output file: plain UTF-8 text, one record per line, fields separated by `|`. Never use the characters `` ` ``, `\`, `${`, or `|` inside a field. For EVERY input key write exactly these 9 lines, in this order:

```
R|key|日本語の意味
E|key|English sentence with the word in **double asterisks**|日本語訳（訳語の部分だけを【】で囲む）
C|key|wrong1|wrong2|wrong3
X|key|English sentence 2 with **word**|日本語訳【】|wrong1|wrong2|wrong3
X|key|English sentence 3 with **word**|日本語訳【】|wrong1|wrong2|wrong3
P|key|sentence with **word**|paraphrase|wrong1|wrong2|wrong3
S|key|soundalike1|soundalike2|soundalike3
F|key|sentence with {wrong word}|right word|日本語訳
H|key|覚え方のヒント
```

Optional 10th line, only if the word clearly contains one of the parts listed in parts_ids.txt (`id=form(meaning)`):
```
T|key|id,id|word = part（意味）＋ part（意味）→ … → 意味
```

## Rules per line
- **R**: short meanings separated by `、`, most common TOEIC sense first (the hint's sense). Like `参照する、言及する、紹介する`. Verbs end in する/う-form as natural; adjectives in な/い. Use 〜 for phrase slots (`〜の後で`).
- **E**: the main example. 8–16 words, TOEIC business/daily setting (offices, shops, hotels, travel, events). Exactly one `**…**` pair around the word (an inflected form is fine: **arrived**). Japanese: natural translation with exactly one `【…】` pair around the part that translates the word.
- **C**: three wrong options for a Part 5 fill-in-the-blank on the E sentence. Use the Part 5 style: other forms / parts of speech of the same word (arrive → arrival, arriving, arrives) and words that look similar (arrive → derive, archive). Each wrong option must be grammatically WRONG in that blank; there must be only one right answer. All 4 (answer + 3) different, case-insensitive. Real English words only.
- **X** (two lines): two NEW sentences (different from E and from each other, different situations), same format as E plus 3 wrong options following the C rules for that sentence's blank.
- **P**: a sentence with `**word**` (may be inflected) + a word/phrase that could replace it with the same meaning in that sentence (in the same form, e.g. `**arrived**` → `reached`) + 3 wrong replacements that do NOT fit the meaning. 5 options all different.
- **S**: three real English words that SOUND or look similar to the word (begin → began, beginning is NOT allowed: use different words like `begging|bargain|beguine`; prefer common words). If you truly cannot find three, write `-` for the missing ones.
- **F**: a sentence where the word was replaced by a wrong but similar-looking/sounding word in `{}`; then the correct word in the form that fits (e.g. `arrived`); then the Japanese translation of the CORRECT sentence. The wrong word must differ from the right one.
- **H**: one short memory hint in Japanese (語源・似た語・対になる語・使い分け). ≤ 40 characters. E.g. `re（元へ）＋fer（運ぶ）→ 元の資料へ運ぶ→参照する`.

## Examples (from the existing data)
```
R|600:2|参照する、言及する、紹介する
E|600:2|Please **refer** to the user guide for more information.|詳しくは利用ガイドを【参照して】ください。
C|600:2|referral|referring|referred
X|600:2|Employees may **refer** to the safety manual whenever they are unsure.|従業員は迷ったときはいつでも安全マニュアルを【参照して】構いません。|referral|referring|referred
X|600:2|Our manager asked me to **refer** the customer to the billing office.|部長は私に、その顧客を経理課へ【紹介する】よう頼みました。|referral|refers|referring
P|600:2|The receptionist **referred** the visitor to the personnel office.|directed|assigned|transferred|welcomed
S|600:2|defer|infer|prefer
F|600:2|Please {infer} to the attached map for directions.|refer|道順については添付の地図を参照してください。
H|600:2|re（元へ）＋fer（運ぶ）→ 元の資料へ運ぶ→参照する
T|600:2|reback,fer|refer = re（元へ）＋ fer（運ぶ）→ 元の所へ持っていく → 参照する、言及する
```
Connective example (s4:3 because): `C|s4:3|however|therefore|because of`.

For multi-word items (`real estate`) keep the whole phrase in `**…**`. For `on-site`, keep the hyphen.

When done, re-read your file once and fix: missing lines, wrong field counts, a C/X option that also fits the blank (two right answers), non-existent words.
