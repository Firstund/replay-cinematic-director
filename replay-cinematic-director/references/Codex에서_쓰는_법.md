# Codex에서 쓰는 법

이 문서는 [replay-cinematic-director](https://github.com/Firstund/replay-cinematic-director) 스킬을 Windows의 Codex에서 쓰는 실제 순서를 정리한 것입니다. 명령어·스키마·검증 세부는 [README](../../README.md)를 보세요.

Follow 좌/우와 Paste Code는 2026-11-29에 게임에서 확인했습니다. Orbit/Manual Path의 화면 동작은 아직 확인 전입니다.

## 1. 한 번만 설치하기

1. **Python 3** 이 있어야 합니다. 명령 프롬프트에서 `python --version` (또는 `py -3 --version`) 이 나오면 됩니다. 없으면 [python.org](https://www.python.org/) 에서 설치하고, 설치 화면에서 *Add python.exe to PATH* 를 체크 두세요.
2. 이 저장소를 받습니다. `Code → Download ZIP` 후 압축을 풀거나, `git clone https://github.com/Firstund/replay-cinematic-director` 을 쓰세요.
3. 안쪽의 **`replay-cinematic-director` 폴더 전체**를 아래 위치로 복사합니다.
   - 모든 프로젝트에서 쓰기: `%USERPROFILE%\.agents\skills\replay-cinematic-director`  
     (예: `C:\Users\나\.agents\skills\replay-cinematic-director`. `.agents`, `skills` 폴더가 없으면 만드세요.)
   - 특정 프로젝트에서만 쓰기: `<프로젝트 폴더>\.agents\skills\replay-cinematic-director`
4. 최종 모양은 `...\skills\replay-cinematic-director\SKILL.md` 가 **바로** 보여야 합니다. 폴더가 한 겹 더 들어가면 Codex가 스킬을 찾지 못 합니다.
5. Codex를 **재시작**합니다. 대화창에 `/skills` 를 치고 `replay-cinematic-director` 가 보이는지 확인하세요. 없으면 경로를 다시 보세요.
6. 한글이 깨지면 명령 프롬프트에서 `set PYTHONUTF8=1` 을 먼저 실행하세요.

설치 위치는 [Codex Skills 문서](https://developers.openai.com/codex/skills)의 사용자 스킬 경로(`$HOME/.agents/skills`, Windows에서는 `%USERPROFILE%\.agents\skills`) 입니다.

## 2. Codex에 요청하기

Codex CLI 또는 IDE 확장의 대화창에 `$replay-cinematic-director` 를 붙여 요청합니다. ChatGPT 데스크톱 앱에서는 `@` 로 스킬을 고를 수도 있습니다. `$` 를 안 붙여도, 샷 요청이면 Codex가 스킬을 고를 수 있습니다. 안 고르면 `$replay-cinematic-director` 를 붙이세요.

예:

```
$replay-cinematic-director 글링을 오른쪽에서 8칸 떨어져 6초 동안 따라가는 샷 만들어줘
```

다른 예:

```
$replay-cinematic-director 글링을 뒤에서 8초 동안 따라가
$replay-cinematic-director 글링을 왼쪽에서 찍어줘
```

Codex는 스킬 스크립트로 JSON과 `RMC1:` 공유 코드를 만듭니다. 좌표나 몹 UUID는 추측하지 않습니다.

### 처음 Follow 샷을 만들 때 (대상 등록)

추적 샷에는 대상의 **UUID** 가 필요합니다. 이 값은 만들 수 없으므로, 게임에서 한 번 Follow 샷을 저장한 뒤 등록합니다.

1. 게임: 대상을 십자선에 맞추고 `F7` → New Shot → Follow 로 샷을 만듭니다.
2. Shot Library → **Copy Code** 로 나온 `RMC1:` 코드(또는 Save Current 로 저장한 JSON)를 Codex에 붙여 넣고, `글링` 처럼 이름을 붙여 등록해 달라고 하세요.
3. 그다음부터는 `글링을 오른쪽에서 따라가` 처럼 이름만으로 요청할 수 있습니다.

스킬 폴더의 `samples/real/entities.example.json` 에는 예제로 `글링` = 플레이어 `sune5` 가 들어 있습니다. **플레이어 UUID는 리플레이가 달라도 같을 가능성이 높습니다.** **몹은 보통 리플레이(스폰)마다 UUID가 달라지므로, 그 리플레이에서 Follow 샷을 다시 저장해 등록**해야 합니다.

## 3. 나온 코드를 게임에 넣기

1. 리플레이 화면에서 `C` 를 누르고 **Clear all Keyframes?** 가 뜨면 Yes. 아래 키프레임 줄의 점이 다 사라져야 합니다. Shot Library의 Delete가 아닙니다. 그 버튼은 저장된 JSON만 지웁니다.
2. Codex가 준 `RMC1:` 줄 전체, 또는 `{` 로 시작하는 JSON 전체를 **클립보드에 복사**합니다. 앞뒤의 따옴표나 ``` 표시는 빼세요.
3. 게임 `F7` → **Shot Library** → **Paste Code** 를 누릅니다. 코드를 붙여 넣는 글 상자는 없습니다. **Name / Shot name** 칸은 샷 이름만 넣는 곳이므로, 코드를 거기에 붙여 넣지 마세요.
4. 이미 작업 중인 샷이 있으면 첫 클릭은 버튼을 **Replace?** 로만 바꿉니다. **한 번 더 눌러야** 적용됩니다.
5. 성공하면 이름이 채워지고, 상태가 `Loaded the shot from the clipboard` 가 됩니다. 그다음 **Focus & Tracking** 의 View 를 확인하세요. 오른쪽 요청이면 View는 **Left**, 왼쪽 요청이면 **Right** 여야 합니다.
6. 리플레이를 원하는 장면으로 맞추고 `F8` → **Start: Cursor** 로 된 것을 확인한 뒤 **Place Path**. **After Last** 는 예전 경로 뒤에 이어 붙습니다. 시작 시각은 JSON에 없습니다.

## 4. 좌우 매핑 (게임에서 확인됨, 뒤집지 말 것)

| 말한 것 | 게임 View / JSON `follow.view` |
|---|---|
| 오른쪽, 실제 오른쪽 | **Left** |
| 왼쪽, 실제 왼쪽 | **Right** |
| 앞 / 뒤 / 위 | Front / Back / Bird's eye |

게임 화면의 View 이름을 그대로 쓰고 싶으면 Codex에 `게임 View Left 그대로` 라고 말하거나, 스크립트에서는 `--view LEFT` 를 쓰세요. `--view RIGHT` 는 enum 그대로라 **실제 왼쪽**입니다.

## 5. 잘 안 될 때

- 잠깐 오른쪽으로 갔다가 **뒤에서만 따라간다**면, 좌우 설정 문제보다는 타임라인에 예전 Follow(Back) 경로가 남아 있거나, Paste Code가 Replace? 에서 끝난 가능성이 큽니다. `C` 로 키프레임을 지운 뒤 다시 붙여넣고 View를 확인하세요.
- Shot Library **Delete** 는 저장된 샷 파일만 지웁니다. 이미 Place Path 한 경로는 `C` → Clear all Keyframes 로 지웁니다.
- 대각선(“오른쪽 뒤 45도”) 추적은 모드가 지원하지 않습니다. 앞/뒤/좌/우/위 중 하나를 고르세요.
- Orbit(회전)·Manual Path(수동 경로)는 JSON은 만들 수 있지만, 게임 화면에서 아직 확인하지 않았습니다.

## 6. 리플레이 파일 복사본에 경로 넣기 (.mcpr)

F7/F8 대신, 리플레이 파일의 **복사본**에 카메라 경로를 미리 넣을 수도 있습니다. 원본은 바뀌지 않습니다.

```
$replay-cinematic-director 이 리플레이에서 시작부터 6초간 플레이어를 오른쪽에서 따라가줘
C:\Users\나\AppData\Roaming\.minecraft\replay_recordings\2026_11_29_01_59_12_1.mcpr
```

Codex가 `output\replay_copies\` 에 새 파일을 만들고 경로를 알려 줍니다. 그 **복사본만** `replay_recordings` 폴더에 넣고 Replay Viewer 에서 여세요. 원본은 덮어쓰지 마세요.
게임에서 확인된 것은 "녹화한 플레이어, 0초부터, 오른쪽" 입니다. 자세한 내용과 지원 안 되는 것: [리플레이에_경로_넣기.md](리플레이에_경로_넣기.md)

### 추상적인 요청 ("할리우드 영화처럼")

```
$replay-cinematic-director 이 리플레이 0~6초를 할리우드 영화처럼 무빙해줘
C:\Users\나\AppData\Roaming\.minecraft\replay_recordings\2026_11_29_01_59_12_1.mcpr
```

Codex는 바로 만들지 않고, 정해진 움직임(따라가기, 다가가기, 물러나기, 높이 바꾸기, 돌아 나오기, 멈춰서 바라보기)으로 만든 **계획 2~3개**를 한국어로 보여 줍니다.
마음에 드는 것을 고르거나("A로 해줘"), 고쳐 달라고 하세요("물러나는 건 10칸까지만"). **"좋아"라고 해야** 복사본을 만듭니다.
게임에서 확인된 것: 오른쪽 따라가기(0초든 중간 시작이든), 여러 구간 이어 붙이기. 물러나기·높이 바꾸기는 재생은 되지만 **멀어지면 블록에 캐릭터가 가려질 수 있어서** 제안은 최대 10칸까지만 합니다. 다가가기·돌아 나오기·멈춰서 바라보기는 아직 **실험**입니다. 하나씩 확인하는 순서: [실험_게임_확인_체크리스트.md](실험_게임_확인_체크리스트.md)

