# samples

- `real/sample_follow.json` — **게임(ReplayModCinematics 1.1.4)에서 실제로 저장한 Follow 샷** (2026-11-29, 사용자 본인 플레이어 `sune5` 추적). 회귀 테스트 기준 파일.
- `real/sune5_right_6s.rmc1.txt` — 위 샘플로 생성한 "sune5 오른쪽(RIGHT) 6초" Follow 샷의 `RMC1:` 공유 코드 (게임 F7 → Shot Library → Paste Code). 진짜 `ShotCodec` 으로 수락/디코드 확인했지만 게임 화면에서의 동작은 미확인.
- `real/entities.example.json` — 위 샘플의 대상을 `글링` 이름으로 등록해 둔 예제 등록부 (읽기 전용 예제. 사용자 등록부는 `user_data/entities.json`).
- `sample_orbit.json`, `sample_follow.json`, `sample_manual.json` — 모드 자신의 인코더(`ShotCodec.toJson`)로 만든 **합성** 샘플 (게임 화면에서 저장한 파일이 아님, 가짜 UUID 포함). `entities.py register` 는 이런 가짜 UUID 를 거부합니다.
