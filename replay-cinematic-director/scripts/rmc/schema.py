"""ReplayModCinematics 1.1.4 샷 스키마 상수 + 검증기.

모든 규칙은 jar 역컴파일 결과에서 확인한 것입니다 (SOURCE 표기 참고).
- ShotCodec.fromJson / toJson            : 필드 이름, 필수 여부, 기본값
- path.EditableCameraPath / OrbitPath     : 범위 검사
- client.EntityFollowSettings             : 팔로우 범위 검사
- client.WorkingPathState.WorkingShot     : targets 최대 3개
- path.PathGenerationLimits               : 키프레임 2~600
- path.PointTiming                        : hold 0~600000ms, speed 0.1~10
- client.ClipTiming / ShotLook            : 타이밍/룩 범위

검증 통과 = "게임의 ShotCodec.fromJson 이 거부하지 않을 것으로 보이는 JSON" 이라는 뜻일 뿐,
GUI 에서 실제로 잘 동작한다는 뜻이 아닙니다. (README 의 Phase 3 체크리스트 참고)
"""
from __future__ import annotations

import math
import re
import uuid as _uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

FORMAT = "replaymodcinematics.shot"           # ShotCodec.FORMAT
VERSION = 1                                    # ShotCodec.VERSION
SHARE_PREFIX = "RMC1:"                         # ShotCodec.SHARE_PREFIX
MAX_NAME_LENGTH = 64                           # ShotCodec.MAXIMUM_NAME_LENGTH
MAX_MAGNITUDE = 1.0e8                          # ShotCodec.MAXIMUM_MAGNITUDE (좌표/실수 한계)
MAX_FILE_BYTES = 0x100000                      # ShotStore.MAXIMUM_FILE_BYTES (1 MiB)
MAX_DECODED_BYTES = 0x100000                   # 공유 코드 압축 해제 한계

PATH_MODES = ("MANUAL", "ORBIT")                                              # PathMode
ORIENTATIONS = ("CAPTURED", "FACE_TARGET", "TRACK_ENTITY", "TANGENT")         # ManualOrientationMode
EASINGS = ("LINEAR", "EASE_IN", "EASE_OUT", "EASE_IN_OUT", "SINE_IN", "SINE_OUT",
           "SINE_IN_OUT", "CUBIC_IN", "CUBIC_OUT", "CUBIC_IN_OUT", "QUINT_IN_OUT",
           "SMOOTHERSTEP")                                                    # path.PathEasing
FOLLOW_VIEWS = ("FRONT", "BACK", "LEFT", "RIGHT", "BIRDS_EYE")                # EntityFollowView
# 게임 enum 이름을 바꾸거나 뒤집지 말 것. 말한 오른쪽 = LEFT, 말한 왼쪽 = RIGHT
# (RMC 1.1.4, 2026-11-29 게임 확인). 변환은 rmc/follow_view.py. --view 는 enum 그대로.
FOCAL_POINTS = ("FEET", "BODY", "HEAD")                                       # EntityFollowFocalPoint
HEADINGS = ("BODY_YAW", "MOB_YAW", "PROJECTILE", "DRAGON", "MOTION")          # HeadingSource
TIMING_MODES = ("REALTIME", "FREEZE", "FIT")                                  # TimingMode
TIME_PRESETS = ("RECORDED", "SUNRISE", "NOON", "SUNSET", "NIGHT", "MIDNIGHT", "CUSTOM")  # TimeOfDayPreset
WEATHERS = ("RECORDED", "CLEAR", "RAIN", "THUNDER")                           # WeatherOverride

MIN_KEYFRAMES, MAX_KEYFRAMES = 2, 600          # PathGenerationLimits
MAX_CONTROL_POINTS = 100                       # EditableCameraPath
MAX_TARGETS = 3                                # WorkingShot
MAX_HOLD_MS = 600000                           # PointTiming
MIN_SPEED, MAX_SPEED = 0.1, 10.0               # PointTiming
ELEV_MIN, ELEV_MAX = -70.0, 70.0               # EntityFollowSettings
MAX_SMOOTHING_MS = 10000                       # EntityFollowSettings
MAX_TURN_DEG_PER_SEC = 3600.0                  # TurnRateLimiter.validate
FIT_SPAN_MIN_MS, FIT_SPAN_MAX_MS = 100, 3600000  # ClipTiming (범위 밖이면 게임이 clamp)

PROJECT_KEY_RE = re.compile(r"^[0-9a-f]{64}$")  # ReplayProjectKey

# 알려진 필드 (이 밖의 필드는 "미확인 필드" - 지우지 않고 보존)
KNOWN_ROOT = {"format", "version", "name", "projectKey", "pathMode", "orientation", "manualPath",
              "orbit", "targets", "follow", "trackedEntity", "timing", "look"}
