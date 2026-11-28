"""기존 Shot Library 보호: 백업, 안전 복사(덮어쓰기 금지), 롤백(삭제 대신 '치워두기')."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import schema
from .shotio import (ShotIOError, ensure_output, guard_not_replay, load_shot_file, sha256_file, timestamp,
                     to_json_text, write_new_file)


def require_shots_dir(p: Path, must_exist: bool = True) -> Path:
    guard_not_replay(p)
    if str(p).lower().endswith(".mcpr"):
        raise ShotIOError("샷 폴더로 .mcpr 을 지정할 수 없습니다.")
    if must_exist and not p.is_dir():
        raise ShotIOError(f"샷 폴더가 없습니다: {p}\n  (게임에서 Shot Library 를 열고 'Open Folder' 를 누르면 정확한 위치가 열립니다. 경로: .../config/replaymodcinematics/shots)")
    return p


def detect_candidates() -> List[Path]:
    """흔한 런처 위치에서 config/replaymodcinematics/shots (또는 상위 config) 후보를 찾습니다. 읽기 전용."""
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    roots = [appdata / ".minecraft", home / ".minecraft",
             home / "curseforge" / "minecraft" / "Instances",
             home / "Documents" / "curseforge" / "minecraft" / "Instances",
             appdata / "PrismLauncher" / "instances", appdata / "ATLauncher" / "instances",
             appdata / "gdlauncher_next" / "instances", home / ".local" / "share" / "PrismLauncher" / "instances"]
    found: List[Path] = []
    for r in roots:
        if not r.exists():
            continue
        cands = [r] + ([d for d in r.iterdir() if d.is_dir()] if r.name.lower() in ("instances",) else [])
        for c in cands:
            for sub in (c / "config" / "replaymodcinematics" / "shots", c / ".minecraft" / "config" / "replaymodcinematics" / "shots"):
                if sub.is_dir():
                    found.append(sub)
    return found


def list_shot_files(shots_dir: Path) -> List[Path]:
    return sorted(p for p in shots_dir.glob("*.json") if p.is_file())


def backup_shots(shots_dir: Path, output_root: Path) -> Dict[str, Any]:
    """shots_dir 의 *.json 을 output/backups/shots-<시각>/ 로 복사 (원본은 그대로). 이미 있는 백업 폴더는 건드리지 않음."""
    require_shots_dir(shots_dir)
    bdir = ensure_output(output_root, "backups")
    dest = bdir / f"shots-{timestamp()}"
    n = 1
    while dest.exists():
        n += 1
        dest = bdir / f"shots-{timestamp()}-{n}"
    dest.mkdir(parents=True)
    manifest: Dict[str, Any] = {"created": timestamp(), "source": str(shots_dir), "files": []}
    for f in list_shot_files(shots_dir):
        shutil.copy2(f, dest / f.name)
        manifest["files"].append({"name": f.name, "sha256": sha256_file(f), "bytes": f.stat().st_size})
    (dest / "MANIFEST.json").write_text(to_json_text(manifest), encoding="utf-8", newline="\n")
    manifest["backup_dir"] = str(dest)
    return manifest


def plan_install(files: List[Path], shots_dir: Path) -> List[Dict[str, Any]]:
    """복사 계획: 검증 실패 파일은 거부, 이름 충돌은 새 이름으로 피함 (기존 파일은 절대 덮어쓰지 않음)."""
    plan = []
    taken = {p.name.lower() for p in shots_dir.glob("*")} if shots_dir.is_dir() else set()
    for f in files:
        item: Dict[str, Any] = {"source": str(f), "status": "ok", "target_name": None, "problems": []}
        try:
            guard_not_replay(f)
            if f.suffix.lower() != ".json":
                raise ShotIOError("샷 파일은 .json 이어야 합니다.")
            data, _ = load_shot_file(f)
            rep = schema.validate_shot(data)
            if not rep.ok:
                item["status"] = "rejected"
                item["problems"] = [x.message for x in rep.errors]
            else:
                stem, name = f.stem, f.name
                i = 1
                while name.lower() in taken:
                    i += 1
                    name = f"{stem}-{i}{f.suffix}"
                if name != f.name:
                    item["status"] = "renamed"
                    item["problems"].append(f"'{f.name}' 이(가) 이미 있어 '{name}' 으로 복사합니다 (기존 파일은 그대로).")
                taken.add(name.lower())
                item["target_name"] = name
                item["warnings"] = [x.message for x in rep.warnings]
        except ShotIOError as e:
            item["status"] = "rejected"
            item["problems"] = [str(e)]
        plan.append(item)
    return plan


def apply_install(plan: List[Dict[str, Any]], shots_dir: Path, output_root: Path, create_dir: bool = False) -> Dict[str, Any]:
    if not shots_dir.is_dir():
        if not create_dir:
            raise ShotIOError(f"샷 폴더가 없습니다: {shots_dir}  (게임에서 샷을 한 번 저장하면 만들어집니다. 직접 만들려면 --create-dir)")
        if not shots_dir.parent.parent.is_dir():
            raise ShotIOError(f"상위 폴더({shots_dir.parent.parent})가 없어 샷 폴더를 만들지 않습니다. 경로가 맞는지 확인하세요.")
        shots_dir.mkdir(parents=True, exist_ok=True)
        backup = {"backup_dir": None, "files": [], "note": "샷 폴더가 새로 만들어져 백업할 기존 파일이 없습니다."}
    else:
        backup = backup_shots(shots_dir, output_root)
    copied = []
    for item in plan:
        if item["status"] not in ("ok", "renamed"):
            continue
        src = Path(item["source"])
        target = shots_dir / item["target_name"]
        with open(src, "rb") as s, open(target, "xb") as t:  # 'x' = 이미 있으면 실패 -> 덮어쓰기 불가능
            shutil.copyfileobj(s, t)
        copied.append({"name": target.name, "sha256": sha256_file(target)})
    manifest = {"created": timestamp(), "shots_dir": str(shots_dir), "backup_dir": backup.get("backup_dir"), "copied": copied}
    bdir = ensure_output(output_root, "backups")
    mpath = write_new_file(bdir, f"install-manifest-{timestamp()}", ".json", to_json_text(manifest))
    manifest["manifest_path"] = str(mpath)
    return manifest


def rollback_install(manifest_path: Path, output_root: Path) -> Dict[str, Any]:
    """설치 때 '추가한 파일만' output/backups/rolled-back-<시각>/ 으로 옮겨 치웁니다 (삭제 아님).
    내용이 설치 후 바뀐 파일(해시 불일치)은 건드리지 않습니다."""
    try:
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ShotIOError(f"설치 기록(manifest)을 읽을 수 없습니다: {e}")
    shots_dir = Path(m["shots_dir"])
    dest = ensure_output(output_root, "backups") / f"rolled-back-{timestamp()}"
    dest.mkdir(parents=True, exist_ok=False)
    moved, skipped = [], []
    for c in m.get("copied", []):
        f = shots_dir / c["name"]
        if not f.is_file():
            skipped.append({"name": c["name"], "reason": "이미 없음"})
        elif sha256_file(f) != c["sha256"]:
            skipped.append({"name": c["name"], "reason": "설치 후 내용이 바뀌어 그대로 둠"})
        else:
            shutil.move(str(f), str(dest / f.name))
            moved.append(c["name"])
    return {"moved": moved, "skipped": skipped, "moved_to": str(dest)}


def restore_backup(backup_dir: Path, shots_dir: Path, output_root: Path, allow_overwrite: bool = False) -> Dict[str, Any]:
    """백업 -> 샷 폴더. 기본은 '없는 파일만' 복원하고 충돌은 건너뜀. --allow-overwrite 면 먼저 현재 상태를 다시 백업한 뒤 덮어씀."""
    require_shots_dir(shots_dir)
    if not backup_dir.is_dir():
        raise ShotIOError(f"백업 폴더가 없습니다: {backup_dir}")
    restored, conflicts = [], []
    pre = None
    files = [f for f in sorted(backup_dir.glob("*.json")) if f.name != "MANIFEST.json"]
    if allow_overwrite and any((shots_dir / f.name).exists() for f in files):
        pre = backup_shots(shots_dir, output_root)
    for f in files:
        t = shots_dir / f.name
        if t.exists():
            if sha256_file(t) == sha256_file(f):
                continue
            if not allow_overwrite:
                conflicts.append(f.name)
                continue
            shutil.copy2(f, t)
            restored.append(f.name + " (덮어씀)")
        else:
            with open(f, "rb") as s, open(t, "xb") as d:
                shutil.copyfileobj(s, d)
            restored.append(f.name)
    return {"restored": restored, "conflicts": conflicts, "pre_restore_backup": pre.get("backup_dir") if pre else None}
