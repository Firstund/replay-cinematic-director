"""샷 파일 읽기/쓰기, 공유 코드(RMC1:), 안전한 저장(덮어쓰기 금지), 경로 도우미.

핵심 안전 규칙
- .mcpr(리플레이)은 샷 도구에서 거부합니다. 리플레이 복사본에 경로를 넣는 것은 replay_path.py(rmc/mcpr.py) 만 합니다.
- 새 파일은 항상 'x' 모드(이미 있으면 실패)로 만들고, 이름이 겹치면 -2, -3 ... 을 붙입니다.
- 출력은 output/ 아래 generated_shots, backups, validation_reports 만 사용합니다.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import unicodedata
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .schema import (FORMAT, MAX_DECODED_BYTES, MAX_FILE_BYTES, SHARE_PREFIX, Report)

OUTPUT_SUBDIRS = ("generated_shots", "backups", "validation_reports", "templates")
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class ShotIOError(Exception):
    """사용자에게 그대로 보여줄 수 있는 쉬운 오류 메시지."""


def setup_console() -> None:
    """콘솔 인코딩 문제로 한글/기호 때문에 죽지 않게 합니다.
    - 터미널(직접 보는 화면): 그 터미널의 인코딩을 유지하고, 못 찍는 글자만 '?' 로 대체
    - 파이프/파일로 나갈 때(Codex 가 출력을 읽는 경우): UTF-8 로 고정
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


# ------------------------------------------------------------------ 경로 보호
def guard_not_replay(path: Path) -> None:
    if str(path).lower().endswith(".mcpr"):
        raise ShotIOError(f"'{path.name}' 은 ReplayMod 녹화 원본(.mcpr)입니다. 샷 도구는 .mcpr 을 다루지 않습니다. 리플레이 복사본에 경로를 넣으려면 scripts/replay_path.py 를 쓰세요 (원본은 바뀌지 않음).")


def expand(p: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(p)))


def looks_like_shot_library(p: Path) -> bool:
    parts = [x.lower() for x in p.resolve().parts]
    return len(parts) >= 2 and parts[-1] == "shots" and parts[-2] == "replaymodcinematics"


def output_dirs(output_root: Path) -> Dict[str, Path]:
    return {name: output_root / name for name in OUTPUT_SUBDIRS}


def ensure_output(output_root: Path, which: str) -> Path:
    if looks_like_shot_library(output_root) or looks_like_shot_library(output_root / which):
        raise ShotIOError("output 폴더를 게임의 샷 라이브러리(config/replaymodcinematics/shots) 안으로 지정할 수 없습니다. "
                          "게임 폴더에는 install_shots.py 로만 복사하세요.")
    d = output_root / which
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ 읽기
def _reject_constant(name: str):
    raise ValueError(f"JSON 에 허용되지 않는 값 {name}")


def _dup_hook(pairs):
    d: Dict[str, Any] = {}
    dups = []
    for k, v in pairs:
        if k in d:
            dups.append(k)
        d[k] = v
    if dups:
        d.setdefault("__duplicate_keys__", None)
        d["__duplicate_keys__"] = sorted(set(dups))
    return d


def parse_json_text(text: str) -> Tuple[Any, Dict[str, Any]]:
    """JSON 문자열 파싱. (데이터, 메모) 반환. 문법 오류는 ShotIOError."""
    notes: Dict[str, Any] = {}
    if text.startswith("\ufeff"):
        notes["bom"] = True
        text = text[1:]
    if not text.strip():
        raise ShotIOError("파일이 비어 있습니다. (게임: 'Shot data must be a JSON object')")
    try:
        data = json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_dup_hook)
    except json.JSONDecodeError as e:
        raise ShotIOError(f"JSON 문법 오류: {e.msg} ({e.lineno}번째 줄, {e.colno}번째 칸). 쉼표/따옴표/중괄호를 확인하세요.")
    except ValueError as e:
        raise ShotIOError(f"JSON 값 오류: {e}")
    _collect_dups(data, notes)
    return data, notes


def _collect_dups(node: Any, notes: Dict[str, Any]) -> None:
    if isinstance(node, dict):
        if "__duplicate_keys__" in node and node["__duplicate_keys__"] is not None:
            notes.setdefault("duplicate_keys", []).extend(node.pop("__duplicate_keys__"))
        else:
            node.pop("__duplicate_keys__", None)
        for v in node.values():
            _collect_dups(v, notes)
    elif isinstance(node, list):
        for v in node:
            _collect_dups(v, notes)


def read_text_file(path: Path) -> str:
    guard_not_replay(path)
    if not path.exists():
        raise ShotIOError(f"파일을 찾을 수 없습니다: {path}")
    if not path.is_file():
        raise ShotIOError(f"파일이 아닙니다: {path}")
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ShotIOError(f"파일이 너무 큽니다 ({size} bytes). 게임은 1 MiB 넘는 샷 파일을 읽지 않습니다.")
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ShotIOError(f"'{path.name}' 이 UTF-8 이 아닙니다. 메모장에서 '다른 이름으로 저장 → 인코딩 UTF-8' 로 저장하세요.")


