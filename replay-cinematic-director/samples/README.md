# samples

- `real/sample_follow.json` — **게임(ReplayModCinematics 1.1.4)에서 실제로 저장한 Follow 샷** (2026-11-29, 사용자 본인 플레이어 `sune5` 추적). 회귀 테스트 기준 파일.
- `real/sune5_right_6s.rmc1.txt` — 위 샘플로 생성한 Follow 공유 코드. 샷 이름 `sune5 RIGHT 6s`, `follow.view` = 게임 enum **`RIGHT`**, 거리 8, 대상 sune5. 파일 이름의 right 는 enum 이름입니다. 2026-11-29 게임 확인: 이 enum 은 캐릭터의 **실제 왼쪽(왼손)** 이지, 말한 "오른쪽"이 아닙니다. 말한 오른쪽은 enum `LEFT` 입니다. Paste Code 로 넣는 법은 `references/camera_guide.md` §6.
- `real/entities.example.json` — 위 샘플의 대상을 `글링` 이름으로 등록해 둔 예제 등록부 (읽기 전용 예제. 사용자 등록부는 `user_data/entities.json`).
- `sample_orbit.json`, `sample_follow.json`, `sample_manual.json` — 모드 자신의 인코더(`ShotCodec.toJson`)로 만든 **합성** 샘플 (게임 화면에서 저장한 파일이 아님, 가짜 UUID 포함). `entities.py register` 는 이런 가짜 UUID 를 거부합니다.
- `real/timelines.ingame_place_path.json` — 사용자가 게임에서 Place Path 한 뒤 ReplayMod 가 리플레이(.mcpr) 안에 직접 저장한 `timelines.json` (sune5 실제 오른쪽 8칸, 6초). 스키마 검증 기준.
- `real/timelines.right6s_verified.json` — `scripts/replay_path.py` 가 같은 리플레이 복사본에 넣은 `timelines.json`. 2026-11-30 게임에서 이 복사본을 열어 0~6초 실제 오른쪽 추적을 확인함 (첫 카메라 yaw −98.44).
- `plans/example_follow_then_pullback_rise.plan.json` — 카메라 계획서 예제 (**이 도구의 자체 형식**, ReplayMod/RMC 파일 아님. 게임 폴더에 넣지 말 것). 0~3초 오른쪽 추적 → 3~6초 14칸까지 물러나며 상승. 2026-11-30 게임에서 불러와지고 재생됨(3초 경계 튐 보고 없음), 단 멀어졌을 때 캐릭터가 블록에 가려짐 → 새 제안 기본은 최대 10칸. 이 파일은 그 시험 기록이라 14칸 그대로 둠.
