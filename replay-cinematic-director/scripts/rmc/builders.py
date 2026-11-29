"""Orbit / Follow / Manual Path 샷 dict 생성기.

원칙
- 좌표, 엔티티 UUID 는 절대 추측하지 않습니다. 없으면 MissingInput 을 던지고, 호출 쪽이 템플릿을 만듭니다.
- 필드 이름/구조는 schema.py (ShotCodec 확인 결과)만 따릅니다.
- --base 로 받은 기존 샷의 '알 수 없는 필드'는 그대로 보존합니다 (merge_base).
"""
from __future__ import annotations

import copy
import math
import re
import uuid as _uuid
from typing import Any, Dict, List, Optional, Sequence

from . import follow_view as FV
from . import schema
from .geometry import auto_keyframes, look_at, parse_angle, r6, unwrap_near


class MissingInput(Exception):
    """필수 입력(좌표, 엔티티 등)이 없을 때. fields 에 빠진 항목 이름."""

    def __init__(self, fields: Sequence[str], hint: str = ""):
        self.fields = list(fields)
        self.hint = hint
        super().__init__(f"필수 입력이 없습니다: {', '.join(self.fields)}" + (f" - {hint}" if hint else ""))


class BadInput(ValueError):
    """잘못된 값 (음수 시간, 숫자가 아닌 좌표 등)."""


# ------------------------------------------------------------------ 입력 정리
def as_float(v: Any, name: str) -> float:
    if isinstance(v, bool) or v is None:
        raise BadInput(f"'{name}' 는 숫자여야 합니다 (현재 {v!r}).")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise BadInput(f"'{name}' 는 숫자여야 합니다 (현재 {v!r}).")
    if not math.isfinite(f):
        raise BadInput(f"'{name}' 는 유한한 숫자여야 합니다.")
    if abs(f) > schema.MAX_MAGNITUDE:
        raise BadInput(f"'{name}' 값이 너무 큽니다 ({f:g}).")
    return f


def as_xyz(v: Any, name: str) -> List[float]:
    if v is None:
        raise MissingInput([name], "x y z 세 숫자가 필요합니다. 추측하지 않습니다.")
    if isinstance(v, dict):
        v = [v.get("x"), v.get("y"), v.get("z")]
    if not isinstance(v, (list, tuple)) or len(v) != 3 or any(x is None for x in v):
        raise MissingInput([name], f"'{name}' 는 [x, y, z] 세 숫자여야 합니다 (현재 {v!r}).")
    return [as_float(x, f"{name}[{i}]") for i, x in enumerate(v)]


def duration_ms_from(params: Dict[str, Any], default_sec: Optional[float], name: str = "duration_sec") -> int:
    if params.get("duration_ms") is not None:
        ms = as_float(params["duration_ms"], "duration_ms")
    elif params.get(name) is not None:
        ms = as_float(params[name], name) * 1000.0
    elif default_sec is not None:
        ms = default_sec * 1000.0
    else:
        raise MissingInput([name], "촬영 길이(초)가 필요합니다.")
    if ms <= 0:
        raise BadInput(f"촬영 시간은 0보다 커야 합니다 (현재 {ms / 1000:g}초).")
    return int(round(ms))


def get_keyframes(params: Dict[str, Any], duration_ms: int) -> int:
    k = params.get("keyframes")
    if k is None:
        return auto_keyframes(duration_ms)
    if isinstance(k, bool) or not isinstance(k, (int, float)) or int(k) != k:
        raise BadInput(f"keyframes 는 정수여야 합니다 (현재 {k!r}).")
    k = int(k)
    if not (schema.MIN_KEYFRAMES <= k <= schema.MAX_KEYFRAMES):
        raise BadInput(f"keyframes 는 {schema.MIN_KEYFRAMES}~{schema.MAX_KEYFRAMES} 이어야 합니다 (현재 {k}).")
    return k


