#!/usr/bin/env python3
"""여러 구간 카메라 계획서(plan)를 만들고/검사하고/리플레이 **복사본**에 적용합니다.

⚠️ 계획서 JSON 은 이 도구의 **자체 형식**("format": "replay-cinematic-director.replay-plan")입니다.
   ReplayMod / ReplayModCinematics 파일이 아닙니다. 게임 폴더에 넣지 마세요.

흐름 (추상적인 요청, 예: "이 구간을 할리우드 영화처럼 무빙해줘"):
  1) python replay_plan.py suggest --start-sec 0 --end-sec 6 --request "..."   → 고정 조합 A/B/C 계획서 3개
  2) 사용자에게 한국어 계획을 보여 주고 고르게/고치게 한다.  (확인 전 적용 금지)
  3) python replay_plan.py preview 계획.json --replay 원본.mcpr                 → 읽기 전용 검사
  4) 사용자가 "좋아" 한 뒤에만:
     python replay_plan.py apply 계획.json 원본.mcpr --confirmed --experimental

  python replay_plan.py moves      # 움직임 어휘와 확인 상태

게임 확인 (2026-11-30): follow(오른쪽, 높이 0) — 0초/중간 시작 모두, 여러 구간 이어 붙이기.
pull_back/crane: 재생은 확인, 멀어지면 블록에 가려질 수 있음 → 아직 --experimental. 제안 조합의 최대 거리 기본 10칸(--max-distance).
push_in/arc/hold/높이 ≠ 0: 실험(--experimental). 가려짐은 자동 검사하지 않고 경고만 합니다.
종료코드: 0=성공, 1=실패/계획 오류, 2=지원 안 함/확인·실험 플래그 없음
"""
import argparse
import json
import os
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import mcpr as M  # noqa: E402
from rmc import replay_plan as P  # noqa: E402
from rmc.shotio import ShotIOError, ensure_output, expand, setup_console  # noqa: E402

EXIT_OK, EXIT_FAIL, EXIT_BAD_INPUT = 0, 1, 2


def cmd_moves(args) -> int:
    print("움직임(move) 어휘 — 이 도구가 timelines.json 에 실제로 쓸 수 있는 것만")
    print("(모두 확인된 모양의 camera:position / camera:rotation 키프레임으로만 만듭니다. 카메라는 항상 플레이어를 바라봅니다.)")
    for m in P.MOVES:
        status = {"follow": "✅ 확인(오른쪽, 높이 0; 중간 시작·이어 붙이기 포함)",
                  "pull_back": "🎬 재생 확인, 멀어지면 블록에 가려질 수 있음 (--experimental)",
                  "crane": "🎬 재생 확인, 멀어지면 블록에 가려질 수 있음 (--experimental)"}.get(m, "🧪 실험 (--experimental)")
        print(f"  {m:10s} {P.MOVE_KO[m]:16s} {status}")
        print(f"             {P.MOVE_HELP[m]}")
    print("공통: start_sec, end_sec (초), note(메모). 쪽: right/left/front/back (오른쪽/왼쪽/앞/뒤, 캐릭터 기준).")
    print("생략한 쪽/거리/높이는 앞 구간 끝 값을 이어받습니다. 구간은 빈틈 없이 이어져야 합니다.")
    print("확인됨: 0초가 아닌 시작, 여러 구간 이어 붙이기 (2026-11-30).")
    print("--experimental 필요: follow 외 모든 move, 높이 ≠ 0.")
    print(f"가려짐: 카메라가 멀어질수록(특히 pull_back, {P.OCCLUSION_WARN_DISTANCE:g}칸 초과) 블록에 캐릭터가 가려질 수 있습니다. 자동 검사는 없습니다.")
    print("확인 전(경고만): 왼쪽/앞/뒤 쪽.")
    print("지원 안 함: 다른 엔티티, 구간 중 차원 이동/리스폰, 대각선 고정 각도, 줌(FOV), 화면 흔들기, 컷(순간 이동).")
    return EXIT_OK


def _window(args):
    req = M.parse_request(args.request or "")
    s = args.start_sec if args.start_sec is not None else (req.get("start_ms", None) / 1000 if "start_ms" in req else None)
    e = args.end_sec
    if e is None and "duration_ms" in req and s is not None:
        e = s + req["duration_ms"] / 1000
    if e is None and "end_ms" in req:
        e = req["end_ms"] / 1000
    if s is None or e is None:
        raise M.McprError("구간(몇 초부터 몇 초까지)을 알려 주세요: --start-sec, --end-sec (또는 '0~6초' 같은 요청 문장).")
    return float(s), float(e), req


