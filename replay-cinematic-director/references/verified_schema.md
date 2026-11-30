# ReplayModCinematics 1.1.4 샷 JSON — 확인된 스키마

> 대상: **ReplayModCinematics 1.1.4 (Fabric 1.21.1)** — CurseForge file id `9862949`,
> `replaymodcinematics-fabric-1.21.1-1.1.4.jar`, 682,068 bytes,
> sha256 `b2855239768ea780cf78ba3b7fd80139bbc1a2c0cc290a080036ae2263904212`
> (GPL-3.0-only, 공개 배포 jar. 소스 저장소는 공개돼 있지 않아 jar 를 CFR 0.152 로 역컴파일해 읽었습니다.)

## 0. 확인 방법과 표기법

| 표기 | 의미 |
|---|---|
| ✅ **verified (code)** | jar 의 클래스/메서드에서 직접 읽어 확인. 근거 `클래스.메서드 (CFR 역컴파일 줄번호)` 를 적음 |
| ✅ **verified (run)** | 위에 더해, 진짜 jar 의 `ShotCodec` 을 실제로 실행해서 동작을 확인 (`tools/oracle/`, 168개 케이스 — 아래 §8) |
| ✅ **verified (in-game)** | 게임 GUI 에서 확인. 날짜·버전·대상을 적음 |
| ⚠️ **unverified** | 코드만으로는 확정할 수 없거나 게임 GUI 에서만 확인 가능. 구현은 하되 경고/표시를 붙임 |

> 줄번호는 **CFR 이 만든 .java 의 줄번호**입니다 (원본 소스 줄번호 아님). 재현: jar 를 받아 `java -jar cfr.jar <jar> --outputdir src` 후 같은 클래스를 열면 됩니다.

**중요한 한계**: Follow 샷 1개(`samples/real/sample_follow.json`)는 게임 GUI 저장본으로 §13 에서 대조했습니다. Follow 의 LEFT/RIGHT 가 화면에서 어느 손 쪽인지는 §5 (2026-11-29 게임 확인)입니다. Orbit / Manual Path 의 GUI 저장본은 아직 없습니다. `samples/` 의 합성 샘플 3종은 **모드 jar 의 `ShotCodec.toJson` 으로 만든 파일**입니다. 남은 샘플을 받는 방법은 `in_game_sample_guide_ko.md` 에 있습니다.

## 1. 저장 위치와 파일 규칙 ✅

| 항목 | 내용 | 근거 |
|---|---|---|
| 폴더 | `<게임폴더>/config/replaymodcinematics/shots/` (같은 상위에 `drafts/`, `looks/`, `fov/`) | `ShotStore.<init>` (줄 33), `ShotPersistence.store()` → `Platform.configDir().resolve("replaymodcinematics")` |
| 파일 | `*.json` 파일 하나 = 샷 하나. 목록은 폴더의 `*.json` 전부를 읽음 | `ShotStore.listShots()` (줄 54) — `newDirectoryStream(dir, "*.json")` |
| 목록 이름 | 파일 안의 `name` (비어 있으면 파일 이름) | `ShotStore.listShots()` |
| 크기 한계 | 파일 1 MiB 초과 거부 | `ShotStore.read` / `MAXIMUM_FILE_BYTES` (줄 27) |
| 인코딩 | UTF-8 (BOM 은 게임이 받아줌 — 실행으로 확인) | `ShotStore.read` → `Files.readString(UTF_8)` |
| ⚠️ **덮어쓰기 위험** | 게임이 샷을 저장할 때 파일명은 `name` 을 소문자/ASCII 만 남기고 `_` 로 바꾼 값이고 **같은 이름이면 조용히 덮어씁니다** (한글 이름은 모두 `shot.json` 이 됨) | `ShotStore.saveShot` (줄 79), `fileNameFor` (줄 129) — `replaceAll("[^a-z0-9._-]+","_")`, `REPLACE_EXISTING` |

→ 그래서 이 도구는 항상 고유한 ASCII 파일명(`<이름슬러그>_<시각>.json`)으로 만들고, 게임 폴더에 복사할 때도 절대 덮어쓰지 않습니다.

## 2. 최상위 구조 ✅  (`ShotCodec.toJson` 줄 73, `fromJson` 줄 108)

