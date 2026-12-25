# -*- coding: utf-8 -*-
"""4하~6하 data/*.json 의 여러 문장 묶음(.line.grp) 줄을 문장별 1:1 한국어 뜻 줄로 분리한다.
중국어 문장 텍스트와 zhSents 평탄 시퀀스(순서/개수/인덱스)는 한 글자도 바꾸지 않는다.
병음은 pySents 로 같은 경계에서 나누고, 첫 줄만 화자를 두고 이어지는 줄은 화자를 빈 문자열로 둔다(.line.cont).
사용: python3 tools/split_4b_6b_grp.py [--apply]
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KODIR = os.path.join(ROOT, 'tools', 'ko_split')
BOOKS = ['hsk4b', 'hsk5a', 'hsk5b', 'hsk6a', 'hsk6b']
MAPFILES = {
    'hsk4b': ['hsk4b.json'],
    'hsk5a': ['hsk5a.json'],
    'hsk5b': ['hsk5b.json'],
    'hsk6a': ['hsk6a_p1.json', 'hsk6a_p2.json', 'hsk6a_p3.json'],
    'hsk6b': ['hsk6b_p1.json', 'hsk6b_p2.json', 'hsk6b_p3.json', 'hsk6b_p4.json'],
}

OQ = '“‘「『（(《'
CQ = '”’」』）)》'
T = '。？！'


def zhSents(s):
    s = s or ''
    out = []; buf = ''; depth = 0; saw = False; cut = False; i = 0; n = len(s)
    while i < n:
        c = s[i]; buf += c
        if c in OQ:
            depth += 1
        elif c in CQ:
            if depth > 0:
                depth -= 1
            if depth == 0 and saw:
                cut = True; saw = False
        elif c in T:
            if depth == 0:
                cut = True
            else:
                saw = True
        i += 1
        if cut and depth == 0:
            while i < n and (s[i] in T or s[i] in CQ or s[i] == '…'):
                buf += s[i]; i += 1
            seg = re.sub(r'^[，,、\s]+', '', buf).strip()
            if seg:
                out.append(seg)
            buf = ''; cut = False; saw = False
    seg = re.sub(r'^[，,、\s]+', '', buf).strip()
    if seg:
        out.append(seg)
    return out


def pySents(s):
    s = s or ''
    if not s:
        return []
    hasFw = bool(re.search('[。？！]', s))
    T2 = '。？！?!' if hasFw else '.?!'
    OQ2 = '“‘「『('
    CQ2 = '”’」』)'
    out = []; buf = ''; depth = 0; saw = False; cut = False; i = 0; n = len(s)
    while i < n:
        c = s[i]; buf += c
        if c in OQ2:
            depth += 1
        elif c in CQ2:
            if depth > 0:
                depth -= 1
                if depth == 0 and saw:
                    cut = True; saw = False
        elif c in T2:
            if depth == 0:
                if not (c == '.' and i + 1 < n and s[i + 1].isdigit()):
                    cut = True
            else:
                saw = True
        i += 1
        if cut and depth == 0:
            while i < n and (s[i] in T2 or s[i] in CQ2 or s[i] == '…'):
                buf += s[i]; i += 1
            seg = buf.strip()
            if seg:
                out.append(seg)
            buf = ''; cut = False; saw = False
    seg = buf.strip()
    if seg:
        out.append(seg)
    return out


def load_map():
    m = {}
    for bk, files in MAPFILES.items():
        for fn in files:
            p = os.path.join(KODIR, fn)
            part = json.load(open(p, encoding='utf-8'))
            for k, v in part.items():
                if k in m:
                    raise SystemExit('duplicate key ' + k)
                m[k] = v
    return m


def flat_zh_after(lines):
    out = []
    for l in lines:
        for z in zhSents(l[1] or ''):
            out.append(z)
    return out


def main(apply=False):
    m = load_map()
    used = set()
    total_lines = 0
    report = {}
    for bk in BOOKS:
        path = os.path.join(ROOT, 'data', bk + '.json')
        d = json.load(open(path, encoding='utf-8'))
        replaced = 0
        for ch in d['chapters']:
            cid = ch.get('no') or ch['id']
            for ti, t in enumerate(ch.get('TEXTS') or []):
                lines = t.get('lines') or []
                newlines = []
                for li, l in enumerate(lines):
                    key = '%s|%s|%d|%d' % (bk, cid, ti, li)
                    if key not in m:
                        newlines.append(l)
                        continue
                    used.add(key)
                    if len(l) != 4:
                        raise SystemExit('unexpected fields %s (%d)' % (key, len(l)))
                    spk, zh, py, ko = l
                    zs = zhSents(zh)
                    ps = pySents(py) if py else []
                    ks = m[key]
                    if len(zs) != len(ks):
                        raise SystemExit('count mismatch %s zh=%d ko=%d' % (key, len(zs), len(ks)))
                    if ps and len(ps) != len(zs):
                        raise SystemExit('py mismatch %s zh=%d py=%d' % (key, len(zs), len(ps)))
                    for i, (z, k) in enumerate(zip(zs, ks)):
                        p = ps[i] if ps else ''
                        newlines.append([spk if i == 0 else '', z, p, k])
                    replaced += 1
                old_flat = flat_zh_after(lines)
                new_flat = flat_zh_after(newlines)
                if old_flat != new_flat:
                    raise SystemExit('zhSents flat sequence changed in %s %s t%d' % (bk, cid, ti))
                # ensure no grouped line remains in this text
                for nl in newlines:
                    if len(zhSents(nl[1] or '')) > 1:
                        raise SystemExit('still grouped in %s %s t%d: %s' % (bk, cid, ti, nl[1][:30]))
                t['lines'] = newlines
        report[bk] = replaced
        total_lines += replaced
        if apply:
            raw = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
            open(path, 'w', encoding='utf-8').write(raw)
    missing = [k for k in m if k not in used]
    print(json.dumps({'replaced_lines': total_lines, 'per_book': report, 'map_keys': len(m), 'unused_keys': missing}, ensure_ascii=False))
    if missing:
        raise SystemExit('unused keys: %d' % len(missing))
    if apply:
        print('written')


if __name__ == '__main__':
    main(apply=('--apply' in sys.argv))