def load_shot_file(path: Path) -> Tuple[Any, Dict[str, Any]]:
    data, notes = parse_json_text(read_text_file(path))
    return data, notes


def load_shot_any(source: str) -> Tuple[Any, Dict[str, Any]]:
    """파일 경로, 'RMC1:' 공유 코드, 또는 JSON 문자열 모두 받습니다."""
    s = source.strip()
    if s.startswith(SHARE_PREFIX):
        data, notes = parse_json_text(decode_share_code(s))
        notes["from_share_code"] = True
        return data, notes
    if s.startswith("{"):
        return parse_json_text(s)
    return load_shot_file(expand(source))


# ------------------------------------------------------------------ 공유 코드
def to_json_text(data: Any) -> str:
    """게임(Gson pretty printing)과 같은 모양: 2칸 들여쓰기, 한글 그대로, BOM 없음, 줄바꿈 LF."""
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def encode_share_code(data: Any) -> str:
    """ShotCodec.toShareCode: JSON(UTF-8) -> zlib(Deflater level 9) -> URL-safe base64(패딩 없음) 앞에 'RMC1:'."""
    raw = to_json_text(data).rstrip("\n").encode("utf-8")
    return SHARE_PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")


def decode_share_code(code: str) -> str:
    s = code.strip()
    if not s.startswith(SHARE_PREFIX):
        raise ShotIOError("공유 코드는 'RMC1:' 으로 시작해야 합니다.")
    body = s[len(SHARE_PREFIX):]
    body += "=" * (-len(body) % 4)
    try:
        comp = base64.urlsafe_b64decode(body.encode("ascii"))
    except Exception:
        raise ShotIOError("공유 코드가 손상되었습니다 (base64 해석 실패).")
    try:
        d = zlib.decompressobj()
        raw = d.decompress(comp, MAX_DECODED_BYTES + 1)
    except zlib.error:
        raise ShotIOError("공유 코드가 손상되었습니다 (압축 해제 실패).")
    if len(raw) > MAX_DECODED_BYTES:
        raise ShotIOError("공유 코드가 너무 큽니다 (1 MiB 초과).")
    if not d.eof:
        raise ShotIOError("공유 코드가 중간에 끊겼습니다.")
    return raw.decode("utf-8")


# ------------------------------------------------------------------ 쓰기 (덮어쓰기 금지)
def slugify(name: str, fallback: str = "shot") -> str:
    """파일 이름용 ASCII 슬러그. 한글 이름은 짧은 해시를 붙여 구분합니다 (게임도 비ASCII 파일명 규칙이 ASCII 만 허용)."""
    norm = unicodedata.normalize("NFKD", name)
    ascii_part = re.sub(r"[^a-z0-9]+", "_", norm.encode("ascii", "ignore").decode("ascii").lower()).strip("_")
    if ascii_part and ascii_part == re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"):
        slug = ascii_part
    else:
        h = hashlib.sha1(name.encode("utf-8")).hexdigest()[:6]
        slug = f"{ascii_part}_{h}" if ascii_part else f"{fallback}_{h}"
    slug = slug[:48].strip("_") or fallback
    if slug.lower() in WINDOWS_RESERVED:
        slug = f"{slug}_shot"
    return slug


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def write_new_file(directory: Path, stem: str, suffix: str, content: str, *, newline_lf: bool = True) -> Path:
    """절대 덮어쓰지 않고 새 파일을 만듭니다. 이름이 겹치면 -2, -3 ..."""
    directory.mkdir(parents=True, exist_ok=True)
    for i in range(1, 1000):
        candidate = directory / (f"{stem}{suffix}" if i == 1 else f"{stem}-{i}{suffix}")
        try:
            with open(candidate, "x", encoding="utf-8", newline="\n" if newline_lf else None) as fh:
                fh.write(content)
            return candidate
        except FileExistsError:
            continue
    raise ShotIOError(f"'{stem}{suffix}' 와 겹치지 않는 이름을 만들지 못했습니다 (1000개 시도).")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def report_to_text(report: Report, title: str = "") -> str:
    lines = []
    if title:
        lines.append(title)
    lines.append(f"샷 종류: {report.shot_kind}")
    lines.append("검증 결과: " + ("통과 (JSON 구조 기준)" if report.ok else "실패"))
    lines.append("※ JSON 검증 통과 ≠ 게임에서 정상 작동. 실제 작동은 게임 GUI 에서 확인해야 합니다.")
    for label, items in (("오류", report.errors), ("경고", report.warnings), ("참고", report.infos)):
        if items:
            lines.append(f"\n[{label} {len(items)}]")
            for f in items:
                lines.append(f"  - ({f.code}) {f.path}: {f.message}")
    return "\n".join(lines) + "\n"