def get_easing(params: Dict[str, Any], default: str) -> str:
    e = str(params.get("easing", default)).upper().replace("-", "_")
    if e not in schema.EASINGS:
        raise BadInput(f"지원하지 않는 easing '{e}'. 가능한 값: {', '.join(schema.EASINGS)}")
    return e


def get_bool(v: Any, name: str, default: bool) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "yes", "y", "1", "on", "예", "네", "참"):
        return True
    if isinstance(v, str) and v.strip().lower() in ("false", "no", "n", "0", "off", "아니오", "거짓"):
        return False
    raise BadInput(f"'{name}' 는 true/false 여야 합니다 (현재 {v!r}).")


# ------------------------------------------------------------------ 공통 껍데기
DEFAULT_MAX_TURN = 120.0  # ClientConfig.DEFAULT_FOLLOW_MAX_TURN. 게임이 새 Follow 샷에 넣는 값(실제 저장본 sample_follow 에서 확인, 사용자 설정으로 바뀔 수 있음)

DEFAULT_FOLLOW = {  # EntityFollowSettings.DEFAULT 를 게임이 저장하는 모양 그대로 (확인: ShotCodec.writeFollow)
    "enabled": False, "distance": 8.0, "view": "BACK", "durationMillis": 9000, "keyframes": 37,
    "roll": 0.0, "startElevationDegrees": 0.0, "endElevationDegrees": 0.0,
    "focalPoint": "BODY", "smoothingMillis": 500,
}


def shell(name: str, path_mode: str, orientation: str) -> Dict[str, Any]:
    return {"format": schema.FORMAT, "version": schema.VERSION, "name": clean_name(name),
            "pathMode": path_mode, "orientation": orientation}


def clean_name(name: str) -> str:
    n = re.sub(r"[\x00-\x1f\x7f]", "", (name or "").strip())
    return n[: schema.MAX_NAME_LENGTH]


