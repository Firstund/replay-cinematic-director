"""생성 파이프라인: 입력 -> (템플릿 | 샷 dict) -> 검증 -> 파일 저장(덮어쓰기 금지) + 검증 리포트."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import builders as B
from . import entities as E
from . import presets as P
from . import schema
from .follow_view import TEMPLATE_DIRECTION_NOTE
from .shotio import (ShotIOError, encode_share_code, ensure_output, load_shot_file, report_to_text, slugify,
                     timestamp, to_json_text, write_new_file, expand, guard_not_replay)

KINDS = ("orbit", "follow", "path")

# 종류별 '사용자가 꼭 줘야 하는 입력' (템플릿에 null 로 표시)
KIND_NEEDS: Dict[str, Dict[str, Any]] = {
    "orbit": {"center": [None, None, None], "radius": None, "height": None, "revolutions": None, "duration_sec": None},
    "follow": {"entity": None, "entity_uuid": None, "entity_name": None, "distance": None, "duration_sec": None},
    "path": {"points": [None, None], "duration_sec": None},
}
KIND_OPTIONAL = {
    "orbit": {"radius_end": None, "height_end": None, "clockwise": False, "start_angle": 0, "easing": "SINE_IN_OUT", "face_center": True, "keyframes": None},
    "follow": {"entity_height": 1.0, "view": "BACK", "side": None, "elevation": 0, "smoothing_ms": 500, "focal_point": "BODY", "distance_end": None, "keyframes": None},
    "path": {"look_at": None, "easing": "SINE_IN_OUT", "orientation": "CAPTURED", "keyframes": None},
}
COMMON_OPTIONAL = {"name": None, "fit_span_sec": None, "time_of_day": None, "weather": None}

TEMPLATE_NOTE = ("이 파일은 '샷 JSON'이 아니라 '생성 요청서'입니다. null 로 비어 있는 값(좌표, 엔티티 등)을 실제 값으로 채운 뒤 "
                 "`python generate_shot.py from-spec 이파일.json` 으로 실행하세요. 좌표/UUID 는 추측하지 말고 게임에서 확인한 값을 쓰세요 "
                 "(F3 화면의 XYZ, 또는 게임에서 저장한 샘플 JSON).")


class GenerationResult:
    def __init__(self):
        self.shot: Optional[Dict[str, Any]] = None
        self.shot_path: Optional[Path] = None
        self.report: Optional[schema.Report] = None
        self.report_paths: List[Path] = []
        self.template_path: Optional[Path] = None
        self.missing: List[str] = []
        self.message: str = ""
        self.share_code: Optional[str] = None
        self.ok = False


def make_template(kind_or_preset: str, output_root: Path, known: Optional[Dict[str, Any]] = None, missing: Optional[List[str]] = None) -> Path:
    """없는 입력이 빈 칸(null)으로 표시된 요청서를 output/templates 에 만듭니다."""
    tdir = ensure_output(output_root, "templates")
    params: Dict[str, Any] = {}
    if kind_or_preset in P.PRESETS:
        pr = P.PRESETS[kind_or_preset]
        spec: Dict[str, Any] = {"_설명": TEMPLATE_NOTE, "preset": kind_or_preset, "_프리셋": f"{pr.name_ko} - {pr.summary_ko}"}
        if pr.notes_ko:
            spec["_주의"] = pr.notes_ko
        if "center" in pr.needs:
            params["center"] = [None, None, None]
        if "entity" in pr.needs:
            params["entity"] = None
            params["entity_uuid"] = None
            params["entity_name"] = None
        params.update(pr.defaults)
        params["name"] = None
        if pr.kind == "follow":
            params.setdefault("side", None)
    elif kind_or_preset in KINDS:
        spec = {"_설명": TEMPLATE_NOTE, "kind": kind_or_preset}
        params.update(KIND_NEEDS[kind_or_preset])
        params.update(KIND_OPTIONAL[kind_or_preset])
        params.update(COMMON_OPTIONAL)
    else:
        raise ShotIOError(f"템플릿 종류를 알 수 없습니다: {kind_or_preset} (가능: {', '.join(KINDS + tuple(P.PRESETS))})")
    for k, v in (known or {}).items():
        if v is not None:
            params[k] = v
    is_follow = kind_or_preset == "follow" or (kind_or_preset in P.PRESETS and P.PRESETS[kind_or_preset].kind == "follow")
    if is_follow:
        spec["_follow_방향"] = TEMPLATE_DIRECTION_NOTE
    spec["params"] = params
    spec["base"] = None
    if missing:
        spec["_비어있는_필수값"] = missing
    return write_new_file(tdir, f"{kind_or_preset}.template", ".json", to_json_text(spec))


def resolve_entity_param(kind_or_preset: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """params['entity'](등록 이름)를 등록부에서 찾아 params['_entity'] 에 trackedEntity 로 채웁니다. 없으면 만들어내지 않고 MissingInput."""
    name = params.get("entity")
    if name is None or name == "":
        return params
    is_follow = kind_or_preset == "follow" or (kind_or_preset in P.PRESETS and P.PRESETS[kind_or_preset].kind == "follow")
    if not is_follow:
        raise B.BadInput("--entity 는 follow 계열 샷(follow, character_follow, battle_side)에서만 쓸 수 있습니다.")
    out = dict(params)
    try:
        out["_entity"] = E.resolve(str(name), Path(params["entity_registry"]) if params.get("entity_registry") else None)
    except E.EntityNotRegistered as e:
        raise B.MissingInput(["entity"], f"{e} → 게임에서 그 대상을 Follow 샷으로 저장(또는 Copy Code)한 뒤 "
                                         f"`python entities.py register {name} <파일|RMC1코드>` 로 등록하세요. UUID 는 추측하지 않습니다.")
    except ShotIOError as e:
        raise B.BadInput(str(e))
    return out


def build_shot(kind_or_preset: str, params: Dict[str, Any], base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    params = resolve_entity_param(kind_or_preset, params)
    linked = not (params.get("entity_uuid") or params.get("_entity"))
    if kind_or_preset in P.PRESETS:
        shot = P.build_preset(kind_or_preset, params, base)
        keep_link = P.PRESETS[kind_or_preset].kind == "follow" and linked
    elif kind_or_preset == "orbit":
        shot, keep_link = B.build_orbit(params), False
    elif kind_or_preset == "follow":
        shot, keep_link = B.build_follow(params, base), linked
    elif kind_or_preset == "path":
        shot, keep_link = B.build_manual(params), False
    else:
        raise B.BadInput(f"알 수 없는 종류 '{kind_or_preset}'. 가능: {', '.join(KINDS + tuple(P.PRESETS))}")
    if base is not None:
        shot = B.finish(B.merge_base(shot, base, keep_replay_link=keep_link), {})
    return shot


def generate(kind_or_preset: str, params: Dict[str, Any], output_root: Path, base_path: Optional[str] = None,
             write: bool = True, want_share_code: bool = False) -> GenerationResult:
    res = GenerationResult()
    base: Optional[Dict[str, Any]] = None
    try:
        if base_path:
            bp = expand(base_path)
            guard_not_replay(bp)
            base, _ = load_shot_file(bp)
            if not isinstance(base, dict):
                raise ShotIOError("--base 파일이 샷 JSON 객체가 아닙니다.")
            brep = schema.validate_shot(base)
            if not brep.ok:
                raise ShotIOError("--base 샷에 오류가 있어 기준으로 쓸 수 없습니다: " + "; ".join(f.message for f in brep.errors[:3]))
        shot = build_shot(kind_or_preset, params, base)
    except B.MissingInput as e:
        res.missing = e.fields
        res.message = str(e)
        if write:
            res.template_path = make_template(kind_or_preset, output_root, known=params, missing=e.fields)
        return res
    except (B.BadInput, ShotIOError) as e:
        res.message = f"입력 오류: {e}"
        return res

    res.shot = shot
    res.report = schema.validate_shot(shot)
    stem = f"{slugify(shot.get('name') or kind_or_preset)}_{timestamp()}"
    if write:
        rdir = ensure_output(output_root, "validation_reports")
        title = f"검증 리포트 - {shot.get('name')}"
        res.report_paths.append(write_new_file(rdir, stem, ".report.txt", report_to_text(res.report, title)))
        res.report_paths.append(write_new_file(rdir, stem, ".report.json", to_json_text(res.report.as_dict())))
    if not res.report.ok:
        res.message = "생성한 샷이 내부 검증에 실패해 저장하지 않았습니다: " + "; ".join(f.message for f in res.report.errors[:3])
        return res
    if write:
        gdir = ensure_output(output_root, "generated_shots")
        res.shot_path = write_new_file(gdir, stem, ".json", to_json_text(shot))
    if want_share_code:
        res.share_code = encode_share_code(shot)
        if write and res.shot_path is not None:
            write_new_file(res.shot_path.parent, res.shot_path.stem, ".rmc1.txt", res.share_code + "\n")
    res.ok = True
    return res


def load_spec(path: Path) -> List[Dict[str, Any]]:
    """요청서 파일 -> 요청 목록. {"shots":[...], "common":{...}} 형태로 여러 샷 일괄 생성도 지원."""
    guard_not_replay(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ShotIOError(f"요청서 파일을 찾을 수 없습니다: {path}")
    except json.JSONDecodeError as e:
        raise ShotIOError(f"요청서 JSON 문법 오류: {e.msg} ({e.lineno}번째 줄)")
    if not isinstance(data, dict):
        raise ShotIOError("요청서는 JSON 객체여야 합니다.")
    items = data["shots"] if isinstance(data.get("shots"), list) else [data]
    common = data.get("common", {}) if isinstance(data.get("common"), dict) else {}
    out = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise ShotIOError(f"shots[{i}] 가 객체가 아닙니다.")
        kind = it.get("preset") or it.get("kind")
        if not kind:
            raise ShotIOError(f"shots[{i}] 에 'preset' 또는 'kind' 가 없습니다.")
        params = dict(common.get("params", {}))
        params.update(it.get("params", {}) or {})
        params = {k: v for k, v in params.items() if v is not None and not (isinstance(v, list) and all(x is None for x in v))}
        out.append({"kind": kind, "params": params, "base": it.get("base", common.get("base"))})
    return out
