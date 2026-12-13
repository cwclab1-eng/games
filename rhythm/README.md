# 한판 리듬 (hanpan rhythm)

12레인 3D 원근 트랙 리듬게임. 게임 포털 `https://cwclab1-eng.github.io/games/rhythm/`
(작업본 `work/rhythm/` → 배포본 `work/gh_games/rhythm/`)

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `index.html` | 화면(홈·곡 선택·플레이·결과·관리자·에디터) + CSS. 포털 공용 스크립트를 불러온다 |
| `engine.js` | 판정·콤보·점수·라이프·롱 노트. 화면·소리를 모르는 순수 계산 |
| `analyzer.js` | STFT(1024/20ms) → 온셋(스펙트럼 플럭스) → BPM·박자 위상 → 난이도별 채보 생성 |
| `charts.js` | 수록곡 3곡의 채보 12개(미리 생성). `tools/make_charts.py` 결과 |
| `store.js` | IndexedDB(채보·내 음악·배경 사진). 못 쓰면 메모리 |
| `render.js` | 3D 원근 트랙·노트·이펙트 그리기 |
| `editor.js` | 채보 에디터(파형+박자 격자, 드래그·타입·폭·길이, 저장/JSON) |
| `app.js` | 화면 전환·오디오 시계·입력·업로드 분석·관리자 |
| `img/` | 표지 그림(ep1~3, 512×512 JPEG) |

## 수록곡 채보 다시 만들기

```sh
python3 work/rhythm/tools/make_charts.py     # analyzer.js 를 브라우저에서 실제로 돌려 생성
python3 work/rhythm/tools/build_standalone.py  # 단독 실행 HTML(오디오·표지 내장)
sh      work/rhythm/tools/deploy.sh           # work/gh_games/rhythm 으로 복사
```

## 검사

```sh
python3 work/gh_games/_tests/test_rhythm.py
```
단위(판정·점수·정규화·분석기 BPM·생성기 유효성) + 실브라우저 E2E(곡 선택·플레이·터치·
일시정지·결과·관리자 자동 생성·에디터·내 음악 업로드) + 세로/가로 레이아웃. 53/53.
스크린샷은 `documents/한판리듬-확인/` 에 저장된다.

## 관리자

포털 관리자(닉네임 `석호` + 관리자 암호)로 로그인했으면 게임 안 관리자 화면이 바로 열리고,
아니면 게임 안 인증 창(같은 닉네임·암호)으로 연다.
- **채보 관리**: 곡별 4난이도 노트 수·레벨, ▶테스트 / ✏️에디터 / ⬇JSON / ♻자동 생성
- **자동 생성**: 곡·난이도·밀도를 골라 분석→생성→저장(또는 에디터로)
- **내 음악**: 올린 곡 목록·삭제
- **백업**: 전체 채보 JSON 내보내기/가져오기, 수록곡 초기화, 로컬 데이터 삭제

## 단독 실행

`documents/한판_리듬.html` (약 7.5MB) — 수록곡 3곡(모노 80kbps)과 표지를 base64로 품어
인터넷 없이 열린다. 구글 드라이브 `아르미 작업물` 폴더에 같은 이름으로 올려 두었다.
