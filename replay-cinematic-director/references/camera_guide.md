# 카메라 연출 가이드 (모드가 지원하는 범위 안에서)

이 문서의 숫자는 **연출 기본값/경험칙**이지 모드가 정한 규칙이 아닙니다. 모드가 실제로 정한 규칙은 `verified_schema.md` 를 보세요.

## 1. 모드가 표현할 수 있는 카메라 (확인됨)

| 하고 싶은 것 | 쓸 수 있는 구조 | 비고 |
|---|---|---|
| 한 점/대상 주변을 돈다 | **Orbit** (`pathMode=ORBIT`) | 중심은 **고정 좌표**. 움직이는 대상 중심 오빗은 불가 (대상 좌표를 직접 줘야 함) |
| 움직이는 몹/플레이어를 따라간다 | **Follow** (`TRACK_ENTITY` + `follow.enabled`) | 게임 enum 5가지(FRONT/BACK/LEFT/RIGHT/BIRDS_EYE) + 거리 + 고도각 + 부드러움. 말한 오른쪽/왼쪽은 enum 과 반대 (§2) |
| 내가 정한 길을 따라 이동 | **Manual Path** | 포인트 2~100개, Catmull-Rom 곡선, 포인트별 hold/speed |
| 이동하며 한 지점을 계속 본다 | Manual Path + `orientation=FACE_TARGET` + `targets` | 접근/후퇴/크레인 프리셋이 이 방식 |

**할 수 없는 것(스키마에 없음):** 임의의 좌우 오프셋("오른쪽 뒤 45°"), 몹을 바라보는 고정 카메라(몹 추적은 Follow 로만), 엔티티 주변을 도는 오빗, 샷 시작 시각을 파일에 저장.

## 2. 한국어 요청 → 샷 변환표

| 요청 표현 | 종류 | 파라미터 |
|---|---|---|
| "~를 중심으로 N초 동안 반 바퀴" | orbit | `--revolutions 0.5 --duration-sec N`, 중심 좌표 필요 |
| "천천히" | — | 시간을 길게(8~12초), easing `SINE_IN_OUT`/`SMOOTHERSTEP` |
| "한 바퀴 / 360도" | orbit | `--revolutions 1` |
| "시계방향 / 반시계방향" | orbit | `--clockwise` / `--counterclockwise` (지도 기준과 같은지 미확인 → 첫 샷에서 확인) |
| "~를 N초 동안 천천히 확대(다가가기)" | path+FACE_TARGET | 프리셋 `slow_push_in` (`--duration-sec N`, 대상 좌표 필요) |
| "뒤로 물러나며" | path+FACE_TARGET | 프리셋 `pull_back` |
| "~를 따라가는 카메라" | follow | 프리셋 `character_follow` (기본 enum `BACK`), 대상 UUID 필요 |
| "~의 **오른쪽**에서 따라가는" (실제 오른쪽, from the right, true right) | follow | `--side right` → JSON `follow.view` **`LEFT`**. `battle_side --side right` |
| "~의 **왼쪽**에서 따라가는" (실제 왼쪽, from the left, true left) | follow | `--side left` → JSON `follow.view` **`RIGHT`**. `battle_side --side left` |
| "게임 View 를 Right/Left 로" | follow | `--view RIGHT` / `--view LEFT`. **변환 없음.** enum `RIGHT` = 실제 왼쪽(왼손), enum `LEFT` = 실제 오른쪽. 소문자 `--view right` 도 enum 이다 |
| "옆에서" (쪽을 안 말함) | follow | 프리셋 `battle_side` 기본값 = 게임 enum `RIGHT` = **실제 왼쪽**. 쪽을 물어서 `--side` 로 정하는 편이 안전 |
| "~의 (오른쪽) 뒤편에서 따라가는" | follow | **대각선 불가** → `--view BACK`(뒤) 또는 `--side right`(옆, enum `LEFT`) 중 선택해서 안내하고, 사용자가 고르게 하세요 |
| "발밑에서 올려다보는 위압적인" | orbit | 프리셋 `low_angle_hero` (`height` 음수 → 아래에서 올려다봄) |
| "전투 전체가 보이는 와이드샷" | orbit | 프리셋 `boss_reveal_wide` (반지름 크게, 높이 높게). 중심 = 전투 중앙 좌표 |
| "던전 입구 전경" | path+FACE_TARGET | 프리셋 `dungeon_entrance_establishing` |
| "N분 M초부터 …까지의 장면" | — | **파일에 저장 불가.** 게임에서 리플레이 시간을 N:M 에 맞추고 F8. 구간 전체를 샷 길이에 맞추고 싶으면 `--fit-span-sec` (타임랩스/슬로모션) |