KNOWN_MANUAL_PATH = {"durationMillis", "keyframes", "easing", "points"}
KNOWN_POINT = {"x", "y", "z", "yaw", "pitch", "roll", "holdMillis", "speed"}
KNOWN_ORBIT = {"center", "startRadiusX", "startRadiusZ", "endRadiusX", "endRadiusZ", "startHeight",
               "endHeight", "startAngleDegrees", "revolutions", "clockwise", "faceCenter",
               "durationMillis", "keyframes", "easing"}
KNOWN_XYZ = {"x", "y", "z"}
KNOWN_FOLLOW = {"enabled", "distance", "view", "durationMillis", "keyframes", "roll",
                "startElevationDegrees", "endElevationDegrees", "focalPoint", "smoothingMillis",
                "endDistance", "endRoll", "maxTurnDegreesPerSecond"}
KNOWN_ENTITY = {"uuid", "name", "entityId", "eyeHeight", "height", "width", "heading", "physics"}
KNOWN_TIMING = {"mode", "spanMillis"}
KNOWN_LOOK = {"time", "ticks", "weather"}

NIL_UUID = "00000000-0000-0000-0000-000000000000"


@dataclass
class Finding:
    level: str          # "error" | "warning" | "info"
    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"level": self.level, "code": self.code, "path": self.path, "message": self.message}


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    shot_kind: str = "unknown"     # orbit | follow | manual | unknown

    def add(self, level: str, code: str, path: str, message: str) -> None:
        self.findings.append(Finding(level, code, path, message))

    def error(self, code, path, msg): self.add("error", code, path, msg)
    def warn(self, code, path, msg): self.add("warning", code, path, msg)
    def info(self, code, path, msg): self.add("info", code, path, msg)

    @property
    def errors(self): return [f for f in self.findings if f.level == "error"]
    @property
    def warnings(self): return [f for f in self.findings if f.level == "warning"]
    @property
    def infos(self): return [f for f in self.findings if f.level == "info"]
    @property
    def ok(self) -> bool: return not self.errors

    def as_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "shot_kind": self.shot_kind,
                "errors": [f.as_dict() for f in self.errors],
                "warnings": [f.as_dict() for f in self.warnings],
                "info": [f.as_dict() for f in self.infos]}


