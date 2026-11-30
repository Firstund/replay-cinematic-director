---
name: replay-cinematic-director
description: ReplayModCinematics 1.1.4 (Minecraft 1.21.1 Fabric) 카메라 샷 JSON을 분석·생성·검증·백업하는 스킬. 리플레이 영상 촬영용 Orbit(회전)/Follow(추적)/Manual Path(경로) 샷을 만들거나, "글링을 중심으로 8초 반 바퀴", "던전 입구 천천히 확대", "보스 로우앵글" 같은 한국어 연출 요청을 샷 파일로 바꿀 때, 또는 shot JSON/RMC1 공유 코드를 검사·검증할 때 사용. 리플레이 파일(.mcpr)을 주고 "시작부터 6초간 플레이어를 오른쪽에서 따라가" 처럼 요청하면, 원본은 그대로 두고 복사본의 timelines.json 에 플레이어 추적 카메라 경로를 넣는다. "이 구간을 할리우드 영화처럼 무빙해줘" 같은 추상적인 요청은 정해진 움직임 어휘로 구간별 계획을 만들어 보여 주고, 사용자가 확인한 뒤에만 복사본에 적용한다. 좌표나 엔티티 UUID를 추측하지 않고, 기존 파일을 덮어쓰지 않으며, 원본 .mcpr 에는 절대 쓰지 않는다.
---

# Replay Cinematic Director

ReplayModCinematics **1.1.4** 의 Shot JSON(`config/replaymodcinematics/shots/*.json`)을 다룬다.
스키마는 모드 jar 를 역컴파일하고 실제 `ShotCodec` 을 실행해 확인했다 (`references/verified_schema.md`).
**Follow 의 좌/우와 Paste Code·키프레임 지우기는 2026-11-29 에 게임에서 확인했다** (아래). 그 외 Orbit/Manual 의 화면 동작이나 렌더 품질을 "게임에서 작동함"이라고 말하지 말 것.

## Follow 좌/우 — 말한 쪽과 게임 enum (확인됨, 뒤집지 말 것)

JSON `follow.view` 는 게임 enum 만 쓴다: `FRONT` `BACK` `LEFT` `RIGHT` `BIRDS_EYE`. 이름을 바꾸거나 새 값을 만들지 않는다.

사람이 말하는 쪽과 enum 은 **반대**다. `EntityFollowCamera`: 정면 f = (−sin yaw, cos yaw), `BACK`=−f, `FRONT`=+f, `LEFT`=(−fz, fx), `RIGHT`=(fz, −fx). 엔티티가 +Z(남)를 보면 enum `RIGHT` 는 +X(동) = **왼손**. Follow 는 몸통 yaw 기준이다.

2026-11-29, 사용자 Firstund, Minecraft Java 1.21.1 Fabric, RMC 1.1.4, 플레이어 sune5(글링, UUID `68f1d16f-498b-493a-9611-fb4e04d223b2`):

| 사용자가 말한 것 | 생성기에 넣을 것 | JSON `follow.view` | 화면 |
|---|---|---|---|
| 오른쪽, 실제 오른쪽, from the right, true right, character's right | `--side right` 또는 `--side 오른쪽` | `LEFT` | 캐릭터의 오른손 |
| 왼쪽, 실제 왼쪽, from the left, true left, character's left | `--side left` 또는 `--side 왼쪽` | `RIGHT` | 캐릭터의 왼손 |
| 앞 / 뒤 / 위 | `--view FRONT` / `BACK` / `BIRDS_EYE` | 그 enum | 앞 / 뒤 / 위 |
| 게임 화면의 View 이름을 그대로 | `--view LEFT` 또는 `--view RIGHT` | 그 enum 그대로 | `RIGHT` 가 왼손, `LEFT` 가 오른손 |