## 3. 연출 기본값 (경험칙)
- **소개/히어로 오빗**: 반지름 3~5, 높이 0~1(중심이 가슴 높이일 때), 6~10초, 한 바퀴 이하. 회전 속도 10~40도/초.
- **와이드**: 반지름 15~25, 높이 6~12, 4분의 1 바퀴, 8~12초, easing `EASE_OUT`.
- **로우앵글**: 중심을 가슴~머리 높이로, 카메라 높이 −1 ~ −0.5, 반지름 4~6. 지형 속으로 들어가면 반지름/높이를 조정하거나 게임에서 *Fix Clipping*.
- **추적(뒤)**: 거리 4~7, 고도각 8~15도, smoothing 500~800ms.
- **측면(전투)**: 거리 8~12, 고도각 3~8도, smoothing 700~1000ms (몹이 갑자기 돌아도 카메라가 휙 돌지 않게). 급회전이 많으면 `--max-turn 90` 정도.
- **멀미 방지**: 회전 속도 90도/초 초과, 이동 60블록/초 초과는 검증기가 경고합니다.
- 키프레임 수는 기본 **초당 6개**(자동). 많다고 부드러운 게 아니고, 300개 넘으면 게임이 배치 때 경고합니다.

## 4. 좌표를 얻는 법 (추측하지 말고 확인)
- 리플레이에서 `F3` 을 누르면 현재 카메라의 `XYZ` 가 보입니다. 대상 가까이 가서 **대상 위치의 XYZ** 를 적으세요. (`center` 는 *바라볼 점* — 몸 높이로 y 를 잡으면 가슴 근처를 봅니다)
- 몹의 UUID: 게임에서 대상을 십자선에 맞추고 Follow 샷을 저장한 JSON 에서 가져옵니다 (`in_game_sample_guide_ko.md`).
- 방위: 동쪽 = +X, 남쪽 = +Z, 서쪽 = −X, 북쪽 = −Z. F3 화면의 `Facing:` 에 방향이 나옵니다.

## 5. 배치할 때 주의 (게임 쪽 규칙)
- 샷은 **타임라인 커서**에서 시작하고, 그 길이만큼 **비어 있는 POSITION 구간**이 필요합니다. 깨끗한 시험의 Place Path 는 **Start: Cursor** 입니다. **After Last** 는 이전 경로 뒤에 이어 붙입니다.
- 팔로우는 불러온 뒤 UUID 로 엔티티를 찾으니, 그 엔티티가 보이는 장면에서 F8 을 누르세요.
- 벽/지형에 카메라가 박히면 F8 리뷰 화면의 *Fix Clipping* 을 쓰세요 (1.1.4: 오빗/팔로우는 지형 위로 올라가도록 개선됨).
- **Shot Library Delete 는 저장된 JSON 만 지웁니다.** 타임라인에 이미 놓인 경로는 남습니다. 남은 BACK 경로 때문에 새 LEFT/RIGHT 샷도 뒤에서 따라가는 것처럼 보인 적이 있습니다 (2026-11-29). 경로는 `C` → **Clear all Keyframes** 로 지웁니다. 배치 직후이고 히스토리가 유효하면 `F8` → Undo Placement.

## 6. Paste Code (2026-11-29 게임에서 확인)

공유 코드를 치는 **글 상자는 없습니다.**

1. `RMC1:` 로 시작하는 코드, 또는 `{` 로 시작하는 JSON 전체를 클립보드에 복사합니다.
2. `F7` → Shot Library → **Paste Code** 를 클릭합니다.
3. **Name / Shot name** (힌트 "Shot name")은 샷 이름 칸입니다. 코드를 거기에 붙이지 않습니다.
4. 이미 작업 중 샷이 있으면 첫 클릭은 버튼을 **Replace?** 로만 바꾸고 교체 안내를 보여 줍니다. 이름은 아직 비어 있습니다. **한 번 더 클릭**해야 적용됩니다.
5. 성공하면 Name 에 샷 이름이 채워지고 상태는 `Loaded the shot from the clipboard` 입니다. (확인에 쓴 샷 이름: `sune5 실제오른쪽 고정 6s`.) 그 다음 Focus & Tracking 의 View 를 확인합니다. 화면의 View Right = 게임 enum `RIGHT` = 캐릭터의 실제 왼쪽, View Left = enum `LEFT` = 실제 오른쪽.

## 7. Follow 좌/우가 이렇게 확인됨

RMC 1.1.4, Minecraft Java 1.21.1 Fabric, 플레이어 sune5(글링). 수학: 정면 f = (−sin yaw, cos yaw), `LEFT`=(−fz, fx), `RIGHT`=(fz, −fx). +Z 를 보면 enum `RIGHT` 는 +X = 왼손.

- 생성한 Follow, enum `RIGHT`, 거리 8 → 카메라가 sune5 의 **왼쪽(왼손)**.
- 키프레임을 전부 지우고(`C`), Paste Code 를 끝까지 적용하고, View 가 Left 인 것을 확인한 뒤 Place Path(Start: Cursor): enum `LEFT`, 거리 8, 6초, smoothing 0, maxTurn 생략 → sune5 의 **실제 오른쪽**.
- 이 대응을 다시 뒤집지 않습니다. 생성기는 `--side` 가 말한 쪽을 변환하고, `--view` 는 enum 이름을 그대로 넣습니다.