# ---------------------------------------------------------------- 값 검사 도우미
def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_int(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return True
    return isinstance(v, float) and math.isfinite(v) and float(v).is_integer()


class _Ctx:
    """필드 읽기 도우미: 없음/자료형/범위 오류를 Report 로 모읍니다."""

    def __init__(self, report: Report):
        self.r = report

    def require(self, obj: dict, key: str, path: str) -> Any:
        if key not in obj or obj[key] is None:
            self.r.error("missing_field", f"{path}.{key}" if path else key,
                         f"필수 필드 '{key}' 가 없습니다 (게임이 'Missing field {key}' 로 거부).")
            return None
        return obj[key]

    def number(self, obj: dict, key: str, path: str, required: bool = True) -> Optional[float]:
        full = f"{path}.{key}" if path else key
        if key not in obj or obj[key] is None:
            if required:
                self.r.error("missing_field", full, f"필수 필드 '{key}' 가 없습니다 (좌표/숫자 누락).")
            return None
        v = obj[key]
        if not _is_num(v):
            self.r.error("bad_type", full, f"'{key}' 는 숫자여야 합니다 (현재: {type(v).__name__}).")
            return None
        if not math.isfinite(v):
            self.r.error("not_finite", full, f"'{key}' 는 유한한 숫자여야 합니다 (NaN/Infinity 금지).")
            return None
        if abs(v) > MAX_MAGNITUDE:
            self.r.error("out_of_range", full, f"'{key}' 값이 너무 큽니다 (|값| <= 1e8). 잘못된 좌표일 가능성이 큽니다.")
            return None
        return float(v)

    def integer(self, obj: dict, key: str, path: str, required: bool = True) -> Optional[int]:
        full = f"{path}.{key}" if path else key
        if key not in obj or obj[key] is None:
            if required:
                self.r.error("missing_field", full, f"필수 필드 '{key}' 가 없습니다.")
            return None
        v = obj[key]
        if not _is_int(v):
            self.r.error("bad_type", full, f"'{key}' 는 정수여야 합니다 (현재: {v!r}).")
            return None
        return int(v)

    def boolean(self, obj: dict, key: str, path: str, required: bool = True) -> Optional[bool]:
        full = f"{path}.{key}" if path else key
        if key not in obj or obj[key] is None:
            if required:
                self.r.error("missing_field", full, f"필수 필드 '{key}' 가 없습니다.")
            return None
        v = obj[key]
        if not isinstance(v, bool):
            self.r.error("bad_type", full, f"'{key}' 는 true/false 여야 합니다 (현재: {v!r}).")
            return None
        return v

    def string(self, obj: dict, key: str, path: str, required: bool = True) -> Optional[str]:
        full = f"{path}.{key}" if path else key
        if key not in obj or obj[key] is None:
            if required:
                self.r.error("missing_field", full, f"필수 필드 '{key}' 가 없습니다.")
            return None
        v = obj[key]
        if not isinstance(v, str):
            self.r.error("bad_type", full, f"'{key}' 는 문자열이어야 합니다 (현재: {type(v).__name__}).")
            return None
        return v

    def obj(self, parent: dict, key: str, path: str, required: bool = True) -> Optional[dict]:
        full = f"{path}.{key}" if path else key
        if key not in parent or parent[key] is None:
            if required:
                self.r.error("missing_field", full, f"필수 항목 '{key}' 가 없습니다.")
            return None
        v = parent[key]
        if not isinstance(v, dict):
            self.r.error("bad_type", full, f"'{key}' 는 객체({{...}})여야 합니다.")
            return None
        return v

    def enum(self, obj: dict, key: str, path: str, allowed, fallback: str, required: bool = True) -> Optional[str]:
        """게임은 모르는 enum 값을 조용히 fallback 으로 바꿉니다(ShotCodec.knownOr). 그래서 경고."""
        s = self.string(obj, key, path, required)
        if s is None:
            return None
        up = s.upper()
        if up not in allowed:
            full = f"{path}.{key}" if path else key
            self.r.warn("unknown_enum", full,
                        f"'{s}' 는 알려진 값이 아닙니다. 게임은 조용히 '{fallback}' 로 바꿔 읽습니다. 가능한 값: {', '.join(allowed)}")
            return fallback
        if s != up:
            full = f"{path}.{key}" if path else key
            self.r.info("enum_case", full, f"'{s}' 는 대소문자 무시로 '{up}' 로 읽힙니다. 게임이 저장하는 형식은 대문자입니다.")
        return up


def _unknown(r: Report, obj: dict, known: set, path: str) -> None:
    extra = sorted(k for k in obj if k not in known)
    if extra:
        r.info("unknown_fields", path or "(root)",
               f"미확인 필드 {extra}: 1.1.4 의 ShotCodec 이 읽지 않는 필드입니다. 도구는 지우지 않고 그대로 보존합니다 "
               f"(게임이 다시 저장하면 사라질 수 있음).")


def _check_xyz(c: _Ctx, obj: dict, path: str) -> Optional[tuple]:
    x, y, z = c.number(obj, "x", path), c.number(obj, "y", path), c.number(obj, "z", path)
    if None in (x, y, z):
        return None
    return (x, y, z)


def _check_keyframe_timing(c: _Ctx, duration: Optional[int], kf: Optional[int], path: str, what: str) -> None:
    r = c.r
    if duration is not None and duration <= 0:
        r.error("bad_duration", f"{path}.durationMillis", f"{what} 길이(durationMillis)는 0보다 커야 합니다 (현재 {duration}ms).")
    if kf is not None and not (MIN_KEYFRAMES <= kf <= MAX_KEYFRAMES):
        r.error("bad_keyframes", f"{path}.keyframes", f"{what} keyframes 는 {MIN_KEYFRAMES}~{MAX_KEYFRAMES} 이어야 합니다 (현재 {kf}).")
        return
    if duration is not None and kf is not None and duration > 0 and duration < kf - 1:
        r.error("duration_too_short", f"{path}.durationMillis",
                f"{what} 길이({duration}ms)가 keyframes({kf}) 개수에 비해 너무 짧습니다 (최소 keyframes-1 ms).")
    if duration is not None and kf is not None and duration > 0 and kf >= 2:
        step = duration / (kf - 1)
        if step < 20:
            r.warn("dense_keyframes", f"{path}.keyframes",
                   f"키프레임 간격이 {step:.1f}ms 로 매우 촘촘합니다. 타임라인이 지저분해질 수 있어요.")
    if kf is not None and kf > 300:
        r.warn("large_path", f"{path}.keyframes", f"keyframes 가 {kf} 개입니다. 게임 기본 경고 기준(300) 초과 - 배치 때 경고가 뜹니다 (config placement.largePathWarning 기본값 300 기준).")
    if duration is not None and duration > 10 * 60 * 1000:
        r.warn("very_long", f"{path}.durationMillis", f"{what} 길이가 10분 이상입니다. 단위가 ms 인지 확인하세요 (1초 = 1000).")
    if duration is not None and 0 < duration < 500:
        r.warn("very_short", f"{path}.durationMillis", f"{what} 길이가 0.5초 미만입니다. 단위가 ms 인지 확인하세요 (1초 = 1000).")


# ---------------------------------------------------------------- 섹션별 검증
def _check_manual(c: _Ctx, mp: dict, path: str) -> List[tuple]:
    r = c.r
    dur = c.integer(mp, "durationMillis", path)
    kf = c.integer(mp, "keyframes", path)
    c.enum(mp, "easing", path, EASINGS, "LINEAR")
    pts_raw = c.require(mp, "points", path)
    coords: List[tuple] = []
    if pts_raw is not None and not isinstance(pts_raw, list):
        r.error("bad_type", f"{path}.points", "'points' 는 목록([...])이어야 합니다.")
        pts_raw = None
    _check_keyframe_timing(c, dur, kf, path, "수동 경로")
    if pts_raw is not None:
        if len(pts_raw) > MAX_CONTROL_POINTS:
            r.error("too_many_points", f"{path}.points", f"카메라 포인트는 최대 {MAX_CONTROL_POINTS}개입니다 (현재 {len(pts_raw)}).")
        for i, p in enumerate(pts_raw):
            pp = f"{path}.points[{i}]"
            if not isinstance(p, dict):
                r.error("bad_type", pp, "포인트는 객체({...})여야 합니다.")
                continue
            xyz = _check_xyz(c, p, pp)
            for k in ("yaw", "pitch", "roll"):
                c.number(p, k, pp)
            pitch = p.get("pitch")
            if _is_num(pitch) and math.isfinite(pitch) and abs(pitch) > 90:
                r.warn("pitch_range", f"{pp}.pitch", f"pitch {pitch} 는 -90~90 범위를 벗어납니다 (마인크래프트 시점은 위/아래 90도까지).")
            if "holdMillis" in p and p["holdMillis"] is not None:
                h = c.integer(p, "holdMillis", pp, required=False)
                if h is not None and not (0 <= h <= MAX_HOLD_MS):
                    r.error("bad_hold", f"{pp}.holdMillis", f"holdMillis 는 0~{MAX_HOLD_MS} 이어야 합니다 (현재 {h}).")
            if "speed" in p and p["speed"] is not None:
                s = c.number(p, "speed", pp, required=False)
                if s is not None and not (MIN_SPEED <= s <= MAX_SPEED):
                    r.error("bad_speed", f"{pp}.speed", f"speed 는 {MIN_SPEED}~{MAX_SPEED} 이어야 합니다 (현재 {s}).")
            _unknown(r, p, KNOWN_POINT, pp)
            if xyz:
                coords.append(xyz)
                _range_warn(r, xyz, pp)
    _unknown(r, mp, KNOWN_MANUAL_PATH, path)
    return coords


def _range_warn(r: Report, xyz: tuple, path: str) -> None:
    y = xyz[1]
    if y < -64 or y > 320:
        r.warn("y_range", path, f"y={y:g} 는 오버월드 높이(-64~320)를 벗어납니다. 좌표를 다시 확인하세요 (다른 차원이면 무시).")
    if max(abs(xyz[0]), abs(xyz[2])) > 3.0e7:
        r.warn("xz_range", path, "x/z 가 3천만 블록을 넘습니다. 월드 경계 밖입니다.")


def _check_orbit(c: _Ctx, ob: dict, path: str) -> Optional[tuple]:
    r = c.r
    center_obj = c.obj(ob, "center", path)
    center = _check_xyz(c, center_obj, f"{path}.center") if center_obj else None
    if center_obj:
        _unknown(r, center_obj, KNOWN_XYZ, f"{path}.center")
    vals = {}
    for k in ("startRadiusX", "startRadiusZ", "endRadiusX", "endRadiusZ", "startHeight", "endHeight",
              "startAngleDegrees", "revolutions"):
        vals[k] = c.number(ob, k, path)
    for k in ("startRadiusX", "startRadiusZ", "endRadiusX", "endRadiusZ"):
        if vals[k] is not None and vals[k] <= 0:
            r.error("bad_radius", f"{path}.{k}", f"반지름 '{k}' 는 0보다 커야 합니다 (현재 {vals[k]:g}).")
        elif vals[k] is not None and vals[k] < 1.0:
            r.warn("tiny_radius", f"{path}.{k}", f"반지름이 1블록 미만({vals[k]:g})입니다. 카메라가 대상 안으로 들어갈 수 있어요.")
    if vals["revolutions"] is not None:
        if vals["revolutions"] <= 0:
            r.error("bad_revolutions", f"{path}.revolutions", f"회전수(revolutions)는 0보다 커야 합니다 (현재 {vals['revolutions']:g}). 반 바퀴 = 0.5")
        elif vals["revolutions"] > 10:
            r.warn("many_revolutions", f"{path}.revolutions", f"회전수가 {vals['revolutions']:g} 바퀴입니다. 너무 빠르게 돌 수 있어요.")
    c.boolean(ob, "clockwise", path)
    c.boolean(ob, "faceCenter", path)
    dur = c.integer(ob, "durationMillis", path)
    kf = c.integer(ob, "keyframes", path)
    c.enum(ob, "easing", path, EASINGS, "LINEAR")
    _check_keyframe_timing(c, dur, kf, path, "오빗")
    if center:
        _range_warn(r, center, f"{path}.center")
        sh, eh = vals["startHeight"], vals["endHeight"]
        if sh is not None and eh is not None:
            for name, hh in (("startHeight", sh), ("endHeight", eh)):
                if center[1] + hh < -64 or center[1] + hh > 320:
                    r.warn("camera_y_range", f"{path}.{name}", f"카메라 높이가 y={center[1] + hh:g} 가 됩니다 (월드 밖일 수 있음).")
    _unknown(r, ob, KNOWN_ORBIT, path)
    return center


def _check_follow(c: _Ctx, fo: dict, path: str) -> dict:
    r = c.r
    out: dict = {}
    out["enabled"] = c.boolean(fo, "enabled", path)
    dist = c.number(fo, "distance", path)
    if dist is not None and dist <= 0:
        r.error("bad_distance", f"{path}.distance", f"팔로우 거리는 0보다 커야 합니다 (현재 {dist:g}).")
    elif dist is not None and dist < 2:
        r.warn("close_follow", f"{path}.distance", "팔로우 거리가 2블록 미만입니다. 모드도 '가까운 거리는 추적 정확도가 떨어질 수 있다'고 경고합니다.")
    c.enum(fo, "view", path, FOLLOW_VIEWS, "BACK")
    dur = c.integer(fo, "durationMillis", path)
    kf = c.integer(fo, "keyframes", path)
    _check_keyframe_timing(c, dur, kf, path, "팔로우")
    c.number(fo, "roll", path)
    se = c.number(fo, "startElevationDegrees", path)
    ee = c.number(fo, "endElevationDegrees", path)
    for name, v in (("startElevationDegrees", se), ("endElevationDegrees", ee)):
        if v is not None and not (ELEV_MIN <= v <= ELEV_MAX):
            r.error("bad_elevation", f"{path}.{name}", f"'{name}' 는 {ELEV_MIN:g}~{ELEV_MAX:g} 도여야 합니다 (현재 {v:g}).")
    c.enum(fo, "focalPoint", path, FOCAL_POINTS, "BODY")
    if "smoothingMillis" in fo and fo["smoothingMillis"] is not None:
        s = c.integer(fo, "smoothingMillis", path, required=False)
        if s is not None and not (0 <= s <= MAX_SMOOTHING_MS):
            r.error("bad_smoothing", f"{path}.smoothingMillis", f"smoothingMillis 는 0~{MAX_SMOOTHING_MS} 이어야 합니다 (현재 {s}).")
    if "endDistance" in fo and fo["endDistance"] is not None:
        ed = c.number(fo, "endDistance", path, required=False)
        if ed is not None and ed <= 0:
            r.error("bad_distance", f"{path}.endDistance", f"endDistance 는 0보다 커야 합니다 (현재 {ed:g}).")
    if "endRoll" in fo and fo["endRoll"] is not None:
        c.number(fo, "endRoll", path, required=False)
    if "maxTurnDegreesPerSecond" in fo and fo["maxTurnDegreesPerSecond"] is not None:
        t = c.number(fo, "maxTurnDegreesPerSecond", path, required=False)
        if t is not None and not (0 <= t <= MAX_TURN_DEG_PER_SEC):
            r.error("bad_turn_limit", f"{path}.maxTurnDegreesPerSecond", f"최대 회전 속도는 0~{MAX_TURN_DEG_PER_SEC:g} 도/초 입니다 (현재 {t:g}).")
    _unknown(r, fo, KNOWN_FOLLOW, path)
    return out


def _check_entity(c: _Ctx, en: dict, path: str) -> dict:
    r = c.r
    info: dict = {}
    u = c.string(en, "uuid", path)
    if u is not None:
        try:
            parsed = _uuid.UUID(u)
            info["uuid"] = str(parsed)
            if str(parsed) == NIL_UUID:
                r.error("placeholder_uuid", f"{path}.uuid", "엔티티 UUID 가 전부 0 입니다. 실제 UUID 가 아니라 자리표시자입니다.")
        except (ValueError, AttributeError):
            r.error("bad_uuid", f"{path}.uuid", f"UUID 형식이 올바르지 않습니다: {u!r} (게임이 UUID.fromString 에서 거부).")
    info["name"] = c.string(en, "name", path)
    eid = c.integer(en, "entityId", path)
    info["entityId"] = eid
    if eid is not None and eid < -1:
        r.error("bad_entity_id", f"{path}.entityId", f"entityId 는 -1(미지정) 또는 0 이상이어야 합니다 (현재 {eid}). 게임: 'Entity ID must be non-negative or unavailable'.")
    h = c.number(en, "height", path)
    if h is not None and h <= 0:
        r.error("bad_entity_height", f"{path}.height", f"엔티티 height 는 0보다 커야 합니다 (현재 {h:g}). 게임: 'Entity height must be positive and finite'.")
    eye = c.number(en, "eyeHeight", path, required=False)
    if eid is not None and eid >= 0:
        if eye is None:
            r.error("missing_eye_height", f"{path}.eyeHeight", "entityId 가 0 이상이면 eyeHeight 가 필요합니다 (0 이상 유한값). 게임: 'Entity eye height must be non-negative and finite'. 모르면 entityId 를 -1 로 두세요.")
        elif eye < 0:
            r.error("bad_eye_height", f"{path}.eyeHeight", f"eyeHeight 는 0 이상이어야 합니다 (현재 {eye:g}).")
    w = c.number(en, "width", path, required=False)
    if w is not None and w <= 0:
        r.info("entity_width_unknown", f"{path}.width", "width 가 0 이하이면 게임이 '알 수 없음'으로 읽습니다.")
    if "heading" in en and en["heading"] is not None:
        s = c.string(en, "heading", path, required=False)
        if s is not None and s not in HEADINGS:
            r.warn("unknown_enum", f"{path}.heading", f"heading '{s}' 는 알려진 값이 아닙니다. 게임은 MOB_YAW 로 읽습니다. 가능한 값: {', '.join(HEADINGS)}")
    if "physics" in en and en["physics"] is not None:
        if not isinstance(en["physics"], str):
            r.error("bad_type", f"{path}.physics", "physics 는 문자열 'gravity,airDrag,waterDrag' 여야 합니다.")
    _unknown(r, en, KNOWN_ENTITY, path)
    return info


# ---------------------------------------------------------------- 전체 검증
def validate_shot(data: Any) -> Report:
    """샷 dict 를 검증. 오류(error) = 게임이 거부하거나 샷으로 쓸 수 없는 경우."""
    r = Report()
    c = _Ctx(r)
    if not isinstance(data, dict):
        r.error("not_object", "(root)", "샷 데이터는 JSON 객체({...})여야 합니다 (게임: 'Shot data must be a JSON object').")
        return r

    fmt = c.string(data, "format", "")
    if fmt is not None and fmt != FORMAT:
        r.error("bad_format", "format", f"format 이 '{FORMAT}' 가 아닙니다 (현재 {fmt!r}). 게임: 'Not a ReplayModCinematics shot'.")
    ver = c.integer(data, "version", "")
    if ver is not None:
        if ver > VERSION:
            r.error("newer_version", "version", f"version {ver}: 더 새로운 모드 버전이 저장한 샷입니다. 1.1.4 는 version 1 까지만 읽습니다.")
        elif ver < 1:
            r.error("bad_version", "version", f"알 수 없는 version {ver}.")

    if "name" in data and data["name"] is not None:
        nm = c.string(data, "name", "", required=False)
        if nm is not None:
            if len(nm.strip()) > MAX_NAME_LENGTH:
                r.warn("name_truncated", "name", f"이름이 {MAX_NAME_LENGTH}자를 넘어 게임이 잘라서 읽습니다.")
            if re.search(r"[\x00-\x1f\x7f]", nm):
                r.warn("name_control_chars", "name", "이름에 제어문자가 있어 게임이 제거합니다.")
            if not nm.strip():
                r.info("name_blank", "name", "이름이 비어 있어 라이브러리 목록에는 파일 이름이 표시됩니다.")
    else:
        r.info("name_missing", "name", "name 이 없습니다 (선택 필드). 목록에는 파일 이름이 표시됩니다.")

    if "projectKey" in data and data["projectKey"] is not None:
        pk = c.string(data, "projectKey", "", required=False)
        if pk is not None and pk != "" and not PROJECT_KEY_RE.match(pk):
            r.warn("bad_project_key", "projectKey", "projectKey 는 64자리 소문자 16진수(SHA-256)여야 합니다. 아니면 게임이 무시합니다.")
        elif pk:
            r.info("project_key", "projectKey", "projectKey 가 있습니다. 같은 리플레이에서만 entityId 가 그대로 쓰이고, 다른 리플레이면 엔티티를 UUID 로 다시 찾습니다.")

    path_mode = c.enum(data, "pathMode", "", PATH_MODES, "MANUAL")
    orientation = c.enum(data, "orientation", "", ORIENTATIONS, "CAPTURED")

    manual = c.obj(data, "manualPath", "", required=False)
    orbit = c.obj(data, "orbit", "", required=False)
    coords: List[tuple] = []
    center = None
    if manual is not None:
        coords = _check_manual(c, manual, "manualPath")
    if orbit is not None:
        center = _check_orbit(c, orbit, "orbit")

    # targets
    targets_raw = data.get("targets")
    targets: List[tuple] = []
    if targets_raw is not None:
        if not isinstance(targets_raw, list):
            r.error("bad_type", "targets", "'targets' 는 목록([...])이어야 합니다.")
        else:
            if len(targets_raw) > MAX_TARGETS:
                r.error("too_many_targets", "targets", f"targets 는 최대 {MAX_TARGETS}개입니다 (현재 {len(targets_raw)}).")
            for i, t in enumerate(targets_raw):
                if not isinstance(t, dict):
                    r.error("bad_type", f"targets[{i}]", "target 은 {x,y,z} 객체여야 합니다.")
                    continue
                xyz = _check_xyz(c, t, f"targets[{i}]")
                _unknown(r, t, KNOWN_XYZ, f"targets[{i}]")
                if xyz:
                    targets.append(xyz)
                    _range_warn(r, xyz, f"targets[{i}]")

    follow_enabled = False
    follow = c.obj(data, "follow", "", required=False)
    if follow is not None:
        f = _check_follow(c, follow, "follow")
        follow_enabled = bool(f.get("enabled"))

    entity = c.obj(data, "trackedEntity", "", required=False)
    entity_info = _check_entity(c, entity, "trackedEntity") if entity is not None else None

    if "timing" in data and data["timing"] is not None:
        if not isinstance(data["timing"], dict):
            r.warn("bad_type", "timing", "timing 이 객체가 아니면 게임이 무시합니다 (REALTIME 으로 읽음).")
        else:
            t = data["timing"]
            if "mode" in t and isinstance(t["mode"], str) and t["mode"].upper() not in TIMING_MODES:
                r.warn("unknown_enum", "timing.mode", f"timing.mode '{t['mode']}' 는 알 수 없어 REALTIME 으로 읽힙니다. 가능한 값: {', '.join(TIMING_MODES)}")
            if "spanMillis" in t:
                sp = t["spanMillis"]
                if not _is_num(sp):
                    r.warn("bad_type", "timing.spanMillis", "spanMillis 가 숫자가 아니면 게임이 기본값 10000 으로 읽습니다.")
                elif not (FIT_SPAN_MIN_MS <= sp <= FIT_SPAN_MAX_MS):
                    r.warn("span_clamped", "timing.spanMillis", f"spanMillis 는 {FIT_SPAN_MIN_MS}~{FIT_SPAN_MAX_MS} 로 게임이 보정합니다 (현재 {sp}).")
            if str(t.get("mode", "")).upper() == "FIT" and "spanMillis" not in t:
                r.warn("fit_without_span", "timing.spanMillis", "FIT 인데 spanMillis 가 없어 기본값 10000ms(10초)로 읽힙니다.")
            _unknown(r, t, KNOWN_TIMING, "timing")
    if "look" in data and data["look"] is not None:
        if not isinstance(data["look"], dict):
            r.warn("bad_type", "look", "look 이 객체가 아니면 게임이 무시합니다.")
        else:
            lk = data["look"]
            for key, allowed in (("time", TIME_PRESETS), ("weather", WEATHERS)):
                if key in lk and isinstance(lk[key], str) and lk[key].upper() not in allowed:
                    r.warn("unknown_enum", f"look.{key}", f"look.{key} '{lk[key]}' 는 알 수 없어 RECORDED 로 읽힙니다. 가능한 값: {', '.join(allowed)}")
            if "ticks" in lk and _is_num(lk["ticks"]) and not (0 <= lk["ticks"] <= 23999):
                r.warn("ticks_clamped", "look.ticks", "look.ticks 는 0~23999 로 보정됩니다.")
            _unknown(r, lk, KNOWN_LOOK, "look")

    _unknown(r, data, KNOWN_ROOT, "")

    # ---- 샷 종류 판별 + 의미 검사 (게임 로직: ReForgedPlayIntegration.prepare...)
    is_follow = (path_mode != "ORBIT" and orientation == "TRACK_ENTITY" and follow_enabled)
    if path_mode == "ORBIT":
        r.shot_kind = "orbit"
        if orbit is None:
            r.error("missing_orbit", "orbit", "pathMode 가 ORBIT 인데 'orbit' 항목이 없습니다. (게임은 조용히 MANUAL 로 바꿔 읽어 빈 경로가 됩니다.)")
        if follow_enabled:
            r.info("follow_ignored", "follow.enabled", "pathMode 가 ORBIT 이므로 follow.enabled 는 무시됩니다.")
        if orientation == "TRACK_ENTITY":
            r.info("orientation_ignored", "orientation", "ORBIT 샷에서는 orientation 이 쓰이지 않습니다 (faceCenter 로 방향 결정).")
        if orbit is not None and orbit.get("faceCenter") is True and len(targets) > 1:
            r.info("multi_target", "targets", "faceCenter + targets 2개 이상: 카메라가 targets 를 따라 바라보는 지점을 옮깁니다.")
    elif is_follow:
        r.shot_kind = "follow"
        if entity is None:
            r.error("missing_entity", "trackedEntity",
                    "팔로우 샷인데 'trackedEntity'(촬영 대상 엔티티)가 없습니다. 엔티티 UUID 를 추측해서 만들지 않습니다 - 게임에서 저장한 샘플에서 가져오세요.")
        else:
            if entity_info and entity_info.get("entityId") is not None and entity_info["entityId"] >= 0 and "projectKey" not in data:
                r.info("entity_id_ignored", "trackedEntity.entityId",
                       "projectKey 가 없으면 다른 리플레이 샷으로 취급되어 entityId 는 -1 로 바뀌고, UUID 로 엔티티를 다시 찾습니다.")
            r.info("entity_lookup", "trackedEntity.uuid",
                   "팔로우는 불러온 뒤 UUID 로 '현재 열린 리플레이 월드'에서 엔티티를 찾습니다. 그 시점에 엔티티가 월드에 로드돼 있어야 합니다 (타임라인 커서를 엔티티가 있는 시간에 두세요). 못 찾으면 Focus & Tracking 에서 다시 고르라는 메시지가 나옵니다.")
    else:
        r.shot_kind = "manual"
        if manual is None:
            if orientation == "TRACK_ENTITY" and entity is not None:
                r.warn("follow_not_enabled", "follow.enabled",
                       "orientation=TRACK_ENTITY + trackedEntity 가 있지만 follow.enabled 가 false 입니다. 배치 때 'Follow 를 켜거나 카메라 포인트 2개를 캡처하라'는 오류가 납니다.")
            else:
                r.error("missing_points", "manualPath", "수동 경로 샷인데 'manualPath' 가 없습니다 (카메라 포인트 누락).")
        else:
            n = len(coords)
            declared = manual.get("points")
            if isinstance(declared, list) and len(declared) < 2:
                r.error("need_two_points", "manualPath.points", f"수동 경로는 카메라 포인트가 최소 2개 필요합니다 (현재 {len(declared)}개). 게임 설명: 'You need at least 2 points'.")
            if orientation == "FACE_TARGET" and not targets:
                r.warn("face_target_no_target", "targets", "orientation=FACE_TARGET 인데 targets 가 비어 있습니다. 바라볼 대상이 없어 각 포인트의 yaw/pitch 가 그대로 쓰일 가능성이 큽니다 (미확인).")
            if orientation == "TRACK_ENTITY" and entity is None:
                r.warn("track_entity_no_entity", "trackedEntity", "orientation=TRACK_ENTITY 인데 trackedEntity 가 없습니다.")
            _path_sanity(r, manual, coords)
    if orbit is not None and path_mode == "ORBIT":
        _orbit_sanity(r, orbit, center)
    return r


def _path_sanity(r: Report, manual: dict, coords: List[tuple]) -> None:
    """카메라 이동 경로에서 생길 수 있는 문제 (휴리스틱 경고)."""
    pts = manual.get("points")
    dur = manual.get("durationMillis")
    if not isinstance(pts, list) or len(coords) != len(pts) or len(coords) < 2:
        return
    total = 0.0
    for i in range(1, len(coords)):
        a, b = coords[i - 1], coords[i]
        d = math.dist(a, b)
        total += d
        if d < 1e-6:
            r.warn("duplicate_points", f"manualPath.points[{i}]", f"포인트 {i - 1} 과 {i} 의 위치가 같습니다 (멈춰 있는 구간).")
        pa, pb = pts[i - 1], pts[i]
        if _is_num(pa.get("yaw")) and _is_num(pb.get("yaw")):
            dy = abs(pb["yaw"] - pa["yaw"])
            if dy > 180:
                r.warn("yaw_wrap", f"manualPath.points[{i}].yaw",
                       f"포인트 {i - 1}→{i} 에서 yaw 차이가 {dy:.0f}도입니다. 보간이 반대 방향(긴 쪽)으로 크게 돌 수 있습니다 (미확인: 게임 보간 방식). 각도를 -180~180 안에서 가까운 쪽으로 맞춰 보세요.")
    if _is_num(dur) and dur > 0:
        speed = total / (dur / 1000.0)
        if speed > 60:
            r.warn("fast_path", "manualPath.durationMillis", f"평균 이동 속도가 {speed:.0f} 블록/초 입니다. 매우 빠릅니다 (참고: 서바이벌 비행 약 11 블록/초).")
        if total < 0.5:
            r.warn("tiny_path", "manualPath.points", "전체 이동 거리가 0.5블록 미만입니다. 거의 움직이지 않는 샷입니다.")


def _orbit_sanity(r: Report, orbit: dict, center: Optional[tuple]) -> None:
    try:
        rev = float(orbit["revolutions"])
        dur = float(orbit["durationMillis"])
        rx = max(float(orbit["startRadiusX"]), float(orbit["endRadiusX"]))
    except (KeyError, TypeError, ValueError):
        return
    if dur > 0 and rev > 0:
        deg_per_sec = rev * 360.0 / (dur / 1000.0)
        if deg_per_sec > 90:
            r.warn("fast_orbit", "orbit.revolutions", f"회전 속도가 {deg_per_sec:.0f}도/초 입니다. 멀미 날 수 있어요 (참고: 느린 샷은 보통 10~30도/초).")
        speed = deg_per_sec * math.pi / 180.0 * rx
        if speed > 60:
            r.warn("fast_orbit_linear", "orbit.durationMillis", f"카메라가 초속 약 {speed:.0f} 블록으로 움직입니다.")