- `--view RIGHT` 와 `--view right` 는 **변환하지 않는다**. 게임 enum `RIGHT` = 실제 왼쪽이다. `--view left` 도 enum `LEFT` 다.
- `--side right` 와 `--side RIGHT` 는 둘 다 **말한 오른쪽** → enum `LEFT` 다. enum 을 넣고 싶으면 `--side` 를 쓰지 말고 `--view` 만 쓴다.
- 둘이 가리키는 enum 이 다르면 생성기는 오류로 멈춘다.
- `battle_side` 의 기본값은 게임 enum `RIGHT`(실제 왼쪽)다. 사용자가 쪽을 말하면 기본값에 맡기지 말고 `--side` 를 붙인다. 예: `preset battle_side --entity 글링 --side right` → `follow.view` = `LEFT`.
- 확인에 쓴 샷: enum `RIGHT`, 거리 8 → sune5 의 왼쪽. 키프레임을 지운 뒤 enum `LEFT`, 거리 8, 6초, smoothing 0, maxTurn 생략, View 가 Left 인 것을 확인하고 Place Path(Start: Cursor) → sune5 의 실제 오른쪽. 예전에 둘 다 뒤에서 따라가는 것처럼 보인 것은 타임라인에 남은 BACK 경로이거나, Paste Code 가 첫 클릭(Replace?)에서 멈춘 경우였다.
- 대각선("오른쪽 뒤")은 스키마에 없다. `BACK` 또는 한쪽만 고르게 한다.

모든 스크립트는 이 스킬 폴더 기준 `scripts/` 에 있고, Python 3 표준 라이브러리만 쓴다. Windows 에서는 `python`(또는 `py -3`) 으로 실행한다. 한글 경로/파일명 가능. 한글이 깨지면 `set PYTHONUTF8=1`.

## 절대 규칙
1. **스키마를 만들어내지 않는다.** 필드는 `references/verified_schema.md` 에 있는 것만 쓴다. 모르면 사용자에게 게임에서 저장한 샘플 JSON 을 요청한다.
2. **좌표·엔티티 UUID 를 추측하지 않는다.** 없으면 스크립트가 빈칸 템플릿(`output/templates/`)을 만들고 종료코드 2 를 낸다 → 사용자에게 필요한 값을 물어본다. (좌표: 리플레이에서 F3 의 XYZ. UUID: 게임에서 Follow 샷을 저장한 JSON 에서.)
3. **기존 파일을 덮어쓰거나 삭제하지 않는다.** 결과는 항상 새 파일(`output/generated_shots`, `output/backups`, `output/validation_reports`). 이름이 겹치면 `-2`, `-3` 이 붙는다.
4. **원본 `.mcpr` 에는 절대 쓰지 않는다.** `.mcpr` 을 다루는 것은 `scripts/replay_path.py` 하나뿐이고, 항상 원본을 먼저 복제한 뒤 **복사본**에만 경로를 넣는다 (아래 "리플레이 복사본에 경로 넣기"). 샷 도구(inspect/generate/validate/install)는 `.mcpr` 을 거부한다. `.mcpr` 을 직접 열어 고치거나, 다른 방법(zip 도구 등)으로 원본을 수정하지 않는다.
5. 모드팩/게임 폴더에 직접 쓰지 않는다. 복사는 `install_shots.py` 로만: 기본은 미리보기(dry-run), `--apply` 일 때만 복사, 항상 백업 먼저, 사용자 승인 후.
6. 모르는 필드는 보존한다 (`--base` 로 실제 샘플을 주면 그 안의 필드를 그대로 유지).

## 작업 흐름
1. **요청 해석** — 아래 변환표로 종류(orbit/follow/path)와 값을 정한다. 프리셋 추천: `python scripts/generate_shot.py list-presets --suggest "<요청 문장>"`.
2. **필수 입력 확인** — orbit/path 는 좌표, follow 는 대상 엔티티(아래 "대상(엔티티) 등록부" 흐름). 없으면 사용자에게 묻거나 템플릿을 만든다. 모호한 요청("오른쪽 뒤 45도")은 지원 범위로 바꿔서 사용자에게 선택지를 준다.
3. **분석(선택)** — 샘플/기존 샷: `python scripts/inspect_shots.py <파일|폴더>` (읽기 전용, 한국어 요약 + 불확실 항목).
4. **생성** — `python scripts/generate_shot.py <preset|orbit|follow|path|from-spec> ...` → 내부에서 검증까지 하고, 검증 실패 시 샷을 저장하지 않는다.
5. **검증** — `python scripts/validate_shot.py <파일...> [--strict]` (0=통과, 1=오류, 2=사용법). 게임 쪽 규칙과 같은 검사 + 연출 경고.
6. **안내** — 결과 경로와 아래 Paste Code 절차를 말한다. Follow 좌/우는 확인된 매핑(말한 오른쪽 = enum `LEFT`)으로 설명하고, Orbit/Manual 의 화면 동작은 아직 확인 전이라고 말한다. 시작 시간은 JSON 에 없으므로 "리플레이 시간을 맞추고 F8 → Place Path, Start: Cursor" 라고 설명한다.
7. **복사(요청 시)** — `backup_shots.py --detect` → `install_shots.py <파일> --shots-dir <경로>` (미리보기) → 사용자가 승인하면 `--apply` → 문제 시 `--rollback <manifest>`.

