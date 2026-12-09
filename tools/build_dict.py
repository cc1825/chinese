#!/usr/bin/env python3
"""data/dict.json 빌드: 교재 어휘 + HSK 1~6 + CC-CEDICT 부분집합.

병음 우선순위: 교재 인쇄 병음 > HSK 목록 병음 > pinyin-pro(빌드 시 계산)
뜻 우선순위:  교재 한국어 > tools/ko_extra.json(직접 작성)

사용: python3 tools/build_dict.py [--report]
  --report  번역이 필요한 목록(tools/_todo_*.txt)을 다시 만든다
"""
import json, os, re, gzip, subprocess, sys

TONE = {'a': ['ā', 'á', 'ǎ', 'à'], 'e': ['ē', 'é', 'ě', 'è'], 'i': ['ī', 'í', 'ǐ', 'ì'],
        'o': ['ō', 'ó', 'ǒ', 'ò'], 'u': ['ū', 'ú', 'ǔ', 'ù'], 'ü': ['ǖ', 'ǘ', 'ǚ', 'ǜ']}


def num2marks(syl):
    """CC-CEDICT의 'pin1 yin1' 표기를 성조 부호로."""
    syl = syl.replace('u:', 'ü').replace('v', 'ü').replace('V', 'ü').replace('U:', 'Ü')
    m = re.match(r'^([A-Za-züÜ]+?)([1-5])$', syl)
    if not m:
        return syl.lower()
    base, tone = m.group(1), int(m.group(2))
    low = base.lower()
    if tone == 5:
        return low
    idx = -1
    if 'a' in low:
        idx = low.index('a')
    elif 'e' in low:
        idx = low.index('e')
    elif 'ou' in low:
        idx = low.index('o')
    else:
        for i, c in enumerate(low):
            if c in 'aeiouü':
                idx = i
    if idx < 0:
        return low
    return low[:idx] + TONE[low[idx]][tone - 1] + low[idx + 1:]


def cedict_pinyin(py):
    out = []
    for tok in py.split():
        t = tok.replace('u:', 'ü').replace('v', 'ü')
        if re.match(r'^[A-Za-züÜ]+[1-5]$', t):
            out.append(num2marks(t))
        elif re.match(r'^[A-Za-züÜ]+$', t):
            out.append(t.lower())
    return ''.join(out)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = '/workspace/tmp'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from corpus import load_chapters, words_of, sentences

HAN = re.compile(r'^[\u4e00-\u9fff]+$')
REPORT = '--report' in sys.argv

# ---------- 1. 교재 어휘 (96과 V + EXTRA) ----------
chs = load_chapters()
book = {}
for c in chs:
    for w, py, ko in words_of(c):
        w = (w or '').strip()
        if not w or not HAN.match(w) or len(w) > 6:
            continue
        if w not in book or (not book[w][0] and py):
            book[w] = [re.sub(r'\s+', '', (py or '').lower()), (ko or '').strip(), 'book']

# ---------- 2. HSK 2.0 1~6급 ----------
hsk = {}
for lvl in range(1, 7):
    for e in json.load(open(os.path.join(TMP, 'hsk%d.json' % lvl))):
        w = e['simplified']
        if not w or not HAN.match(w) or len(w) > 6:
            continue
        f = (e.get('forms') or [{}])[0]
        py = ((f.get('transcriptions') or {}).get('pinyin') or '').lower()
        py = py.replace('u:', 'ü').replace("'", '').replace('’', '')
        py = re.sub(r'\s+', '', py)
        if w in hsk:
            if not hsk[w][0] and py:
                hsk[w][0] = py
        else:
            hsk[w] = [py, '', 'hsk%d' % lvl]

# ---------- 3. CC-CEDICT ----------
ced = {}
ced_trad = {}
for line in gzip.open(os.path.join(TMP, 'cedict.gz'), 'rt', encoding='utf-8'):
    if line.startswith('#') or not line.strip():
        continue
    m = re.match(r'^(\S+)\s+(\S+)\s+\[([^\]]+)\]\s+/(.*)/\s*$', line.rstrip('\n'))
    if not m:
        continue
    trad, simp, py, defs = m.groups()
    if trad != simp and trad not in ced_trad and HAN.match(trad):
        ced_trad[trad] = simp
    if simp not in ced:
        ced[simp] = (py, defs)