def finish(shot: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    """timing / look / projectKey 같은 선택 항목을 붙이고 게임이 저장하는 키 순서로 정리."""
    if params.get("fit_span_sec") is not None:
        span = as_float(params["fit_span_sec"], "fit_span_sec") * 1000.0
        if not (schema.FIT_SPAN_MIN_MS <= span <= schema.FIT_SPAN_MAX_MS):
            raise BadInput(f"fit_span_sec 는 {schema.FIT_SPAN_MIN_MS / 1000:g}~{schema.FIT_SPAN_MAX_MS / 1000:g}초 범위여야 합니다.")
        shot["timing"] = {"mode": "FIT", "spanMillis": int(round(span))}
    elif str(params.get("timing_mode", "")).upper() == "FREEZE":
        shot["timing"] = {"mode": "FREEZE"}
    tod = params.get("time_of_day")
    weather = params.get("weather")
    if tod is not None or weather is not None:
        look: Dict[str, Any] = {"time": str(tod or "RECORDED").upper(), "weather": str(weather or "RECORDED").upper()}
        if look["time"] not in schema.TIME_PRESETS:
            raise BadInput(f"time_of_day 는 {', '.join(schema.TIME_PRESETS)} 중 하나여야 합니다.")
        if look["weather"] not in schema.WEATHERS:
            raise BadInput(f"weather 는 {', '.join(schema.WEATHERS)} 중 하나여야 합니다.")
        if look["time"] == "CUSTOM":
            ticks = int(as_float(params.get("time_ticks", 6000), "time_ticks"))
            look = {"time": "CUSTOM", "ticks": ticks % 24000, "weather": look["weather"]}
        shot["look"] = look
    if params.get("project_key"):
        shot["projectKey"] = str(params["project_key"])
    order = ["format", "version", "name", "projectKey", "pathMode", "orientation", "manualPath", "orbit",
             "targets", "follow", "trackedEntity", "timing", "look"]
    out = {k: shot[k] for k in order if k in shot}
    for k, v in shot.items():  # 보존된 미확인 필드
        if k not in out:
            out[k] = v
    return out


# ------------------------------------------------------------------ Orbit
def build_orbit(params: Dict[str, Any]) -> Dict[str, Any]:
    center = as_xyz(params.get("center"), "center")
    r0 = params.get("radius", params.get("radius_start"))
    if r0 is None:
        raise MissingInput(["radius"], "반지름(블록)이 필요합니다. 예: 6")
    rx0 = as_float(r0, "radius")
    r1 = params.get("radius_end")
    rx1 = as_float(r1, "radius_end") if r1 is not None else rx0
    rz0 = as_float(params["radius_z"], "radius_z") if params.get("radius_z") is not None else rx0
    rz1 = as_float(params["radius_z_end"], "radius_z_end") if params.get("radius_z_end") is not None else (rz0 if r1 is None else rx1)
    h0 = params.get("height", params.get("height_start"))
    if h0 is None:
        raise MissingInput(["height"], "카메라 높이(center 기준 위로 몇 블록)가 필요합니다. 예: 2")
    sh = as_float(h0, "height")
    eh = as_float(params["height_end"], "height_end") if params.get("height_end") is not None else sh
    if params.get("degrees") is not None and params.get("revolutions") is not None:
        raise BadInput("degrees 와 revolutions 중 하나만 지정하세요.")
    if params.get("degrees") is not None:
        rev = abs(as_float(params["degrees"], "degrees")) / 360.0
    elif params.get("revolutions") is not None:
        rev = as_float(params["revolutions"], "revolutions")
    else:
        raise MissingInput(["revolutions"], "회전량이 필요합니다. 반 바퀴 = 0.5, 한 바퀴 = 1")
    for n, v in (("radius", rx0), ("radius_end", rx1), ("radius_z", rz0), ("radius_z_end", rz1)):
        if v <= 0:
            raise BadInput(f"'{n}' 는 0보다 커야 합니다 (현재 {v:g}).")
    if rev <= 0:
        raise BadInput(f"회전량은 0보다 커야 합니다 (현재 {rev:g} 바퀴).")
    dur = duration_ms_from(params, None)
    kf = get_keyframes(params, dur)
    if dur < kf - 1:
        raise BadInput(f"촬영 시간({dur}ms)이 keyframes({kf})에 비해 너무 짧습니다.")
    clockwise = get_bool(params.get("clockwise"), "clockwise", False)
    face = get_bool(params.get("face_center"), "face_center", True)
    ang = parse_angle(params.get("start_angle", 0.0))
    s = shell(params.get("name") or "orbit", "ORBIT", "CAPTURED")
    s["orbit"] = {
        "center": {"x": r6(center[0]), "y": r6(center[1]), "z": r6(center[2])},
        "startRadiusX": r6(rx0), "startRadiusZ": r6(rz0), "endRadiusX": r6(rx1), "endRadiusZ": r6(rz1),
        "startHeight": r6(sh), "endHeight": r6(eh), "startAngleDegrees": r6(ang),
        "revolutions": r6(rev), "clockwise": clockwise, "faceCenter": face,
        "durationMillis": dur, "keyframes": kf, "easing": get_easing(params, "SINE_IN_OUT"),
    }
    s["targets"] = _targets(params)
    s["follow"] = dict(DEFAULT_FOLLOW)
    return finish(s, params)


def _targets(params: Dict[str, Any]) -> List[Dict[str, float]]:
    raw = params.get("targets")
    if raw is None and params.get("look_at") is not None:
        raw = [params["look_at"]]
    if raw is None:
        return []
    if len(raw) > schema.MAX_TARGETS:
        raise BadInput(f"targets(look_at)는 최대 {schema.MAX_TARGETS}개입니다.")
    out = []
    for i, t in enumerate(raw):
        xyz = as_xyz(t, f"targets[{i}]")
        out.append({"x": r6(xyz[0]), "y": r6(xyz[1]), "z": r6(xyz[2])})
    return out


# ------------------------------------------------------------------ Follow
ENTITY_KEY_ORDER = ("uuid", "name", "entityId", "eyeHeight", "height", "width", "heading", "physics")


def order_entity(ent: Dict[str, Any]) -> Dict[str, Any]:
    """게임(ShotCodec.writeEntity)이 저장하는 키 순서로 정리. 모르는 키는 뒤에 그대로 둡니다."""
    out = {k: ent[k] for k in ENTITY_KEY_ORDER if k in ent}
    for k, v in ent.items():
        if k not in out:
            out[k] = v
    return out


def entity_from_params(params: Dict[str, Any], base: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """trackedEntity 객체. 우선순위: 등록부(--entity, params['_entity']) > uuid/name 직접 > --base 샷."""
    ent: Optional[Dict[str, Any]] = None
    if isinstance(params.get("_entity"), dict):
        ent = copy.deepcopy(params["_entity"])
    elif base and isinstance(base.get("trackedEntity"), dict) and not params.get("entity_uuid"):
        ent = copy.deepcopy(base["trackedEntity"])
    elif params.get("entity_uuid"):
        try:
            u = str(_uuid.UUID(str(params["entity_uuid"])))
        except ValueError:
            raise BadInput(f"entity_uuid 형식이 올바르지 않습니다: {params['entity_uuid']!r}")
        if u == schema.NIL_UUID:
            raise BadInput("entity_uuid 가 전부 0 입니다. 실제 UUID 가 필요합니다.")
        if not params.get("entity_name"):
            raise MissingInput(["entity_name"], "엔티티 이름이 필요합니다 (게임이 필수로 읽습니다). 예: Zergling")
        ent = {"uuid": u, "name": str(params["entity_name"]),
               "entityId": -1, "height": as_float(params.get("entity_height", 1.0), "entity_height")}
        if params.get("entity_eye_height") is not None:
            ent["eyeHeight"] = as_float(params["entity_eye_height"], "entity_eye_height")
        if params.get("entity_width") is not None:
            ent["width"] = as_float(params["entity_width"], "entity_width")
        ent["heading"] = str(params.get("heading", "MOB_YAW")).upper()
    else:
        raise MissingInput(["entity_uuid", "entity_name"],
                           "촬영 대상 엔티티가 필요합니다. 등록된 이름을 --entity 로 주거나(python entities.py list), "
                           "게임에서 대상을 골라 Follow 샷을 저장한 JSON/Copy Code(RMC1:...) 를 entities.py register 로 등록하거나 --base 로 주세요. UUID 는 추측하지 않습니다.")
    if params.get("heading"):
        ent["heading"] = str(params["heading"]).upper()
    return order_entity(ent)


def build_follow(params: Dict[str, Any], base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ent = entity_from_params(params, base)
    dist = as_float(params["distance"], "distance") if params.get("distance") is not None else None
    if dist is None:
        raise MissingInput(["distance"], "카메라와 대상 사이 거리(블록)가 필요합니다. 예: 6")
    if dist <= 0:
        raise BadInput(f"distance 는 0보다 커야 합니다 (현재 {dist:g}).")
    dist_end = as_float(params["distance_end"], "distance_end") if params.get("distance_end") is not None else dist
    if dist_end <= 0:
        raise BadInput(f"distance_end 는 0보다 커야 합니다 (현재 {dist_end:g}).")
    try:
        # side = 말한 쪽(오른쪽→LEFT, 왼쪽→RIGHT). view = 게임 enum 그대로. 자세한 표는 follow_view.py.
        view = FV.resolve_follow_view(params.get("view"), params.get("side"))
    except ValueError as e:
        raise BadInput(str(e))
    el0, el1 = _elevations(params, dist, dist_end)
    focal = str(params.get("focal_point", "BODY")).upper()
    if focal not in schema.FOCAL_POINTS:
        raise BadInput(f"focal_point 는 {', '.join(schema.FOCAL_POINTS)} 중 하나여야 합니다.")
    dur = duration_ms_from(params, None)
    kf = get_keyframes(params, dur)
    if dur < kf - 1:
        raise BadInput(f"촬영 시간({dur}ms)이 keyframes({kf})에 비해 너무 짧습니다.")
    smoothing = params.get("smoothing_ms", 500)
    if isinstance(smoothing, bool) or not isinstance(smoothing, (int, float)) or int(smoothing) != smoothing or not (0 <= smoothing <= schema.MAX_SMOOTHING_MS):
        raise BadInput(f"smoothing_ms 는 0~{schema.MAX_SMOOTHING_MS} 정수여야 합니다 (현재 {smoothing!r}).")
    roll = as_float(params.get("roll", 0.0), "roll")
    fo: Dict[str, Any] = {
        "enabled": True, "distance": r6(dist), "view": view, "durationMillis": dur, "keyframes": kf,
        "roll": r6(roll), "startElevationDegrees": r6(el0), "endElevationDegrees": r6(el1),
        "focalPoint": focal, "smoothingMillis": int(smoothing),
    }
    if dist_end != dist:
        fo["endDistance"] = r6(dist_end)
    if params.get("roll_end") is not None and as_float(params["roll_end"], "roll_end") != roll:
        fo["endRoll"] = r6(as_float(params["roll_end"], "roll_end"))
    if params.get("max_turn") is not None:
        mt = as_float(params["max_turn"], "max_turn")
    else:
        mt = DEFAULT_MAX_TURN
        bfo = (base or {}).get("follow")
        if isinstance(bfo, dict) and bfo.get("enabled") is True and not isinstance(bfo.get("maxTurnDegreesPerSecond"), bool):
            # 실제 Follow 샷이 기준이면 그 사용자의 값을 따른다 (키가 없으면 '제한 없음' = 0)
            bmt = bfo.get("maxTurnDegreesPerSecond", 0.0)
            if isinstance(bmt, (int, float)):
                mt = float(bmt)
    if not (0 <= mt <= schema.MAX_TURN_DEG_PER_SEC):
        raise BadInput(f"max_turn 은 0~{schema.MAX_TURN_DEG_PER_SEC:g} 도/초 입니다.")
    if mt > 0:  # 게임은 0(제한 없음)이면 키를 저장하지 않습니다 (ShotCodec.writeFollow: hasTurnLimit)
        fo["maxTurnDegreesPerSecond"] = r6(mt)
    s = shell(params.get("name") or "follow", "MANUAL", "TRACK_ENTITY")
    s["targets"] = []
    s["follow"] = fo
    s["trackedEntity"] = ent
    return finish(s, params)


def _elevations(params: Dict[str, Any], dist: float, dist_end: float):
    """높이는 '고도각'으로 저장됩니다 (모드 구조상 카메라 높이 직접 지정 불가).
    camera_height(블록) 를 주면 asin(h/거리) 로 환산합니다."""
    def conv(h, d, name):
        ratio = h / d
        if abs(ratio) >= 1:
            raise BadInput(f"{name}={h:g} 이 거리 {d:g} 보다 커서 각도로 바꿀 수 없습니다.")
        return math.degrees(math.asin(ratio))
    if params.get("elevation") is not None and params.get("camera_height") is not None:
        raise BadInput("elevation 과 camera_height 중 하나만 지정하세요.")
    if params.get("camera_height") is not None:
        e0 = conv(as_float(params["camera_height"], "camera_height"), dist, "camera_height")
        e1 = conv(as_float(params["camera_height_end"], "camera_height_end"), dist_end, "camera_height_end") if params.get("camera_height_end") is not None else e0
        # 거리가 변하면 같은 높이를 유지하도록 각도를 다시 계산했으니 e1 은 위에서 계산됨
        if params.get("camera_height_end") is None and dist_end != dist:
            e1 = conv(as_float(params["camera_height"], "camera_height"), dist_end, "camera_height")
    else:
        e0 = as_float(params.get("elevation", 0.0), "elevation")  # 0.0 = 게임의 기본값 (EntityFollowSettings.DEFAULT)
        e1 = as_float(params["elevation_end"], "elevation_end") if params.get("elevation_end") is not None else e0
    for n, v in (("elevation", e0), ("elevation_end", e1)):
        if not (schema.ELEV_MIN <= v <= schema.ELEV_MAX):
            raise BadInput(f"{n} 은 {schema.ELEV_MIN:g}~{schema.ELEV_MAX:g} 도 범위여야 합니다 (현재 {v:.1f}).")
    return e0, e1


# ------------------------------------------------------------------ Manual Path
def parse_point(spec: Any, i: int) -> Dict[str, Any]:
    """'x,y,z' / 'x,y,z,yaw,pitch[,roll]' 문자열 또는 dict -> 포인트 dict (yaw/pitch 없으면 None)."""
    hold = speed = None
    if isinstance(spec, str):
        parts = [p.strip() for p in re.split(r"[,\s]+", spec.strip()) if p.strip()]
        if len(parts) not in (3, 5, 6):
            raise BadInput(f"포인트 {i}: 'x,y,z' 또는 'x,y,z,yaw,pitch[,roll]' 형식이어야 합니다 (현재 {spec!r}).")
        vals = [as_float(p, f"points[{i}]") for p in parts]
        d = {"x": vals[0], "y": vals[1], "z": vals[2]}
        if len(vals) >= 5:
            d["yaw"], d["pitch"] = vals[3], vals[4]
        if len(vals) == 6:
            d["roll"] = vals[5]
    elif isinstance(spec, dict):
        missing = [k for k in ("x", "y", "z") if spec.get(k) is None]
        if missing:
            raise MissingInput([f"points[{i}].{k}" for k in missing], "카메라 포인트의 좌표 누락")
        d = {k: as_float(spec[k], f"points[{i}].{k}") for k in ("x", "y", "z")}
        for k in ("yaw", "pitch", "roll"):
            if spec.get(k) is not None:
                d[k] = as_float(spec[k], f"points[{i}].{k}")
        hold, speed = spec.get("holdMillis", spec.get("hold_ms")), spec.get("speed")
    else:
        raise BadInput(f"포인트 {i} 형식이 올바르지 않습니다: {spec!r}")
    if hold is not None:
        d["holdMillis"] = int(hold)
    if speed is not None:
        d["speed"] = as_float(speed, f"points[{i}].speed")
    return d


def build_manual(params: Dict[str, Any]) -> Dict[str, Any]:
    raw = params.get("points")
    if not raw:
        raise MissingInput(["points"], "카메라 포인트가 최소 2개 필요합니다 ('x,y,z' 형식). 위치를 추측하지 않습니다.")
    if len(raw) < 2:
        raise MissingInput(["points"], f"카메라 포인트가 최소 2개 필요합니다 (현재 {len(raw)}개).")
    if len(raw) > schema.MAX_CONTROL_POINTS:
        raise BadInput(f"카메라 포인트는 최대 {schema.MAX_CONTROL_POINTS}개입니다.")
    pts = [parse_point(p, i) for i, p in enumerate(raw)]
    targets = _targets(params)
    orientation = str(params.get("orientation") or ("FACE_TARGET" if targets else "CAPTURED")).upper()
    if orientation not in ("CAPTURED", "FACE_TARGET", "TANGENT"):
        raise BadInput("path 의 orientation 은 CAPTURED / FACE_TARGET / TANGENT 만 지원합니다 (TRACK_ENTITY 는 follow 로).")
    if orientation == "FACE_TARGET" and not targets:
        raise MissingInput(["look_at"], "FACE_TARGET 은 바라볼 좌표(look_at)가 필요합니다.")
    out_pts = []
    prev_yaw = None
    for i, p in enumerate(pts):
        have_dir = "yaw" in p and "pitch" in p
        if not have_dir:
            aim = None
            if targets:
                aim = (targets[0]["x"], targets[0]["y"], targets[0]["z"])
            elif i + 1 < len(pts):
                aim = (pts[i + 1]["x"], pts[i + 1]["y"], pts[i + 1]["z"])
            elif i > 0:
                aim = (2 * p["x"] - pts[i - 1]["x"], 2 * p["y"] - pts[i - 1]["y"], 2 * p["z"] - pts[i - 1]["z"])
            if aim is None:
                raise MissingInput([f"points[{i}].yaw/pitch"], "방향(yaw,pitch) 또는 look_at 이 필요합니다.")
            yaw, pitch = look_at((p["x"], p["y"], p["z"]), aim)
            p["yaw"], p["pitch"] = yaw, pitch
        yaw = p["yaw"]
        if prev_yaw is not None:
            yaw = unwrap_near(yaw, prev_yaw)  # 긴 쪽으로 도는 보간 방지
        prev_yaw = yaw
        q = {"x": r6(p["x"]), "y": r6(p["y"]), "z": r6(p["z"]),
             "yaw": r6(yaw), "pitch": r6(p["pitch"]), "roll": r6(p.get("roll", 0.0))}
        if p.get("holdMillis"):
            q["holdMillis"] = int(p["holdMillis"])
        if p.get("speed") is not None and p["speed"] != 1.0:
            q["speed"] = r6(p["speed"])
        out_pts.append(q)
    dur = duration_ms_from(params, None)
    kf = get_keyframes(params, dur)
    if dur < kf - 1:
        raise BadInput(f"촬영 시간({dur}ms)이 keyframes({kf})에 비해 너무 짧습니다.")
    s = shell(params.get("name") or "path", "MANUAL", orientation)
    s["manualPath"] = {"durationMillis": dur, "keyframes": kf, "easing": get_easing(params, "SINE_IN_OUT"), "points": out_pts}
    s["targets"] = targets
    s["follow"] = dict(DEFAULT_FOLLOW)
    return finish(s, params)


# ------------------------------------------------------------------ --base 병합 (미확인 필드 보존)
def merge_base(new: Dict[str, Any], base: Dict[str, Any], keep_replay_link: bool = False) -> Dict[str, Any]:
    """base(게임이 저장한 실제 샷)의 알 수 없는 필드를 보존하면서 new 의 값으로 덮어씁니다.

    - 섹션 안에서는 new 가 가진 키만 덮어쓰고, base 에만 있는 키(미확인 필드 포함)는 그대로 둡니다.
    - 오빗/수동 경로 샷이면 base 의 follow.enabled 는 끕니다 (샷 종류가 바뀌므로).
    - 다른 종류의 경로 섹션(orbit <-> manualPath)은 새 샷에 없으면 제거합니다.
    - projectKey 는 keep_replay_link=True (팔로우 샷을 같은 리플레이 샘플에서 만들 때)일 때만 유지합니다.
      timing/look 은 새 샷이 지정한 것만 씁니다.
    """
    merged = copy.deepcopy(base)
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = copy.deepcopy(v)
    is_follow = new.get("orientation") == "TRACK_ENTITY" and isinstance(new.get("follow"), dict) and new["follow"].get("enabled")
    if is_follow and isinstance(merged.get("follow"), dict):
        # 게임은 값이 없으면(변화 없음/제한 없음) 이 키들을 저장하지 않으므로, base 의 낡은 값이 남지 않게 한다
        for k in ("endDistance", "endRoll", "maxTurnDegreesPerSecond"):
            if k not in new["follow"]:
                merged["follow"].pop(k, None)
    if not is_follow and isinstance(merged.get("follow"), dict):
        merged["follow"]["enabled"] = False
    if "orbit" not in new:
        merged.pop("orbit", None)
    if "manualPath" not in new:
        merged.pop("manualPath", None)
    if not is_follow and "trackedEntity" not in new:
        merged.pop("trackedEntity", None)
    for k in ("timing", "look"):
        if k not in new:
            merged.pop(k, None)
    if not keep_replay_link and "projectKey" not in new:
        merged.pop("projectKey", None)
    return merged


def _deep_merge(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out
