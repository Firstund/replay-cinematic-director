---
name: replay-cinematic-director
description: ReplayModCinematics 1.1.4 (Minecraft 1.21.1 Fabric) 카메라 샷 JSON을 분석·생성·검증·백업하는 스킬. 리플레이 영상 촬영용 Orbit(회전)/Follow(추적)/Manual Path(경로) 샷을 만들거나, "글링을 중심으로 8초 반 바퀴", "던전 입구 천천히 확대", "보스 로우앵글" 같은 한국어 연출 요청을 샷 파일로 바꿀 때, 또는 shot JSON/RMC1 공유 코드를 검사·검증할 때 사용. 좌표나 엔티티 UUID를 추측하지 않고, 기존 파일을 덮어쓰지 않으며, .mcpr 은 건드리지 않는다.
---

# Replay Cinematic Director

ReplayModCinematics **1.1.4** 의 Shot JSON(`config/replaymodcinematics/shots/*.json`)을 다룬다.
스키마는 모드 jar 를 역컴파일하고 실제 `ShotCodec` 을 실행해 확인했다 (`references/verified_schema.md`).
**게임 GUI 에서의 실제 동작은 아직 사용자가 확인하지 않았다.** 결과를 "게임에서 작동함"이라고 말하지 말 것.

모든 스크립트는 이 스킬 폴더 기준 `scripts/` 에 있고, Python 3 표준 라이브러리만 쓴다. Windows 에서는 `python`(또는 `py -3`) 으로 실행한다. 한글 경로/파일명 가능. 한글이 깨지면 `set PYTHONUTF8=1`.

## 절대 규칙
1. **스키마를 만들어내지 않는다.** 필드는 `references/verified_schema.md` 에 있는 것만 쓴다. 모르면 사용자에게 게임에서 저장한 샘플 JSON 을 요청한다.
2. **좌표·엔티티 UUID 를 추측하지 않는다.** 없으면 스크립트가 빈칸 템플릿(`output/templates/`)을 만들고 종료코드 2 를 낸다 → 사용자에게 필요한 값을 물어본다. (좌표: 리플레이에서 F3 의 XYZ. UUID: 게임에서 Follow 샷을 저장한 JSON 에서.)
3. **기존 파일을 덮어쓰거나 삭제하지 않는다.** 결과는 항상 새 파일(`output/generated_shots`, `output/backups`, `output/validation_reports`). 이름이 겹치면 `-2`, `-3` 이 붙는다.
4. **`.mcpr` 은 읽지도 쓰지도 않는다.** 스크립트가 거부한다.
5. 모드팩/게임 폴더에 직접 쓰지 않는다. 복사는 `install_shots.py` 로만: 기본은 미리보기(dry-run), `--apply` 일 때만 복사, 항상 백업 먼저, 사용자 승인 후.
6. 모르는 필드는 보존한다 (`--base` 로 실제 샘플을 주면 그 안의 필드를 그대로 유지).

## 작업 흐름
1. **요청 해석** — 아래 변환표로 종류(orbit/follow/path)와 값을 정한다. 프리셋 추천: `python scripts/generate_shot.py list-presets --suggest "<요청 문장>"`.
2. **필수 입력 확인** — orbit/path 는 좌표, follow 는 대상 엔티티(아래 "대상(엔티티) 등록부" 흐름). 없으면 사용자에게 묻거나 템플릿을 만든다. 모호한 요청("오른쪽 뒤 45도")은 지원 범위로 바꿔서 사용자에게 선택지를 준다.
3. **분석(선택)** — 샘플/기존 샷: `python scripts/inspect_shots.py <파일|폴더>` (읽기 전용, 한국어 요약 + 불확실 항목).
4. **생성** — `python scripts/generate_shot.py <preset|orbit|follow|path|from-spec> ...` → 내부에서 검증까지 하고, 검증 실패 시 샷을 저장하지 않는다.
5. **검증** — `python scripts/validate_shot.py <파일...> [--strict]` (0=통과, 1=오류, 2=사용법). 게임 쪽 규칙과 같은 검사 + 연출 경고.
6. **안내** — 결과 경로, 게임에서 불러오는 법(아래), 그리고 *아직 게임 확인 전*임을 알린다. 시작 시간은 JSON 에 없으므로 "리플레이 시간을 맞추고 F8" 이라고 설명한다.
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

