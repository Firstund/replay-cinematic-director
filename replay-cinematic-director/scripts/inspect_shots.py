#!/usr/bin/env python3
"""기존 ReplayModCinematics 샷(JSON/공유 코드) 분석. 읽기 전용 - 파일을 바꾸지 않습니다.

  python inspect_shots.py 샷.json
  python inspect_shots.py "C:\\...\\config\\replaymodcinematics\\shots"      # 폴더 전체
  python inspect_shots.py --decode "RMC1:eNq..."        # 공유 코드 -> JSON 출력
  python inspect_shots.py --encode 샷.json              # JSON -> RMC1: 공유 코드
  python inspect_shots.py 샷.json --json                # 기계가 읽는 형태
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import schema  # noqa: E402
from rmc.inspect_lib import describe  # noqa: E402
from rmc.shotio import (ShotIOError, decode_share_code, encode_share_code, expand, load_shot_any, load_shot_file,  # noqa: E402
                        setup_console)


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="샷 분석 (읽기 전용)")
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--decode", metavar="CODE", help="RMC1: 공유 코드를 JSON 으로 풀어 출력")
    ap.add_argument("--encode", metavar="FILE", help="샷 JSON 을 RMC1: 공유 코드로 변환")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.decode:
            print(decode_share_code(a.decode))
            return 0
        if a.encode:
            data, _ = load_shot_file(expand(a.encode))
            print(encode_share_code(data))
            return 0
        if not a.inputs:
            ap.error("분석할 파일/폴더/공유 코드를 지정하세요")
        targets = []
        for item in a.inputs:
            if item.strip().startswith(("RMC1:", "{")):
                targets.append(item)
                continue
            p = expand(item)
            if p.is_dir():
                targets.extend(str(x) for x in sorted(p.glob("*.json")))
            else:
                targets.extend(sorted(glob.glob(str(p))) or [str(p)])
        rc = 0
        results = []
        for t in targets:
            try:
                data, notes = load_shot_any(t)
            except ShotIOError as e:
                print(f"[입력 문제] {t}\n   {e}")
                rc = 2
                continue
            d = describe(data)
            if a.json:
                results.append({"input": t, "kind": d["kind"], "valid": d["valid"], "summary": d["summary"], "report": d["report"].as_dict() if hasattr(d["report"], "as_dict") else None})
                continue
            print("=" * 70)
            print(t if len(t) < 100 else t[:80] + "...")
            for line in d["summary"]:
                print("  " + line)
            rep = d["report"]
            print(f"  구조 검증: {'통과' if rep.ok else '실패'} (오류 {len(rep.errors)}, 경고 {len(rep.warnings)})")
            for f in rep.errors + rep.warnings:
                print(f"    - [{f.level}] {f.path}: {f.message}")
            for f in rep.infos:
                if f.code in ("unknown_fields",):
                    print(f"    - [참고] {f.path}: {f.message}")
            print("  불확실한 점:")
            for u in d["uncertain"]:
                print("    · " + u)
            if not rep.ok:
                rc = max(rc, 1)
        if a.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
        return rc
    except ShotIOError as e:
        print(f"오류: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
