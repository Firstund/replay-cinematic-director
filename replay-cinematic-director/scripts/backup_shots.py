#!/usr/bin/env python3
"""기존 Shot Library 백업/복원 (원본은 절대 수정하지 않음).

  python backup_shots.py --detect                          # 흔한 위치에서 shots 폴더 후보 찾기 (읽기 전용)
  python backup_shots.py --shots-dir "C:\\...\\config\\replaymodcinematics\\shots"   # output/backups/shots-시각/ 에 복사
  python backup_shots.py --list                            # 만들어 둔 백업 목록
  python backup_shots.py --restore output/backups/shots-... --shots-dir ...      # 없는 파일만 복원 (충돌은 건너뜀)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc.safecopy import backup_shots, detect_candidates, require_shots_dir, restore_backup  # noqa: E402
from rmc.shotio import ShotIOError, expand, setup_console  # noqa: E402


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="Shot Library 백업/복원")
    ap.add_argument("--shots-dir", help="게임의 config/replaymodcinematics/shots 폴더")
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--detect", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--restore", metavar="BACKUP_DIR")
    ap.add_argument("--allow-overwrite", action="store_true", help="복원 시 같은 이름 파일을 덮어씀 (먼저 현재 상태를 자동 백업)")
    a = ap.parse_args(argv)
    out = expand(a.output_dir)
    try:
        if a.detect:
            c = detect_candidates()
            if not c:
                print("자동으로 찾지 못했습니다. 게임에서 F7 → Shot Library → Open Folder 로 위치를 확인하세요.")
            for p in c:
                print(p)
            return 0
        if a.list:
            b = out / "backups"
            items = sorted(b.glob("shots-*")) if b.is_dir() else []
            print("\n".join(str(i) for i in items) if items else "백업이 없습니다.")
            return 0
        if not a.shots_dir:
            ap.error("--shots-dir 가 필요합니다 (또는 --detect / --list)")
        shots = require_shots_dir(expand(a.shots_dir))
        if a.restore:
            r = restore_backup(expand(a.restore), shots, out, a.allow_overwrite)
            print(f"복원: {len(r['restored'])}개, 충돌로 건너뜀: {len(r['conflicts'])}개")
            for n in r["restored"]:
                print("  +", n)
            for n in r["conflicts"]:
                print("  ! 같은 이름이 이미 있어 건너뜀:", n)
            if r["pre_restore_backup"]:
                print("복원 전 상태 백업:", r["pre_restore_backup"])
            return 0
        m = backup_shots(shots, out)
        print(f"백업 완료: {m['backup_dir']}  (파일 {len(m['files'])}개, 원본은 그대로)")
        return 0
    except ShotIOError as e:
        print(f"오류: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
