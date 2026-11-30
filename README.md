# Replay Cinematic Director

**ReplayModCinematics 1.1.4 (Minecraft 1.21.1 Fabric)** 의 카메라 샷 JSON 을 **분석 · 생성 · 검증 · 백업**하는 Codex 스킬입니다.
"글링을 중심으로 8초 동안 반 바퀴 도는 샷", "던전 입구를 5초 동안 천천히 확대" 같은 한국어 연출 요청을 샷 파일로 바꿔 줍니다.

> ⚠️ **Follow 좌/우와 Paste Code 는 게임에서 확인했습니다. Orbit/Manual 화면 동작은 아직입니다.**
> JSON 구조는 모드 jar 를 역컴파일하고, 진짜 모드 코드(`ShotCodec`)로 생성 결과를 읽혀 보는 방식으로 확인했습니다 (168개 케이스, 거짓 통과 0).
> **게임에서 실제로 저장한 Follow 샷 1개**(`samples/real/sample_follow.json`)와 우리 도구의 구조·기본값·키 순서를 대조해 일치함을 확인했습니다 ([`verified_schema.md` §13](replay-cinematic-director/references/verified_schema.md)).
> 2026-11-29, Minecraft Java 1.21.1 Fabric, RMC 1.1.4, 플레이어 sune5(글링): 생성한 Follow 를 Paste Code 로 불러 추적했습니다. **말한 오른쪽 = 게임 enum `LEFT`, 말한 왼쪽 = enum `RIGHT`.** `--view RIGHT` 는 enum 그대로라 실제 왼쪽입니다 ([§5](replay-cinematic-director/references/verified_schema.md)).
> Orbit/Manual 이 화면에서 어떻게 보이는지, 그리고 모든 샷의 렌더 품질은 아직 확인 전입니다. 아래 [Phase 3 체크리스트](#phase-3-게임-안-수동-확인-체크리스트)를 보세요.

**Codex에서 쓰는 법만 보려면** → [`docs/Codex에서_쓰는_법.md`](docs/Codex에서_쓰는_법.md)

**새 기능: 리플레이(.mcpr) 복사본에 경로 넣기** → [`docs/리플레이에_경로_넣기.md`](docs/리플레이에_경로_넣기.md)
리플레이 파일을 주고 "시작부터 6초간 플레이어를 오른쪽에서 따라가" 라고 하면, 원본은 그대로 두고 **복사본**에 카메라 경로를 넣어 줍니다. 2026-11-30 게임에서 확인: 녹화한 플레이어 sune5 를 0~6초 실제 오른쪽에서 따라감. 중간 시작(3초부터)과 여러 구간 이어 붙이기도 같은 날 확인했습니다. 다른 쪽/거리는 게임 확인 전이고, 다른 엔티티·중간 차원 이동은 지원하지 않습니다.
"이 구간을 할리우드 영화처럼 무빙해줘" 같은 **추상적인 요청**은 정해진 움직임 어휘(따라가기/다가가기/물러나기/높이 바꾸기/돌아 나오기/멈춰서 바라보기)로 구간별 계획을 보여 주고, **확인을 받은 뒤에만** 복사본에 적용합니다 (`scripts/replay_plan.py`; 물러나기/높이 바꾸기는 재생 확인됐지만 멀어지면 블록에 가려질 수 있어 아직 실험 플래그 필요, 제안 최대 거리 기본 10칸; 다가가기/돌아 나오기/멈춰서 바라보기는 🧪 실험). 하나씩 확인하는 순서: [`docs/실험_게임_확인_체크리스트.md`](docs/실험_게임_확인_체크리스트.md)

- 표준 라이브러리만 쓰는 Python 3 CLI (설치할 패키지 없음, Windows/한글 경로 지원)
- 몹/플레이어는 **이름으로 등록**해 두고 `--entity 글링` 으로 사용 (게임에서 저장한 Follow 샷/Copy Code 에서 UUID 를 그대로 가져옴)
- 원본을 **절대 덮어쓰지 않음** (모든 결과는 `output/` 의 새 파일). 원본 `.mcpr` 에는 절대 쓰지 않음 — `replay_path.py` 만 `.mcpr` 을 읽고, 먼저 복제한 뒤 **복사본**에만 경로를 넣음
- 좌표/몹 UUID 를 **절대 추측하지 않음** (모르면 빈칸 템플릿을 만들고 물어봄)
- 모드팩 폴더에는 직접 쓰지 않음 (복사는 dry-run → 백업 → `--apply` 순서)

## 폴더 구성

```
README.md
replay-cinematic-director/     ← Codex 에 설치하는 스킬 폴더 (이것만 복사하면 됨)
  SKILL.md                     Codex 가 읽는 지침
  agents/openai.yaml           Codex 표시 이름/기본 프롬프트
  scripts/                     inspect_shots / generate_shot / validate_shot / entities / backup_shots / install_shots / replay_path / replay_plan(.mcpr 복사본)
  references/                  verified_schema.md(검증된 구조), camera_guide.md, examples.md, in_game_sample_guide_ko.md
  samples/real/                게임에서 실제로 저장한 Follow 샷 + 예제 엔티티 등록부(글링=sune5)
  samples/                     모드 자신의 인코더로 만든 합성 샘플 3종 (GUI 저장본 아님)
  user_data/                   (실행 시 생김, git 제외) 내 엔티티 등록부 entities.json
  tests/                       unittest (Windows/Linux)
tools/oracle/                  진짜 jar 로 검증 결과를 대조하는 개발용 도구 (jar 는 포함 안 함)
docs/                          게임에서 샘플 저장하는 법(한국어), 검증된 스키마 사본
```

## 1. Windows 에서 Codex 에 설치하기

1. **Python 3** 가 있어야 합니다. 명령 프롬프트에서 `python --version` (또는 `py -3 --version`) 이 나오면 됩니다. 없으면 python.org 에서 설치 (설치 화면에서 *Add python.exe to PATH* 체크).
2. 이 저장소를 받습니다 (`Code → Download ZIP` 후 압축 풀기, 또는 `git clone https://github.com/Firstund/replay-cinematic-director`).
3. 안쪽의 **`replay-cinematic-director` 폴더 전체**를 아래 위치로 복사합니다.
   - 내 모든 프로젝트에서 쓰기: `%USERPROFILE%\.agents\skills\replay-cinematic-director`
     (예: `C:\Users\나\.agents\skills\replay-cinematic-director`. `.agents`, `skills` 폴더가 없으면 만드세요.)
   - 특정 프로젝트에서만 쓰기: `<프로젝트 폴더>\.agents\skills\replay-cinematic-director`
   - 최종 모양: `...\skills\replay-cinematic-director\SKILL.md` 가 바로 보여야 합니다. (폴더가 한 겹 더 들어가면 안 됨)
4. Codex 를 **재시작**합니다. (스킬이 안 보이면 Codex 에서 `/skills` 로 확인)
5. 사용: 대화창에 `$replay-cinematic-director` 를 붙여서 요청하세요.
   ```
   $replay-cinematic-director 글링을 중심으로 8초 동안 반 바퀴 도는 샷을 만들어줘. 좌표는 100.5 64 -200.5
   ```
   Codex 가 요청이 맞다고 판단하면 `$` 없이도 자동으로 쓸 수 있습니다.
6. 한글이 깨져 보이면 명령 프롬프트에서 `set PYTHONUTF8=1` 을 먼저 실행하세요.

> 스킬 위치/호출 방식은 OpenAI Codex Skills 문서(developers.openai.com/codex/skills)를 따랐습니다.

## 2. 직접 명령어로 쓰기

스킬 폴더(`replay-cinematic-director\`) 안에서 실행합니다. 모든 결과는 **현재 폴더의 `output\`** 에 새 파일로 생깁니다.

```
python scripts\generate_shot.py list-presets
python scripts\generate_shot.py list-presets --suggest "던전 입구를 5초 동안 천천히 확대"

REM 글링 중심 8초 반 바퀴 (좌표는 F3 으로 확인한 값)
python scripts\generate_shot.py orbit --center 100.5 64 -200.5 --radius 6 --height 2 --revolutions 0.5 --duration-sec 8 --name "글링 반바퀴"

REM 던전 입구 5초 확대
python scripts\generate_shot.py preset slow_push_in --center 20 70 -40 --duration-sec 5 --name "던전 입구 확대"

REM 글링 추적 8초 (등록부 사용 — 아래 "촬영 대상 등록" 참고)
python scripts\generate_shot.py preset character_follow --entity 글링 --duration-sec 8 --name "글링 추적"

REM 검증 / 분석
python scripts\validate_shot.py output\generated_shots
python scripts\inspect_shots.py output\generated_shots
```

더 많은 예제(측면 8초 + 오빗 6초, 12:30 장면의 샷 3개, 수동 경로, 일괄 생성, 공유 코드): [`references/examples.md`](replay-cinematic-director/references/examples.md)

### 촬영 대상(몹/플레이어) 등록 — "글링 따라가"
Follow 샷에는 대상의 **UUID** 가 필요하고 이 값은 추측할 수 없어서, 게임에서 저장한 Follow 샷에서 꺼내 이름을 붙여 둡니다.

```
REM 1) 게임: 대상을 십자선에 맞추고 F7 → New Shot → Follow → (Shot Library → Copy Code 또는 Save Current)
REM 2) 등록 (파일 / RMC1 코드 / JSON 문자열 모두 가능, 모든 trackedEntity 필드를 그대로 보관, 한글 이름 가능)
python scripts\entities.py register 글링 "RMC1:eNq..."
python scripts\entities.py register 글링 samples\real\sample_follow.json
REM 코드가 너무 길면: python scripts\entities.py register 글링 -   (붙여넣고 Ctrl+Z, Enter)
python scripts\entities.py list
python scripts\entities.py show 글링