## 스크립트
| 스크립트 | 용도 |
|---|---|
| `scripts/inspect_shots.py` | 샷 파일/폴더/RMC1 코드를 읽어 요약. `--decode CODE`, `--encode FILE`, `--json` |
| `scripts/generate_shot.py` | `list-presets`, `preset NAME`, `orbit`, `follow`, `path`, `template`, `from-spec`(일괄) |
| `scripts/validate_shot.py` | 검증 + 리포트(`output/validation_reports`) |
| `scripts/entities.py` | 촬영 대상 등록부: `register 이름 <파일\|RMC1코드\|JSON>`, `list`, `show 이름` |
| `scripts/backup_shots.py` | 샷 폴더 백업(`output/backups/shots-<시각>/`), `--detect`, `--list`, `--restore` |
| `scripts/install_shots.py` | 안전 복사: dry-run 기본, `--apply`, `--create-dir`, `--rollback` |
| `scripts/replay_plan.py` | 카메라 계획서(자체 형식): `moves`, `suggest`(고정 조합 3개), `preview`(읽기 전용 검사), `apply --confirmed [--experimental]`(복사본에 적용) |
| `scripts/replay_path.py` | 리플레이(.mcpr) **복사본**에 플레이어 추적 경로 넣기: `inspect`(읽기 전용), `follow --request "..."` / `--side --duration-sec --distance` |

