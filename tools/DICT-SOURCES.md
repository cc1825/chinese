# 단어 사전·병음 데이터 출처

`data/dict.json`은 아래 자료를 조합해 `tools/build_dict.py`가 만듭니다.

| 부분 | 출처 | 라이선스 | 비고 |
|---|---|---|---|
| 교재 어휘 8,475개(96과 V·EXTRA) | HSK标准教程 4上~6下 교재에서 추출한 앱 자체 데이터 | 앱 데이터 | 인쇄 병음·한국어 뜻 그대로 |
| HSK 1~6급 어휘 4,991개 | [drkameleon/complete-hsk-vocabulary](https://github.com/drkameleon/complete-hsk-vocabulary) `wordlists/inclusive/old/1~6.json` | MIT | 병음·병음 보조 |
| 단음자·성어·상용 복합어 | [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cc-cedict) 2026-12-09 판 | CC BY-SA 4.0 | 사전에 실제 나오는 2~4자 단어와 본문에 나오는 모든 단음자만 발췌 |
| 병음 계산 | [pinyin-pro](https://github.com/zh-lx/pinyin-pro) 3.29.5 | MIT | `vendor/pinyin-pro.min.js`로 번들, 오프라인 동작 |
| 한국어 뜻 보충 | `tools/ko_extra.json` (직접 작성) | 앱 데이터 | HSK 목록에만 있던 단어, 상용 단음자, 성어 일부 |

## 병음 규칙
1. 교재 인쇄 병음이 있으면 그것을 쓴다.
2. 없으면 HSK 목록 병음 → CC-CEDICT 병음 → pinyin-pro 계산값 순.
3. 단음자는 CEDICT/HSK의 첫 독음이 희귀음일 수 있어(鸟 diǎo, 句 gōu) pinyin-pro 값과 `SINGLE_FIX` 보정을 쓴다.
4. 不·一의 성조 변조는 사전 항목에도 적용한다(不是 búshì, 一样 yíyàng).
5. 문장 병음은 단어 사전 병음 + 문맥 보정(地·得·了·着·过·个, 一/不 변조)으로 앱에서 계산한다.

## 다시 만들기
```
python3 tools/build_dict.py          # data/dict.json 생성
python3 tools/build_dict.py --report # 번역 필요 목록(tools/_todo_*.txt) 갱신
python3 test_dict.py local           # 96과·쉐도잉 구멍 0, 병음 표본, 팝업·단어장 검증
```
`tools/build_dict.py`는 `/workspace/tmp`의 HSK JSON·CC-CEDICT 덤프와 Node(pinyin-pro)를 사용합니다. 다른 환경에서 다시 만들 때는 그 경로를 맞춰 주세요.