REM 3) 사용 — 프리셋(character_follow, battle_side)도 똑같이 --entity
python scripts\generate_shot.py follow --entity 글링 --side right --distance 8 --duration-sec 6 --share-code
```
- 같은 이름이 이미 있으면 **덮어쓰지 않습니다** (`--replace` 를 주면 바꾸되 이전 값은 등록부 안 `history` 에 남고, 수정 전 등록부는 `user_data\backups\` 에 복사). 등록부가 깨져 있으면 아무것도 쓰지 않고 멈춥니다.
- `--side right` / `오른쪽` = 캐릭터의 실제 오른쪽 = JSON `follow.view` **`LEFT`**. `--side left` / `왼쪽` = 실제 왼쪽 = **`RIGHT`**. `--view RIGHT` 는 게임 enum 을 그대로 넣으며 **실제 왼쪽**입니다 (`--view right` 도 enum). 게임 화면의 View Right 도 왼손 쪽입니다 (2026-11-29 확인).
- 등록부 위치: `user_data\entities.json` (환경변수 `RMC_ENTITY_REGISTRY` 또는 `--registry` 로 변경). `samples/real/entities.example.json` 에 예제로 `글링`(= 실제 샘플의 플레이어 `sune5`)이 들어 있어 바로 `--entity 글링` 을 쓸 수 있습니다 (내 등록부에 같은 이름이 있으면 내 것이 우선).
- ⚠️ **플레이어 UUID 는 리플레이가 달라도 같을 가능성이 높습니다** (계정 UUID, 이 도구로 직접 검증은 못 함). **몹은 보통 리플레이(스폰)마다 UUID 가 새로 생기므로 그 리플레이에서 Follow 샷을 새로 저장해 다시 등록**해야 합니다.
- 생성한 샷에는 `projectKey` 를 넣지 않아 게임이 `entityId` 를 버리고 UUID 로 엔티티를 다시 찾습니다. 그 엔티티가 불러온 장면에 로드되어 있어야 합니다.

### 지원하는 샷

| 종류 | 만들 수 있는 것 | 필요한 입력 |
|---|---|---|
| Orbit | 중심 좌표 주변 회전 (반지름/높이 시작-끝, 회전수, CW/CCW, 중심 바라보기) | 중심 XYZ |
| Follow | 몹/플레이어 추적 (앞/뒤/위는 `--view`, 말한 좌/우는 `--side`, 거리, 고도각, 부드러움, 최대 회전 속도, 포커스). 오른쪽→enum `LEFT`, 왼쪽→enum `RIGHT` | 등록한 대상 `--entity 이름` (또는 `--base` 샘플, `--entity-uuid`) |
| Manual Path | 포인트(2~100)를 잇는 곡선 + 포인트별 대기/속도, 대상 바라보기 | 포인트 XYZ |

프리셋 8종: `character_intro_orbit`, `character_follow`, `dungeon_entrance_establishing`, `boss_reveal_wide`, `battle_side`, `slow_push_in`, `pull_back`, `low_angle_hero`

### 한계 (모드 구조상 못 하는 것 — 추측해서 만들지 않음)
- **샷 시작 시각("12분 30초부터")은 JSON 에 저장되지 않습니다.** 게임에서 리플레이 시간을 맞추고 `F8 → Place Path`. (구간을 샷 길이에 압축/확장하려면 `--fit-span-sec`)
- Follow 는 앞/뒤/좌/우/위 5방향만 있고 "오른쪽 뒤 45도" 같은 대각선/임의 오프셋은 없습니다. 좌/우 JSON 값은 말한 쪽과 반대입니다 (위).
- 움직이는 대상을 중심으로 한 Orbit 은 없습니다 (중심은 고정 좌표).
- 몹 UUID 는 스폰마다 달라서 **게임에서 그 몹으로 저장한 Follow 샷(Copy Code)** 을 `entities.py register` 로 등록해야 추적 샷을 만들 수 있습니다.

## 3. 게임에 안전하게 가져가기

방법 A (파일 복사 없이, 가장 안전): 생성된 `.json` 전체(`{` 로 시작) 또는 `RMC1:` 코드를 **클립보드에 복사**한 뒤 게임 `F7 → Shot Library → Paste Code` 를 클릭합니다. 코드를 치는 글 상자는 없고, **Name(Shot name)** 칸은 샷 이름입니다. 이미 샷이 있으면 첫 클릭은 버튼만 **Replace?** 로 바뀝니다. 한 번 더 눌러야 이름이 채워지고 상태가 `Loaded the shot from the clipboard` 가 됩니다. 그 다음 Focus & Tracking 의 View 를 확인하세요.

방법 B (shots 폴더에 복사): 순서를 지키세요. **복사 전까지 어떤 것도 바뀌지 않습니다.**

```
REM 1) shots 폴더 후보 찾기 (읽기만 함)
python scripts\backup_shots.py --detect

