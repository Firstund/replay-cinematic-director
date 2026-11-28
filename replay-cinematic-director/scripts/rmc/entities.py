"""촬영 대상(trackedEntity) 등록부: 게임에서 저장한 Follow 샷에서 엔티티를 꺼내 '글링' 같은 이름으로 저장해 두고,
이후 `--entity 글링` 으로 샷에 채워 넣습니다.

- 엔티티는 게임이 저장한 trackedEntity 의 모든 필드를 그대로 보관합니다 (모르는 필드 포함, UUID 는 만들어내지 않음).
- 이름 비교는 유니코드 정규화(NFC) + 대소문자 무시. 한글 이름 가능.
- 같은 이름이 이미 있으면 덮어쓰지 않고 거절합니다. --replace 를 주면 새 값으로 바꾸되 이전 값은 등록부 안
  history 에 남기고, 수정 전 등록부 전체를 user_data/backups/ 에 복사해 둡니다.
- 등록부 파일이 깨져 있으면 아무것도 쓰지 않고 오류를 냅니다.
- 위치: 환경변수 RMC_ENTITY_REGISTRY, 없으면 <스킬 폴더>/user_data/entities.json.
  읽기 전용 예제 등록부(samples/real/entities.example.json)도 함께 조회합니다 (사용자 등록부가 우선).
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import unicodedata
import uuid as _uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import schema
from .shotio import ShotIOError, expand, load_shot_any, timestamp, to_json_text

REGISTRY_FORMAT = "replay-cinematic-director.entities"
REGISTRY_VERSION = 1
SKILL_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_REGISTRY = SKILL_ROOT / "samples" / "real" / "entities.example.json"
MAX_NAME = 64

PERSISTENCE_NOTE = (
    "참고: 플레이어(예: 본인 계정) UUID 는 리플레이가 달라도 같을 가능성이 높습니다(마인크래프트 계정 UUID, 이 도구에서 직접 검증하지는 못함). "
    "몹은 보통 스폰될 때마다 새 UUID 가 생기므로, 리플레이(또는 몹)가 바뀌면 그 장면에서 Follow 샷을 새로 저장해 다시 등록해야 합니다. "
    "entityId(숫자)는 리플레이마다 달라서 의미가 없고, 게임은 샷에 projectKey 가 없거나 다르면 entityId 를 버리고 UUID 로 다시 찾습니다. "
    "단, 그 엔티티가 불러온 장면에 실제로 존재(로드)해야 찾을 수 있습니다."
)


def default_registry_path() -> Path:
    env = os.environ.get("RMC_ENTITY_REGISTRY")
    return expand(env) if env else SKILL_ROOT / "user_data" / "entities.json"


def norm(name: str) -> str:
    return unicodedata.normalize("NFC", str(name)).strip().casefold()


def clean_name(name: str) -> str:
    n = unicodedata.normalize("NFC", str(name)).strip()
    if not n or any(ord(c) < 32 or ord(c) == 127 for c in n):
        raise ShotIOError("등록 이름은 비어 있거나 제어 문자가 들어 있으면 안 됩니다.")
    if len(n) > MAX_NAME:
        raise ShotIOError(f"등록 이름은 {MAX_NAME}자 이내여야 합니다.")
    return n


def _empty() -> Dict[str, Any]:
    return {"format": REGISTRY_FORMAT, "version": REGISTRY_VERSION, "entities": {}}


def load_registry(path: Path) -> Dict[str, Any]:
    """없으면 빈 등록부, 깨졌으면 ShotIOError (절대 덮어쓰지 않기 위해)."""
    if not path.exists():
        return _empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise ShotIOError(f"등록부 파일을 읽을 수 없습니다 ({path}): {e}. 파일을 직접 확인해 주세요. 이 도구는 깨진 등록부를 덮어쓰지 않습니다.")
    if not isinstance(data, dict) or data.get("format") != REGISTRY_FORMAT or not isinstance(data.get("entities"), dict):
        raise ShotIOError(f"등록부 형식이 올바르지 않습니다 ({path}). 이 도구는 알 수 없는 파일을 덮어쓰지 않습니다.")
    return data


def _find(reg: Dict[str, Any], name: str) -> Optional[str]:
    key = norm(name)
    for k in reg["entities"]:
        if norm(k) == key:
            return k
    return None


def extract_entity(source: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """RMC1 코드 / 샷 JSON 파일 / JSON 문자열 -> (trackedEntity, 출처 정보). 엔티티 필드는 하나도 버리지 않음."""
    data, _notes = load_shot_any(source)
    if not isinstance(data, dict):
        raise ShotIOError("샷 JSON 객체가 아닙니다.")
    ent = data.get("trackedEntity")
    if not isinstance(ent, dict):
        raise ShotIOError("이 샷에는 trackedEntity 가 없습니다. 게임에서 대상(몹/플레이어)을 십자선에 맞추고 "
                          "F7 → New Shot → Follow 로 만든 샷을 저장(Shot Library → Save Current)하거나 Copy Code 한 것을 주세요.")
    rep = schema.validate_shot(data)
    bad = [f for f in rep.errors if f.path.startswith("trackedEntity")]
    if bad:
        raise ShotIOError("trackedEntity 에 오류가 있어 등록하지 않았습니다: " + "; ".join(f.message for f in bad[:3]))
    try:
        u = str(_uuid.UUID(str(ent.get("uuid"))))
    except ValueError:
        raise ShotIOError("trackedEntity.uuid 가 올바른 UUID 가 아닙니다.")
    if u == schema.NIL_UUID or _uuid.UUID(u).int < 1 << 16:
        raise ShotIOError("trackedEntity.uuid 가 전부 0 입니다. 실제 샷에서 가져온 엔티티가 아닌 것 같아 등록하지 않았습니다.")
    meta = {"shotName": data.get("name"), "projectKey": data.get("projectKey")}
    return copy.deepcopy(ent), meta


def _backup(path: Path) -> Optional[Path]:
    if not path.exists():
        return None
    bdir = path.parent / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    dest = bdir / f"{path.stem}-{timestamp()}{path.suffix}"
    n = 2
    while dest.exists():
        dest = bdir / f"{path.stem}-{timestamp()}-{n}{path.suffix}"
        n += 1
    shutil.copy2(path, dest)
    return dest


def _write_atomic(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(to_json_text(data), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


class RegisterResult:
    def __init__(self):
        self.name = ""
        self.entity: Dict[str, Any] = {}
        self.path: Optional[Path] = None
        self.backup: Optional[Path] = None
        self.replaced = False
        self.same_uuid_as: List[str] = []
        self.warnings: List[str] = []


def register(name: str, source: str, registry_path: Optional[Path] = None, replace: bool = False, note: str = "") -> RegisterResult:
    name = clean_name(name)
    path = registry_path or default_registry_path()
    ent, meta = extract_entity(source)
    reg = load_registry(path)
    res = RegisterResult()
    res.name, res.entity, res.path = name, ent, path
    existing = _find(reg, name)
    entry: Dict[str, Any] = {
        "trackedEntity": ent,
        "registeredAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sourceShotName": meta.get("shotName"),
    }
    if meta.get("projectKey"):
        entry["projectKey"] = meta["projectKey"]
    if note:
        entry["note"] = note
    if existing is not None:
        old = reg["entities"][existing]
        if old.get("trackedEntity") == ent:
            res.warnings.append(f"'{existing}' 은 이미 같은 내용으로 등록되어 있습니다. 바꾼 것이 없습니다.")
            return res
        if not replace:
            raise ShotIOError(f"'{existing}' 이름이 이미 등록되어 있습니다 (UUID {old.get('trackedEntity', {}).get('uuid')}). "
                              "덮어쓰지 않았습니다. 바꾸려면 --replace (이전 값은 history 에 남음), 아니면 다른 이름을 쓰세요.")
        hist = list(old.get("history", []))
        prev = {k: v for k, v in old.items() if k != "history"}
        hist.append(prev)
        entry["history"] = hist
        name = existing
        res.name = existing
        res.replaced = True
    for k, v in reg["entities"].items():
        if k != name and v.get("trackedEntity", {}).get("uuid") == ent.get("uuid"):
            res.same_uuid_as.append(k)
    if res.same_uuid_as:
        res.warnings.append("같은 UUID 가 다른 이름으로도 등록되어 있습니다: " + ", ".join(res.same_uuid_as))
    res.backup = _backup(path)
    reg["entities"][name] = entry
    _write_atomic(path, reg)
    return res


def _sources(registry_path: Optional[Path]) -> List[Tuple[str, Path]]:
    out = [("user", registry_path or default_registry_path())]
    if EXAMPLE_REGISTRY.exists() and (registry_path is None or registry_path.resolve() != EXAMPLE_REGISTRY.resolve()):
        out.append(("example", EXAMPLE_REGISTRY))
    return out


def list_entities(registry_path: Optional[Path] = None) -> List[Tuple[str, str, Dict[str, Any], Path]]:
    """[(출처, 이름, entry, 파일)] 사용자 등록부가 같은 이름의 예제를 가립니다."""
    seen = set()
    out = []
    for origin, p in _sources(registry_path):
        reg = load_registry(p)
        for k, v in reg["entities"].items():
            if norm(k) in seen:
                continue
            seen.add(norm(k))
            out.append((origin, k, v, p))
    return out


def lookup(name: str, registry_path: Optional[Path] = None) -> Tuple[str, str, Dict[str, Any], Path]:
    key = norm(name)
    items = list_entities(registry_path)
    for it in items:
        if norm(it[1]) == key:
            return it
    names = ", ".join(i[1] for i in items) or "(없음)"
    raise EntityNotRegistered(name, names)


class EntityNotRegistered(ShotIOError):
    def __init__(self, name: str, names: str):
        super().__init__(f"'{name}' 은(는) 등록된 엔티티가 아닙니다. 등록된 목록: {names}")
        self.name = name


def resolve(name: str, registry_path: Optional[Path] = None) -> Dict[str, Any]:
    """생성기가 쓰는 함수: 이름 -> trackedEntity (깊은 복사)."""
    return copy.deepcopy(lookup(name, registry_path)[2]["trackedEntity"])