## 리플레이 복사본에 경로 넣기 (.mcpr) — "이 리플레이에서 시작부터 6초간 오른쪽에서 따라가"
사용자가 리플레이 파일(.mcpr) 경로를 주고 그 리플레이 안의 카메라 경로를 원하면 이 흐름을 쓴다 (샷 JSON/Paste Code 가 필요 없음).
1. (선택) 요약: `python scripts/replay_path.py inspect "<원본.mcpr>"` — 읽기 전용. 길이, 녹화한 플레이어 이름/UUID, 저장된 경로.
2. 생성: `python scripts/replay_path.py follow "<원본.mcpr>" --request "<사용자 문장 그대로>"` 또는 옵션 `--side right|left` / `--view FRONT|BACK`, `--duration-sec N` / `--to-end`, `--distance 8`. 출력: `output/replay_copies/<원본>.<쪽><초>s.mcpr`.
3. 스크립트가 출력한 **복사본 경로, 원본 sha256(전후 같음), 게임 확인 단계**를 사용자에게 그대로 전한다: 복사본만 `.minecraft\replay_recordings` 에 넣고 원본은 덮어쓰지 말 것 → Replay Viewer 에서 복사본 열기 → 0~N초에 키프레임 점이 이미 있으면 성공, 첫 키프레임 yaw 로 확인 → 문제면 복사본만 지우기.
- **안전 (코드로 강제)**: 원본은 읽기 전용으로만 연다 → 먼저 통째로 복제하고 sha256 확인 → 복제본에서 읽어 임시 파일에 새 zip → 검증(zip 검사, `timelines.json` 외 모든 항목 CRC 동일, 스키마 검사) 통과 시에만 최종 이름으로 → 이미 있는 파일은 덮어쓰지 않음(-2, -3) → 마지막에 원본 sha256 재확인. 실패하면 임시 파일을 지우고 원본은 그대로. 복사본에서 바뀌는 것은 `timelines.json` 의 기본 타임라인(`""` 키)뿐이고, 다른 이름으로 저장된 타임라인은 보존한다. 출력 폴더를 게임 폴더로 지정하지 말고, 게임 폴더로의 복사는 사용자가 직접 한다.
- **스키마**: ReplayMod 가 직접 쓴 실제 `timelines.json` 과 RMC 1.1.4 `ReplayModCameraTimeline` 역컴파일에서 확인한 모양만 쓴다 (`references/verified_schema.md` §16). 시간 경로(`timestamp`, linear) + 카메라 경로(`camera:rotation` [yaw,pitch,roll], `camera:position` [x,y,z], catmull-rom-spline alpha 0.5). 필드를 새로 만들지 않는다.
- **게임에서 확인된 것 (2026-11-30, ReplayMod 1.21-2.6.28)**: 녹화한 플레이어(sune5)를 **0초부터 6초간, 실제 오른쪽(enum LEFT) 8칸** (이 스크립트 결과는 그때 연 복사본과 바이트까지 같다). 그리고 **중간 시작: 3초부터 5초간 실제 오른쪽** ("3초 부분부터 오른쪽으로 죽 따라감").
- **확인 전 (말할 때 "게임 확인 전"이라고 할 것)**: 왼쪽/앞/뒤, 다른 거리·길이 (스크립트가 "주의" 출력). 0초가 아닌 시작은 이제 확인됨 → `--experimental` 필요 없음 (예전 명령 호환으로 붙여도 됨).
- **지원 안 함 (거부됨)**: 녹화한 플레이어 외의 엔티티(몹, 다른 플레이어 — `--player` 로 다른 이름이면 거부), 구간 중 차원 이동/죽음/리스폰, BIRDS_EYE·대각선·고도, Minecraft 1.21.1(protocol 767) 외의 녹화, 리플레이 길이를 넘는 구간. 이런 요청엔 게임 안 `F7` 샷(위 흐름)이나 지원되는 구간을 제안한다.
- **한계**: 녹화에는 머리 방향만 있고 게임 Follow 는 몸통 방향을 쓴다 → 급회전 순간엔 게임에서 만든 경로와 조금 다를 수 있다 (샘플에서 최대 약 4.7칸). 몸통 방향을 추측해 꾸며 넣지 않는다.
- 대상은 "플레이어/나/내 캐릭터" 또는 녹화한 플레이어 이름일 때만. 요청이 몹을 가리키면 이 흐름을 쓰지 말 것 (스크립트는 문장 속 대상 이름을 모두 알아내지 못하므로, 대상이 녹화한 플레이어가 맞는지 Codex 가 먼저 확인한다).
- 구간 요청 "3~8초 플레이어를 왼쪽에서 바라보며 따라가" 도 `--request` 로 읽는다 (3초 시작은 확인됨, 왼쪽은 확인 전이라고 알린다).
- 사용자용 한국어 안내: `references/리플레이에_경로_넣기.md`.