```jsonc
{
  "format": "replaymodcinematics.shot",   // 필수, 정확히 이 문자열
  "version": 1,                           // 필수, 정수. 2 이상은 "newer version" 으로 거부, 1 미만도 거부
  "name": "샷 이름",                       // 선택. 64자로 잘림, 제어문자 제거 (cleanName 줄 64)
  "projectKey": "<64자리 소문자 hex>",      // 선택. 형식이 틀리면 게임이 무시 (""), ReplayProjectKey = SHA-256
  "pathMode": "ORBIT" | "MANUAL",         // 필수. 모르는 값 → MANUAL 로 조용히 대체 (knownOr)
  "orientation": "CAPTURED" | "FACE_TARGET" | "TRACK_ENTITY" | "TANGENT",  // 필수. 모르는 값 → CAPTURED
  "manualPath": { ... },                  // 선택 (null 허용). §3
  "orbit": { ... },                       // 선택 (null 허용). §4. pathMode=ORBIT 인데 없으면 MANUAL 로 대체됨
  "targets": [ {"x":0,"y":0,"z":0}, ... ],// 선택. 최대 3개 (WorkingShot 줄 434)
  "follow": { ... },                      // 선택. 없으면 기본값(enabled=false). §5
  "trackedEntity": { ... },               // 선택 (null 허용). §6
  "timing": { ... },                      // 선택. REALTIME 이면 저장 안 함. §7
  "look": { ... }                         // 선택. RECORDED 이면 저장 안 함. §7
}
```
- 열거형은 **대소문자 무시**(`toUpperCase`)로 읽고, **모르는 값은 오류 없이 기본값으로 바뀝니다** → 오타가 조용히 다른 샷이 될 수 있어 검증기가 경고합니다. (`ShotCodec.knownOr` 줄 417)
- 숫자 좌표/값: 유한해야 하고 `|값| ≤ 1e8` (`ShotCodec.number` 줄 438).
- **알 수 없는 추가 필드는 게임이 읽지 않고 무시**합니다(Gson 이 버림) → 파일로 두는 것은 안전하지만, 게임이 그 샷을 다시 저장하면 사라집니다. 이 도구는 지우지 않고 보존합니다.
- 필수 필드가 없으면 `Missing field <이름>` 으로 샷 전체를 거부합니다 (`ShotCodec.required` 줄 426).

## 3. 수동 경로 `manualPath` ✅ (`writePath` 줄 224, `readPath` 줄 252)

```jsonc
"manualPath": {
  "durationMillis": 6000,     // 필수, long ms. >0
  "keyframes": 24,            // 필수, int. 2~600  (PathGenerationLimits 줄 8~14)
  "easing": "EASE_IN_OUT",    // 필수. §9 목록. 모르는 값 → LINEAR
  "points": [                 // 필수 배열. 최대 100개 (EditableCameraPath 줄 33~)
    { "x":0.0,"y":70.0,"z":0.0, "yaw":0.0,"pitch":10.0,"roll":0.0,   // 6개 모두 필수
      "holdMillis": 500,      // 선택. 0~600000 (PointTiming 줄 12). 0 이면 저장 안 함
      "speed": 1.5 }          // 선택. 0.1~10 (PointTiming). 1.0 이면 저장 안 함
  ]
}
```
- 조건: `durationMillis ≥ keyframes − 1` (`EditableCameraPath.validateGenerationSettings` 줄 159).
- 게임은 포인트 0~1개짜리도 **읽기는 하지만** 배치(F8)는 "최소 2개 필요" — 이 도구는 2개 미만을 오류로 취급합니다. (게임 설명: *You need at least 2 points*, CurseForge 가이드 §7)
- 경로 곡선: **Catmull-Rom 스플라인** (CurseForge 가이드 §7). 방향: `orientation` 이 CAPTURED 면 각 포인트의 yaw/pitch/roll, FACE_TARGET 이면 `targets` 를 바라보게 다시 계산(`LookAtOrientation`), TANGENT 면 진행 방향.

## 4. 오빗 `orbit` ✅ (`writeOrbit` 줄 265, `readOrbit` 줄 284, `OrbitPath` 줄 12, `OrbitPathGenerator.generate` 줄 20)

```jsonc
"orbit": {
  "center": {"x":100.5,"y":64.0,"z":-200.5},   // 필수. 바라보는 점이자 원의 중심
  "startRadiusX": 8.0, "startRadiusZ": 8.0, "endRadiusX": 8.0, "endRadiusZ": 8.0,   // 필수, 모두 >0. 타원/나선 가능
  "startHeight": 3.0, "endHeight": 3.0,        // 필수. center.y 에 더하는 '상대 높이' (음수 = 아래에서 올려다봄)
  "startAngleDegrees": 0.0,                    // 필수. 0 = +X(동쪽) 쪽에 카메라, 90 = +Z(남쪽)
  "revolutions": 0.5,                          // 필수, >0. 반 바퀴 = 0.5
  "clockwise": false,                          // 필수. true 면 각도 감소 방향
  "faceCenter": true,                          // 필수. true=중심을 바라봄, false=진행방향(접선)을 봄
  "durationMillis": 8000, "keyframes": 48,     // 필수. >0 / 2~600, duration ≥ keyframes−1
  "easing": "SINE_IN_OUT"                      // 필수
}
```
- 위치 공식 (`OrbitPathGenerator.generate`): `각도 = 시작각 + (clockwise ? −1 : +1) × 360° × revolutions × easing(t)`, `x = cx + rx·cos(각도)`, `z = cz + rz·sin(각도)`, `y = cy + height`.
- 반지름·높이는 시작→끝 값을 같은 easing 진행률로 선형 보간.
- `faceCenter=true` 이면 카메라가 `center`(또는 targets 가 2개 이상이면 targets 를 따라 이동하는 점)를 바라봄. targets 가 1개일 땐 무시되고 center 를 바라봄 (`CollisionPaths.orbitKeyframes` 줄 122).
- ⚠️ `clockwise` 가 **지도(북쪽이 위)** 기준 시계방향과 같은지는 미확인입니다. 코드상으론 "각도 감소(+X → −Z, 즉 동 → 북)". 게임 GUI 에는 CW/CCW 버튼이 있습니다(`orbit_editor.clockwise`). 첫 샷에서 확인하세요.

