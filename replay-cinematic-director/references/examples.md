# 예제 (모두 `output/` 에 새 파일로 저장되고, 기존 파일은 덮어쓰지 않습니다)

> 아래 좌표 `100.5 64 -200.5` 는 **설명용 가짜 값**입니다. 실제로는 F3 화면에서 확인한 좌표를 쓰세요.
> 생성 결과가 "게임에서 정상 작동"한다는 뜻은 아닙니다 (Phase 3 체크리스트 전).

## 프리셋 목록 / 문장으로 추천
```
python scripts/generate_shot.py list-presets
python scripts/generate_shot.py list-presets --suggest "던전 입구를 5초 동안 천천히 확대"
```

## 1. 글링을 중심으로 8초 동안 반 바퀴 (오빗)
```
python scripts/generate_shot.py orbit --center 100.5 64 -200.5 --radius 6 --height 2 --revolutions 0.5 --duration-sec 8 --name "글링 반바퀴"
```

## 2. 던전 입구를 5초 동안 천천히 확대
```
python scripts/generate_shot.py preset slow_push_in --center 20 70 -40 --duration-sec 5 --name "던전 입구 확대"
```

## 3. 보스 발밑에서 올려다보는 위압적인 샷
```
python scripts/generate_shot.py preset low_angle_hero --center 80 66 -120 --name "보스 로우앵글"
```

## 4. 글링을 따라가는 카메라 / 오른쪽·왼쪽에서 따라가는 카메라
게임에서 글링을 십자선에 맞춰 Follow 샷을 저장한 `sample_follow.json` (또는 4-1 의 등록부)이 있어야 합니다 (`in_game_sample_guide_ko.md`).

말한 쪽과 게임 enum 은 반대입니다 (RMC 1.1.4, 2026-11-29 게임 확인). `--side right` = 실제 오른쪽 = JSON `follow.view` **LEFT**. `--side left` = 실제 왼쪽 = **RIGHT**. `--view RIGHT` 는 변환하지 않으며 캐릭터의 실제 왼쪽입니다.

```
python scripts/generate_shot.py preset character_follow --entity 글링 --duration-sec 8 --name "글링 추적"
python scripts/generate_shot.py preset battle_side --entity 글링 --side right --duration-sec 8 --name "글링 실제오른쪽"
python scripts/generate_shot.py preset battle_side --entity 글링 --side left --duration-sec 8 --name "글링 실제왼쪽"
```
(UUID 를 직접 아는 경우: `--entity-uuid <UUID> --entity-name Zergling`)
`battle_side` 에 `--side` 를 빼면 기본값은 게임 enum `RIGHT`(실제 왼쪽)입니다.

## 4-1. 대상 등록부로 "글링 따라가" (권장)
```
python scripts/entities.py register 글링 sample_follow.json          # 또는 "RMC1:..." 코드, 또는 - (표준입력)
python scripts/entities.py list
python scripts/generate_shot.py follow --entity 글링 --side right --distance 8 --duration-sec 6 --share-code
python scripts/generate_shot.py follow --entity 글링 --view RIGHT --distance 8 --duration-sec 6
python scripts/generate_shot.py preset battle_side --entity 글링 --side left --duration-sec 8
```
- 같은 이름이 있으면 덮어쓰지 않습니다 (`--replace` 로 바꾸면 이전 값은 history 에 남음).
- 플레이어 UUID 는 리플레이가 달라도 같을 가능성이 높지만, 몹은 보통 리플레이마다 다시 등록해야 합니다.
- 실제 샘플로 만든 예제 등록부(`samples/real/entities.example.json`)에 `글링`(= 플레이어 sune5)이 들어 있어 바로 `--entity 글링` 을 쓸 수 있습니다.
- 위 `--side right` 는 `follow.view` = `LEFT` 를 씁니다. 바로 아래 `--view RIGHT` 는 게임 enum 그대로라 **실제 왼쪽**입니다. 둘을 같은 뜻으로 쓰지 마세요.

## 5. 12분 30초 ~ 13분 장면 (30초) 에 쓸 세 가지 샷
```
# (a) 글링 추적 8초  (b) 실제 오른쪽 측면 8초 (enum LEFT)  (c) 전투 전체 와이드 10초 (전투 중앙 좌표)
python scripts/generate_shot.py preset character_follow --entity 글링 --duration-sec 8 --replay-start 12:30 --name "A 추적"
python scripts/generate_shot.py preset battle_side      --entity 글링 --side right --duration-sec 8 --replay-start 12:30 --name "B 실제오른쪽"
python scripts/generate_shot.py preset boss_reveal_wide --center 80 66 -120 --duration-sec 10 --replay-start 12:30 --name "C 와이드"
```
- 시작 시간(12:30)은 JSON 에 저장되지 않습니다. 게임에서 리플레이 시간을 12:30 에 맞추고 샷마다 F8 → Place Path. 깨끗한 시험은 Start: Cursor (After Last 는 이전 경로 뒤에 이어 붙음). Paste Code 는 글 상자가 없고, 기존 샷이 있으면 Replace? 를 한 번 더 눌러야 적용됩니다 (`camera_guide.md` §6).
- 30초 구간 전체를 8초에 압축하고 싶다면 `--fit-span-sec 30` (타임랩스, 약 3.75배속).