REM 2) 지금 있는 샷 백업 (output\backups\shots-<시각>\ 에 복사본 + MANIFEST.json)
python scripts\backup_shots.py --shots-dir "C:\Users\나\AppData\Roaming\.minecraft\config\replaymodcinematics\shots"

REM 3) 복사 미리보기 (dry-run: 아무것도 복사 안 함)
python scripts\install_shots.py output\generated_shots\내샷.json --shots-dir "<위와 같은 경로>"

REM 4) 확인 후 실제 복사 (--apply). 같은 이름이 있으면 덮어쓰지 않고 이름을 바꿔 복사, 복사 전 자동 백업
python scripts\install_shots.py output\generated_shots\내샷.json --shots-dir "<경로>" --apply

REM 5) 문제가 있으면: 이 도구가 추가한 파일만 rolled-back-<시각> 폴더로 옮김 (삭제하지 않음, 사용자가 고친 파일은 건드리지 않음)
python scripts\install_shots.py --rollback output\backups\install-manifest-<시각>.json
```
- 게임: 리플레이 열기 → `F7 → Shot Library` → 목록에서 선택 → **Load** → 리플레이 시간 맞추기 → `F8 → Place Path`. 깨끗한 시험은 **Start: Cursor** (After Last 는 이전 경로 뒤에 이어 붙임). Shot Library **Delete** 는 저장된 JSON 만 지웁니다. 타임라인 경로는 `C` → **Clear all Keyframes**. 배치 직후이고 히스토리가 유효하면 Undo Placement / `Ctrl+Z`.
- 샷 스크립트는 `.mcpr` 을 거부합니다. `.mcpr` 은 `replay_path.py` 만 다루며, 원본은 읽기만 하고 복사본에만 씁니다 ([`docs/리플레이에_경로_넣기.md`](docs/리플레이에_경로_넣기.md)).

## 4. 검증된 것 / 미검증 / 앞으로

### ✅ 검증됨 (코드 근거 있음 — 자세한 줄 번호는 [`verified_schema.md`](replay-cinematic-director/references/verified_schema.md))
출처: ReplayModCinematics **1.1.4 Fabric 1.21.1** jar (CurseForge 프로젝트 1703780, 파일 9862949, sha256 `b2855239…4212`) 를 CFR 로 역컴파일 + 실제 `ShotCodec` 실행.
- 루트 필드, `manualPath`, `orbit`, `follow`, `trackedEntity`, `timing`, `look` 의 필수/선택 필드와 제약
- 좌표계 (yaw 0 = 남쪽 +Z, pitch 양수 = 아래, 오빗 각도 0 = 동쪽 +X, 높이는 `center.y` 기준 상대값)
- Orbit/Follow/Manual Path 구분, Place Path 가 ReplayMod 키프레임으로 바뀌는 방식
- 샷 시작 시각이 JSON 에 없음 / 몹 재연결은 UUID 기준
- `RMC1:` 공유 코드 = `"RMC1:" + base64url(zlib(JSON))` (진짜 코드와 양방향 호환 확인)
- 생성기가 만든 모든 샷은 진짜 `ShotCodec.fromJson` 이 수락하고 다시 저장해도 같음
- **게임에서 실제로 저장한 Follow 샷과의 대조 (§13)**: 필드 집합·키 순서·없는 키(`manualPath`/`timing`/`look`)·`targets: []`·float→double 표기·플레이어 대상(`BODY_YAW`)이 코드 해석과 일치. 진짜 `ShotCodec` 으로 다시 저장해도 동일. 이 대조로 `maxTurnDegreesPerSecond` 기본값(게임은 120 저장)·엔티티 키 순서·`--base` 낡은 키 문제를 찾아 고침
- **Follow 좌/우, 게임에서 확인 (2026-11-29, sune5 / 글링)**: 말한 오른쪽 → enum `LEFT`(실제 오른쪽), 말한 왼쪽 → enum `RIGHT`(왼손). `--view` 는 enum 이름을 그대로 통과. Paste Code 는 글 상자가 없고, 기존 샷이면 Replace? 를 한 번 더 눌러야 하며, 타임라인 경로는 Shot Library Delete 로 안 지워집니다 (`C` → Clear all Keyframes, Place Path 는 Start: Cursor)
- **리플레이 복사본 경로, 게임에서 확인 (2026-11-30, ReplayMod 1.21-2.6.28)**: `replay_path.py` 로 실제 리플레이 복사본의 `timelines.json` 만 바꾼 파일이 열렸고, 카메라가 sune5 를 0~6초 실제 오른쪽 8칸에서 따라감. 스키마: [`verified_schema.md` §16](replay-cinematic-director/references/verified_schema.md)
- 테스트: `python -m unittest discover -s tests` (스킬 폴더에서, 169개, jar 가 없으면 실시간 오라클 2개 생략, 진짜 리플레이 회귀 1개는 `RMC_REAL_MCPR` 가 있을 때만 — 임시 복사본으로 돌림). 실제 jar 와의 대조 168건 기록(`tests/fixtures/oracle_verdicts.json`) — 거짓 통과 0

### ❓ 미검증 (사용자 확인 필요)
1. 게임 GUI 에서 생성 파일 불러오기 / 경로 미리보기 / Place Path 결과
2. **Orbit / Manual Path** 의 GUI 저장본과의 대조 (Follow 는 실제 저장본으로 확인 완료. Orbit/Manual 샘플은 아직 모드 인코더로 만든 것)
3. Orbit `clockwise` 가 지도 기준 시계방향과 같은지 (`LEFT`/`RIGHT` 가 어느 손인지는 2026-11-29 에 확인됨 — 위 목록)
4. yaw 가 ±180° 를 넘을 때 ReplayMod 보간이 어떻게 보이는지
5. Dungeon Heroes 의 커스텀 몹(글링 등)이 Follow 대상으로 잡히는지 (플레이어 `sune5` 는 잡혀서 저장된 것이 확인됨)
6. 1.1.4 외 다른 버전의 스키마
7. 실제 Windows 에서의 실행 (테스트는 Linux / Python 3.13 에서만 돌렸음)
8. 리플레이 복사본 경로: 왼쪽/앞/뒤·다른 거리, push_in/arc/hold, 멀어질 때의 블록 가려짐(자동 검사 없음), 녹화가 1.21.1 이 아닌 경우. 다른 엔티티·구간 중 차원 이동은 지원하지 않음. 녹화엔 머리 방향만 있어 급회전 때 게임 경로와 차이 날 수 있음

### Phase 3: 게임 안 수동 확인 체크리스트
- [x] ~~Follow 샘플~~ 받음 (`samples/real/sample_follow.json`, 플레이어 sune5). 남은 샘플: Orbit, Manual, 실제 글링 몹 Follow — [`게임에서_샘플_저장하기.md`](docs/게임에서_샘플_저장하기.md)
- [ ] 받은 Orbit/Manual 샘플을 `inspect_shots.py` / `validate_shot.py` 로 돌려 에러 없는지 → 미검증 2번 대조
- [ ] 생성한 Orbit 샷: Paste Code(또는 shots 폴더 복사 후 Load) → 불러와지는가
- [ ] `F7` 미리보기 경로가 대상 주변 원으로 보이는가, 방향(CW/CCW)이 의도와 같은가
- [ ] `F8 → Place Path` 가 실패 없이 키프레임을 만드는가 (실패 메시지가 있으면 그대로 기록)
- [x] 생성한 Follow 의 좌/우 (sune5, 거리 8, Paste Code): enum `RIGHT` = 실제 왼쪽, enum `LEFT`(6초, smoothing 0, maxTurn 생략, Start: Cursor) = 실제 오른쪽. 다른 몹/다른 거리의 추적이 항상 같은지는 이 한 번의 확인만으로 일반화하지 않음
- [ ] 생성한 Manual Path 샷: 포인트 위치/방향이 맞고 카메라가 지형에 박히지 않는가
- [ ] 한 샷 렌더(또는 미리 재생) 해서 속도/멀미/흔들림 확인
- [ ] 문제 시 `Ctrl+Z`, 필요하면 `install_shots.py --rollback`
- 위 항목이 확인되기 전에는 이 도구의 결과를 "게임에서 작동함"이라고 부르지 않습니다.

### 앞으로 (별도 단계, 아직 구현 안 함)
- Phase 4 확장 후보: 타임라인에 샷 자동 배치, 여러 샷을 한 번에 배치하는 편집 목록, 샷 이름/폴더 정리
- MCP 서버: 이 스크립트들을 MCP 도구로 감싸기 (파일 도구는 같은 안전 규칙 유지)
- 모드 쪽 확장 (별도 프로젝트, 게임 안에서 직접 확인 필요): 엔티티 UUID 를 게임 안에서 내보내기, 대각선 추적 같은 새 기능은 **ReplayModCinematics 가 지원할 때만**. 이 저장소는 모드를 수정하거나 설치하지 않습니다.

## 5. 개발자용: 진짜 jar 로 대조하기 (선택)

```
python tools\oracle\make_fixtures.py --jar rmc-1.1.4-fabric-1.21.1.jar --gson gson-2.10.1.jar
```
실시간 대조 테스트는 환경변수 `RMC_JAR`, `RMC_GSON` 을 jar 경로로 지정하면 같이 돌아갑니다 (없으면 기록된 판정으로만 테스트).
Java 21(JDK) 과 CurseForge 에서 받은 모드 jar(저장소에 포함하지 않음)가 필요합니다. 자세한 사용법은 `tools/oracle/Oracle.java` 맨 위 주석.

## 라이선스
MIT (이 저장소의 파일만). ReplayMod / ReplayModCinematics 는 각자의 라이선스를 따르며 코드는 포함하지 않았습니다.
