#!/usr/bin/env python3
"""생성한 샷을 게임의 Shot Library 폴더로 '안전하게' 복사합니다.

기본은 미리보기(dry-run)입니다. --apply 를 붙여야 실제로 복사합니다.
  - 복사 전에 shots 폴더를 output/backups/ 에 통째로 백업
  - 이미 있는 파일은 절대 덮어쓰지 않음 (이름이 겹치면 -2, -3 으로 새 이름)
  - 검증에 실패한 파일은 복사하지 않음
  - 복사 기록(manifest)을 남기고, --rollback 으로 '추가한 파일만' 치울 수 있음 (삭제가 아니라 이동)

  python install_shots.py output/generated_shots/*.json --shots-dir "C:\\...\\config\\replaymodcinematics\\shots"
  python install_shots.py output/generated_shots/foo.json --shots-dir ... --apply
  python install_shots.py --rollback output/backups/install-manifest-....json
"""
import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path  # noqa: E402

from rmc.safecopy import apply_install, plan_install, require_shots_dir, rollback_install  # noqa: E402
from rmc.shotio import ShotIOError, expand, looks_like_shot_library, setup_console  # noqa: E402


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="샷 파일 안전 복사 (기본 dry-run)")
    ap.add_argument("files", nargs="*", help="복사할 샷 .json (와일드카드 가능)")
    ap.add_argument("--shots-dir", help="게임의 config/replaymodcinematics/shots")
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--apply", action="store_true", help="실제로 복사 (없으면 미리보기만)")
    ap.add_argument("--create-dir", action="store_true", help="shots 폴더가 없으면 만들기 (config 폴더가 있을 때만)")
    ap.add_argument("--rollback", metavar="MANIFEST", help="설치 기록으로 '추가한 파일만' 치우기 (backups/rolled-back-* 로 이동)")
    a = ap.parse_args(argv)
    out = expand(a.output_dir)
    try:
        if a.rollback:
            r = rollback_install(expand(a.rollback), out)
            print(f"되돌리기: {len(r['moved'])}개를 {r['moved_to']} 로 옮겼습니다 (삭제 아님).")
            for s in r["skipped"]:
                print(f"  건너뜀: {s['name']} - {s['reason']}")
            return 0
        if not a.shots_dir:
            ap.error("--shots-dir 가 필요합니다 (backup_shots.py --detect 로 후보를 찾을 수 있어요)")
        if not a.files:
            ap.error("복사할 파일을 지정하세요")
        shots = expand(a.shots_dir)
        require_shots_dir(shots, must_exist=False)
        if not looks_like_shot_library(shots):
            print("주의: 경로 끝이 .../config/replaymodcinematics/shots 가 아닙니다. 정말 샷 폴더가 맞는지 확인하세요.")
        files = []
        for pat in a.files:
            matches = sorted(glob.glob(os.path.expandvars(os.path.expanduser(pat))))
            files.extend(Path(m) for m in (matches or [pat]))
        plan = plan_install(files, shots)
        for it in plan:
            tag = {"ok": "복사 예정", "renamed": "이름 바꿔 복사 예정", "rejected": "거부"}[it["status"]]
            print(f"[{tag}] {it['source']}" + (f"  →  {it['target_name']}" if it["target_name"] else ""))
            for p in it["problems"]:
                print(f"    - {p}")
            for w in it.get("warnings", []):
                print(f"    ! 경고: {w}")
        todo = [i for i in plan if i["status"] in ("ok", "renamed")]
        if not a.apply:
            print(f"\n미리보기입니다. 아무것도 복사하지 않았습니다. ({len(todo)}개 복사 가능) 실제로 복사하려면 --apply 를 붙이세요.")
            return 0 if todo else 1
        if not todo:
            print("복사할 수 있는 파일이 없습니다.")
            return 1
        m = apply_install(plan, shots, out, create_dir=a.create_dir)
        print(f"\n복사 완료: {len(m['copied'])}개 → {shots}")
        print(f"백업: {m['backup_dir']}")
        print(f"되돌리기 기록: {m['manifest_path']}")
        print("게임에서: F7 → Shot Library 를 열어 목록에 보이는지 확인하세요 (안 보이면 화면을 닫았다 다시 열거나 게임을 재시작).")
        print("※ 게임에서 불러와 배치/미리보기가 정상인지는 아직 확인되지 않았습니다 (README 체크리스트).")
        return 0
    except ShotIOError as e:
        print(f"오류: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