## 대상(엔티티) 등록부 — "글링 따라가" 처리 흐름
Follow 샷에는 대상의 UUID 가 꼭 필요하고 UUID 는 추측할 수 없다. 게임에서 저장한 Follow 샷에서만 얻는다.
1. 사용자가 "글링 따라가 / 글링 옆에서 따라가" 처럼 이름으로 요청하면 먼저 `python scripts/entities.py list` 로 등록 여부를 본다 (`show 글링` 으로 상세).
2. **등록돼 있으면** `--entity 글링` 으로 생성: `python scripts/generate_shot.py follow --entity 글링 --view RIGHT --distance 8 --duration-sec 6 --share-code`, 프리셋도 같음 (`preset character_follow --entity 글링`, `battle_side`).
3. **등록돼 있지 않으면 만들어내지 말고** 사용자에게 이렇게 부탁한다: "게임에서 그 대상(글링)을 십자선에 맞추고 F7 → New Shot → Follow 로 샷을 만든 뒤 Shot Library → **Copy Code** 를 눌러 나온 `RMC1:` 코드를 여기에 붙여넣어 주세요 (또는 Save Current 로 저장한 JSON 파일)." 받으면 `python scripts/entities.py register 글링 "RMC1:..."` (코드는 따옴표로 감싼다. 길면 `register 글링 -` 로 표준입력) 후 2번으로.
4. 같은 이름이 이미 있으면 덮어쓰지 않는다(종료코드 1). 대상이 바뀐 게 맞을 때만 사용자 확인 후 `--replace` (이전 값은 history 에 남음).
5. 안내: **플레이어 UUID 는 리플레이가 달라도 같을 가능성이 높다**(검증은 못 함). **몹은 보통 리플레이(스폰)마다 UUID 가 달라서 그 리플레이에서 다시 등록**해야 한다. 샷은 `projectKey` 없이 생성되어 게임이 UUID 로 엔티티를 다시 찾으며, 그 엔티티가 불러온 장면에 로드돼 있어야 한다.
- 등록부 위치: `user_data/entities.json` (환경변수 `RMC_ENTITY_REGISTRY` 또는 `--registry` 로 변경). 읽기 전용 예제 `samples/real/entities.example.json` 에 `글링`(= 실제 샘플의 플레이어 sune5)이 들어 있다.
- 공유 코드(`RMC1:`)를 사용자에게 줄 때는 `generate_shot.py ... --share-code` 출력의 코드를 그대로 전달 (게임 F7 → Shot Library → Paste Code).

## 한국어 요청 → 파라미터 (자세한 표는 `references/camera_guide.md`)
- "N초 동안 반 바퀴/한 바퀴" → `orbit --revolutions 0.5|1 --duration-sec N` (중심 좌표 필요)
- "천천히" → 시간을 길게(8~12초) + easing `SINE_IN_OUT`/`SMOOTHERSTEP`
- "시계/반시계" → `--clockwise` / `--counterclockwise` (지도 기준 일치는 미확인)
- "따라가는/추적" → `follow` (UUID 필요). 방향: 앞 `FRONT`, 뒤 `BACK`, 왼쪽 `LEFT`, 오른쪽 `RIGHT`, 위 `BIRDS_EYE`. 높이 → `--camera-height`(고도각으로 변환) 또는 `--elevation`
- "확대/다가가며" → 프리셋 `slow_push_in`, "물러나며" → `pull_back`, "던전 입구 전경" → `dungeon_entrance_establishing`
- "와이드/전체" → `boss_reveal_wide`, "위압적/올려다보는" → `low_angle_hero`, "측면" → `battle_side`, "캐릭터 소개 회전" → `character_intro_orbit`
- "12분 30초부터" → JSON 에 저장 **불가**. 사용자가 게임에서 시간을 맞춤. `--replay-start 12:30` 은 안내용. 구간을 샷 길이에 압축/확장 → `--fit-span-sec`
- 지원 안 함: 임의 좌우 오프셋/대각선 추적, 움직이는 대상을 중심으로 한 오빗, 샷 시작 시각 저장. 이런 요청은 가장 가까운 지원 옵션을 제안한다.

## 프리셋 8종
`character_intro_orbit`, `character_follow`, `dungeon_entrance_establishing`, `boss_reveal_wide`, `battle_side`, `slow_push_in`, `pull_back`, `low_angle_hero`. 기본값은 연출 경험칙이며 좌표는 절대 기본값이 없다.

## 게임에서 쓰는 법 (사용자에게 안내)
- 방법 A: 샷 JSON 파일 내용을 전체 복사 → 게임 `F7` → **Shot Library** → **Paste Code** (순수 JSON 도 가능). 파일 복사 없이 가장 안전.
- 방법 B: `install_shots.py` 로 `config/replaymodcinematics/shots/` 에 복사 → 게임 `F7` → Shot Library → 목록에서 **Load**.
- 리플레이 시간을 원하는 장면에 맞추고 `F8` → **Place Path**. 되돌리기는 Undo Placement(Ctrl+Z).
- 팔로우는 그 엔티티가 로드된 장면에서 불러와야 한다 (UUID 로 다시 찾음).
- 게임 확인 체크리스트와 샘플 요청: 저장소 README, `references/in_game_sample_guide_ko.md`.

## 참고 문서
- `references/verified_schema.md` — 검증된 필드/제약/좌표계/증거(CFR 줄 번호), 미확인 항목
- `references/camera_guide.md` — 연출 기본값, 요청 변환표, 좌표 얻는 법
- `references/examples.md` — 명령어 예제
- `references/in_game_sample_guide_ko.md` — 게임에서 샘플 샷 3종 저장하는 한국어 안내
- `samples/real/sample_follow.json` — 게임에서 실제로 저장한 Follow 샷 (스키마 대조 기준, verified_schema §13)
