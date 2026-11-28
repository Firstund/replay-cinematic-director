"""좌표/각도 계산 (마인크래프트 좌표계). 공식은 모드 코드에서 확인한 것을 그대로 옮겼습니다.

좌표계 (확인: path.LookAtOrientation / OrbitPathGenerator / EntityFollowCamera)
- yaw   : 0 = 남쪽(+Z), 90 = 서쪽(-X), 180/-180 = 북쪽(-Z), -90 = 동쪽(+X).
          카메라가 바라보는 방향 벡터 = (-sin(yaw), cos(yaw)).   yaw = atan2(-dx, dz)
- pitch : 양수 = 아래를 봄, 음수 = 위를 봄.                     pitch = -atan2(dy, 수평거리)
- 오빗 각도: 0 = +X(동쪽) 쪽에 카메라, 90 = +Z(남쪽). 위치 = center + r*(cos a, sin a).
- 오빗 높이(startHeight/endHeight)는 center.y 에 더하는 '상대 높이'입니다.
"""
from __future__ import annotations

import math
from typing import Sequence, Tuple

COMPASS = {  # 오빗/접근 각도 표기 (0=+X 동쪽, 90=+Z 남쪽)
    "east": 0.0, "e": 0.0, "동": 0.0, "동쪽": 0.0,
    "south": 90.0, "s": 90.0, "남": 90.0, "남쪽": 90.0,
    "west": 180.0, "w": 180.0, "서": 180.0, "서쪽": 180.0,
    "north": 270.0, "n": 270.0, "북": 270.0, "북쪽": 270.0,
}


def parse_angle(value) -> float:
    """숫자(도) 또는 동/서/남/북(east/west/south/north) 문자열 -> 오빗 각도(도)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    s = str(value).strip().lower()
    if s in COMPASS:
        return COMPASS[s]
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"각도를 이해할 수 없습니다: {value!r} (숫자 또는 east/south/west/north/동/남/서/북)")


def look_at(frm: Sequence[float], to: Sequence[float]) -> Tuple[float, float]:
    """frm 에서 to 를 바라보는 (yaw, pitch). 같은 위치면 (0, 0)."""
    dx, dy, dz = to[0] - frm[0], to[1] - frm[1], to[2] - frm[2]
    horiz = math.hypot(dx, dz)
    if horiz * horiz + dy * dy < 1e-12:
        return 0.0, 0.0
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = -math.degrees(math.atan2(dy, horiz))
    return yaw, pitch


def unwrap_near(angle: float, reference: float) -> float:
    """angle 을 reference 에 가장 가까운 등가 각도(±360 배수)로 맞춥니다 (보간이 긴 쪽으로 돌지 않게)."""
    while angle - reference > 180:
        angle -= 360
    while angle - reference < -180:
        angle += 360
    return angle


def orbit_position(center: Sequence[float], radius_x: float, radius_z: float, height: float, angle_deg: float):
    a = math.radians(angle_deg)
    return (center[0] + radius_x * math.cos(a), center[1] + height, center[2] + radius_z * math.sin(a))


def r6(v: float) -> float:
    """부동소수 잡음 제거 (1.2246e-16 같은 값 방지)."""
    out = round(float(v), 6)
    return 0.0 if out == 0 else out


def auto_keyframes(duration_ms: int, per_second: float = 6.0, lo: int = 12, hi: int = 240) -> int:
    n = int(round(duration_ms / 1000.0 * per_second))
    n = max(lo, min(hi, n))
    return max(2, min(n, max(2, duration_ms + 1)))
