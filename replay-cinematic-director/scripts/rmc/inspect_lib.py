"""샷 분석 (기능 A): 사람이 읽을 요약 + 구조화된 dict. 읽기 전용."""
from __future__ import annotations

import math
from typing import Any, Dict, List

from . import schema
from .follow_view import view_caption
from .geometry import orbit_position

UNCERTAIN_ALWAYS = [
    "이동 속도(블록/초, 도/초)는 JSON 값으로 계산한 '이론값'입니다. 실제 카메라 속도는 이징/보간/Fix Clipping 에 따라 달라질 수 있습니다.",
    "카메라 시작/끝 위치(오빗)는 모드의 OrbitPathGenerator 공식으로 계산했습니다. 팔로우 샷은 엔티티 위치에 따라 달라져 계산하지 않습니다.",
]


def _get(d: Any, k: str, default=None):
    return d.get(k, default) if isinstance(d, dict) else default


def describe(data: Any) -> Dict[str, Any]:
    rep = schema.validate_shot(data)
    out: Dict[str, Any] = {"kind": rep.shot_kind, "valid": rep.ok, "uncertain": list(UNCERTAIN_ALWAYS)}
    if not isinstance(data, dict):
        out["summary"] = ["(JSON 객체가 아닙니다)"]
        out["report"] = rep
        return out
    s: List[str] = []
    s.append(f"이름: {data.get('name', '(없음)')!r}")
    kind_ko = {"orbit": "오빗 (Orbit)", "follow": "팔로우 (Follow)", "manual": "수동 경로 (Manual Path)"}.get(rep.shot_kind, "알 수 없음")
    s.append(f"샷 종류: {kind_ko}   [pathMode={data.get('pathMode')}, orientation={data.get('orientation')}]")
    if data.get("projectKey"):
        s.append("projectKey: 있음 (특정 리플레이에 묶인 샷)")
    else:
        s.append("projectKey: 없음 (어느 리플레이에서든 불러올 수 있음; 엔티티는 UUID 로 다시 찾음)")

    ob = _get(data, "orbit")
    if isinstance(ob, dict) and data.get("pathMode") == "ORBIT":
        c = _get(ob, "center", {})
        try:
            ctr = (float(c["x"]), float(c["y"]), float(c["z"]))
            rev = float(ob["revolutions"])
            dur = float(ob["durationMillis"])
            sign = -1.0 if ob["clockwise"] else 1.0
            a0 = float(ob["startAngleDegrees"])
            a1 = a0 + sign * 360.0 * rev
            p0 = orbit_position(ctr, float(ob["startRadiusX"]), float(ob["startRadiusZ"]), float(ob["startHeight"]), a0)
            p1 = orbit_position(ctr, float(ob["endRadiusX"]), float(ob["endRadiusZ"]), float(ob["endHeight"]), a1)
            s.append(f"중심(바라보는 점): x={ctr[0]:g}, y={ctr[1]:g}, z={ctr[2]:g}")
            s.append(f"반지름: {ob['startRadiusX']:g}×{ob['startRadiusZ']:g} → {ob['endRadiusX']:g}×{ob['endRadiusZ']:g}")
            s.append(f"카메라 높이(중심 기준): {ob['startHeight']:g} → {ob['endHeight']:g}")
            s.append(f"회전: {rev:g} 바퀴 ({rev * 360:g}도), 방향 {'CW(각도 감소)' if ob['clockwise'] else 'CCW(각도 증가)'}, 시작 각도 {a0:g}도")
            s.append(f"카메라 시작 위치: ({p0[0]:.2f}, {p0[1]:.2f}, {p0[2]:.2f})  →  끝 위치: ({p1[0]:.2f}, {p1[1]:.2f}, {p1[2]:.2f})")
            s.append(f"길이: {dur / 1000:g}초, keyframes {ob['keyframes']}, easing {ob['easing']}, faceCenter={ob['faceCenter']}")
            if dur > 0:
                s.append(f"평균 회전 속도(이론): {rev * 360 / (dur / 1000):.1f} 도/초")
            out["orbit"] = {"start": p0, "end": p1}
        except (KeyError, TypeError, ValueError):
            s.append("오빗 항목을 해석하지 못했습니다 (필드 누락/형식 오류).")
    mp = _get(data, "manualPath")
    if isinstance(mp, dict) and rep.shot_kind == "manual":
        pts = _get(mp, "points", [])
        s.append(f"카메라 포인트: {len(pts) if isinstance(pts, list) else '?'}개, 길이 {_ms(_get(mp, 'durationMillis'))}, keyframes {_get(mp, 'keyframes')}, easing {_get(mp, 'easing')}")
        if isinstance(pts, list):
            total = 0.0
            for i, p in enumerate(pts):
                if not isinstance(p, dict):
                    continue
                extra = ""
                if p.get("holdMillis"):
                    extra += f", 대기 {p['holdMillis']}ms"
                if p.get("speed") not in (None, 1, 1.0):
                    extra += f", 속도배율 {p['speed']}"
                s.append(f"  - 포인트 {i}: ({_f(p.get('x'))}, {_f(p.get('y'))}, {_f(p.get('z'))}) yaw={_f(p.get('yaw'))} pitch={_f(p.get('pitch'))} roll={_f(p.get('roll'))}{extra}")
                if i and isinstance(pts[i - 1], dict):
                    try:
                        total += math.dist([pts[i - 1][k] for k in "xyz"], [p[k] for k in "xyz"])
                    except (KeyError, TypeError):
                        pass
            d = _get(mp, "durationMillis")
            if isinstance(d, (int, float)) and d > 0 and total > 0:
                s.append(f"경로 길이(포인트 직선 합): {total:.1f}블록, 평균 {total / (d / 1000):.1f}블록/초 (이론)")
    fo = _get(data, "follow")
    if rep.shot_kind == "follow" and isinstance(fo, dict):
        s.append(f"팔로우: 방향 {view_caption(fo.get('view'))}, 거리 {fo.get('distance')}→{fo.get('endDistance', fo.get('distance'))}, 고도각 {fo.get('startElevationDegrees')}→{fo.get('endElevationDegrees')}도, "
                 f"초점 {fo.get('focalPoint')}, 부드럽게(smoothing) {fo.get('smoothingMillis', 0)}ms, 길이 {_ms(fo.get('durationMillis'))}, keyframes {fo.get('keyframes')}")
    en = _get(data, "trackedEntity")
    if isinstance(en, dict):
        s.append(f"촬영 대상 엔티티: 이름 {en.get('name')!r}, UUID {en.get('uuid')}, entityId {en.get('entityId')}, heading {en.get('heading', 'MOB_YAW(기본)')}")
    tg = _get(data, "targets", [])
    if tg:
        s.append("바라볼 대상 좌표(targets): " + ", ".join(f"({_f(t.get('x'))}, {_f(t.get('y'))}, {_f(t.get('z'))})" for t in tg if isinstance(t, dict)))
    tm = _get(data, "timing")
    if isinstance(tm, dict):
        s.append(f"시간 처리(timing): {tm.get('mode')}" + (f", 녹화본 {tm['spanMillis'] / 1000:g}초 구간을 샷 길이에 맞춰 재생" if tm.get('mode') == 'FIT' and 'spanMillis' in tm else ""))
    else:
        s.append("시간 처리(timing): REALTIME (기본, 파일에 없음) - 샷 시작 리플레이 시간은 파일에 저장되지 않고 '타임라인 커서/현재 리플레이 시간'에서 시작합니다.")
    lk = _get(data, "look")
    if isinstance(lk, dict):
        s.append(f"룩(look): 시간대 {lk.get('time')}, 날씨 {lk.get('weather')} (미리보기/렌더에서만 적용)")
    unknown = sorted(k for k in data if k not in schema.KNOWN_ROOT)
    if unknown:
        s.append(f"미확인 필드(보존됨): {unknown}")
    out["summary"] = s
    out["report"] = rep
    return out


def _f(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def _ms(v) -> str:
    return f"{v / 1000:g}초" if isinstance(v, (int, float)) and not isinstance(v, bool) else "?"