## 5. 팔로우 `follow` ✅ (`writeFollow` 줄 300, `readFollow` 줄 324, `EntityFollowSettings` 줄 38, `EntityFollowCamera.positionCamera` 줄 153)

```jsonc
"follow": {
  "enabled": true,                  // 필수. 팔로우 샷은 true
  "distance": 6.0,                  // 필수, >0 (시작 거리, 블록)
  "view": "RIGHT",                  // 필수. FRONT | BACK | LEFT | RIGHT | BIRDS_EYE (모르면 BACK)
  "durationMillis": 8000,           // 필수, >0
  "keyframes": 48,                  // 필수, 2~600, duration ≥ keyframes−1
  "roll": 0.0,                      // 필수. 시작 롤(도)
  "startElevationDegrees": 10.0,    // 필수. −70~70
  "endElevationDegrees": 10.0,      // 필수. −70~70
  "focalPoint": "BODY",             // 필수. FEET | BODY | HEAD (모르면 BODY)
  "smoothingMillis": 500,           // 선택(기본 0). 0~10000
  "endDistance": 4.0,               // 선택(기본=distance). >0. 다르면 저장됨
  "endRoll": 0.0,                   // 선택(기본=roll)
  "maxTurnDegreesPerSecond": 120.0  // 선택(기본 0=제한없음). 0~3600
}
```
- 카메라 위치: `focus + 방향 × cos(고도각) × distance`, `y = focus.y + sin(고도각) × distance`. 즉 **높이는 '고도각'으로만 지정**됩니다(블록 단위 높이 필드 없음). 이 도구의 `--camera-height` 는 `asin(높이/거리)` 로 환산해 저장합니다.
- 방향 (`positionCamera`, 엔티티 정면 벡터 f = (−sin yaw, cos yaw)): `BACK`=−f, `FRONT`=+f, `LEFT`=(−fz, fx), `RIGHT`=(fz, −fx). `BIRDS_EYE` = 바로 위(고도 90°). Follow 는 몸통 yaw 기준입니다.
- ✅ **verified (in-game), 2026-11-29.** 사용자 Firstund, Minecraft Java 1.21.1 Fabric, RMC 1.1.4, 플레이어 sune5(캐릭터 글링, UUID `68f1d16f-498b-493a-9611-fb4e04d223b2`). 엔티티가 +Z(남쪽)를 볼 때 enum `RIGHT` 는 카메라를 +X(동쪽)에 두며, 이는 캐릭터의 **왼손(실제 왼쪽)** 입니다. enum `LEFT` 는 **실제 오른쪽**입니다. 이 대응을 다시 뒤집지 않습니다.
  - 사람이 말한 **오른쪽** / true right / "from the right" → JSON `follow.view` = **`LEFT`**
  - 사람이 말한 **왼쪽** / true left / "from the left" → JSON `follow.view` = **`RIGHT`**
  - JSON 값 이름은 게임 enum 그대로입니다. `LEFT`/`RIGHT` 를 다른 철자로 바꾸거나 새 enum 을 만들지 않습니다.
  - 생성기: `--side right` / `--side 오른쪽` / `--side RIGHT` 가 말한 오른쪽을 enum `LEFT` 로 바꿉니다. `--view RIGHT` 와 `--view right` 는 **변환 없이** 게임 enum `RIGHT`(실제 왼쪽)입니다. `--view` 에 `오른쪽` / `from-the-right` 처럼 enum 이름이 아닌 말을 넣으면 `--side` 와 같이 변환합니다.
  - 확인 1: 생성한 Follow, enum `RIGHT`, 거리 8, sune5 를 추적 → 카메라가 sune5 의 왼쪽(왼손).
  - 확인 2: 키프레임을 `C` 로 전부 지우고, Paste Code 를 끝까지 적용(첫 클릭은 Replace? 뿐일 수 있음)하고, Focus & Tracking 의 View 가 Left 인 것을 본 뒤 Place Path(Start: Cursor). enum `LEFT`, 거리 8, 6초, smoothing 0, maxTurn 생략 → sune5 의 **실제 오른쪽**.
  - 예전에 LEFT 와 RIGHT 가 둘 다 뒤에서 따라가는 것처럼 보인 것은 조작 실수였습니다. 타임라인에 예전에 놓은 BACK 경로가 남아 있었거나, Paste Code 가 첫 클릭(Replace? 확인)에서 끝나 JSON 이 아직 적용되지 않은 경우입니다.
