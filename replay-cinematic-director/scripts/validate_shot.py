#!/usr/bin/env python3
"""샷 JSON 검증기. 통과 = '게임이 파일을 거부하지 않을 구조' 일 뿐, 게임 내 정상 작동 보장이 아닙니다.

  python validate_shot.py output/generated_shots/*.json
  python validate_shot.py "RMC1:eNq..."            # 공유 코드도 가능
  python validate_shot.py 샷.json --strict          # 경고도 실패로 취급
종료 코드: 0 통과 / 1 오류 있음 / 2 입력 문제(파일 없음 등)
"""
import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import schema  # noqa: E402
from rmc.shotio import (ShotIOError, ensure_output, expand, load_shot_any, report_to_text, setup_console, slugify,  # noqa: E402
                        timestamp, to_json_text, write_new_file)


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="ReplayModCinematics 샷 검증")
    ap.add_argument("inputs", nargs="+", help="샷 .json 파일/폴더 또는 RMC1: 공유 코드")
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--no-report", action="store_true", help="validation_reports 파일을 만들지 않음")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    targets = []
    for item in a.inputs:
        if item.strip().startswith(("RMC1:", "{")):
            targets.append(item)
            continue
        p = expand(item)
        if p.is_dir():
            targets.extend(str(x) for x in sorted(p.glob("*.json")))
        else:
            matches = sorted(glob.glob(str(p)))
            targets.extend(matches or [str(p)])
    if not targets:
        print("검증할 파일이 없습니다.")
        return 2
    worst = 0
    for t in targets:
        label = t if len(t) < 80 else t[:60] + "..."
        try:
            data, notes = load_shot_any(t)
        except ShotIOError as e:
            print(f"[입력 문제] {label}\n    입력 문제: {e}")
            worst = max(worst, 2)
            continue
        rep = schema.validate_shot(data)
        if notes.get("bom"):
            rep.warn("bom", "(file)", "파일 맨 앞에 BOM 이 있습니다. 게임(Gson)은 읽지만, 메모장 '유니코드' 저장 대신 'UTF-8' 저장을 권장합니다.")
        for k in notes.get("duplicate_keys", []):
            rep.warn("duplicate_key", k, f"같은 키 '{k}' 가 여러 번 나옵니다 (마지막 값이 쓰임).")
        failed = (not rep.ok) or (a.strict and rep.warnings)
        print(("[실패] " if failed else "[통과] ") + label + f"   [{rep.shot_kind}]")
        for f in rep.errors:
            print(f"    오류 ({f.code}) {f.path}: {f.message}")
        for f in rep.warnings:
            print(f"    경고 ({f.code}) {f.path}: {f.message}")
        if not a.no_report:
            rdir = ensure_output(expand(a.output_dir), "validation_reports")
            base = slugify(os.path.splitext(os.path.basename(t))[0] if not t.startswith(("RMC1:", "{")) else "pasted")
            stem = f"{base}_{timestamp()}"
            write_new_file(rdir, stem, ".report.txt", report_to_text(rep, f"검증 리포트 - {label}"))
            write_new_file(rdir, stem, ".report.json", to_json_text(rep.as_dict()))
        if failed:
            worst = max(worst, 1)
    print("\n※ 이 검증은 JSON 구조 기준입니다. 게임 GUI 에서의 실제 작동(불러오기, 대상 지정, 경로 미리보기, 타임라인 배치)은 직접 확인해야 합니다.")
    return worst


if __name__ == "__main__":
    sys.exit(main())
