"""리플레이 카메라 **계획서(plan)** — 이 저장소가 정한 자체 형식입니다.

⚠️ 이 계획서 JSON 은 ReplayMod / ReplayModCinematics 의 파일 형식이 **아닙니다**.
   게임에 직접 넣는 파일이 아니고, `replay_plan.py apply` 가 이 계획서를 읽어서
   이미 게임에서 확인된 timelines.json 모양(camera:position / camera:rotation 키프레임 + timestamp 시간 경로)
   으로만 바꿔 **복사본**에 씁니다. ReplayMod 필드는 새로 만들지 않습니다.

움직임(move) 어휘 — 코드가 실제로 쓸 수 있는 것만:
  follow     옆/뒤/앞에서 일정 거리·높이로 따라감
  push_in    따라가며 점점 다가감 (거리 감소)
  pull_back  따라가며 점점 물러남 (거리 증가)
  crane      따라가며 카메라 높이를 올리거나 내림
  arc        플레이어 주위를 돌며 따라감 (쪽이 바뀜: 예 뒤 → 오른쪽)
  hold       카메라는 한 자리에 멈추고, 고개만 돌려 플레이어를 바라봄

게임 확인 (2026-11-30): follow(실제 오른쪽, 높이 0) — 0초부터든 중간(3초)부터든, 여러 구간 이어 붙이기
(follow → pull_back+높이 상승 체인이 불러와지고 재생됨, 경계 튐 보고 없음).
pull_back / crane: 게임에서 재생은 확인, 단 14칸까지 물러나니 캐릭터가 블록에 가려짐 → 아직 --experimental,
기본 최대 거리 10칸. push_in, arc, hold, 높이 ≠ 0 도 --experimental. 왼쪽/앞/뒤는 확인 전(경고).
가려짐(occlusion)을 자동으로 검사하지는 않습니다 (녹화의 블록 데이터를 읽지 않음) — 경고만 합니다.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import mcpr as M

PLAN_FORMAT = "replay-cinematic-director.replay-plan"
PLAN_VERSION = 1
PLAN_NOTE = ("이 파일은 replay-cinematic-director 의 자체 계획서 형식입니다. "
             "ReplayMod/ReplayModCinematics 파일 형식이 아니므로 게임 폴더에 넣지 마세요. "
             "replay_plan.py apply 로만 사용합니다.")

MOVES = ("follow", "push_in", "pull_back", "crane", "arc", "hold")
MOVE_KO = {
    "follow": "따라가기", "push_in": "다가가기(푸시 인)", "pull_back": "물러나기(풀 백)",
    "crane": "높이 바꾸기(크레인)", "arc": "돌아 나오기(아크)", "hold": "멈춰서 바라보기(고정)",
}
MOVE_HELP = {
    "follow": "side, distance, height 를 유지하며 따라갑니다.",
    "push_in": "distance_from → distance_to (작아짐). 선택: height_from/height_to, ease.",
    "pull_back": "distance_from → distance_to (커짐). 선택: height_from/height_to, ease.",
    "crane": "height_from → height_to (블록, 초점 높이 기준). distance 유지. 선택: ease.",
    "arc": "side_from → side_to (가까운 쪽으로 돎). distance, height 유지. 선택: ease.",
    "hold": "구간 시작 때의 카메라 자리에 멈추고, 방향만 플레이어를 향합니다.",
}
ALLOWED = {
    "follow": {"side", "distance", "height"},
    "push_in": {"side", "distance_from", "distance_to", "height", "height_from", "height_to", "ease"},
    "pull_back": {"side", "distance_from", "distance_to", "height", "height_from", "height_to", "ease"},
    "crane": {"side", "distance", "height_from", "height_to", "ease"},
    "arc": {"side_from", "side_to", "distance", "height", "ease"},
    "hold": {"side", "distance", "height"},
}
COMMON = {"start_sec", "end_sec", "move", "note"}

SIDE_ANGLE = {"front": 0.0, "right": 90.0, "back": 180.0, "left": -90.0}  # 캐릭터 기준 (실제 오른쪽 = 90)
SIDE_KO = {"front": "앞", "right": "오른쪽", "back": "뒤", "left": "왼쪽"}
SIDE_KO_RO = {"front": "앞으로", "right": "오른쪽으로", "back": "뒤로", "left": "왼쪽으로"}
SIDE_VIEW = {"right": "LEFT", "left": "RIGHT", "front": "FRONT", "back": "BACK"}  # 확인된 enum 매핑
_SIDE_ALIASES = {
    "right": "right", "오른쪽": "right", "우측": "right", "실제 오른쪽": "right",
    "left": "left", "왼쪽": "left", "좌측": "left", "실제 왼쪽": "left",
    "back": "back", "behind": "back", "뒤": "back", "뒤쪽": "back", "후방": "back",
    "front": "front", "앞": "front", "정면": "front", "앞쪽": "front",
}
MAX_HEIGHT = 32.0
DEFAULT_MAX_DISTANCE = 10.0  # 제안 조합의 최대 거리. 14칸 풀백에서 블록 가려짐이 게임에서 보고됨
OCCLUSION_WARN_DISTANCE = 10.0
PLAYED_MOVES = {"pull_back", "crane"}  # 게임에서 재생은 확인 (가려짐 주의), 아직 실험 플래그 필요
SPEED_WARN = 80.0  # 블록/초. 게임이 만든 확인된 경로도 급회전 때 초당 약 50칸


class PlanError(M.McprError):
    pass


def norm_side(v: Any, where: str) -> str:
    key = str(v).strip().lower()
    if key in _SIDE_ALIASES:
        return _SIDE_ALIASES[key]
    raise PlanError(f"{where}: 쪽 '{v}' 를 모릅니다. right/left/front/back (오른쪽/왼쪽/앞/뒤) 중 하나.")


def _num(seg: Dict[str, Any], key: str, where: str, lo: float, hi: float) -> Optional[float]:
    if key not in seg:
        return None
    v = seg[key]
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        raise PlanError(f"{where}: {key} 는 숫자여야 합니다.")
    if not lo <= v <= hi:
        raise PlanError(f"{where}: {key} 는 {lo:g} ~ {hi:g} 사이여야 합니다.")
    return float(v)


# ------------------------------------------------------------------ 계획서 검사/정규화
def normalize(plan: Any) -> Dict[str, Any]:
    """계획서를 검사하고 내부 형태로 바꿉니다. 문제 있으면 PlanError(한국어)."""
    if not isinstance(plan, dict):
        raise PlanError("계획서는 JSON 객체여야 합니다.")
    if plan.get("format") != PLAN_FORMAT:
        raise PlanError(f'"format" 이 "{PLAN_FORMAT}" 이 아닙니다. (ReplayMod/RMC 파일을 넣은 건 아닌지 확인하세요.)')
    if plan.get("version") != PLAN_VERSION:
        raise PlanError(f"version {plan.get('version')} 은 모릅니다 (지원: {PLAN_VERSION}).")
    allowed_top = {"format", "format_note", "version", "title", "request", "kind", "target", "segments"}
    extra = set(plan) - allowed_top
    if extra:
        raise PlanError(f"모르는 최상위 키: {sorted(extra)}")
    target = str(plan.get("target", "player")).strip()
    if target.lower() not in ("player", "플레이어"):
        raise M.Unsupported("target 은 \"player\"(녹화한 플레이어)만 됩니다. 다른 엔티티는 지원하지 않습니다.")
    kind = plan.get("kind", "concrete")
    if kind not in ("concrete", "abstract"):
        raise PlanError('kind 는 "concrete" 또는 "abstract".')
    segs = plan.get("segments")
    if not isinstance(segs, list) or not segs:
        raise PlanError("segments 가 비어 있습니다.")
    if len(segs) > 12:
        raise PlanError("구간은 12개까지만.")
    out: List[Dict[str, Any]] = []
    prev: Optional[Dict[str, Any]] = None
    for i, seg in enumerate(segs, 1):
        where = f"구간 {i}"
        if not isinstance(seg, dict):
            raise PlanError(f"{where}: 객체여야 합니다.")
        move = seg.get("move")
        if move not in MOVES:
            raise PlanError(f"{where}: move '{move}' 는 어휘에 없습니다. 가능: {', '.join(MOVES)}")
        extra = set(seg) - COMMON - ALLOWED[move]
        if extra:
            raise PlanError(f"{where}({move}): 쓸 수 없는 키 {sorted(extra)}. 가능: {sorted(ALLOWED[move] | COMMON)}")
        s = _num(seg, "start_sec", where, 0, 24 * 3600)
        e = _num(seg, "end_sec", where, 0, 24 * 3600)
        if s is None or e is None:
            raise PlanError(f"{where}: start_sec, end_sec 가 필요합니다.")
        s_ms, e_ms = int(round(s * 1000)), int(round(e * 1000))
        if e_ms - s_ms < 200:
            raise PlanError(f"{where}: 구간이 너무 짧습니다 (0.2초 이상).")
        if prev is not None and s_ms != prev["end_ms"]:
            raise PlanError(f"{where}: 시작({s:g}초)이 앞 구간 끝({prev['end_ms']/1000:g}초)과 같아야 합니다 (빈틈/겹침 불가).")
        # 이전 구간 끝 값 상속
        p_side = prev["side_to"] if prev else None
        p_dist = prev["dist_to"] if prev else M.DEFAULT_DISTANCE
        p_h = prev["h_to"] if prev else 0.0
        ease = seg.get("ease", "smooth")
        if ease not in ("smooth", "linear"):
            raise PlanError(f"{where}: ease 는 smooth 또는 linear.")
        d = _num(seg, "distance", where, 1.0, 64.0)
        h = _num(seg, "height", where, -MAX_HEIGHT, MAX_HEIGHT)
        if move == "arc":
            sf = norm_side(seg["side_from"], where) if "side_from" in seg else p_side
            if sf is None or "side_to" not in seg:
                raise PlanError(f"{where}(arc): side_from(첫 구간이면 필수), side_to 가 필요합니다.")
            st = norm_side(seg["side_to"], where)
            if sf == st:
                raise PlanError(f"{where}(arc): side_from 과 side_to 가 같습니다. 그럼 follow 를 쓰세요.")
            if {sf, st} in ({"left", "right"}, {"front", "back"}):
                raise PlanError(f"{where}(arc): 정반대 쪽(180°)은 도는 방향이 모호합니다. 두 구간으로 나누세요 (예: 뒤→오른쪽→앞).")
        else:
            sf = norm_side(seg["side"], where) if "side" in seg else p_side
            if sf is None:
                raise PlanError(f"{where}: 첫 구간에는 side 가 필요합니다.")
            st = sf
        if move in ("push_in", "pull_back"):
            d0 = _num(seg, "distance_from", where, 1.0, 64.0)
            d1 = _num(seg, "distance_to", where, 1.0, 64.0)
            d0 = p_dist if d0 is None else d0
            if d1 is None:
                raise PlanError(f"{where}({move}): distance_to 가 필요합니다.")
            if move == "push_in" and not d1 < d0:
                raise PlanError(f"{where}(push_in): distance_to({d1:g}) 는 distance_from({d0:g}) 보다 작아야 합니다.")
            if move == "pull_back" and not d1 > d0:
                raise PlanError(f"{where}(pull_back): distance_to({d1:g}) 는 distance_from({d0:g}) 보다 커야 합니다.")
            if h is not None and ("height_from" in seg or "height_to" in seg):
                raise PlanError(f"{where}: height 와 height_from/height_to 는 같이 쓰지 마세요.")
            h0 = _num(seg, "height_from", where, -MAX_HEIGHT, MAX_HEIGHT)
            h1 = _num(seg, "height_to", where, -MAX_HEIGHT, MAX_HEIGHT)
            h0 = (h if h is not None else p_h) if h0 is None else h0
            h1 = h0 if h1 is None else h1
            if h is not None:
                h0 = h1 = h
        elif move == "crane":
            d0 = d1 = p_dist if d is None else d
            h0 = _num(seg, "height_from", where, -MAX_HEIGHT, MAX_HEIGHT)
            h1 = _num(seg, "height_to", where, -MAX_HEIGHT, MAX_HEIGHT)
            h0 = p_h if h0 is None else h0
            if h1 is None or h1 == h0:
                raise PlanError(f"{where}(crane): height_to 가 필요하고 height_from 과 달라야 합니다.")
        else:  # follow, arc, hold
            d0 = d1 = p_dist if d is None else d
            h0 = h1 = p_h if h is None else h
        out.append({"index": i, "move": move, "start_ms": s_ms, "end_ms": e_ms,
                    "side_from": sf, "side_to": st, "dist_from": d0, "dist_to": d1,
                    "h_from": h0, "h_to": h1, "ease": ease, "note": seg.get("note")})
        prev = out[-1]
    return {"title": plan.get("title") or "", "request": plan.get("request") or "", "kind": kind,
            "segments": out, "start_ms": out[0]["start_ms"], "end_ms": out[-1]["end_ms"]}


def experimental_reasons(n: Dict[str, Any]) -> List[str]:
    """게임에서 확인 안 된 요소 목록. 비어 있으면 확인된 범위(--experimental 불필요)."""
    r: List[str] = []
    segs = n["segments"]
    # 0초가 아닌 시작, 여러 구간 이어 붙이기는 2026-11-30 게임 확인 → 실험 아님
    for s in segs:
        if s["move"] in PLAYED_MOVES:
            r.append(f"구간 {s['index']}: {s['move']}({MOVE_KO[s['move']]}, 재생은 확인됐지만 멀어지면 블록에 가려질 수 있음)")
        elif s["move"] != "follow":
            r.append(f"구간 {s['index']}: {s['move']}({MOVE_KO[s['move']]})")
        if s["h_from"] != 0 or s["h_to"] != 0:
            r.append(f"구간 {s['index']}: 높이 ≠ 0")
    return r


def unverified_notes(n: Dict[str, Any]) -> List[str]:
    """실험은 아니지만 게임 확인 전인 것 (경고만)."""
    r = []
    for s in n["segments"]:
        for side in {s["side_from"], s["side_to"]}:
            if side != "right":
                r.append(f"구간 {s['index']}: {SIDE_KO[side]} 쪽은 게임 확인 전 (확인된 것은 오른쪽뿐)")
    return r


def max_distance(n: Dict[str, Any]) -> float:
    return max(max(s["dist_from"], s["dist_to"]) for s in n["segments"])


def occlusion_notes(n: Dict[str, Any]) -> List[str]:
    """가려짐 경고 (자동 검사 아님: 녹화의 블록 데이터는 읽지 않습니다)."""
    r = []
    for s in n["segments"]:
        far = max(s["dist_from"], s["dist_to"])
        if s["move"] == "pull_back" or far > OCCLUSION_WARN_DISTANCE:
            r.append(f"구간 {s['index']}: 카메라가 {far:g}칸까지 멀어집니다. 사이에 블록(벽, 나무, 지형)이 있으면 캐릭터가 가려질 수 있습니다 "
                     f"(게임에서 14칸까지 물러나는 시험 중 캐릭터가 블록에 가려진 순간이 있었음). 자동 검사는 하지 않으니 게임에서 확인하세요. "
                     f"트인 곳이 아니면 {OCCLUSION_WARN_DISTANCE:g}칸 이하를 권장합니다.")
    return r


def check_max_distance(n: Dict[str, Any], limit: Optional[float]) -> None:
    if limit is not None and max_distance(n) > limit + 1e-9:
        raise PlanError(f"계획의 최대 거리 {max_distance(n):g}칸이 --max-distance {limit:g}칸보다 큽니다.")


# ------------------------------------------------------------------ 키프레임 계산
def _ease(p: float, kind: str) -> float:
    if kind == "linear":
        return p
    return p * p * (3 - 2 * p)


def _lerp(a: float, b: float, p: float) -> float:
    return a + (b - a) * p if a != b else a


def _arc_delta(a: float, b: float) -> float:
    d = (b - a) % 360.0
    return d - 360.0 if d > 180.0 else d


def _dir(side_angle: float, yaw: float, exact_side: Optional[str]) -> Tuple[float, float]:
    if exact_side is not None:  # 확인된 경로와 같은 계산(같은 비트)
        return M._offset(SIDE_VIEW[exact_side], yaw)
    a = math.radians(yaw + side_angle)
    return -math.sin(a), math.cos(a)


def _pose(track: M.PlayerTrack, t_replay: float, seg: Dict[str, Any], p: float,
          fixed: Optional[Tuple[float, float, float]] = None) -> Tuple[List[float], List[float], Tuple[float, float, float]]:
    x, y, z = M._position_at(track, t_replay)
    fx, fy, fz = x, y + M.FOCUS_HEIGHT, z
    e = _ease(p, seg["ease"])
    d = _lerp(seg["dist_from"], seg["dist_to"], e)
    h = _lerp(seg["h_from"], seg["h_to"], e)
    if fixed is not None:
        ex, ey, ez = fixed
    else:
        if seg["side_from"] == seg["side_to"]:
            ox, oz = _dir(0, M._yaw_at(track, t_replay), seg["side_from"])
        else:
            a0 = SIDE_ANGLE[seg["side_from"]]
            ang = a0 + _arc_delta(a0, SIDE_ANGLE[seg["side_to"]]) * e
            ox, oz = _dir(ang, M._yaw_at(track, t_replay), None)
        ex, ey, ez = fx + ox * d, fy + h, fz + oz * d
    yaw = math.degrees(math.atan2(-(fx - ex), (fz - ez)))
    dy = ey - fy
    if dy == 0:
        pitch = -0.0
    else:
        pitch = math.degrees(math.atan2(dy, math.hypot(fx - ex, fz - ez)))  # 양수 = 아래를 봄
    return [yaw, pitch, 0.0], [ex, ey - M.CAMERA_EYE, ez], (ex, ey, ez)


def build_plan_timeline(track: M.PlayerTrack, n: Dict[str, Any]) -> Dict[str, Any]:
    """정규화된 계획서 → timelines.json 의 "" (확인된 모양 그대로)."""
    S, E = n["start_ms"], n["end_ms"]
    kfs: List[Dict[str, Any]] = []
    prev_yaw: Optional[float] = None
    for si, seg in enumerate(n["segments"]):
        L = seg["end_ms"] - seg["start_ms"]
        cnt = M.keyframe_count(L)
        fixed = None
        if seg["move"] == "hold":
            fixed = _pose(track, seg["start_ms"], seg, 0.0)[2]
        for k in range(cnt):
            if si > 0 and k == 0:
                continue  # 경계는 앞 구간의 마지막 키프레임과 같은 시각 → 한 번만
            local = round(k * L / (cnt - 1))
            t_path = seg["start_ms"] - S + local
            rot, pos, _ = _pose(track, seg["start_ms"] + local, seg, local / L, fixed)
            if prev_yaw is not None:
                while rot[0] - prev_yaw > 180:
                    rot[0] -= 360
                while rot[0] - prev_yaw < -180:
                    rot[0] += 360
            prev_yaw = rot[0]
            if kfs and t_path <= kfs[-1]["time"]:
                continue
            kfs.append({"time": t_path, "properties": {"camera:rotation": rot, "camera:position": pos}})
    D = E - S
    return {"": [
        {"keyframes": [{"time": 0, "properties": {"timestamp": S}}, {"time": D, "properties": {"timestamp": E}}],
         "segments": [0], "interpolators": [{"type": "linear", "properties": ["timestamp"]}]},
        {"keyframes": kfs, "segments": [0] * (len(kfs) - 1),
         "interpolators": [{"type": {"type": "catmull-rom-spline", "alpha": 0.5},
                            "properties": ["camera:rotation", "camera:position"]}]},
    ]}


def boundary_jumps(track: M.PlayerTrack, n: Dict[str, Any]) -> List[str]:
    """구간 경계에서 앞 구간 끝과 다음 구간 시작의 카메라 자리가 다르면 오류 문장."""
    errs = []
    segs = n["segments"]
    for a, b in zip(segs, segs[1:]):
        t = a["end_ms"]
        fa = _pose(track, a["start_ms"], a, 0.0)[2] if a["move"] == "hold" else None
        pa = _pose(track, t, a, 1.0, fa)[2]
        fb = _pose(track, b["start_ms"], b, 0.0)[2] if b["move"] == "hold" else None
        pb = _pose(track, t, b, 0.0, fb)[2]
        gap = math.dist(pa, pb)
        if gap > 0.75:
            errs.append(f"구간 {a['index']}→{b['index']} ({t/1000:g}초): 카메라가 {gap:.1f}칸 튑니다. "
                        "다음 구간의 쪽/거리/높이를 앞 구간 끝과 맞추거나(생략하면 이어받음), 사이에 arc/crane 구간을 넣으세요.")
    return errs


def speed_report(tl: Dict[str, Any]) -> Tuple[float, float]:
    kf = tl[""][1]["keyframes"]
    best, at = 0.0, 0.0
    for a, b in zip(kf, kf[1:]):
        dt = (b["time"] - a["time"]) / 1000.0
        v = math.dist(a["properties"]["camera:position"], b["properties"]["camera:position"]) / dt
        if v > best:
            best, at = v, a["time"] / 1000.0
    return best, at


# ------------------------------------------------------------------ 한국어 설명
def _fmt(v: float) -> str:
    return f"{v:g}"


def describe_segment(s: Dict[str, Any], plan_experimental: bool = False) -> str:
    rng = f"{s['start_ms']/1000:g}~{s['end_ms']/1000:g}초"
    side = SIDE_KO[s["side_from"]]
    h = "" if s["h_from"] == s["h_to"] == 0 else (
        f", 높이 {_fmt(s['h_from'])}칸" if s["h_from"] == s["h_to"] else f", 높이 {_fmt(s['h_from'])}→{_fmt(s['h_to'])}칸")
    m = s["move"]
    if m == "follow":
        body = f"{side}에서 {_fmt(s['dist_from'])}칸 떨어져 따라가기{h}"
    elif m in ("push_in", "pull_back"):
        verb = "다가가기" if m == "push_in" else "물러나기"
        body = f"{side}에서 따라가며 {_fmt(s['dist_from'])}→{_fmt(s['dist_to'])}칸으로 {verb}{h}"
    elif m == "crane":
        updown = "올라가기" if s["h_to"] > s["h_from"] else "내려가기"
        body = f"{side}에서 {_fmt(s['dist_from'])}칸 떨어져 따라가며 높이 {_fmt(s['h_from'])}→{_fmt(s['h_to'])}칸으로 {updown}"
    elif m == "arc":
        body = f"{side}에서 {SIDE_KO_RO[s['side_to']]} 돌아 나오며 따라가기, {_fmt(s['dist_from'])}칸{h}"
    else:
        body = f"{side} {_fmt(s['dist_from'])}칸 자리에 카메라를 멈추고 플레이어를 바라보기{h}"
    plain_follow = m == "follow" and s["h_from"] == s["h_to"] == 0
    if plain_follow and s["side_from"] == "right":
        status = "✅ 게임 확인" if not plan_experimental else "✅ 이 움직임은 확인됨 (계획에 실험 요소 있음)"
    elif plain_follow:
        status = "⚠️ 확인 전"
    elif m in PLAYED_MOVES:
        status = "🎬 게임에서 재생 확인, 단 멀어지면 블록에 가려질 수 있음 (실험 플래그 필요)"
    else:
        status = "🧪 실험"
    return f"{s['index']}. {rng}  [{MOVE_KO[m]}] {body}  ({status})"


def describe_plan(n: Dict[str, Any]) -> List[str]:
    lines = []
    if n["title"]:
        lines.append(f"계획: {n['title']}")
    if n["request"]:
        lines.append(f"요청: {n['request']}")
    lines.append(f"대상: 녹화한 플레이어 / 구간 {n['start_ms']/1000:g}~{n['end_ms']/1000:g}초")
    exp = bool(experimental_reasons(n))
    lines += ["  " + describe_segment(s, exp) for s in n["segments"]]
    return lines


# ------------------------------------------------------------------ 고정 조합 (추상 요청용)
def _r(v: float) -> float:
    return round(v, 2)


def suggest_combos(start_sec: float, end_sec: float, side: str = "right", request: str = "",
                   max_dist: float = DEFAULT_MAX_DISTANCE) -> List[Tuple[str, Dict[str, Any]]]:
    """추상적인 요청("할리우드처럼")에 내놓는 고정 조합 3개. 모두 실험 요소 포함.
    max_dist: 물러나기/다가가기의 가장 먼 거리 (기본 10칸, 가려짐 줄이기)."""
    side = norm_side(side, "side")
    if end_sec - start_sec < 2:
        raise PlanError("조합은 2초 이상 구간에서만 만듭니다.")
    if not 9 <= max_dist <= 64:
        raise PlanError("--max-distance 는 9 ~ 64 칸 사이로 주세요 (기본 따라가기 거리가 8칸).")
    far = round(float(max_dist), 2)
    S, E, L = start_sec, end_sec, end_sec - start_sec
    m1, m2, m3 = _r(S + L * 0.5), _r(S + L * 0.4), _r(S + L * 0.6)
    arc_from = "back" if side in ("right", "left") else "right"

    def plan(title, segs):
        return {"format": PLAN_FORMAT, "format_note": PLAN_NOTE, "version": PLAN_VERSION, "title": title,
                "request": request, "kind": "abstract", "target": "player", "segments": segs}
    return [
        ("A_follow_then_pullback_rise", plan(f"A. {SIDE_KO[side]} 추적 → 물러나며 상승 (엔딩 느낌)", [
            {"start_sec": S, "end_sec": m1, "move": "follow", "side": side, "distance": 8, "height": 0},
            {"start_sec": m1, "end_sec": E, "move": "pull_back", "distance_to": far, "height_from": 0, "height_to": 4},
        ])),
        ("B_pushin_then_follow", plan(f"B. 멀리 위에서 다가가며 시작 → {SIDE_KO[side]} 추적 (등장 느낌)", [
            {"start_sec": S, "end_sec": m2, "move": "push_in", "side": side, "distance_from": far, "distance_to": 8,
             "height_from": 3, "height_to": 0},
            {"start_sec": m2, "end_sec": E, "move": "follow"},
        ])),
        ("C_arc_then_follow", plan(f"C. {SIDE_KO[arc_from]}에서 {SIDE_KO_RO[side]} 돌아 나옴 → 추적 (공개 느낌)", [
            {"start_sec": S, "end_sec": m3, "move": "arc", "side_from": arc_from, "side_to": side, "distance": 8, "height": 1},
            {"start_sec": m3, "end_sec": E, "move": "crane", "height_to": 0},
        ])),
    ]


def load_plan(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise PlanError(f"계획서 파일이 없습니다: {path}")
    except json.JSONDecodeError as e:
        raise PlanError(f"계획서 JSON 을 읽지 못했습니다: {e}")


def dump_plan(plan: Dict[str, Any]) -> str:
    return json.dumps(plan, ensure_ascii=False, indent=2) + "\n"


def slug(text: str) -> str:
    s = re.sub(r"[^0-9A-Za-z_-]+", "-", text).strip("-")
    return s[:40] or "plan"


# ------------------------------------------------------------------ 복사본에 적용
def apply_plan(plan: Dict[str, Any], source: Path, out_dir: Path, *, experimental: bool,
               out_name: Optional[str] = None, name_hint: str = "plan", max_dist: Optional[float] = None) -> Tuple[M.CopyResult, Dict[str, Any], List[str]]:
    n = normalize(plan)
    check_max_distance(n, max_dist)
    reasons = experimental_reasons(n)
    if reasons and not experimental:
        raise M.Unsupported("게임에서 확인 안 된 요소가 있어 --experimental 이 필요합니다: " + "; ".join(reasons))
    notes = [f"실험: {r}" for r in reasons] + unverified_notes(n) + occlusion_notes(n)

    def build(track: M.PlayerTrack, replay_ms: Optional[int]) -> Dict[str, Any]:
        M.check_window(track, n["start_ms"], n["end_ms"] - n["start_ms"], replay_ms)
        jumps = boundary_jumps(track, n)
        if jumps:
            raise PlanError(" / ".join(jumps))
        tl = build_plan_timeline(track, n)
        v, at = speed_report(tl)
        if v > SPEED_WARN:
            notes.append(f"카메라가 {at:g}초 근처에서 초당 {v:.0f}칸으로 매우 빠르게 움직입니다 (멀미 주의).")
        return tl

    name = out_name or f"{Path(source).stem}.plan-{slug(name_hint)}.mcpr"
    res = M.write_timeline_copy(source, out_dir, name, build)
    return res, n, notes


def preview_with_track(plan: Dict[str, Any], track: M.PlayerTrack, replay_ms: Optional[int]) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """읽기 전용 미리보기: (정규화, 오류, 알림)."""
    n = normalize(plan)
    errs: List[str] = []
    notes: List[str] = []
    try:
        M.check_window(track, n["start_ms"], n["end_ms"] - n["start_ms"], replay_ms)
    except M.McprError as e:
        errs.append(str(e))
    if not errs:
        errs += boundary_jumps(track, n)
    if not errs:
        tl = build_plan_timeline(track, n)
        bad = M.validate_timelines(tl)
        errs += bad
        v, at = speed_report(tl)
        notes.append(f"키프레임 {len(tl[''][1]['keyframes'])}개, 가장 빠른 카메라 속도 초당 {v:.1f}칸 ({at:g}초 근처)")
        if v > SPEED_WARN:
            notes.append("매우 빠른 구간이 있습니다 (멀미 주의). 참고: 확인된 오른쪽 추적도 급회전 때 초당 약 50칸.")
    return n, errs, notes