- ❌ **지원 안 됨(스키마에 없음)**: 임의의 좌우 오프셋, 대각선(예: "오른쪽 뒤") 위치. 5방향 중 하나만 고를 수 있습니다.
- 샷 종류 판정(게임 로직): `pathMode ≠ ORBIT` **그리고** `orientation = TRACK_ENTITY` **그리고** `follow.enabled = true` ⇒ 팔로우 샷 (`ReForgedPlayIntegration` 줄 370, `TrackingApply` 줄 61).

## 6. 촬영 대상 엔티티 `trackedEntity` ✅ (`writeEntity` 줄 330, `readEntity` 줄 349, `TrackedEntitySelection` 줄 453~)

```jsonc
"trackedEntity": {
  "uuid": "123e4567-e89b-12d3-a456-426614174000",  // 필수. UUID.fromString 가능한 값
  "name": "Zergling",                              // 필수 (표시용)
  "entityId": 123,                                 // 필수 int. -1 = 미지정. -2 이하 거부
  "eyeHeight": 0.8,                                // 선택. 단 entityId ≥ 0 이면 필요 (유한, ≥0)
  "height": 1.0,                                   // 필수, >0 (0 이하는 거부 — 실행으로 확인)
  "width": 0.6,                                    // 선택. 0 이하면 '알 수 없음' 취급
  "heading": "MOB_YAW",                            // 선택. BODY_YAW|MOB_YAW|PROJECTILE|DRAGON|MOTION (모르면 MOB_YAW)
  "physics": "0.05,0.99,0.6"                       // 선택. 'gravity,airDrag,waterDrag' (투사체용, 이 도구는 생성 안 함/보존만)
}
```
- **재연결 방식** (핵심):
  1. 샷을 불러올 때 `ShotPersistence.adoptForCurrentReplay` (줄 130): 파일의 `projectKey` 가 **지금 열린 리플레이의 키와 같으면** 그대로 사용, 아니면(또는 projectKey 가 없으면) 엔티티를 "외부 엔티티"로 취급해 `entityId = −1`, `eyeHeight = NaN` 으로 바꿈.
  2. 배치 준비 때 `ReForgedPlayIntegration.resolveTracking` (줄 1165): **UUID 로 현재 월드(`ClientLevel.entitiesForRendering`)에서 엔티티를 찾음** (`findEntity` 줄 1153). 찾으면 그 엔티티의 실제 id/크기를 사용.
  3. 못 찾았고 저장된 `entityId < 0` 이면 → "Pick the entity again in Focus & Tracking" 오류.
  4. 그 다음 ReplayMod 의 `EntityPositionTracker` 에서 그 `entityId` 의 **녹화된 위치 이력**을 읽어 따라갈 경로를 만듦 (`TrackerKnots.read`). 기록이 없으면 "has no recorded positions".
- 결론: **엔티티 UUID 는 반드시 실제 값이어야 하고, 추측할 수 없습니다.** 플레이어는 UUID 를 알 수 있지만, 몹(글링 등)의 UUID 는 스폰마다 다르므로 **게임에서 Follow 샷을 한 번 저장한 샘플**이 필요합니다 → `generate_shot.py follow --base 그샘플.json`.
- 또한 샷을 불러오는 시점에 그 엔티티가 월드에 로드돼 있어야 UUID 로 찾을 수 있습니다(타임라인 커서를 엔티티가 있는 장면에 두기).

## 7. 시간/룩 ✅ (`writeTiming` 줄 357, `readTiming` 줄 366, `ClipTiming`, `writeLook` 줄 380, `readLook` 줄 390, `ShotLook`)

```jsonc
"timing": { "mode": "REALTIME" | "FREEZE" | "FIT", "spanMillis": 30000 },  // FIT 일 때만 spanMillis. 100~3,600,000 으로 보정
"look":   { "time": "RECORDED|SUNRISE|NOON|SUNSET|NIGHT|MIDNIGHT|CUSTOM", "ticks": 6000, "weather": "RECORDED|CLEAR|RAIN|THUNDER" }
```
- **샷의 길이**는 각 섹션의 `durationMillis` (ms) 입니다.
- **샷이 시작되는 리플레이 시간은 JSON 에 저장되지 않습니다.** 배치할 때 `TimePlanner`/`ReForgedPlayIntegration` 이 **타임라인 커서(`cursor`)** 와 현재 리플레이 시간을 시작점으로 씁니다 (줄 363: `long cursor = timeline.getCursorPosition()`). → "12분 30초부터" 는 파일이 아니라 **게임에서 리플레이 시간을 12:30 에 맞춘 뒤 F8** 로 지정합니다.
- `timing.FIT`: 녹화본의 `spanMillis` 구간을 샷 길이에 맞춰 재생(길면 타임랩스, 짧으면 슬로모션). `FREEZE`: 월드 정지. 둘 다 배치 옵션 *Time Keyframes: Auto* 가 필요 (게임 번역문 `placement_review.timing.tooltip`).
- `look`: 미리보기/렌더에서만 적용되는 시간대·날씨 (녹화본은 안 바뀜).

## 8. 실제 코드 실행으로 확인한 것 ✅ (verified run)

`tools/oracle/Oracle.java` 가 jar 의 `ShotCodec` 을 그대로 호출합니다 (마인크래프트 없이 jar + gson 만 필요).

