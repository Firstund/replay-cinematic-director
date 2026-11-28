# 게임에서 샘플 샷 3개 저장하고 JSON 파일 찾기 (Orbit / Follow / Manual Path)

**왜 필요한가요?**
이 도구가 쓰는 JSON 구조는 모드(ReplayModCinematics 1.1.4) jar 의 코드에서 직접 읽어 확인했습니다.
하지만 *게임 화면에서 실제로 저장한 파일*은 아직 못 받아서, "코드에서 읽은 구조 = 게임이 실제로 저장하는 구조"인지 마지막 대조가 안 됐습니다.
또 **Follow(추적) 샷은 몹의 UUID 가 꼭 필요한데**, 글링 같은 몹의 UUID 는 추측할 수 없고 게임에서 저장한 파일에만 들어 있습니다.

아래대로 하면 5~10분이면 됩니다. 컴퓨터를 잘 몰라도 따라 할 수 있게 적었어요.

> 준비: Minecraft 1.21.1 Fabric + ReplayMod + ReplayModCinematics 1.1.4 가 켜져 있는 상태에서, 아무 **리플레이(.mcpr)** 를 엽니다.
> 샘플용이라 아무 장면이나 괜찮지만, **Follow 샘플은 실제로 찍을 글링이 나오는 리플레이의 그 장면**에서 만드는 게 가장 좋습니다.
> `.mcpr` 파일은 열기만 하고 절대 수정/이동하지 마세요. (이 도구도 건드리지 않습니다.)

---

> ✅ 2026-11-29 현재 **Follow 샘플(플레이어 `sune5`)은 이미 받았습니다** (`samples/real/sample_follow.json`). 아직 필요한 것은 **Orbit 샘플, Manual Path 샘플, 그리고 실제 글링(몹)을 대상으로 한 Follow 샘플**입니다.
> 받은 Follow 샘플의 `trackedEntity` 는 `python scripts/entities.py register 글링 <파일 또는 RMC1코드>` 로 등록해 두면 `--entity 글링` 으로 쓸 수 있습니다. (플레이어 UUID 는 리플레이가 달라도 유지될 가능성이 높고, 몹은 리플레이마다 다시 등록해야 합니다.)

## 0. 단축키 (모드 기본값)
- `F7` : Cinematics Editor (메인 메뉴)
- `F8` : Review & Place (미리보기/배치)
- 샷 저장은 `F7` → **Shot Library** → 이름 칸에 이름 입력 → **Save Current**

> 이름은 **영문 소문자/숫자**로 지어 주세요 (예: `sample_orbit`). 게임이 한글 이름은 모두 `shot.json` 이라는 같은 파일 이름으로 저장해서 서로 덮어씁니다.

## 1. Orbit 샘플 만들기
1. 리플레이에서 보고 싶은 곳으로 카메라를 날려서, **십자선(+)이 가운데 대상(블록/몹)을 향하게** 합니다.
2. `F7` → **New Shot** → **Orbit** 선택 → **Continue**.
3. 화면(Review & Place)이 열리면 그대로 둡니다. (바꾸고 싶으면 `F7` → **Procedural Orbit** 에서 반지름/높이/회전수/시간 등을 조절해도 좋아요. 여러 값이 파일에 어떻게 기록되는지 보는 게 목적이라, **반지름 8, 높이 3, 회전수 0.5, 시간 8초, CW/CCW 중 하나** 정도로 바꿔 보면 더 좋습니다.)
4. `F7` → **Shot Library** → 이름 칸에 `sample_orbit` → **Save Current**. ("Saved" 메시지가 뜨면 성공)
5. (선택) 같은 화면에서 **Copy Code** 를 눌러 두면 `RMC1:` 공유 코드가 클립보드에 복사됩니다 → 메모장에 붙여넣어 `sample_orbit_code.txt` 로 저장.