## 6. 측면 8초 + 오빗 6초 (대치 장면)
`battle_side` 에 `--side` 가 없으면 게임 enum `RIGHT`(캐릭터의 실제 왼쪽)입니다. 실제 오른쪽이면 `--side right` (enum `LEFT`).
```
python scripts/generate_shot.py preset battle_side --entity 글링 --duration-sec 8 --name "대치 측면"
python scripts/generate_shot.py preset character_intro_orbit --center 100.5 65 -200.5 --radius 8 --revolutions 0.5 --duration-sec 6 --name "대치 오빗"
```

## 7. 수동 경로 (포인트 직접 지정)
```
python scripts/generate_shot.py path --point 0,70,0 --point 15,74,20 --point 30,72,45 --look-at 20 66 25 --duration-sec 7
```
`--point x,y,z,yaw,pitch[,roll]` 로 방향을 직접 줄 수도 있고, 방향을 생략하면 `--look-at` 또는 다음 포인트를 바라보도록 계산합니다.

## 8. 좌표를 모를 때 (템플릿)
```
python scripts/generate_shot.py preset boss_reveal_wide --duration-sec 10     # 좌표 없음 → 샷 대신 요청서(템플릿) 생성, 종료코드 2
# output/templates/boss_reveal_wide.template.json 의 null 을 채우고
python scripts/generate_shot.py from-spec output/templates/boss_reveal_wide.template.json
```

## 9. 여러 샷 일괄
`batch.json`:
```json
{
  "common": { "params": { "center": [100.5, 65, -200.5] } },
  "shots": [
    { "preset": "character_intro_orbit", "params": { "name": "소개", "duration_sec": 6 } },
    { "preset": "boss_reveal_wide",      "params": { "name": "와이드" } },
    { "kind": "path", "params": { "name": "접근", "points": ["80,72,-170", "95,68,-190"], "look_at": [100.5, 65, -200.5], "duration_sec": 5 } }
  ]
}
```
```
python scripts/generate_shot.py from-spec batch.json
```

## 10. 검증 / 분석 / 공유 코드
```
python scripts/validate_shot.py output/generated_shots/*.json
python scripts/inspect_shots.py output/generated_shots/*.json
python scripts/inspect_shots.py --encode output/generated_shots/foo.json      # RMC1: 코드로 변환
python scripts/inspect_shots.py --decode "RMC1:eNq..."                         # 코드를 JSON 으로
```

## 11. 게임 폴더로 안전하게 복사
```
python scripts/backup_shots.py --detect
python scripts/install_shots.py output/generated_shots/*.json --shots-dir "C:\Users\나\AppData\Roaming\.minecraft\config\replaymodcinematics\shots"
python scripts/install_shots.py output/generated_shots/*.json --shots-dir "..." --apply
python scripts/install_shots.py --rollback output/backups/install-manifest-....json     # 문제 있으면 추가한 파일만 치우기
```

## 리플레이(.mcpr) 복사본에 추적 경로 넣기 (원본은 그대로)
```
python scripts/replay_path.py inspect "C:\...\replay_recordings\2026_11_29_01_59_12_1.mcpr"
python scripts/replay_path.py follow "C:\...\2026_11_29_01_59_12_1.mcpr" --request "시작부터 6초간 플레이어를 오른쪽에서 따라가"
python scripts/replay_path.py follow "C:\...\2026_11_29_01_59_12_1.mcpr" --side right --duration-sec 6 --distance 8
```
결과: `output/replay_copies/2026_11_29_01_59_12_1.right6s.mcpr` (게임 확인됨: 녹화한 플레이어, 0초부터, 오른쪽).
왼쪽/앞/뒤·다른 거리는 확인 전, `--start-sec` (0 이외)은 확인됨, 다른 엔티티는 거부.

## 추상적인 요청 → 계획서 → 확인 후 복사본
```
python scripts/replay_plan.py moves
python scripts/replay_plan.py suggest --request "0~6초를 할리우드 영화처럼 무빙해줘"
python scripts/replay_plan.py preview output/plans/A_follow_then_pullback_rise.plan.json --replay "C:\...\원본.mcpr"
# 사용자에게 계획을 보여 주고 "좋아" 를 받은 뒤에만:
python scripts/replay_plan.py apply output/plans/A_follow_then_pullback_rise.plan.json "C:\...\원본.mcpr" --confirmed --experimental
```
구간 요청(3초 시작은 확인됨, 왼쪽은 확인 전): `python scripts/replay_path.py follow "<원본.mcpr>" --request "3~8초 플레이어를 왼쪽에서 바라보며 따라가"`
물러나기 최대 거리 바꾸기(기본 10칸, 멀수록 블록에 가려지기 쉬움): `python scripts/replay_plan.py suggest --request "0~6초 할리우드처럼" --max-distance 12`