def cmd_suggest(args) -> int:
    try:
        s, e, req = _window(args)
        side = args.side or req.get("side") or "right"
        combos = P.suggest_combos(s, e, side, args.request or "", max_dist=args.max_distance)
        out_dir = ensure_output(expand(args.output_dir), "plans")
    except (M.McprError, ShotIOError) as ex:
        print(f"실패: {ex}", file=sys.stderr)
        return EXIT_FAIL
    print("추상적인 요청용 고정 조합 3개 (모두 실험 요소 포함 → 적용 시 --experimental)")
    print(f"가장 먼 거리: {args.max_distance:g}칸 (--max-distance 로 바꿈). 멀어질수록 블록에 캐릭터가 가려질 수 있습니다 (자동 검사 없음).")
    print("아래 계획을 사용자에게 보여 주고 고르게(또는 고치게) 하세요. 확인 받기 전에는 apply 하지 마세요.")
    for key, plan in combos:
        path = out_dir / f"{key}.plan.json"
        i = 2
        while path.exists():  # 덮어쓰지 않음
            path = out_dir / f"{key}-{i}.plan.json"
            i += 1
        with open(path, "x", encoding="utf-8") as f:
            f.write(P.dump_plan(plan))
        print()
        nn = P.normalize(plan)
        for line in P.describe_plan(nn):
            print(line)
        for w in P.occlusion_notes(nn):
            print(f"  ⚠️ 가려짐 주의: {w}")
        print(f"  계획서 파일: {path}")
    print()
    print("(계획서는 이 도구의 자체 형식입니다. ReplayMod/RMC 파일이 아니므로 게임 폴더에 넣지 마세요.)")
    return EXIT_OK


def _read_track(replay: Path):
    with zipfile.ZipFile(replay) as z:  # 읽기 전용
        meta = M.read_meta(z)
        if meta.get("protocol") not in M.SUPPORTED_PROTOCOLS:
            raise M.Unsupported(f"protocol {meta.get('protocol')} 녹화는 지원하지 않습니다.")
        track = M.extract_player_track(z.read("recording.tmcpr"))
    return track, meta.get("duration") if isinstance(meta.get("duration"), int) else None


def cmd_preview(args) -> int:
    try:
        plan = P.load_plan(expand(args.plan))
        n = P.normalize(plan)
    except M.Unsupported as ex:
        print(f"지원 안 함: {ex}", file=sys.stderr)
        return EXIT_BAD_INPUT
    except M.McprError as ex:
        print(f"계획서 오류: {ex}", file=sys.stderr)
        return EXIT_FAIL
    for line in P.describe_plan(n):
        print(line)
    reasons = P.experimental_reasons(n)
    if reasons:
        print("🧪 실험 요소 (적용하려면 --experimental):")
        for r in reasons:
            print(f"   - {r}")
    else:
        print("✅ 게임에서 확인된 범위입니다.")
    for w in P.unverified_notes(n):
        print(f"⚠️ {w}")
    for w in P.occlusion_notes(n):
        print(f"⚠️ 가려짐 주의: {w}")
    errs = []
    try:
        P.check_max_distance(n, args.max_distance)
    except M.McprError as ex:
        errs.append(str(ex))
    if args.replay:
        try:
            track, replay_ms = _read_track(expand(args.replay))
            print(f"리플레이: 플레이어 {track.name}, 길이 {replay_ms/1000 if replay_ms else '?'}초 (읽기만 함)")
            _, more, notes = P.preview_with_track(plan, track, replay_ms)
            errs += more
            for x in notes:
                print(f"   {x}")
        except M.McprError as ex:
            errs.append(str(ex))
    else:
        print("(--replay 를 주면 그 리플레이로 구간/경계/속도까지 검사합니다.)")
    if errs:
        print("❌ 문제:")
        for x in errs:
            print(f"   - {x}")
        return EXIT_FAIL
    print("이 계획을 사용자에게 보여 주고 확인을 받은 뒤에만 apply --confirmed 를 실행하세요.")
    return EXIT_OK