- 우리 생성기가 만든 샷 **전부**(프리셋 8종 + 변형)를 `ShotCodec.fromJson` 이 받아들이고, `toJson` 으로 다시 저장한 결과가 우리 파일과 **키-값이 동일**합니다 (round-trip).
- `RMC1:` 공유 코드: **Java 가 만든 코드를 Python 이 풀고, Python 이 만든 코드를 Java 가 풂** (양방향 확인). 형식: `"RMC1:" + base64url(패딩 없음)( zlib.compress( JSON(UTF-8), level 9 ) )`, 압축 해제 한도 1 MiB (`toShareCode` 줄 163, `fromShareCode` 줄 183). `Paste Code` 는 `{` 로 시작하는 평문 JSON 도 받습니다.
- `tests/fixtures/oracle_verdicts.json` : 168개 케이스(정상/필수 필드 삭제/범위 위반/열거형 오타/구조 이상/문법 오류/타입 오류)에 대한 **진짜 모드 코드의 판정**. 우리 검증기가 게임이 거부하는 것을 통과시키는 경우는 **0건**입니다 (`tests/test_shots.py::OracleAgreement`).
- 이 실험으로 발견한 사실: 게임은 `entity.height ≤ 0`, `entityId ≥ 0 인데 eyeHeight 없음`, `entityId < −1` 을 거부합니다 (§6). 따옴표 없는 NaN, 작은따옴표, 주석, BOM 은 Gson 이 관대하게 받아줍니다(우리는 NaN/문법 오류는 거부, BOM 은 경고 후 허용).

⚠️ 이것은 **파일을 읽는 코드(ShotCodec)** 의 검증이지, GUI 에서 불러오기·미리보기·타임라인 배치가 되는지의 검증이 **아닙니다**.

## 9. 열거형 전체 목록 ✅

| 필드 | 값 | 근거 |
|---|---|---|
| `pathMode` | MANUAL, ORBIT | `PathMode` |
| `orientation` | CAPTURED, FACE_TARGET, TRACK_ENTITY, TANGENT | `ManualOrientationMode` |
| `easing` | LINEAR, EASE_IN, EASE_OUT, EASE_IN_OUT, SINE_IN, SINE_OUT, SINE_IN_OUT, CUBIC_IN, CUBIC_OUT, CUBIC_IN_OUT, QUINT_IN_OUT, SMOOTHERSTEP | `path.PathEasing` (게임 표시: Quad In/Out = EASE_*) |
| `follow.view` | FRONT, BACK, LEFT, RIGHT, BIRDS_EYE | `EntityFollowView` |
| `follow.focalPoint` | FEET, BODY, HEAD | `EntityFollowFocalPoint` |
| `trackedEntity.heading` | BODY_YAW, MOB_YAW, PROJECTILE, DRAGON, MOTION | `HeadingSource` |
| `timing.mode` | REALTIME, FREEZE, FIT | `TimingMode` |
| `look.time` | RECORDED, SUNRISE, NOON, SUNSET, NIGHT, MIDNIGHT, CUSTOM | `TimeOfDayPreset` |
| `look.weather` | RECORDED, CLEAR, RAIN, THUNDER | `WeatherOverride` |

## 10. 좌표계 ✅

마인크래프트 표준과 같습니다 (`LookAtOrientation.orientPose` 줄 85, `OrbitPathGenerator.tangentPose`).

- `yaw`: 0 = 남쪽(+Z), 90 = 서쪽(−X), 180 = 북쪽(−Z), −90 = 동쪽(+X). 바라보는 방향 = (−sin yaw, cos yaw). `yaw = atan2(−dx, dz)`.
- `pitch`: **양수 = 아래**, 음수 = 위. `pitch = −atan2(dy, 수평거리)`.
- 위치: 월드 좌표 (블록 단위 double). `y` 는 카메라 **위치**(발 기준 아님, 카메라 자체 좌표).
- 보간 시 yaw 를 가까운 등가 각도로 이어 붙임(`LookAtOrientation.unwrapNear`) — 이 도구도 수동 경로를 만들 때 같은 처리를 합니다.

## 11. ReplayMod 키프레임과의 관계 ✅(구조) / ⚠️(세부)

- 샷 JSON 은 ReplayMod 의 타임라인 데이터와 **별개**입니다. 샷은 모드 안의 "작업 중 샷(WorkingShot)"이고, **Review & Place(F8) → Place Path** 를 눌러야 ReplayMod 의 **POSITION 경로 키프레임**(`CameraProperties.POSITION` = x,y,z (double), `CameraProperties.ROTATION` = yaw,pitch,roll (float)) 과 필요하면 **TIME 키프레임**(`TimestampProperty` = 리플레이 시간 ms)으로 변환되어 타임라인에 들어갑니다 (`ReplayModCameraTimeline.addPositionKeyframe` 줄 234, `addTimeKeyframe` 줄 253). 샷의 `keyframes` 값이 만들어지는 위치 키프레임 개수입니다.
- ReplayMod 소스: <https://github.com/ReplayMod/ReplayMod> — `com.replaymod.simplepathing.SPTimeline`, `com.replaymod.pathing.properties.CameraProperties`, `TimestampProperty` (모드가 import 하는 클래스. 위치 확인함).
- 같은 시간 구간에 이미 POSITION 키프레임이 있으면 배치가 막힙니다 (`ReplayModCameraTimeline.place` 줄 120: "A camera keyframe already exists at … ms"). 가이드: "샷은 자기 길이만큼 **비어 있는** POSITION 구간이 필요" (CurseForge 가이드 §4).
- `.mcpr` 안의 `timelines.json` 구조는 §16 에 정리했습니다 (복사본에만 씀, 원본은 읽기만).

