"""카메라 프리셋 8종 (스펙 기능 D). 모두 '검증된 3가지 샷 구조'(orbit / follow / manual path)로만 만듭니다.

프리셋의 숫자(반지름, 높이, 길이 등)는 '연출 기본값'이지 모드가 정한 값이 아닙니다.
촬영 대상의 좌표/엔티티는 항상 사용자가 줘야 하며, 없으면 템플릿을 만듭니다.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

from . import builders as B
from .geometry import orbit_position, parse_angle, r6


class Preset:
    def __init__(self, pid, name_ko, kind, summary_ko, needs, defaults, keywords_ko, build, notes_ko=""):
        self.id = pid
        self.name_ko = name_ko
        self.kind = kind                 # orbit | follow | manual
        self.summary_ko = summary_ko
        self.needs = needs               # 사용자가 꼭 줘야 하는 입력 이름들
        self.defaults = defaults
        self.keywords_ko = keywords_ko
        self.build = build
        self.notes_ko = notes_ko


def _with_defaults(p: Preset, params: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(p.defaults)
    merged.update({k: v for k, v in params.items() if v is not None})
    merged.setdefault("name", p.id)
    return merged


# ---------------------------------------------------------------- 오빗 계열
def _orbit_preset(params):  # center 필수. 나머지는 defaults
    return B.build_orbit(params)


# ---------------------------------------------------------------- 접근/후퇴 (수동 경로 + 대상 바라보기)
def _dolly(params, closer: bool):
    center = B.as_xyz(params.get("center"), "center")
    d0 = B.as_float(params["distance_start"], "distance_start")
    d1 = B.as_float(params["distance_end"], "distance_end")
    if d0 <= 0 or d1 <= 0:
        raise B.BadInput("distance_start / distance_end 는 0보다 커야 합니다.")
    h0 = B.as_float(params.get("height_start", 1.5), "height_start")
    h1 = B.as_float(params.get("height_end", h0), "height_end")
    ang = parse_angle(params.get("bearing", "south"))
    p0 = orbit_position(center, d0, d0, h0, ang)
    p1 = orbit_position(center, d1, d1, h1, ang)
    pts = [{"x": p0[0], "y": p0[1], "z": p0[2]}, {"x": p1[0], "y": p1[1], "z": p1[2]}]
    sub = dict(params)
    sub.update({"points": pts, "look_at": center, "orientation": "FACE_TARGET"})
    return B.build_manual(sub)


def _push_in(params):
    return _dolly(params, True)


def _pull_back(params):
    return _dolly(params, False)


def _entrance(params):
    """던전 입구 전경: 멀고 높은 곳에서 시작해 3점 크레인으로 서서히 내려오며 접근."""
    center = B.as_xyz(params.get("center"), "center")
    ang = parse_angle(params.get("bearing", "south"))
    far = B.as_float(params.get("distance_start", 32), "distance_start")
    near = B.as_float(params.get("distance_end", 14), "distance_end")
    hi = B.as_float(params.get("height_start", 14), "height_start")
    lo = B.as_float(params.get("height_end", 4), "height_end")
    mid_d, mid_h = (far + near) / 2.0, (hi + lo) / 2.0
    pts = []
    for d, h in ((far, hi), (mid_d, mid_h), (near, lo)):
        x, y, z = orbit_position(center, d, d, h, ang)
        pts.append({"x": x, "y": y, "z": z})
    sub = dict(params)
    sub.update({"points": pts, "look_at": center, "orientation": "FACE_TARGET"})
    return B.build_manual(sub)


# ---------------------------------------------------------------- 팔로우 계열
def _follow_factory(default_view):
    def f(params, base=None):
        p = dict(params)
        # side 가 있고 view 가 이미 빠져 있으면(build_preset 가 프리셋 기본 enum 을 뺀 경우) 말한 쪽이 enum 을 고른다.
        if p.get("side") in (None, "") or "view" in p:
            p.setdefault("view", default_view)
        return B.build_follow(p, base)
    return f


PRESETS: Dict[str, Preset] = {}


def _reg(p: Preset):
    PRESETS[p.id] = p


_reg(Preset(
    "character_intro_orbit", "캐릭터 소개용 오빗", "orbit",
    "캐릭터 주변을 천천히 한 바퀴 도는 소개 샷 (center = 캐릭터 가슴 높이 정도의 좌표).",
    ["center"],
    {"radius": 4.0, "height": 0.4, "revolutions": 1.0, "duration_sec": 9, "easing": "SINE_IN_OUT", "clockwise": False, "start_angle": "south"},
    ["소개", "캐릭터 소개", "한 바퀴", "빙글", "회전"], _orbit_preset))
_reg(Preset(
    "character_follow", "캐릭터 추적", "follow",
    "캐릭터 뒤에서 일정 거리를 두고 따라가는 추적 샷.",
    ["entity"],
    {"view": "BACK", "distance": 5.0, "elevation": 12.0, "duration_sec": 9, "smoothing_ms": 600, "focal_point": "BODY"},
    ["추적", "따라가", "팔로우", "뒤에서"], _follow_factory("BACK")))
_reg(Preset(
    "dungeon_entrance_establishing", "던전 입구 전경", "manual",
    "멀고 높은 곳에서 입구 쪽으로 서서히 내려오며 접근하는 3점 크레인 샷 (center = 입구 좌표).",
    ["center"],
    {"distance_start": 32, "distance_end": 14, "height_start": 14, "height_end": 4, "bearing": "south", "duration_sec": 9, "easing": "SINE_IN_OUT"},
    ["던전 입구", "전경", "입구", "확대", "건물"], _entrance,
    "bearing(카메라가 입구의 어느 쪽에 있을지)의 기본값 south 는 추측값입니다. 벽/지형에 카메라가 박히면 east/west/north 로 바꾸세요."))
_reg(Preset(
    "boss_reveal_wide", "보스 등장 와이드샷", "orbit",
    "보스 주변을 넓게 4분의 1 바퀴 돌며 살짝 다가가는 와이드 샷 (center = 보스 위치).",
    ["center"],
    {"radius": 20.0, "radius_end": 14.0, "height": 9.0, "height_end": 6.0, "revolutions": 0.25, "duration_sec": 10, "easing": "EASE_OUT", "clockwise": False, "start_angle": "south"},
    ["보스", "등장", "와이드", "전체", "전경"], _orbit_preset))
_reg(Preset(
    "battle_side", "전투 측면샷", "follow",
    "전투 중인 대상의 옆에서 따라가는 샷. 기본 follow.view 는 게임 enum RIGHT(캐릭터의 실제 왼쪽). 실제 오른쪽은 side=right → enum LEFT.",
    ["entity"],
    {"view": "RIGHT", "distance": 10.0, "elevation": 6.0, "duration_sec": 8, "smoothing_ms": 800, "focal_point": "BODY"},
    ["측면", "옆", "오른쪽", "왼쪽", "전투"], _follow_factory("RIGHT"),
    "기본 view 는 게임 enum RIGHT 입니다. 2026-11-29 게임 확인(RMC 1.1.4): enum RIGHT 는 캐릭터의 왼손(실제 왼쪽), enum LEFT 는 실제 오른쪽입니다. "
    "사용자가 오른쪽/왼쪽을 말하면 이 기본값에 맡기지 말고 side 를 넘기세요. side=right 또는 오른쪽 → enum LEFT, side=left 또는 왼쪽 → enum RIGHT. "
    "view / --view RIGHT 는 게임 enum 을 그대로 넣습니다(변환 없음, 실제 왼쪽)."))
_reg(Preset(
    "slow_push_in", "느린 카메라 접근", "manual",
    "대상 쪽으로 천천히 다가가며 계속 바라보는 샷 (center = 바라볼 대상 좌표).",
    ["center"],
    {"distance_start": 14.0, "distance_end": 5.0, "height_start": 1.8, "bearing": "south", "duration_sec": 8, "easing": "SINE_IN_OUT"},
    ["접근", "확대", "다가", "줌인", "천천히"], _push_in))
_reg(Preset(
    "pull_back", "뒤로 물러나는 카메라", "manual",
    "대상을 바라본 채 뒤로 물러나며 전체를 보여주는 샷 (center = 바라볼 대상 좌표).",
    ["center"],
    {"distance_start": 4.0, "distance_end": 16.0, "height_start": 1.8, "height_end": 4.0, "bearing": "south", "duration_sec": 8, "easing": "SINE_IN_OUT"},
    ["물러", "후퇴", "줌아웃", "뒤로", "빠지"], _pull_back))
_reg(Preset(
    "low_angle_hero", "로우앵글 영웅샷", "orbit",
    "대상보다 낮은 위치에서 올려다보며 4분의 1 바퀴 도는 위압감 있는 샷 (center = 대상 가슴~머리 높이 좌표).",
    ["center"],
    {"radius": 5.0, "height": -1.0, "height_end": -0.5, "revolutions": 0.25, "duration_sec": 7, "easing": "SINE_IN_OUT", "clockwise": False, "start_angle": "south"},
    ["로우앵글", "올려다", "위압", "영웅", "발밑", "아래에서"], _orbit_preset,
    "카메라가 center 보다 낮은 y 에 놓입니다. center 가 땅에서 너무 가까우면 카메라가 땅속에 들어가니 center 의 y 를 확인하세요."))


def list_presets() -> List[Preset]:
    return list(PRESETS.values())


def suggest(text: str) -> List[Preset]:
    """한국어 문장에서 프리셋 후보를 키워드로 고릅니다 (단순 규칙 - 최종 선택은 사람/Codex 가 확인)."""
    scored = []
    for p in PRESETS.values():
        score = sum(1 for k in p.keywords_ko if k in text)
        if score:
            scored.append((score, p))
    scored.sort(key=lambda t: -t[0])
    return [p for _, p in scored]


def build_preset(pid: str, params: Dict[str, Any], base=None) -> Dict[str, Any]:
    if pid not in PRESETS:
        raise B.BadInput(f"알 수 없는 프리셋 '{pid}'. 가능한 값: {', '.join(PRESETS)}")
    p = PRESETS[pid]
    user_set_view = params.get("view") is not None
    user_set_side = params.get("side") not in (None, "")
    merged = _with_defaults(p, params)
    # 프리셋 기본 view 는 게임 enum 이다. 사용자가 쪽만 말하면 그 기본 enum 을 빼고 side 변환을 쓴다.
    if p.kind == "follow" and user_set_side and not user_set_view:
        merged.pop("view", None)
    if p.kind == "follow":
        return p.build(merged, base)
    return p.build(merged)