# ---------- 4. 앱 본문 코퍼스 ----------
corpus = ''.join(z for b, cid, z in sentences(chs))
for f in ('pod-ep115', 'pod-ep122', 'pod-ep128'):
    p = os.path.join(ROOT, 'data', '%s.json' % f)
    if os.path.exists(p):
        corpus += ''.join(l['zh'] for l in json.load(open(p))['lines'])
chars_in_text = set(ch for ch in corpus if '\u4e00' <= ch <= '\u9fff')
# 사전에 들어가는 모든 단어의 글자까지 단음자로 보충해야 단어 밖 글자에도 병음이 붙는다
chars_in_words = set(ch for w in list(book) + list(hsk) for ch in w if '\u4e00' <= ch <= '\u9fff')

# ---------- 5. 사전 구성 ----------
D = {}
SRC = {}
for w, (py, ko, src) in book.items():
    D[w] = [py, ko]; SRC[w] = src
for w, (py, ko, src) in hsk.items():
    if w not in D:
        D[w] = [py if len(w) > 1 else '', ko]; SRC[w] = src
    elif not D[w][0] and py:
        D[w][0] = py

# 단일 글자: 본문에 나오는 모든 한자 (교재·HSK에 없으면 병음은 라이브러리)
for ch in sorted(chars_in_text | chars_in_words):
    if ch not in D:
        D[ch] = ['', '']; SRC[ch] = 'char'
    elif SRC.get(ch, '').startswith('hsk'):
        # 단일 글자의 CEDICT/HSK 첫 독음은 희귀음일 수 있어(鸟 diǎo, 句 gōu) 라이브러리로 계산한다
        D[ch][0] = ''

# CEDICT 다글자: 직접 고른 것 + 본문에 나오는 4자 성어
multi_ok = set(json.load(open(os.path.join(ROOT, 'tools/dict_multi.json')))) if os.path.exists(os.path.join(ROOT, 'tools/dict_multi.json')) else set()
for w in sorted(ced):
    if w in D or not HAN.match(w):
        continue
    if len(w) == 4 and corpus.count(w) >= 1 and not w.endswith('的'):
        D[w] = [cedict_pinyin(ced[w][0]), '']; SRC[w] = 'idiom'
    elif w in multi_ok:
        D[w] = [cedict_pinyin(ced[w][0]), '']; SRC[w] = 'multi'
for w in sorted(multi_ok):
    if w not in D and HAN.match(w) and len(w) <= 6:
        D[w] = ['', '']; SRC[w] = 'multi'

# ---------- 4b. 一·不 성조 변조(앞 음절이 4성일 때 bú/yí) ----------
MARKS = 'āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ'
def _tone(s2):
    for ch in s2:
        k = MARKS.find(ch)
        if k >= 0:
            return k % 4 + 1
    return 0
def fix_sandhi(w, py):
    if not py or not w:
        return py
    if w[0] == '不' and py.startswith('bù') and _tone(py[2:]) == 4:
        return 'bú' + py[2:]
    if w[0] == '一' and py.startswith('yī') and len(py) > 2 and len(w) > 1:
        t = _tone(py[2:])
        if t == 4:
            return 'yí' + py[2:]
        if t in (1, 2, 3):
            return 'yì' + py[2:]
    return py

# ---------- 5a. 사전에서 빼는 조합어 (더 잘게 나누는 편이 학습에 좋은 것) ----------
BLOCK = {'不愿', '不一', '不了', '不到', '不到'}
for w in list(BLOCK):
    D.pop(w, None)
    SRC.pop(w, None)

# ---------- 5b. 라이브러리가 틀리기 쉬운 단음자의 기본 독음 ----------
SINGLE_FIX = {
    '地': 'de', '得': 'de', '的': 'de', '了': 'le', '着': 'zhe', '过': 'guo', '们': 'men',
    '么': 'me', '儿': 'ér', '子': 'zi', '头': 'tou', '吗': 'ma', '呢': 'ne', '吧': 'ba',
    '什': 'shén', '血': 'xuè', '薄': 'báo', '似': 'sì', '系': 'xì', '露': 'lù', '蒙': 'méng',
    '角': 'jiǎo', '号': 'hào', '差': 'chà', '鸟': 'niǎo', '量': 'liàng', '折': 'zhé',
}
for ch, py in SINGLE_FIX.items():
    if ch in D:
        D[ch][0] = py