## 12. 필수/선택 요약표

| 섹션 | 필수 | 선택 |
|---|---|---|
| 루트 | format, version, pathMode, orientation | name, projectKey, manualPath, orbit, targets, follow, trackedEntity, timing, look |
| manualPath | durationMillis, keyframes, easing, points | — |
| point | x, y, z, yaw, pitch, roll | holdMillis, speed |
| orbit | center{x,y,z}, startRadiusX/Z, endRadiusX/Z, startHeight, endHeight, startAngleDegrees, revolutions, clockwise, faceCenter, durationMillis, keyframes, easing | — |
| follow(있다면) | enabled, distance, view, durationMillis, keyframes, roll, startElevationDegrees, endElevationDegrees, focalPoint | smoothingMillis, endDistance, endRoll, maxTurnDegreesPerSecond |
| trackedEntity(있다면) | uuid, name, entityId, height | eyeHeight(entityId≥0 이면 사실상 필수), width, heading, physics |
| targets[i] | x, y, z | — |
| timing | (없으면 REALTIME) | mode, spanMillis |
| look | (없으면 RECORDED) | time, ticks, weather |

## 13. 게임이 실제로 저장한 파일로 확인됨 (confirmed by in-game save) ✅

2026-11-29, 사용자가 RMC 1.1.4 에서 **GUI 로 저장한** Follow 샷을 제공했습니다 (`samples/real/sample_follow.json`, 797 바이트, 대상 = 사용자 플레이어 `sune5`).
이 파일을 코드 해석(§2~§7), 우리 생성기, 우리 검증기, 진짜 `ShotCodec` 과 대조한 결과:

| 항목 | 결과 |
|---|---|
| 우리 검증기 | 통과 (오류 0, 경고 0) |
| 진짜 `ShotCodec.fromJson` | 수락 (`Oracle check`) |
| `ShotCodec` 으로 다시 저장 | **원본과 JSON 값 동일** (게임이 쓴 파일 = `toJson` 결과) |
| 우리 `to_json_text` 로 다시 쓰기 | 바이트 동일 (2칸 들여쓰기, 한글/실수 표기 동일; 게임 파일은 끝 줄바꿈 없음, 우리는 LF 하나 추가) |
| 루트 키 순서 | `format, version, name, projectKey, pathMode, orientation, targets, follow, trackedEntity` = §2 의 `toJson` 순서 ✅ |
| 없는 키 | `manualPath`, `orbit`, `timing`, `look` 없음 = 코드대로 (Follow 샷은 `pathMode=MANUAL` 이지만 경로가 없으면 `manualPath` 를 쓰지 않고, REALTIME/RECORDED 이면 `timing`/`look` 을 쓰지 않음) ✅ |
| `targets` | 빈 배열 `[]` 로 항상 존재 ✅ |
| `follow` 키 순서 | `enabled, distance, view, durationMillis, keyframes, roll, startElevationDegrees, endElevationDegrees, focalPoint, smoothingMillis, maxTurnDegreesPerSecond` ✅ (`endDistance`/`endRoll` 은 변화가 있을 때만) |
| `trackedEntity` 키 순서 | `uuid, name, entityId, eyeHeight, height, width, heading` — **`eyeHeight` 가 `height` 앞** ✅ (`physics` 는 있을 때만 맨 뒤) |
| 실수 값 | float 필드가 double 로 넓혀져 저장됨: `eyeHeight 1.6200000047683716`, `height 1.7999999523162842`, `width 0.6000000238418579` (플레이어 크기 1.62/1.8/0.6 의 float 표현) ✅ |
| 플레이어 대상 | `heading: BODY_YAW`, `physics` 없음, `entityId: 157` (그 리플레이에서의 번호) ✅ |
| `projectKey` | 64자리 소문자 hex 로 실제 존재 ✅ |
| Follow 의 기본값 | 새 Follow 샷 기본값 = 거리 8, `BACK`, 9000ms, keyframes 37, roll 0, 고도 0/0, `BODY`, smoothing 500 ✅ (`EntityFollowSettings.DEFAULT`) |