def cmd_apply(args) -> int:
    if not args.confirmed:
        print("적용 안 함: 사용자가 이 계획을 보고 확인했을 때만 --confirmed 를 붙여 실행합니다. "
              "먼저 preview 결과(한국어 계획)를 사용자에게 보여 주세요.", file=sys.stderr)
        return EXIT_BAD_INPUT
    plan_path = expand(args.plan)
    try:
        plan = P.load_plan(plan_path)
        out_dir = ensure_output(expand(args.output_dir), "replay_copies")
        hint = Path(plan_path).name.replace(".plan.json", "").replace(".json", "")
        res, n, notes = P.apply_plan(plan, expand(args.replay), out_dir, experimental=args.experimental,
                                     out_name=args.out_name, name_hint=hint, max_dist=args.max_distance)
    except M.Unsupported as ex:
        print(f"지원 안 함: {ex}", file=sys.stderr)
        return EXIT_BAD_INPUT
    except (M.McprError, ShotIOError) as ex:
        print(f"실패: {ex}", file=sys.stderr)
        print("원본 .mcpr 은 건드리지 않았습니다.", file=sys.stderr)
        return EXIT_FAIL
    kfs = res.timeline[""][1]["keyframes"]
    print("완료: 원본은 그대로 두고 복사본에 계획한 카메라 경로를 넣었습니다.")
    print(f"  원본   : {res.source}")
    print(f"           sha256 {res.source_sha256} (작업 전후 같음 = 원본 안 바뀜)")
    print(f"  복사본 : {res.output}")
    print(f"  대상   : {res.player} (녹화한 플레이어)")
    for line in P.describe_plan(n):
        print("  " + line)
    print(f"  키프레임 {len(kfs)}개, 첫 카메라 yaw {kfs[0]['properties']['camera:rotation'][0]:.2f}")
    if res.replaced_existing_path:
        print("  참고: 복사본에 원래 있던 기본 경로는 새 경로로 바뀌었습니다 (원본 파일에는 그대로).")
    for x in notes:
        print(f"  주의: {x}")
    print("  주의: 녹화에는 머리 방향만 있어, 급하게 도는 순간엔 카메라가 크게 흔들릴 수 있습니다.")
    print("  주의: 카메라가 벽/땅 속으로 들어가는지는 검사하지 못합니다.")
    print()
    print("게임에서 확인하는 법")
    print(f"  1. 복사본 '{res.output.name}' 만 .minecraft\\replay_recordings 에 넣으세요. 원본은 덮어쓰지 마세요.")
    print("  2. Replay Viewer 에서 이 복사본을 엽니다.")
    print(f"  3. 키프레임 줄 {n['start_ms']/1000:g}~{n['end_ms']/1000:g}초에 점(키프레임)이 있는지 봅니다. "
          "(시간 경로는 경로 시간 0 → 리플레이 시간 시작점으로 연결됩니다.)")
    print("  4. 재생(경로 미리보기)하며 구간마다 아래를 확인하고, 된 것/안 된 것을 알려 주세요:")
    for s in n["segments"]:
        print(f"     - {P.describe_segment(s, True)}")
    print("  5. 이상하면 복사본만 지우면 됩니다.")
    return EXIT_OK


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("moves", help="움직임 어휘와 확인 상태")
    sp.set_defaults(func=cmd_moves)
    sp = sub.add_parser("suggest", help="추상 요청용 고정 조합 3개를 계획서로 만듦 (적용 안 함)")
    sp.add_argument("--request", help="사용자 요청 문장 (구간/쪽을 읽음)")
    sp.add_argument("--start-sec", type=float)
    sp.add_argument("--end-sec", type=float)
    sp.add_argument("--side", help="주 쪽: right/left/front/back (기본 right)")
    sp.add_argument("--max-distance", type=float, default=P.DEFAULT_MAX_DISTANCE,
                    help=f"물러나기/다가가기의 가장 먼 거리(칸), 기본 {P.DEFAULT_MAX_DISTANCE:g}. 멀수록 블록에 가려지기 쉬움")
    sp.add_argument("--output-dir", default="output", help="기본 ./output → output/plans")
    sp.set_defaults(func=cmd_suggest)
    sp = sub.add_parser("preview", help="계획서 검사 + 한국어 설명 (읽기 전용)")
    sp.add_argument("plan")
    sp.add_argument("--replay", help="원본 .mcpr (읽기만 함)")
    sp.add_argument("--max-distance", type=float, help="이보다 먼 거리가 있으면 오류로 표시")
    sp.set_defaults(func=cmd_preview)
    sp = sub.add_parser("apply", help="확인 받은 계획서를 리플레이 복사본에 적용")
    sp.add_argument("plan")
    sp.add_argument("replay", help="원본 .mcpr (읽기만 함)")
    sp.add_argument("--confirmed", action="store_true", help="사용자가 이 계획을 확인했음 (없으면 적용 안 함)")
    sp.add_argument("--experimental", action="store_true", help="게임 확인 안 된 요소 허용")
    sp.add_argument("--max-distance", type=float, help="이보다 먼 거리가 있으면 적용하지 않음")
    sp.add_argument("--output-dir", default="output", help="기본 ./output → output/replay_copies")
    sp.add_argument("--out-name", help="결과 파일 이름 (.mcpr)")
    sp.set_defaults(func=cmd_apply)
    args = ap.parse_args(argv)
    on = getattr(args, "out_name", None)
    if on and (not on.lower().endswith(".mcpr") or os.sep in on or "/" in on):
        print("--out-name 은 폴더 없이 .mcpr 로 끝나는 파일 이름만.", file=sys.stderr)
        return EXIT_BAD_INPUT
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