# ---------- 6. 병음 없는 항목은 pinyin-pro로 빌드 시 계산 ----------
todo = [w for w, v in D.items() if not v[0]]
print('pinyin-pro 계산 대상', len(todo))
json.dump(todo, open(os.path.join(TMP, 'pinyin_in.json'), 'w'), ensure_ascii=False)
NODE = '/workspace/tmp/node-v22.14.0-linux-x64/bin/node'
subprocess.run([NODE, '/workspace/tmp/pinyin_build.cjs'], check=True)
calc = json.load(open(os.path.join(TMP, 'pinyin_out.json')))
for w in todo:
    D[w][0] = calc.get(w, '') or ''
for w in D:
    D[w][0] = fix_sandhi(w, D[w][0])

# ---------- 7. 한국어 뜻 보충 ----------
extra = json.load(open(os.path.join(ROOT, 'tools/ko_extra.json'))) if os.path.exists(os.path.join(ROOT, 'tools/ko_extra.json')) else {}
added = 0
for w, ko in extra.items():
    if w in D and not D[w][1]:
        D[w][1] = ko; added += 1

# ---------- 7b. 뜻이 없는 4자 성어는 영어 설명을 붙인다 ----------
def en_of(simp):
    d = ced.get(simp)
    if not d:
        return ''
    defs = [x for x in d[1].split('/') if x and not x.startswith('Taiwan pr.') and not x.startswith('also pr.')]
    s2 = '; '.join(defs[:2])
    s2 = re.sub(r'\[[^\]]*\]', '', s2)
    s2 = re.sub(r'\bCL:[^;]*', '', s2)
    s2 = re.sub(r'\s+', ' ', s2).strip(' ;')
    return s2[:80]

for w, v in D.items():
    if not v[1] and SRC.get(w) == 'idiom':
        e = en_of(w)
        if e:
            v.append(e)

# ---------- 8. 번체 별칭 ----------
alias = {}
for t, s in ced_trad.items():
    if t in chars_in_text and t not in D and s in D:
        alias[t] = s

# ---------- 9. 저장 ----------
D = {k: D[k] for k in sorted(D)}
out = {'v': 1, 'w': D, 'a': alias}
txt = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
open(os.path.join(ROOT, 'data/dict.json'), 'w', encoding='utf-8').write(txt)
no_ko = [k for k, v in D.items() if not v[1]]
print('사전 항목', len(D), '| 한국어', len(D) - len(no_ko), '| 병음 없음', sum(1 for v in D.values() if not v[0]),
      '| 번체 별칭', len(alias), '| ko_extra 반영', added)
print('파일 %.1f KB' % (len(txt.encode()) / 1024))
for k in ('件', '大部分', '大企业', '同事', '听说'):
    print(' ', k, D.get(k))

# ---------- 10. 번역 필요 목록 ----------
if REPORT:
    def cnt(w):
        return corpus.count(w)
    hsk_need = sorted([k for k, v in D.items() if SRC.get(k, '').startswith('hsk') and not v[1]], key=lambda k: -cnt(k))
    open(os.path.join(ROOT, 'tools/_todo_hsk.txt'), 'w').write('\n'.join('%s\t%d' % (k, cnt(k)) for k in hsk_need))
    multi_need = sorted([k for k, v in D.items() if SRC.get(k) in ('multi', 'idiom') and not v[1] and cnt(k) >= 2], key=lambda k: -cnt(k))
    open(os.path.join(ROOT, 'tools/_todo_multi.txt'), 'w').write('\n'.join('%s\t%d' % (k, cnt(k)) for k in multi_need))
    char_need = sorted([k for k, v in D.items() if SRC.get(k) == 'char' and not v[1] and cnt(k) >= 2], key=lambda k: -cnt(k))
    open(os.path.join(ROOT, 'tools/_todo_char.txt'), 'w').write('\n'.join('%s\t%d' % (k, cnt(k)) for k in char_need))
    print('todo hsk', len(hsk_need), 'multi', len(multi_need), 'char', len(char_need))