### 이 대조로 발견해서 고친 불일치 (생성기)
1. **`maxTurnDegreesPerSecond`**: 게임은 새 Follow 샷에 설정 기본값 120 을 넣어 저장합니다 (`ClientConfig.DEFAULT_FOLLOW_MAX_TURN = 120.0`, 실제 파일에서 확인). 우리 생성기는 이 키를 빼서 "제한 없음(0)" 으로 읽히게 만들고 있었습니다 → 기본 120 을 쓰도록 수정. `--base` 가 Follow 샷이면 그 사용자의 값을 따르고(키가 없으면 0), `--max-turn 0` 은 키를 쓰지 않습니다 (`writeFollow`: `hasTurnLimit()` 일 때만 저장).
2. **`trackedEntity` 키 순서**: 직접 입력한 UUID 경로에서 `height` 가 `eyeHeight` 앞에 오던 것을 게임 순서로 수정 (기능 차이는 없고 모양만).
3. **`--base` 가 낡은 선택 키를 끌고 오던 문제**: base 에 `endDistance`/`endRoll`/`maxTurnDegreesPerSecond` 가 있고 새 샷에는 없으면 base 값이 남아 새 `distance` 와 섞이던 것을 제거.
4. **일반 `follow` 의 기본 고도각**: 우리 기본 10° → 게임 기본 0° 로 맞춤 (프리셋은 각자 값을 명시하므로 영향 없음).

### 일치 확인된 것 (수정 불필요)
루트/섹션 필드 집합과 순서, `targets: []`, 선택 섹션 생략 규칙, 엔티티 필드와 float→double 표기, projectKey 형식, 우리 공유 코드 인코더와 Java 인코더 출력의 **바이트 동일**(생성한 RMC1 코드로 확인).
우리 생성기를 `--base samples/real/sample_follow.json` + 게임 기본값(거리 8, BACK, 9초, 37 키프레임, 고도 0)으로 돌리면 이 실제 파일과 **완전히 같은 dict (키 순서 포함)** 가 나옵니다 (회귀 테스트 `tests/test_real_save_and_entities.py`).

### 여전히 우리와 게임이 다를 수 있는 것
- 키프레임 개수 자동값: 우리는 초당 6개(예: 6초 → 36)이고, 게임의 기본은 9초 → 37 입니다. 게임에서 이 필드는 사용자가 따로 입력하는 값이라 정답이 없어 그대로 둡니다 (§12 범위 2~600 만 지키면 됨).
- 생성 샷에는 `projectKey` 를 넣지 않습니다 (다른 리플레이에서도 쓰도록). 게임은 이 경우 `entityId` 를 버리고 UUID 로 다시 찾습니다 (`adoptForCurrentReplay`, §6). 등록부에서 가져온 엔티티의 `entityId` 는 그래서 의미가 없습니다.

## 14. 아직 확인되지 않은 것 (⚠️ unverified)

1. GUI 에서 생성한 **Orbit / Manual Path** 가 목록에 보이고, 미리보기/배치가 되는지 (README 의 Phase 3). Follow 는 2026-11-29 에 Paste Code 로 sune5 를 추적하는 것까지 확인 (§5, §15). 모든 샷의 렌더 품질은 아직. *(게임 GUI 가 저장한 Follow 파일이 우리 코드 해석과 일치한다는 것은 §13)*
2. ~~GUI 저장본과 키 순서/값 일치~~ → Follow 는 §13 으로 확인됨. **Orbit / Manual Path 의 GUI 저장본은 아직 없음.**
3. ~~`follow.view` 의 LEFT/RIGHT 가 엔티티 기준 좌/우 어느 쪽인지~~ → 2026-11-29 게임에서 확인 (§5). enum `LEFT` = 실제 오른쪽, enum `RIGHT` = 실제 왼쪽. 말한 쪽은 생성기의 `--side` 가 변환하고, `--view` 는 enum 이름을 그대로 넣습니다.
4. `orbit.clockwise` 의 지도상 방향 (§4).
5. 수동 경로에서 yaw 가 180° 이상 벌어질 때 ReplayMod 보간이 어느 쪽으로 도는지 (도구는 가까운 쪽으로 정규화함).
6. `Dungeon Heroes` 모드팩의 커스텀 몹(글링)이 `canTrack` 조건을 통과하는지, UUID 로 찾히는지. *(플레이어 sune5 는 Follow 대상으로 잡혀 저장됨이 확인됨)*
7. 모드 1.1.4 외 버전(1.1.2 등)의 스키마 (모든 빌드가 같은 샷 코드를 쓴다고 문서에 적혀 있으나 이 도구는 1.1.4 만 검증).
8. Windows 에서 스크립트 실행 (이 개발은 Linux/Python 3.13 에서 테스트; Windows 경로·한글 처리는 코드로 대응하고 단위 테스트했지만 실제 Windows 실행은 아직).
9. 플레이어 UUID 가 리플레이가 달라도 같은지 (마인크래프트 계정 UUID 이므로 그럴 가능성이 높지만 이 도구에서 직접 확인하지 못함), 몹 UUID 가 리플레이마다 달라지는지(보통 그렇다고 가정).

## 15. Paste Code 와 타임라인 경로 (verified in-game, 2026-11-29) ✅

같은 세션(RMC 1.1.4, 1.21.1 Fabric)에서 확인한 조작입니다. 스키마 필드는 아닙니다.

