#!/usr/bin/env python3
"""촬영 대상(몹/플레이어) 등록부 관리.

게임에서 대상을 십자선에 맞추고 F7 → New Shot → Follow 로 샷을 만든 뒤
  - Shot Library → Save Current 로 저장한 JSON 파일, 또는
  - Shot Library → Copy Code 로 복사한 RMC1:... 코드
를 이 도구에 주면 그 안의 trackedEntity(UUID/이름/크기/heading 등)를 그대로 꺼내 이름을 붙여 저장합니다.
이후 generate_shot.py 의 --entity 이름 으로 쓸 수 있습니다.

예)
  python entities.py register 글링 sample_follow.json
  python entities.py register 글링 "RMC1:eNq..."            (Windows 에서는 따옴표로 감싸세요)
  python entities.py register 글링 -                        (표준입력에서 읽기: 코드나 JSON 을 붙여넣고 Ctrl+Z, Enter)
  python entities.py list
  python entities.py show 글링 [--json]
  python generate_shot.py follow --entity 글링 --side right --distance 8 --duration-sec 6 --share-code
      # 말한 오른쪽 → follow.view LEFT. 게임 enum 그대로는 --view RIGHT (그건 실제 왼쪽)

같은 이름이 이미 있으면 덮어쓰지 않습니다 (--replace 로 바꿀 수 있고 이전 값은 history 에 남습니다).
종료 코드: 0 성공 / 1 등록 실패(이름 충돌, 잘못된 엔티티 등) / 2 사용법·입력 오류
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rmc import entities as E  # noqa: E402
from rmc.shotio import ShotIOError, expand, setup_console  # noqa: E402


def _reg_path(args):
    return expand(args.registry) if getattr(args, "registry", None) else None


def describe(name, origin, entry, path):
    te = entry["trackedEntity"]
    lines = [f"{name}   [{ '예제(읽기 전용)' if origin == 'example' else '사용자 등록부' }]",
             f"  이름(게임 표시): {te.get('name')}",
             f"  UUID: {te.get('uuid')}",
             f"  entityId: {te.get('entityId')}  (리플레이마다 달라지는 값, 게임이 UUID 로 다시 찾음)",
             f"  크기: height {te.get('height')}, eyeHeight {te.get('eyeHeight')}, width {te.get('width')}",
             f"  heading: {te.get('heading')}" + (f", physics: {te.get('physics')}" if te.get("physics") else ""),
             f"  등록 시각: {entry.get('registeredAt')}   원본 샷 이름: {entry.get('sourceShotName')}"]
    if entry.get("note"):
        lines.append(f"  메모: {entry['note']}")
    if entry.get("history"):
        lines.append(f"  이전 등록 기록: {len(entry['history'])}건 (--json 으로 확인)")
    return "\n".join(lines)


def cmd_register(args) -> int:
    source = sys.stdin.read() if args.source == "-" else args.source
    res = E.register(args.name, source, registry_path=_reg_path(args), replace=args.replace, note=args.note or "")
    te = res.entity
    if res.path is not None and not res.warnings and not res.replaced:
        print(f"등록했습니다: '{res.name}'  (UUID {te.get('uuid')}, 게임 이름 '{te.get('name')}')")
    elif res.replaced:
        print(f"'{res.name}' 을(를) 새 값으로 바꿨습니다 (이전 값은 history 에 보관). UUID {te.get('uuid')}")
    for w in res.warnings:
        print("  주의: " + w)
    print(f"  등록부: {res.path}")
    if res.backup:
        print(f"  수정 전 백업: {res.backup}")
    shown = f'"{res.name}"' if " " in res.name else res.name
    print("  사용: python generate_shot.py follow --entity " + shown + " --side right --distance 8 --duration-sec 6")
    print("        --side right = 말한 오른쪽 = 게임 enum LEFT. 게임 enum 그대로는 --view RIGHT (실제 왼쪽).")
    print("  참고: 플레이어 UUID 는 리플레이가 달라도 유지될 가능성이 높지만, 몹은 보통 리플레이(스폰)마다 다시 등록해야 합니다. (자세히: entities.py show " + res.name + ")")
    return 0


def cmd_list(args) -> int:
    items = E.list_entities(_reg_path(args))
    if args.json:
        print(json.dumps([{"name": n, "origin": o, "entry": e} for o, n, e, _ in items], ensure_ascii=False, indent=2))
        return 0
    if not items:
        print("등록된 엔티티가 없습니다. 게임에서 대상을 Follow 샷으로 저장(또는 Copy Code)한 뒤 `python entities.py register 이름 <파일|RMC1코드>` 로 등록하세요.")
        return 0
    for o, n, e, _ in items:
        te = e["trackedEntity"]
        print(f"- {n}  ({te.get('name')}, UUID {te.get('uuid')})" + ("  [예제]" if o == "example" else ""))
    print("등록부 위치: " + str(_reg_path(args) or E.default_registry_path()))
    return 0


def cmd_show(args) -> int:
    origin, name, entry, path = E.lookup(args.name, _reg_path(args))
    if args.json:
        print(json.dumps({"name": name, "origin": origin, **entry}, ensure_ascii=False, indent=2))
        return 0
    print(describe(name, origin, entry, path))
    print("  파일: " + str(path))
    print("  " + E.PERSISTENCE_NOTE)
    return 0


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="촬영 대상(trackedEntity) 등록부", epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", help="등록부 파일 위치 (기본: user_data/entities.json, 환경변수 RMC_ENTITY_REGISTRY)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("register", help="샷(파일/RMC1 코드/JSON)에서 trackedEntity 를 꺼내 이름으로 등록")
    sp.add_argument("name", help="등록할 이름 (한글 가능, 예: 글링)")
    sp.add_argument("source", help="샷 JSON 파일 경로, RMC1: 코드, JSON 문자열, 또는 - (표준입력)")
    sp.add_argument("--replace", action="store_true", help="같은 이름이 있으면 새 값으로 바꿈 (이전 값은 history 에 보관)")
    sp.add_argument("--note", help="메모 (예: 어느 리플레이의 몹인지)")
    sp = sub.add_parser("list", help="등록된 엔티티 목록")
    sp.add_argument("--json", action="store_true")
    sp = sub.add_parser("show", help="등록된 엔티티 상세")
    sp.add_argument("name")
    sp.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        return {"register": cmd_register, "list": cmd_list, "show": cmd_show}[args.cmd](args)
    except E.EntityNotRegistered as e:
        print(f"오류: {e}")
        return 2
    except ShotIOError as e:
        print(f"오류: {e}")
        return 1 if args.cmd == "register" else 2


if __name__ == "__main__":
    sys.exit(main())
