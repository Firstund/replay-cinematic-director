#!/usr/bin/env python3
"""ReplayModCinematics 1.1.4 호환 카메라 샷 JSON 생성기 (표준 라이브러리만 사용).

예)
  python generate_shot.py list-presets
  python generate_shot.py preset character_intro_orbit --center 100.5 64 -200.5 --name "글링 소개"
  python generate_shot.py orbit --center 100 65 -200 --radius 6 --height 2 --revolutions 0.5 --duration-sec 8
  python generate_shot.py follow --entity 글링 --side right --distance 8 --duration-sec 6
      # 말한 '오른쪽' → follow.view LEFT (RMC 1.1.4, 2026-11-29 게임 확인). 등록부 사용 (entities.py)
  python generate_shot.py follow --entity 글링 --view RIGHT --distance 8 --duration-sec 6
      # --view 는 게임 enum 그대로. RIGHT = 캐릭터의 실제 왼쪽(왼손), LEFT = 실제 오른쪽
  python generate_shot.py follow --base 게임에서_저장한_follow샘플.json --side left --distance 8 --duration-sec 8
  python generate_shot.py path --point 0,70,0 --point 20,75,30 --look-at 10,66,15 --duration-sec 6
  python generate_shot.py template orbit            # 빈칸(null)이 있는 요청서 만들기
  python generate_shot.py from-spec 요청서.json     # 채운 요청서로 생성
결과는 output/generated_shots/ 에 새 파일로만 저장됩니다 (덮어쓰기 없음).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import presets as P  # noqa: E402
from rmc import schema  # noqa: E402
from rmc.follow_view import explain_spoken_request  # noqa: E402
from rmc.generate_lib import KINDS, generate, load_spec, make_template  # noqa: E402
from rmc.shotio import ShotIOError, expand, load_shot_file, setup_console  # noqa: E402

EXIT_OK, EXIT_FAIL, EXIT_BAD_INPUT = 0, 1, 2


def add_common(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("공통 옵션")
    g.add_argument("--name", help="샷 이름 (게임 라이브러리에 표시됨, 한글 가능, 64자 이내)")
    g.add_argument("--output-dir", default="output", help="결과 폴더 (기본: ./output). generated_shots/validation_reports 가 만들어집니다")
    g.add_argument("--base", help="게임에서 저장한 실제 샷 JSON. 그 안의 미확인 필드를 보존하고(팔로우는 엔티티도 가져옴) 값만 바꿉니다")
    g.add_argument("--stdout", action="store_true", help="파일을 만들지 않고 JSON 을 화면에 출력")
    g.add_argument("--share-code", action="store_true", help="RMC1: 공유 코드도 출력/저장 (게임 Shot Library → Paste Code 로 붙여넣기)")
    g.add_argument("--duration-sec", type=float, help="촬영 길이(초)")
    g.add_argument("--keyframes", type=int, help="키프레임 개수 (2~600, 기본: 길이에 맞춰 자동)")
    g.add_argument("--easing", help="완급: " + ", ".join(schema.EASINGS))
    g.add_argument("--fit-span-sec", type=float, help="timing=FIT: 녹화본의 몇 초 구간을 이 샷 길이에 맞춰 재생할지 (예: 30초 장면을 8초로 = 타임랩스)")
    g.add_argument("--time-of-day", choices=[x.lower() for x in schema.TIME_PRESETS], help="미리보기/렌더 시간대 (look.time)")
    g.add_argument("--weather", choices=[x.lower() for x in schema.WEATHERS], help="미리보기/렌더 날씨 (look.weather)")
    g.add_argument("--replay-start", help="(안내용) 이 샷을 시작할 리플레이 시간 예: 12:30. JSON 에는 저장되지 않고 사용 안내에만 쓰입니다")
    g.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="고급: 파라미터를 직접 지정 (값은 JSON 또는 문자열). 여러 번 가능")


def add_orbit(p):
    g = p.add_argument_group("오빗 / 접근 계열")
    g.add_argument("--center", nargs=3, type=float, metavar=("X", "Y", "Z"), help="바라볼 중심 좌표 (추측하지 않습니다)")
    g.add_argument("--radius", type=float)
    g.add_argument("--radius-end", type=float)
    g.add_argument("--height", type=float, help="카메라 높이 (중심 y 기준 상대값, 음수=아래에서 올려다봄)")
    g.add_argument("--height-end", type=float)
    g.add_argument("--revolutions", type=float, help="회전 바퀴 수 (반 바퀴=0.5)")
    g.add_argument("--degrees", type=float, help="회전 각도 (도). --revolutions 대신 사용")
    g.add_argument("--clockwise", dest="clockwise", action="store_true", default=None, help="CW(각도 감소 방향). 지도 기준 시계방향과 같은지는 게임에서 확인 필요")
    g.add_argument("--counterclockwise", dest="clockwise", action="store_false")
    g.add_argument("--start-angle", help="시작 각도(도) 또는 east/south/west/north (0=동쪽 +X, 90=남쪽 +Z)")
    g.add_argument("--no-face-center", dest="face_center", action="store_false", default=None, help="중심을 바라보지 않고 진행 방향(접선)을 봄")
    g.add_argument("--distance-start", type=float, help="(접근/후퇴/입구 프리셋) 시작 거리")
    g.add_argument("--bearing", help="(접근/후퇴/입구 프리셋) 카메라가 대상의 어느 쪽에 있을지: 각도 또는 east/south/west/north")
    g.add_argument("--height-start", type=float)


def add_follow(p):
    g = p.add_argument_group("팔로우")
    g.add_argument("--entity", help="등록해 둔 대상 이름 (예: 글링). entities.py register 로 등록한 trackedEntity 를 채워 넣습니다")
    g.add_argument("--entity-registry", help="등록부 파일 위치 (기본: user_data/entities.json 또는 RMC_ENTITY_REGISTRY)")
    g.add_argument("--entity-uuid", help="촬영 대상 UUID (게임에서 확인한 값. 없으면 --base 로 샘플을 주세요)")
    g.add_argument("--entity-name")
    g.add_argument("--entity-height", type=float)
    g.add_argument("--view", help="게임 enum 그대로: FRONT, BACK, LEFT, RIGHT, BIRDS_EYE (대소문자 무시). "
                                 "RIGHT = 캐릭터의 실제 왼쪽, LEFT = 실제 오른쪽. 말한 쪽은 --side. "
                                 "예외: 오른쪽/왼쪽, from-the-right/from-the-left 는 여기서도 캐릭터 기준으로 바뀝니다 "
                                 "(오른쪽 → LEFT, 왼쪽 → RIGHT)")
    g.add_argument("--side", help="캐릭터 기준 쪽. right/RIGHT/오른쪽/from-the-right → 게임 enum LEFT (실제 오른쪽). "
                                  "left/LEFT/왼쪽/from-the-left → 게임 enum RIGHT (실제 왼쪽). "
                                  "게임 enum 을 그대로 넣으려면 --side 없이 --view 를 쓰세요. "
                                  "--view 와 같이 쓰면 둘 다 같은 enum 이어야 합니다")
    g.add_argument("--distance", type=float, help="카메라-대상 거리(블록)")
    g.add_argument("--distance-end", type=float)
    g.add_argument("--elevation", type=float, help="고도각(도, -70~70). 카메라 높이를 직접 못 정하고 각도로 정합니다")
    g.add_argument("--elevation-end", type=float)
    g.add_argument("--camera-height", type=float, help="원하는 카메라 높이(블록) -> asin(높이/거리) 로 고도각 환산")
    g.add_argument("--focal-point", help="FEET, BODY, HEAD")
    g.add_argument("--smoothing-ms", type=int, help="부드러움: 대상 회전을 이 시간만큼 평균 (0~10000)")
    g.add_argument("--roll", type=float)
    g.add_argument("--max-turn", type=float, help="카메라가 대상 둘레를 도는 최대 속도(도/초)")


def add_path(p):
    g = p.add_argument_group("수동 경로")
    g.add_argument("--point", action="append", default=[], help="'x,y,z' 또는 'x,y,z,yaw,pitch[,roll]'. 2개 이상. 여러 번 지정")
    g.add_argument("--look-at", action="append", nargs=3, type=float, metavar=("X", "Y", "Z"), help="바라볼 좌표(최대 3개). 있으면 orientation=FACE_TARGET")
    g.add_argument("--orientation", help="CAPTURED / FACE_TARGET / TANGENT")


def collect_params(args) -> dict:
    d = {}
    mapping = ["name", "duration_sec", "keyframes", "easing", "fit_span_sec", "time_of_day", "weather", "center", "radius",
               "radius_end", "height", "height_end", "revolutions", "degrees", "clockwise", "start_angle", "face_center",
               "distance_start", "bearing", "height_start", "entity", "entity_registry", "entity_uuid", "entity_name", "entity_height", "view", "side", "distance",
               "distance_end", "elevation", "elevation_end", "camera_height", "focal_point", "smoothing_ms", "roll",
               "max_turn", "orientation"]
    for k in mapping:
        v = getattr(args, k, None)
        if v is not None:
            d[k] = v
    if getattr(args, "point", None):
        d["points"] = args.point
    if getattr(args, "look_at", None):
        d["targets"] = args.look_at
    for item in args.set:
        if "=" not in item:
            raise ShotIOError(f"--set 은 KEY=VALUE 형식이어야 합니다: {item!r}")
        k, v = item.split("=", 1)
        try:
            d[k.strip()] = json.loads(v)
        except json.JSONDecodeError:
            d[k.strip()] = v
    if "center" in d:
        d["center"] = list(d["center"])
    return d


def parse_replay_start(s):
    if not s:
        return None
    parts = s.strip().split(":")
    try:
        nums = [int(x) for x in parts]
    except ValueError:
        raise ShotIOError(f"--replay-start 는 MM:SS 또는 H:MM:SS 형식이어야 합니다 (예: 12:30). 현재: {s!r}")
    if len(nums) == 2:
        return f"{nums[0]}분 {nums[1]}초"
    if len(nums) == 3:
        return f"{nums[0]}시간 {nums[1]}분 {nums[2]}초"
    raise ShotIOError(f"--replay-start 형식 오류: {s!r}")


def usage_guide(res, replay_start):
    L = []
    L.append("\n다음 단계:")
    if res.shot_path is not None:
        L.append(f"  1) 안전하게 복사 미리보기:  python install_shots.py \"{res.shot_path}\" --shots-dir <config/replaymodcinematics/shots 경로>")
        L.append("     (--apply 를 붙이기 전에는 아무것도 복사하지 않습니다. 이미 있는 파일은 절대 덮어쓰지 않습니다)")
    L.append("  또는 복사 없이 Paste Code (공유 코드를 넣는 글 상자는 없습니다):")
    L.append("     RMC1: 코드, 또는 { 로 시작하는 JSON 전체를 클립보드에 복사한 뒤 F7 → Shot Library → Paste Code 를 클릭")
    L.append("     Name / Shot name 칸은 샷 이름만 넣는 곳입니다 (힌트 'Shot name'). 코드를 거기에 붙이지 마세요.")
    L.append("     이미 작업 중 샷이 있으면 첫 클릭은 버튼을 Replace? 로만 바꿉니다. 이름은 아직 안 채워집니다. 한 번 더 클릭해야 적용됩니다.")
    L.append("     성공하면 Name 에 샷 이름이 채워지고 상태는 'Loaded the shot from the clipboard' 입니다. 그 다음 Focus & Tracking 의 View 를 확인하세요.")
    L.append("     게임 View RIGHT = 캐릭터의 실제 왼쪽(왼손), View LEFT = 실제 오른쪽 (RMC 1.1.4, 2026-11-29 확인).")
    L.append("  2) 파일로 넣은 경우: 리플레이 열기 → F7 → Shot Library → 목록에서 샷 선택 → Load")
    if replay_start:
        L.append(f"  3) 샷 시작 시간: 리플레이 시간을 {replay_start} 로 맞춘 뒤(타임라인 커서) F8 → Place Path, Start: Cursor. (시작 시간은 JSON 에 저장되지 않습니다)")
    else:
        L.append("  3) 샷은 타임라인 커서에서 시작합니다. 원하는 장면에 맞춘 뒤 F8 → Place Path. 깨끗한 시험은 Start: Cursor (After Last 는 이전 경로 뒤에 이어 붙임)")
    L.append("  4) Shot Library Delete 는 저장된 JSON 만 지웁니다. 타임라인에 놓인 경로는 C → Clear all Keyframes. 배치 직후이고 히스토리가 유효하면 F8 → Undo Placement (Ctrl+Z)")
    return "\n".join(L)


def run_one(kind, params, args, replay_start, parts_label=""):
    res = generate(kind, params, expand(args.output_dir), base_path=args.base, write=not args.stdout, want_share_code=args.share_code)
    label = f"[{kind}]{parts_label}"
    if res.missing:
        print(f"{label} 필수 입력이 비어 있어 샷을 만들지 않았습니다 (좌표/엔티티는 추측하지 않습니다).")
        print(f"  빠진 항목: {', '.join(res.missing)}")
        print(f"  사유: {res.message}")
        if res.template_path:
            print(f"  → 빈칸이 있는 요청서를 만들었습니다: {res.template_path}")
            print("    값을 채운 뒤 실행: python generate_shot.py from-spec \"" + str(res.template_path) + "\"")
        return EXIT_BAD_INPUT
    if res.shot is None:
        print(f"{label} {res.message}")
        return EXIT_BAD_INPUT
    if not res.ok:
        print(f"{label} {res.message}")
        for p in res.report_paths:
            print(f"  리포트: {p}")
        return EXIT_FAIL
    if args.stdout:
        print(json.dumps(res.shot, indent=2, ensure_ascii=False))
    else:
        print(f"{label} 생성 완료: {res.shot_path}")
        for p in res.report_paths:
            print(f"  검증 리포트: {p}")
    if res.report.warnings:
        print("  경고:")
        for f in res.report.warnings:
            print(f"   - ({f.code}) {f.message}")
    print("  ※ 내부 JSON 검증 통과. Follow 좌/우(말한 오른쪽=enum LEFT, 말한 왼쪽=enum RIGHT)와 Paste Code/키프레임 지우기는 2026-11-29 게임에서 확인했습니다. Orbit/Manual 화면 동작은 아직 별도 확인이 필요합니다.")
    if res.share_code:
        print("  공유 코드:\n  " + res.share_code)
    if not args.stdout:
        print(usage_guide(res, replay_start))
    return EXIT_OK


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="ReplayModCinematics 1.1.4 호환 샷 JSON 생성기", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list-presets", help="프리셋 8종 목록")
    sp.add_argument("--suggest", help="한국어 문장에서 어울리는 프리셋 추천")

    sp = sub.add_parser("preset", help="프리셋으로 생성")
    sp.add_argument("preset_id", choices=list(P.PRESETS))
    for f in (add_common, add_orbit, add_follow):
        f(sp)

    for kind, helptext, adders in (("orbit", "오빗 샷", (add_orbit,)), ("follow", "팔로우 샷", (add_follow,)), ("path", "수동 경로 샷", (add_path, add_orbit))):
        sp = sub.add_parser(kind, help=helptext)
        add_common(sp)
        for a in adders:
            a(sp)
        if kind == "path":
            pass

    sp = sub.add_parser("template", help="빈칸(null)이 있는 요청서 생성")
    sp.add_argument("kind", choices=list(KINDS) + list(P.PRESETS))
    sp.add_argument("--output-dir", default="output")

    sp = sub.add_parser("from-spec", help="요청서 JSON 으로 생성 (여러 샷 일괄 가능)")
    sp.add_argument("spec")
    add_common(sp)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "list-presets":
            if args.suggest:
                cands = P.suggest(args.suggest)
                print("추천 프리셋: " + (", ".join(f"{p.id}({p.name_ko})" for p in cands) if cands else "(키워드가 맞는 프리셋 없음 - 직접 orbit/follow/path 를 고르세요)"))
                hint = explain_spoken_request(args.suggest)
                if hint:
                    print("방향: " + hint)
                return EXIT_OK
            for p in P.list_presets():
                print(f"{p.id:32s} {p.name_ko}  [{p.kind}]  필수: {', '.join(p.needs)}")
                print(f"    {p.summary_ko}")
                if p.notes_ko:
                    print(f"    ※ {p.notes_ko}")
            return EXIT_OK
        if args.cmd == "template":
            path = make_template(args.kind, expand(args.output_dir))
            print(f"요청서를 만들었습니다: {path}")
            return EXIT_OK
        replay_start = parse_replay_start(getattr(args, "replay_start", None))
        if args.cmd == "preset":
            return run_one(args.preset_id, collect_params(args), args, replay_start)
        if args.cmd in KINDS:
            return run_one(args.cmd, collect_params(args), args, replay_start)
        if args.cmd == "from-spec":
            items = load_spec(expand(args.spec))
            extra = collect_params(args)
            rc = EXIT_OK
            for i, it in enumerate(items):
                params = dict(it["params"])
                params.update(extra)
                a2 = argparse.Namespace(**vars(args))
                if it.get("base"):
                    a2.base = it["base"]
                r = run_one(it["kind"], params, a2, replay_start, parts_label=f" #{i + 1}" if len(items) > 1 else "")
                rc = max(rc, r)
            return rc
    except ShotIOError as e:
        print(f"오류: {e}")
        return EXIT_BAD_INPUT
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
