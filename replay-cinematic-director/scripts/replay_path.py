#!/usr/bin/env python3
"""리플레이(.mcpr) **복사본**에 플레이어 추적 카메라 경로를 넣습니다. 원본은 절대 바꾸지 않습니다.

예)
  python replay_path.py inspect "C:\\...\\replay_recordings\\2026_11_29_01_59_12_1.mcpr"
  python replay_path.py follow "C:\\...\\2026_11_29_01_59_12_1.mcpr" --request "시작부터 6초간 플레이어를 오른쪽에서 따라가"
  python replay_path.py follow 리플레이.mcpr --side right --duration-sec 6 --distance 8

게임에서 확인된 것 (2026-11-30, ReplayMod 1.21-2.6.28): 녹화한 플레이어를, 0초부터, 실제 오른쪽(--side right)에서.
0초가 아닌 시작(예 "3~8초")도 같은 날 확인 (오른쪽, 3초부터 5초).
그 밖의 쪽(왼쪽/앞/뒤)과 거리 변경은 같은 계산이지만 게임에서 아직 확인 전입니다.
다른 엔티티, 중간 차원 이동은 지원하지 않습니다.

결과: output/replay_copies/<원본이름>.<쪽><초>s.mcpr (새 파일. 이미 있으면 -2, -3 ...)
종료코드: 0=성공, 1=실패, 2=입력 부족/지원 안 함
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import follow_view as FV  # noqa: E402
from rmc import mcpr as M  # noqa: E402
from rmc.shotio import ShotIOError, ensure_output, expand, setup_console  # noqa: E402

EXIT_OK, EXIT_FAIL, EXIT_BAD_INPUT = 0, 1, 2


def _resolve(args):
    req = M.parse_request(args.request or "")
    notes = []
    if req.get("side_conflict"):
        raise M.McprError("요청에 오른쪽과 왼쪽이 같이 있습니다. 한쪽만 고르세요.")
    # 쪽
    side = args.side or req.get("side")
    view = args.view or req.get("view")
    if side is None and view is None:
        raise M.McprError("어느 쪽에서 따라갈지 없습니다. --side right|left 또는 --view BACK|FRONT 를 주세요 "
                          "(요청 문장이면 '오른쪽에서' 같은 말).")
    try:
        enum = FV.resolve_follow_view(view, side)
    except ValueError as e:
        raise M.McprError(str(e))
    if enum == "BIRDS_EYE":
        raise M.Unsupported("BIRDS_EYE(위) 는 이 기능에서 지원하지 않습니다.")
    # 시간
    start_ms = int(round(args.start_sec * 1000)) if args.start_sec is not None else req.get("start_ms", 0)
    duration_ms = int(round(args.duration_sec * 1000)) if args.duration_sec is not None else req.get("duration_ms")
    if duration_ms is None and req.get("end_ms") is not None:
        duration_ms = req["end_ms"] - start_ms
    to_end = args.to_end or (duration_ms is None and req.get("to_end"))
    if duration_ms is None and not to_end:
        raise M.McprError("몇 초 동안 따라갈지 없습니다. --duration-sec N (또는 '6초간'), 끝까지면 --to-end.")
    distance = args.distance if args.distance is not None else req.get("distance", M.DEFAULT_DISTANCE)
    if req:
        notes.append("요청 해석: " + json.dumps(req, ensure_ascii=False))
    return enum, start_ms, duration_ms, bool(to_end), distance, notes


def cmd_follow(args) -> int:
    src = expand(args.replay)
    try:
        enum, start_ms, duration_ms, to_end, distance, notes = _resolve(args)
        if to_end:
            import zipfile
            with zipfile.ZipFile(src) as z:  # 읽기 전용
                total = M.read_meta(z).get("duration")
            if not isinstance(total, int):
                raise M.McprError("리플레이 길이를 알 수 없어 '끝까지'를 계산할 수 없습니다. --duration-sec 를 주세요.")
            duration_ms = total - start_ms
        out_dir = ensure_output(expand(args.output_dir), "replay_copies")
        res = M.make_follow_copy(src, out_dir, view=enum, duration_ms=duration_ms, start_ms=start_ms,
                                 distance=distance, player=args.player, experimental=args.experimental,
                                 out_name=args.out_name)
    except M.Unsupported as e:
        print(f"지원 안 함: {e}", file=sys.stderr)
        return EXIT_BAD_INPUT
    except (M.McprError, ShotIOError) as e:
        print(f"실패: {e}", file=sys.stderr)
        print("원본 .mcpr 은 건드리지 않았습니다.", file=sys.stderr)
        return EXIT_FAIL
    if args.json:
        d = dict(res.__dict__)
        d["source"], d["output"] = str(res.source), str(res.output)
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return EXIT_OK
    side_word = M.SIDE_WORDS[res.view]
    for n in notes:
        print(n)
    print("완료: 원본은 그대로 두고 복사본에 카메라 경로를 넣었습니다.")
    print(f"  원본   : {res.source}")
    print(f"           sha256 {res.source_sha256} (작업 전후 같음 = 원본 안 바뀜)")
    print(f"  복사본 : {res.output}")
    print(f"  대상   : {res.player} (녹화한 플레이어, UUID {res.player_uuid})")
    print(f"  경로   : {side_word}(follow.view {res.view}) {res.distance:g}칸, "
          f"{res.start_ms/1000:g}초부터 {res.duration_ms/1000:g}초간, 키프레임 {res.keyframes}개")
    if res.replay_duration_ms:
        print(f"  리플레이 길이: {res.replay_duration_ms/1000:g}초")
    if res.replaced_existing_path:
        print("  참고: 복사본에 원래 있던 기본 경로는 새 경로로 바뀌었습니다 (원본 파일에는 그대로 남아 있음).")
    for w in res.warnings:
        print(f"  주의: {w}")
    print("  주의: 녹화에는 머리 방향만 있고 게임 Follow 는 몸통 방향을 써서, 급하게 도는 순간엔 게임에서 만든 경로와 조금 다를 수 있습니다.")
    print()
    print("게임에서 확인하는 법")
    print(f"  1. 복사본 '{res.output.name}' 만 .minecraft\\replay_recordings 폴더에 넣으세요. 원본을 덮어쓰지 마세요 (이름이 달라서 따로 보입니다).")
    print("  2. 게임 → Replay Viewer 에서 이 복사본을 엽니다 (원본이 아니라 이름 끝이 다른 것).")
    print(f"  3. 아래 키프레임 줄 {res.start_ms/1000:g}~{(res.start_ms + res.duration_ms)/1000:g}초 구간에 점(키프레임)이 이미 있으면 경로가 들어간 것입니다.")
    print(f"     첫 카메라 키프레임 yaw 는 약 {res.first_yaw:.2f} 입니다 (키프레임을 더블클릭하면 보임).")
    print("  4. 재생(경로 미리보기)해서 카메라가 플레이어의 말한 쪽에서 따라가는지 보세요.")
    print("  5. 이상하면 복사본만 지우면 됩니다. 원본은 처음 그대로입니다.")
    if res.warnings:
        print("  * 위 '주의' 항목은 게임에서 아직 확인 안 된 기능입니다. 결과를 알려 주세요.")
    return EXIT_OK


def cmd_inspect(args) -> int:
    try:
        info = M.inspect_replay(expand(args.replay))
    except Exception as e:  # noqa: BLE001
        print(f"실패: {e}", file=sys.stderr)
        return EXIT_FAIL
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return EXIT_OK
    meta = info["meta"]
    print(f"월드: {meta.get('serverName')}  Minecraft {meta.get('mcversion')} (protocol {meta.get('protocol')})  "
          f"{meta.get('generator')}")
    if isinstance(meta.get("duration"), int):
        print(f"길이: {meta['duration']/1000:g}초")
    print("항목: " + ", ".join(info["entries"]))
    p = info.get("player")
    if p:
        print(f"녹화한 플레이어: {p['name']} (UUID {p['uuid']}, entity {p['entity_ids']}), 위치 기록 {p['position_events']}개, "
              f"차원 {sorted(set(d for _, d in p['dimensions']))}")
    elif info.get("player_error"):
        print("플레이어: " + info["player_error"])
    else:
        print("플레이어: 이 버전(protocol) 녹화는 해석하지 않습니다.")
    t = info.get("timelines")
    if t:
        print(f"저장된 경로(timelines.json): 키 {t['keys']}, 기본 타임라인 키프레임 {t['default_paths']}"
              + (f", 첫 카메라 yaw {t['first_camera_yaw']:.2f}" if "first_camera_yaw" in t else ""))
    else:
        print("저장된 경로(timelines.json): 없음")
    print("(읽기만 했습니다. 아무 파일도 바꾸지 않았습니다.)")
    return EXIT_OK


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("inspect", help="리플레이 요약 (읽기 전용)")
    sp.add_argument("replay")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_inspect)
    sp = sub.add_parser("follow", help="복사본에 플레이어 추적 경로 넣기")
    sp.add_argument("replay", help="원본 .mcpr (읽기만 함)")
    sp.add_argument("--request", help='한국어 요청 문장. 예: "시작부터 6초간 플레이어를 오른쪽에서 따라가"')
    sp.add_argument("--side", help="말한 쪽: right/오른쪽 (→ enum LEFT), left/왼쪽 (→ enum RIGHT)")
    sp.add_argument("--view", help="게임 enum 그대로: BACK/FRONT/LEFT/RIGHT (RIGHT = 실제 왼쪽)")
    sp.add_argument("--duration-sec", type=float, help="몇 초 동안")
    sp.add_argument("--to-end", action="store_true", help="리플레이 끝까지")
    sp.add_argument("--start-sec", type=float, help="시작 초 (0 이외도 게임 확인됨, 2026-11-30)")
    sp.add_argument("--distance", type=float, help=f"거리(블록), 기본 {M.DEFAULT_DISTANCE:g}")
    sp.add_argument("--player", help="따라갈 대상 확인용. 녹화한 플레이어 이름만 허용")
    sp.add_argument("--experimental", action="store_true", help="예전 명령 호환용 (지금 follow 에는 실험 옵션이 없음)")
    sp.add_argument("--output-dir", default="output", help="결과 폴더 (기본 ./output → output/replay_copies)")
    sp.add_argument("--out-name", help="결과 파일 이름 (.mcpr). 기본: <원본>.<쪽><초>s.mcpr")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_follow)
    args = ap.parse_args(argv)
    if getattr(args, "out_name", None) and not args.out_name.lower().endswith(".mcpr"):
        print("--out-name 은 .mcpr 로 끝나야 합니다.", file=sys.stderr)
        return EXIT_BAD_INPUT
    if getattr(args, "out_name", None) and (os.sep in args.out_name or "/" in args.out_name):
        print("--out-name 은 파일 이름만 주세요 (폴더는 --output-dir).", file=sys.stderr)
        return EXIT_BAD_INPUT
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