## 리플레이 카메라 계획서 — 추상적인 요청 ("이 구간을 할리우드 영화처럼 무빙해줘")
**구체적인 요청**(구간·쪽·거리가 분명, 한 구간 follow)은 위 `replay_path.py follow` 로 바로 복사본을 만든다 (경고 규칙 그대로).
**추상적인 요청**(할리우드처럼, 멋있게, 영화처럼, 역동적으로 …)이나 여러 움직임이 섞인 요청은 반드시 이 순서를 따른다:
1. 구간(몇 초~몇 초)과 리플레이 파일을 확인한다. 없으면 묻는다. 대상은 녹화한 플레이어만.
2. `python scripts/replay_plan.py suggest --request "<문장>" [--start-sec S --end-sec E] [--side right] [--max-distance 10]` → 고정 조합 A/B/C 계획서 3개(`output/plans/*.plan.json`)와 한국어 설명. 사용자 문장에 맞게 고쳐야 하면 같은 형식의 계획서를 새 파일로 쓴다 (아래 어휘만 사용).
3. `python scripts/replay_plan.py preview <계획.json> --replay "<원본.mcpr>"` (읽기 전용) → 구간/경계 튐/속도 검사. 오류면 계획을 고친다.
4. **한국어 계획(구간별 시작–끝 초, 움직임, 쪽, 거리, 높이, ✅/⚠️/🧪 상태)을 사용자에게 보여 주고 기다린다.** "A 로 해줘 / 좋아" 같은 확인이 오기 전에는 절대 적용하지 않는다. 사용자가 고치면 2~3번을 다시 한다.
5. 확인 받은 뒤에만: `python scripts/replay_plan.py apply <계획.json> "<원본.mcpr>" --confirmed --experimental` → 출력의 복사본 경로·원본 sha256·구간별 게임 확인 항목을 그대로 전한다.
- 움직임 어휘 (이것 밖의 움직임을 약속하지 않는다): `follow`(따라가기), `push_in`(다가가기), `pull_back`(물러나기), `crane`(높이 바꾸기), `arc`(돌아 나오기, 예 뒤→오른쪽), `hold`(멈춰서 바라보기). 파라미터: side(right/left/front/back = 캐릭터 기준), distance(블록), height(초점 위 블록), *_from/*_to, ease(smooth/linear). 자세한 건 `python scripts/replay_plan.py moves`.
- 상태 (2026-11-30 게임 결과 반영):
  - ✅ `follow` 오른쪽·높이 0 — 0초부터든 중간(3초)부터든. ✅ **여러 구간 이어 붙이기** (follow → pull_back+상승 체인이 불러와지고 재생됨, 3초 경계 튐 보고 없음). 둘 다 `--experimental` 불필요.
  - 🎬 `pull_back`, `crane`: 게임에서 **재생은 확인**, 단 멀어지면 블록에 가려질 수 있음 → 완전 ✅ 아님, 아직 `--experimental` 필요.
  - ⚠️ 왼쪽/앞/뒤: 확인 전 (경고만).
  - 🧪 `push_in`, `arc`, `hold`, 높이 ≠ 0: 실험 → `--experimental` 없으면 거부. 사용자에게 "실험, 게임 확인 전"이라고 말한다.
- 가려짐(occlusion): 카메라가 멀어지면 사이의 블록(벽, 나무, 지형)에 캐릭터가 가려질 수 있다 — 2026-11-30 시험에서 14칸까지 물러날 때 실제로 가려짐. **자동 검사는 없다**(녹화의 블록 데이터를 읽지 않음). 스크립트는 pull_back 과 10칸 초과 거리에 경고만 하고, 제안 조합의 최대 거리는 기본 10칸(`suggest --max-distance N`, `preview/apply --max-distance N` 은 넘으면 거부). 사용자에게도 "가려질 수 있으니 게임에서 확인"이라고 말한다.
- 모든 move 는 이미 확인된 `timelines.json` 모양(`camera:position`/`camera:rotation` 키프레임 + `timestamp` 시간 경로)으로만 쓴다. ReplayMod 필드를 새로 만들지 않는다. 카메라는 항상 플레이어를 바라본다. 줌(FOV), 화면 흔들기, 컷(순간 이동), 다른 엔티티, 대각선 고정 각도는 지원 안 함 → 가까운 어휘로 바꿔 제안.
- **계획서는 이 저장소의 자체 형식**(`"format": "replay-cinematic-director.replay-plan"`)이다. ReplayMod/RMC 파일이 아니며 게임 폴더에 넣지 않는다. RMC 샷 JSON 과 섞지 않는다.
- 안전은 `replay_path.py` 와 같다 (같은 복사 함수): 원본 읽기 전용 → 복제 → 임시 파일 → 검증 → 새 이름(덮어쓰기 없음) → 원본 해시 재확인. `apply` 는 `--confirmed` 없으면 종료코드 2.
- 구간 경계에서 카메라가 0.75칸 넘게 튀면 거부된다 → 다음 구간의 쪽/거리/높이를 생략해 이어받게 하거나 사이에 `arc`/`crane` 구간을 넣는다.
- 실험을 하나씩 게임에서 확인하는 순서와 결과: `references/실험_게임_확인_체크리스트.md` (시험 1·2 완료, 2026-11-30). 사용자가 확인해 준 것만 문서에서 ✅ 로 바꾼다.

## 대상(엔티티) 등록부 — "글링 따라가" 처리 흐름
Follow 샷에는 대상의 UUID 가 꼭 필요하고 UUID 는 추측할 수 없다. 게임에서 저장한 Follow 샷에서만 얻는다.
1. 사용자가 "글링 따라가 / 글링 옆에서 따라가" 처럼 이름으로 요청하면 먼저 `python scripts/entities.py list` 로 등록 여부를 본다 (`show 글링` 으로 상세).
2. **등록돼 있으면** `--entity 글링` 으로 생성. 말한 오른쪽은 `--side right` (JSON `LEFT`): `python scripts/generate_shot.py follow --entity 글링 --side right --distance 8 --duration-sec 6 --share-code`. 게임 enum 을 그대로 넣을 때만 `--view RIGHT` (그건 실제 왼쪽). 프리셋도 같음 (`preset character_follow --entity 글링`, `preset battle_side --entity 글링 --side right`).
3. **등록돼 있지 않으면 만들어내지 말고** 사용자에게 이렇게 부탁한다: "게임에서 그 대상(글링)을 십자선에 맞추고 F7 → New Shot → Follow 로 샷을 만든 뒤 Shot Library → **Copy Code** 를 눌러 나온 `RMC1:` 코드를 여기에 붙여넣어 주세요 (또는 Save Current 로 저장한 JSON 파일)." 받으면 `python scripts/entities.py register 글링 "RMC1:..."` (코드는 따옴표로 감싼다. 길면 `register 글링 -` 로 표준입력) 후 2번으로.
4. 같은 이름이 이미 있으면 덮어쓰지 않는다(종료코드 1). 대상이 바뀐 게 맞을 때만 사용자 확인 후 `--replace` (이전 값은 history 에 남음).
5. 안내: **플레이어 UUID 는 리플레이가 달라도 같을 가능성이 높다**(검증은 못 함). **몹은 보통 리플레이(스폰)마다 UUID 가 달라서 그 리플레이에서 다시 등록**해야 한다. 샷은 `projectKey` 없이 생성되어 게임이 UUID 로 엔티티를 다시 찾으며, 그 엔티티가 불러온 장면에 로드돼 있어야 한다.
- 등록부 위치: `user_data/entities.json` (환경변수 `RMC_ENTITY_REGISTRY` 또는 `--registry` 로 변경). 읽기 전용 예제 `samples/real/entities.example.json` 에 `글링`(= 실제 샘플의 플레이어 sune5)이 들어 있다.
- 공유 코드(`RMC1:`)를 사용자에게 줄 때는 `generate_shot.py ... --share-code` 출력의 코드를 그대로 전달하고, 아래 Paste Code 절차(글 상자 없음, 기존 샷이면 Replace? 를 한 번 더 클릭)를 같이 말한다.

## 한국어 요청 → 파라미터 (자세한 표는 `references/camera_guide.md`)
- "N초 동안 반 바퀴/한 바퀴" → `orbit --revolutions 0.5|1 --duration-sec N` (중심 좌표 필요)
- "천천히" → 시간을 길게(8~12초) + easing `SINE_IN_OUT`/`SMOOTHERSTEP`
- "시계/반시계" → `--clockwise` / `--counterclockwise` (지도 기준 일치는 미확인)
- "따라가는/추적" → `follow` (UUID 필요). 방향은 위 표: 앞 `--view FRONT`, 뒤 `--view BACK`, **말한 왼쪽 `--side left` → enum `RIGHT`**, **말한 오른쪽 `--side right` → enum `LEFT`**, 위 `--view BIRDS_EYE`. 높이 → `--camera-height`(고도각으로 변환) 또는 `--elevation`
- "확대/다가가며" → 프리셋 `slow_push_in`, "물러나며" → `pull_back`, "던전 입구 전경" → `dungeon_entrance_establishing`
- "와이드/전체" → `boss_reveal_wide`, "위압적/올려다보는" → `low_angle_hero`, "측면" → `battle_side`, "캐릭터 소개 회전" → `character_intro_orbit`
- "12분 30초부터" → JSON 에 저장 **불가**. 사용자가 게임에서 시간을 맞춤. `--replay-start 12:30` 은 안내용. 구간을 샷 길이에 압축/확장 → `--fit-span-sec`
- 지원 안 함: 임의 좌우 오프셋/대각선 추적, 움직이는 대상을 중심으로 한 오빗, 샷 시작 시각 저장. 이런 요청은 가장 가까운 지원 옵션을 제안한다.

## 프리셋 8종
`character_intro_orbit`, `character_follow`, `dungeon_entrance_establishing`, `boss_reveal_wide`, `battle_side`, `slow_push_in`, `pull_back`, `low_angle_hero`. 기본값은 연출 경험칙이며 좌표는 절대 기본값이 없다.

## 게임에서 쓰는 법 (사용자에게 안내)

공유 코드를 붙여넣는 **글 상자는 없다** (2026-11-29 게임에서 확인).

1. `RMC1:` 코드, 또는 `{` 로 시작하는 JSON 전체를 **클립보드에 복사**한다. `generate_shot.py --share-code` 출력을 그대로 복사하면 된다.
2. 게임 `F7` → **Shot Library** → **Paste Code** 를 클릭한다.
3. **Name / Shot name** 칸은 샷 이름만 넣는 곳이다 (힌트 "Shot name"). 코드를 거기에 붙여넣지 않는다.
4. 이미 작업 중 샷이 있으면 **첫 클릭은 버튼을 Replace? 로만 바꾸고** 교체 안내를 보여 준다. 이름은 아직 안 채워진다. **한 번 더 클릭**해야 적용된다.
5. 성공하면 Name 에 샷 이름이 채워지고 상태는 `Loaded the shot from the clipboard` 이다. (확인에 쓴 깨끗한 시험 샷 이름: `sune5 실제오른쪽 고정 6s`.) 그 다음 **Focus & Tracking** 의 View 가 기대한 enum 인지 본다. 게임 View `Right` = 실제 왼쪽, View `Left` = 실제 오른쪽.
6. 방법 B: `install_shots.py` 로 `config/replaymodcinematics/shots/` 에 복사 → Shot Library 목록에서 **Load**. 복사 전에는 dry-run, 기존 파일은 덮어쓰지 않는다.
7. 리플레이 시간을 원하는 장면에 맞추고 `F8` → **Place Path**. 깨끗한 시험은 **Start: Cursor**. **After Last** 는 이전 경로 뒤에 이어 붙인다.
8. **Shot Library Delete 는 저장된 JSON 만 지운다.** ReplayMod 타임라인에 이미 놓인 경로는 그대로다. 지우려면 `C` → **Clear all Keyframes**. 배치 직후이고 히스토리가 유효하면 `F8` → Undo Placement(Ctrl+Z).
9. 팔로우는 그 엔티티가 로드된 장면에서 불러와야 한다 (UUID 로 다시 찾음).
- 게임 확인 체크리스트와 샘플 요청: 저장소 README, `references/in_game_sample_guide_ko.md`.

## 참고 문서
- `references/verified_schema.md` — 검증된 필드/제약/좌표계/증거(CFR 줄 번호), 미확인 항목, §16 `.mcpr` 안 `timelines.json`
- `references/리플레이에_경로_넣기.md` — 리플레이 복사본에 경로 넣기 한국어 안내 (안전 규칙, 확인된 범위, 게임 확인법, 추상 요청/계획서)
- `references/실험_게임_확인_체크리스트.md` — 실험 기능을 하나씩 게임에서 확인하는 순서
- `samples/plans/example_follow_then_pullback_rise.plan.json` — 계획서 예제 (자체 형식)
- `references/camera_guide.md` — 연출 기본값, 요청 변환표, 좌표 얻는 법
- `references/examples.md` — 명령어 예제
- `references/in_game_sample_guide_ko.md` — 게임에서 샘플 샷 3종 저장하는 한국어 안내
- `references/Codex에서_쓰는_법.md` — Windows의 Codex에서 설치하고, 요청하고, Paste Code로 게임에 넣는 순서
- `samples/real/sample_follow.json` — 게임에서 실제로 저장한 Follow 샷 (스키마 대조 기준, verified_schema §13)