- 공유 코드를 넣는 **글 상자는 없습니다.** `RMC1:` 코드, 또는 `{` 로 시작하는 JSON 을 클립보드에 복사한 뒤 Shot Library 의 **Paste Code** 를 클릭합니다. (`Paste Code` 가 평문 JSON 도 받는 것은 §8 의 코드 확인과 같습니다.)
- **Name / Shot name** (힌트 "Shot name")은 샷의 `name` 칸입니다. 붙여넣기 대상이 아닙니다.
- 이미 작업 중 샷이 있으면 첫 Paste Code 클릭은 버튼을 **Replace?** 로 바꾸고 교체 안내만 보여 줍니다. 이름은 아직 채워지지 않습니다. **한 번 더 클릭**해야 적용됩니다.
- 성공하면 Name 에 샷 이름이 채워지고 상태는 `Loaded the shot from the clipboard` 입니다. 확인에 쓴 깨끗한 시험 샷 이름은 `sune5 실제오른쪽 고정 6s` 였습니다. 그 다음 Focus & Tracking 의 View 를 확인합니다.
- Shot Library **Delete** 는 저장된 JSON 만 지웁니다. ReplayMod 키프레임 타임라인에 이미 놓은 경로는 지우지 않습니다. 경로는 `C` → **Clear all Keyframes**, 또는 히스토리가 아직 유효하면 `F8` → Undo Placement.
- 깨끗한 시험의 Place Path 는 **Start: Cursor** 입니다. **After Last** 는 이전 경로 뒤에 이어 붙입니다.

## 16. `.mcpr` 안의 `timelines.json` ✅ (2026-11-30 확인)

증거: 사용자의 실제 리플레이 `2026_11_29_01_59_12_1.mcpr` (ReplayMod v1.21-2.6.28, MC 1.21.1, protocol 767) 안에 ReplayMod 가 직접 쓴 `timelines.json` (사용자가 게임에서 Place Path 한 경로, `samples/real/timelines.ingame_place_path.json`) + RMC 1.1.4 `ReplayModCameraTimeline` 역컴파일(`CameraProperties.POSITION/ROTATION`, `TimestampProperty`, 시간 경로는 linear 보간).

- `.mcpr` 은 zip: `metaData.json`, `recording.tmcpr`, `mods.json`, `recording.tmcpr.crc32`, `markers.json`, `timelines.json`.
- `timelines.json` = 타임라인 이름 → 경로 목록. 키 `""` 가 기본(현재) 타임라인이고 경로 2개:
  1. 시간 경로: `{"keyframes":[{"time":0,"properties":{"timestamp":S}}, {"time":D,"properties":{"timestamp":S+D}}], "segments":[0], "interpolators":[{"type":"linear","properties":["timestamp"]}]}`
  2. 카메라 경로: 키프레임마다 `{"time":t,"properties":{"camera:rotation":[yaw,pitch,roll],"camera:position":[x,y,z]}}`, `"segments"`: 0 이 (키프레임 수 − 1) 개, `"interpolators":[{"type":{"type":"catmull-rom-spline","alpha":0.5},"properties":["camera:rotation","camera:position"]}]`
- `time` 은 경로 시간(ms, 0부터), `timestamp` 는 리플레이 시간(ms). 카메라 `y` 는 카메라 위치(초점 y − 1.62).
- 게임 확인: `scripts/replay_path.py` 가 만든 복사본(이 `timelines.json` 만 바뀜, `samples/real/timelines.right6s_verified.json`)을 ReplayMod 가 열었고, 카메라가 sune5 를 0~6초 실제 오른쪽에서 따라감 (2026-11-30). S=0 확인, 그리고 같은 날 S=3000(3초부터 5초, 시간 경로 3000→8000)도 게임 확인.
- 녹화(`recording.tmcpr`): `[int32 BE 시각 ms][int32 BE 길이][패킷]` 반복. 플레이어는 login Login Success(UUID, 이름) → play Spawn Entity(0x01, 같은 UUID) 의 entity id 로 찾고, 위치는 Spawn/Teleport(0x70, 절대)·Move(0x2E/0x2F, 1/4096 상대), 방향은 Set Head Rotation(0x48). 몸통 yaw 는 녹화에 없음.
- 카메라 계획서(`scripts/replay_plan.py`)는 이 저장소의 **자체 형식**(`"format": "replay-cinematic-director.replay-plan"`)이며 ReplayMod/RMC 스키마가 아닙니다. 계획서의 모든 움직임은 위 두 경로(시간 + 카메라)와 같은 키만 가진 키프레임으로 바뀝니다. 새 필드 없음. 2026-11-30 게임 확인: 0초가 아닌 시작, 여러 구간 이어 붙이기(follow → pull_back+상승, pitch ≠ 0 키프레임 포함)가 불러와지고 재생됨. pull_back/crane 은 재생 확인(멀어지면 블록 가려짐), push_in/arc/hold 는 게임 확인 전(실험). 펼친(unwrap) yaw 값(예 −368°)은 게임이 직접 저장한 경로에도 있어 확인된 표현입니다.