## 2. Follow(추적) 샘플 만들기 ★ 가장 중요
1. 글링(또는 아무 몹/플레이어)이 보이는 장면에서, **십자선을 그 몹에 정확히 맞춥니다.**
2. `F7` → **New Shot** → 맨 위 **Follow** 선택 → **Continue**. (몹을 보고 있지 않으면 "Follow (look at a mob or player first)" 로 회색 표시돼요.)
3. (선택) `F7` → **Focus & Tracking** 에서 방향(View: Right 등), 거리, 각도, Smoothing 을 바꿔 보세요. 파일에 값이 어떻게 기록되는지 대조하기 좋아요. 예: **View Right, 거리 8, 각도 10, Smoothing 500**.
4. `F7` → **Shot Library** → 이름 `sample_follow` → **Save Current**.
   - 이 파일 안에 그 몹의 **UUID / 이름 / entityId** 가 들어갑니다. 우리 도구가 이걸 가져다 씁니다.
5. 같은 리플레이에서 **다른 몹**(예: 보스) 으로도 하나 더 `sample_follow_boss` 로 저장해 주시면 보스 추적 샷도 만들 수 있어요.

## 3. Manual Path 샘플 만들기
1. `F7` → **Manual Path** → **Capture Points In-World** 클릭.
2. 카메라를 날려서 첫 위치에 두고 `F8` 한 번, 다른 위치로 옮겨 `F8` 한 번, 또 옮겨 `F8` 한 번 (**3개 포인트**). 잘못 찍었으면 `Ctrl+F8` 로 마지막 점 삭제.
3. `F7` 을 눌러 편집 화면으로 돌아옵니다. (Duration 은 **6초**, Keyframe Count **24** 정도로 바꿔 보세요.)
4. `F7` → **Shot Library** → 이름 `sample_manual` → **Save Current**.
5. (선택) 두 번째 점을 골라 **Hold(대기)** 500ms, **Speed** 1.5 로 바꾸는 "Apply Timing" 을 한 샷도 `sample_manual_timing` 으로 저장하면 hold/speed 필드까지 확인할 수 있어요.

## 4. JSON 파일 찾기
방법 A (가장 쉬움): `F7` → **Shot Library** → **Open Folder** 버튼을 누르면 파일 탐색기가 `shots` 폴더를 열어 줍니다.
방법 B (직접 찾기): 마인크래프트 게임 폴더 안의 `config\replaymodcinematics\shots\` 입니다.
- 기본 런처: `C:\Users\<사용자이름>\AppData\Roaming\.minecraft\config\replaymodcinematics\shots`
- CurseForge 앱: `C:\Users\<사용자이름>\curseforge\minecraft\Instances\<인스턴스 이름>\config\replaymodcinematics\shots`
- Prism/MultiMC 등: 인스턴스 폴더 → `.minecraft\config\replaymodcinematics\shots`
- 주소창에 `%APPDATA%\.minecraft\config\replaymodcinematics\shots` 를 붙여넣어도 열립니다 (기본 런처일 때).
- 폴더가 없으면 아직 샷을 한 번도 저장하지 않은 거예요. 위 1번을 먼저 하세요.

폴더에 `sample_orbit.json`, `sample_follow.json`, `sample_manual.json` 이 보이면 성공입니다.

## 5. 이 파일들을 어떻게 쓰나요?
**복사해서 보내 주세요 (원본은 그대로 두고 복사본만):**
- `sample_orbit.json`, `sample_follow.json`, `sample_manual.json` (+ 있으면 `sample_follow_boss.json`, `sample_manual_timing.json`)
- Codex 에게는 "이 폴더의 샘플을 분석해 줘" 라고 하고 파일을 작업 폴더에 복사해서 줍니다. 분석 명령:

```
python scripts/inspect_shots.py 샘플폴더
python scripts/validate_shot.py 샘플폴더
```
- 이 도구는 **파일을 읽기만** 합니다. 원본을 고치거나 덮어쓰지 않아요.

**그 다음 우리가 하는 일:**
1. 실제 파일이 `references/verified_schema.md` 의 구조와 같은지 대조 → 다르면 문서/검증기를 고칩니다.
2. Follow 샘플의 몹 정보를 기준(`--base`)으로 삼아 추적/측면 샷을 만듭니다:
   ```
   python scripts/generate_shot.py follow --base sample_follow.json --view RIGHT --distance 8 --duration-sec 8 --name "글링 측면"
   ```

## 6. (선택) 공유 코드로 보내기
파일 대신 **Copy Code** 로 복사한 `RMC1:...` 문자열을 보내 주셔도 됩니다. `python scripts/inspect_shots.py --decode "RMC1:..."` 로 JSON 으로 풀 수 있어요.
