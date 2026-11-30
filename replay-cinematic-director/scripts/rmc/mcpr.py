"""ReplayMod 녹화 파일(.mcpr)의 **복사본**에 카메라 경로(timelines.json)를 넣습니다.

2026-11-30 게임(ReplayMod 1.21-2.6.28, Minecraft 1.21.1)에서 확인한 범위
- 실제 리플레이 복사본의 timelines.json 만 바꾼 파일이 정상으로 열렸고,
  카메라가 녹화한 플레이어(sune5)를 시작(0초)부터 6초간 실제 오른쪽에서 따라갔습니다.
- 그 밖의 것(0초가 아닌 시작, 다른 엔티티, 중간 차원 이동)은 게임에서 확인하지 않았습니다.

안전 규칙 (코드로 강제)
1. 원본 .mcpr 은 읽기 전용('rb')으로만 엽니다. 원본에 쓰는 코드는 없습니다.
2. 먼저 원본을 통째로 복제(clone)하고 sha256 이 같은지 확인한 뒤, 그 복제본만 읽습니다.
3. 새 zip 은 임시 파일에 쓰고 검증(zip 검사, 다른 항목 CRC 동일, 스키마 검사)을 통과해야만
   최종 이름으로 옮깁니다. 이미 있는 파일은 덮어쓰지 않습니다(이름 뒤에 -2, -3 ...).
4. 끝나면 원본 sha256 을 다시 재서 처음과 같은지 확인합니다.

timelines.json 스키마는 실제 파일(ReplayMod 가 직접 쓴 것)과 ReplayModCinematics 1.1.4
ReplayModCameraTimeline 역컴파일에서 확인한 모양만 씁니다. 새 필드를 만들지 않습니다.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import re
import shutil
import struct
import uuid as uuidlib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import follow_view as FV

# ------------------------------------------------------------------ 상수
SUPPORTED_PROTOCOLS = {767}          # Minecraft 1.21 / 1.21.1 (실제 파일 protocol 767)
TIMELINES = "timelines.json"
REQUIRED_ENTRIES = ("metaData.json", "recording.tmcpr")

# 1.21.1(767) 패킷 ID. 실제 녹화에서 확인한 것만 해석합니다.
LOGIN_SUCCESS = 0x02                 # login: UUID, 이름
CONFIG_FINISH = 0x03                 # config → play
PLAY_START_CONFIG = 0x69             # play → config
PLAY_SPAWN_ENTITY = 0x01
PLAY_LOGIN = 0x2B
PLAY_MOVE = 0x2E
PLAY_MOVE_ROT = 0x2F
PLAY_REMOVE_ENTITIES = 0x42
PLAY_RESPAWN = 0x47
PLAY_HEAD_ROT = 0x48
PLAY_TELEPORT = 0x70

# RMC 1.1.4 Follow 와 같게 맞춘 값 (실제 게임 경로와 대조: findings / samples/real)
FOCUS_HEIGHT = 1.8 * 0.5 * 0.8      # RMC BODY 초점 높이 0.72 (발 기준, 실제 게임 경로와 대조)
CAMERA_EYE = 1.62                    # 저장된 카메라 y = 초점 y - 1.62 (사용자 경로에서 확인)
KEYFRAMES_PER_SECOND = 6.0           # 6초 → 36개 (게임에서 확인한 파일과 같음)
DEFAULT_DISTANCE = 8.0

SIDE_WORDS = {"LEFT": "실제 오른쪽", "RIGHT": "실제 왼쪽", "BACK": "뒤", "FRONT": "앞"}
VERIFIED_VIEWS = {"LEFT"}            # 게임 확인: 말한 오른쪽(enum LEFT) 만


class McprError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 쉬운 오류."""


class Unsupported(McprError):
    """아직 지원하지 않는(또는 게임에서 확인 안 된) 요청."""


# ------------------------------------------------------------------ 파일 도우미
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        cand = path.with_name(f"{path.stem}-{i}{path.suffix}")
        if not cand.exists():
            return cand
    raise McprError(f"{path} 이름이 너무 많이 겹칩니다.")


def _move_no_overwrite(src: Path, dst: Path) -> None:
    """dst 가 이미 있으면 실패. (POSIX: hard link, Windows: rename 은 원래 덮어쓰지 않음)"""
    if dst.exists():
        raise McprError(f"{dst} 가 이미 있어서 덮어쓰지 않았습니다.")
    if os.name == "nt":
        os.rename(src, dst)
        return
    try:
        os.link(src, dst)
    except OSError:
        # 링크가 안 되는 파일시스템: 존재 확인 후 rename (위에서 이미 확인)
        os.rename(src, dst)
        return
    os.unlink(src)


def same_file(a: Path, b: Path) -> bool:
    try:
        if a.resolve() == b.resolve():
            return True
        return b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


# ------------------------------------------------------------------ 패킷 해석
def _varint(b: bytes, i: int) -> Tuple[int, int]:
    n = s = 0
    while True:
        if i >= len(b):
            raise McprError("녹화 패킷이 중간에 끊겼습니다.")
        c = b[i]
        i += 1
        n |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            if n >= 1 << 31:
                n -= 1 << 32
            return n, i
        if s > 35:
            raise McprError("녹화 패킷의 VarInt 가 잘못됐습니다.")


def _string(b: bytes, i: int) -> Tuple[str, int]:
    n, i = _varint(b, i)
    return b[i:i + n].decode("utf-8", "replace"), i + n


def _angle(byte: int) -> float:
    if byte >= 128:
        byte -= 256
    return byte * 360.0 / 256.0


def iter_packets(data: bytes):
    """recording.tmcpr: [int32 BE 시각 ms][int32 BE 길이][패킷] 반복. (시각, 단계, id, 본문) 생성."""
    i = 0
    phase = "login"
    n = len(data)
    while i < n:
        if i + 8 > n:
            raise McprError("recording.tmcpr 끝이 잘려 있습니다.")
        t, length = struct.unpack_from(">ii", data, i)
        i += 8
        if length < 0 or i + length > n:
            raise McprError("recording.tmcpr 패킷 길이가 잘못됐습니다.")
        body = data[i:i + length]
        i += length
        if not body:
            continue
        pid, j = _varint(body, 0)
        yield t, phase, pid, body[j:]
        if phase == "login" and pid == LOGIN_SUCCESS:
            phase = "config"
        elif phase == "config" and pid == CONFIG_FINISH:
            phase = "play"
        elif phase == "play" and pid == PLAY_START_CONFIG:
            phase = "config"


@dataclass
class PlayerTrack:
    name: str
    uuid: str
    entity_ids: List[int] = field(default_factory=list)
    positions: List[Tuple[int, float, float, float]] = field(default_factory=list)   # (ms, x, y, z) 발 위치
    head_yaw: List[Tuple[int, float]] = field(default_factory=list)                   # (ms, 머리 yaw)
    spawns: List[int] = field(default_factory=list)
    removals: List[int] = field(default_factory=list)
    dimensions: List[Tuple[int, str]] = field(default_factory=list)                   # (ms, 차원 이름)
    config_reentries: List[int] = field(default_factory=list)
    presence: List[Tuple[int, bool]] = field(default_factory=list)                    # 순서대로 (ms, 나타남?)

    def summary(self) -> Dict[str, Any]:
        return {
            "name": self.name, "uuid": self.uuid, "entity_ids": self.entity_ids,
            "position_events": len(self.positions), "head_yaw_events": len(self.head_yaw),
            "first_ms": self.positions[0][0] if self.positions else None,
            "last_ms": self.positions[-1][0] if self.positions else None,
            "spawns_ms": self.spawns, "removals_ms": self.removals,
            "dimensions": self.dimensions,
        }


def _parse_login_dimension(body: bytes) -> Optional[str]:
    """play Login(0x2B, 767): eid int, hardcore, 차원 목록, maxPlayers, view, sim, 3 bool, 차원타입, 차원이름."""
    try:
        i = 4 + 1
        count, i = _varint(body, i)
        for _ in range(count):
            _, i = _string(body, i)
        for _ in range(3):
            _, i = _varint(body, i)
        i += 3
        _, i = _varint(body, i)
        name, i = _string(body, i)
        return name
    except Exception:
        return None


def _parse_respawn_dimension(body: bytes) -> Optional[str]:
    try:
        _, i = _varint(body, 0)
        name, _ = _string(body, i)
        return name
    except Exception:
        return None


def extract_player_track(data: bytes) -> PlayerTrack:
    """녹화한 플레이어(Login Success 의 UUID)의 위치/머리 방향 기록을 뽑습니다.

    위치: Spawn Entity / Teleport 는 절대 위치, Move 계열은 1/4096 블록 상대 이동.
    방향: Set Head Rotation(머리 yaw). 녹화에는 몸통 yaw 가 없습니다(게임 Follow 는 몸통 기준).
    """
    track: Optional[PlayerTrack] = None
    target_uuid: Optional[bytes] = None
    current: Optional[int] = None       # 지금 이 플레이어의 entity id
    cur_pos: Optional[List[float]] = None
    for t, phase, pid, body in iter_packets(data):
        if phase == "login":
            if pid == LOGIN_SUCCESS and track is None:
                target_uuid = body[:16]
                name, _ = _string(body, 16)
                track = PlayerTrack(name=name, uuid=str(uuidlib.UUID(bytes=target_uuid)))
            continue
        if track is None:
            raise McprError("녹화에서 플레이어(Login Success)를 찾지 못했습니다.")
        if phase == "config":
            continue
        if pid == PLAY_START_CONFIG:
            track.config_reentries.append(t)
            continue
        if pid == PLAY_LOGIN:
            dim = _parse_login_dimension(body)
            if dim:
                track.dimensions.append((t, dim))
            continue
        if pid == PLAY_RESPAWN:
            dim = _parse_respawn_dimension(body)
            track.dimensions.append((t, dim or "?"))
            continue
        if pid == PLAY_SPAWN_ENTITY:
            eid, i = _varint(body, 0)
            if body[i:i + 16] != target_uuid:
                continue
            i += 16
            _, i = _varint(body, i)  # entity type
            x, y, z = struct.unpack_from(">ddd", body, i)
            current = eid
            if eid not in track.entity_ids:
                track.entity_ids.append(eid)
            track.spawns.append(t)
            track.presence.append((t, True))
            cur_pos = [x, y, z]
            track.positions.append((t, x, y, z))
            track.head_yaw.append((t, _angle(body[i + 24 + 2])))
            continue
        if pid == PLAY_REMOVE_ENTITIES:
            count, i = _varint(body, 0)
            for _ in range(count):
                eid, i = _varint(body, i)
                if current is not None and eid == current:
                    track.removals.append(t)
                    track.presence.append((t, False))
                    current = None
                    cur_pos = None
            continue
        if pid not in (PLAY_MOVE, PLAY_MOVE_ROT, PLAY_HEAD_ROT, PLAY_TELEPORT):
            continue
        eid, i = _varint(body, 0)
        if current is None or eid != current:
            continue
        if pid == PLAY_HEAD_ROT:
            track.head_yaw.append((t, _angle(body[i])))
        elif pid == PLAY_TELEPORT:
            x, y, z = struct.unpack_from(">ddd", body, i)
            cur_pos = [x, y, z]
            track.positions.append((t, x, y, z))
        elif cur_pos is not None:  # 상대 이동
            dx, dy, dz = struct.unpack_from(">hhh", body, i)
            cur_pos = [cur_pos[0] + dx / 4096.0, cur_pos[1] + dy / 4096.0, cur_pos[2] + dz / 4096.0]
            track.positions.append((t, *cur_pos))
    if track is None:
        raise McprError("녹화에서 플레이어(Login Success)를 찾지 못했습니다.")
    if not track.entity_ids:
        raise McprError(f"녹화에서 플레이어 {track.name} 의 엔티티(Spawn Entity)를 찾지 못했습니다.")
    return track


def _position_at(track: PlayerTrack, t: float) -> List[float]:
    ts = [e[0] for e in track.positions]
    i = bisect.bisect_right(ts, t) - 1
    a = track.positions[max(i, 0)]
    if i + 1 < len(track.positions) and track.positions[i + 1][0] > a[0]:
        b = track.positions[i + 1]
        f = (t - a[0]) / (b[0] - a[0])
        return [a[k] + (b[k] - a[k]) * f for k in (1, 2, 3)]
    return list(a[1:])


def _yaw_at(track: PlayerTrack, t: float) -> float:
    ts = [e[0] for e in track.head_yaw]
    i = bisect.bisect_right(ts, t) - 1
    return track.head_yaw[max(i, 0)][1]


# ------------------------------------------------------------------ 타임라인 생성
def keyframe_count(duration_ms: int) -> int:
    n = int(round(duration_ms / 1000.0 * KEYFRAMES_PER_SECOND))
    return max(2, min(n, 600, duration_ms + 1))


def _offset(view: str, yaw_deg: float) -> Tuple[float, float]:
    """RMC EntityFollowCamera.positionCamera 와 같은 수평 방향 (고도 0)."""
    a = math.radians(yaw_deg)
    fx, fz = -math.sin(a), math.cos(a)
    return {"FRONT": (fx, fz), "BACK": (-fx, -fz), "LEFT": (-fz, fx), "RIGHT": (fz, -fx)}[view]


def build_follow_timeline(track: PlayerTrack, *, view: str, start_ms: int, duration_ms: int,
                          distance: float = DEFAULT_DISTANCE) -> Dict[str, Any]:
    """timelines.json 의 "" 값(시간 경로 + 카메라 경로 2개)을 만듭니다."""
    if view not in ("LEFT", "RIGHT", "FRONT", "BACK"):
        raise Unsupported(f"follow.view {view} 는 이 기능에서 지원하지 않습니다 (LEFT/RIGHT/FRONT/BACK 만).")
    if not (isinstance(duration_ms, int) and duration_ms > 0):
        raise McprError("길이(초)는 0보다 커야 합니다.")
    if not (math.isfinite(distance) and 0.5 <= distance <= 128):
        raise McprError("거리는 0.5 ~ 128 블록 사이로 정하세요.")
    if not track.positions or not track.head_yaw:
        raise McprError("플레이어 위치/방향 기록이 없습니다.")
    n = keyframe_count(duration_ms)
    kfs: List[Dict[str, Any]] = []
    prev: Optional[float] = None
    for k in range(n):
        t = round(k * duration_ms / (n - 1))
        x, y, z = _position_at(track, start_ms + t)
        ox, oz = _offset(view, _yaw_at(track, start_ms + t))
        fx, fy, fz = x, y + FOCUS_HEIGHT, z
        cx, cz = fx + ox * distance, fz + oz * distance
        cyaw = math.degrees(math.atan2(-(fx - cx), (fz - cz)))
        if prev is not None:
            while cyaw - prev > 180:
                cyaw -= 360
            while cyaw - prev < -180:
                cyaw += 360
        prev = cyaw
        kfs.append({"time": t, "properties": {"camera:rotation": [cyaw, -0.0, 0.0],
                                               "camera:position": [cx, fy - CAMERA_EYE, cz]}})
    time_path = {
        "keyframes": [{"time": 0, "properties": {"timestamp": start_ms}},
                      {"time": duration_ms, "properties": {"timestamp": start_ms + duration_ms}}],
        "segments": [0],
        "interpolators": [{"type": "linear", "properties": ["timestamp"]}],
    }
    cam_path = {
        "keyframes": kfs,
        "segments": [0] * (n - 1),
        "interpolators": [{"type": {"type": "catmull-rom-spline", "alpha": 0.5},
                           "properties": ["camera:rotation", "camera:position"]}],
    }
    return {"": [time_path, cam_path]}


# ------------------------------------------------------------------ 스키마 검사
def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_timelines(obj: Any) -> List[str]:
    """우리가 쓰는 "" 타임라인이 검증된 모양과 정확히 같은지 봅니다. 오류 목록(빈 목록 = 통과)."""
    errs: List[str] = []
    if not isinstance(obj, dict):
        return ["timelines.json 최상위는 객체여야 합니다."]
    tl = obj.get("")
    if not isinstance(tl, list) or len(tl) != 2:
        return ['"" 타임라인은 경로 2개(시간, 카메라)의 목록이어야 합니다.']
    for idx, p in enumerate(tl):
        if not isinstance(p, dict) or set(p) != {"keyframes", "segments", "interpolators"}:
            errs.append(f"경로 {idx}: 키는 keyframes/segments/interpolators 만 있어야 합니다.")
            return errs
        kf = p["keyframes"]
        if not isinstance(kf, list) or len(kf) < 2:
            errs.append(f"경로 {idx}: 키프레임이 2개 이상이어야 합니다.")
            return errs
        times = [k.get("time") if isinstance(k, dict) else None for k in kf]
        if not all(isinstance(t, int) and not isinstance(t, bool) for t in times):
            errs.append(f"경로 {idx}: time 은 정수(ms)여야 합니다.")
        elif times[0] != 0 or any(b <= a for a, b in zip(times, times[1:])):
            errs.append(f"경로 {idx}: time 은 0 에서 시작해 계속 커져야 합니다.")
        if p["segments"] != [0] * (len(kf) - 1):
            errs.append(f"경로 {idx}: segments 는 0 이 (키프레임 수 - 1) 개여야 합니다.")
        for k in kf:
            if not isinstance(k, dict) or set(k) != {"time", "properties"}:
                errs.append(f"경로 {idx}: 키프레임 키는 time/properties 만.")
                break
    if errs:
        return errs
    tp, cp = tl
    for k in tp["keyframes"]:
        pr = k["properties"]
        if set(pr) != {"timestamp"} or not isinstance(pr["timestamp"], int) or pr["timestamp"] < 0:
            errs.append("시간 경로: properties 는 {timestamp: 0 이상 정수} 만.")
            break
    if tp["interpolators"] != [{"type": "linear", "properties": ["timestamp"]}]:
        errs.append("시간 경로: interpolators 는 linear/timestamp 여야 합니다.")
    for k in cp["keyframes"]:
        pr = k["properties"]
        if set(pr) != {"camera:rotation", "camera:position"}:
            errs.append("카메라 경로: properties 는 camera:rotation, camera:position 만.")
            break
        for key in ("camera:rotation", "camera:position"):
            v = pr[key]
            if not (isinstance(v, list) and len(v) == 3 and all(_num(x) for x in v)):
                errs.append(f"카메라 경로: {key} 는 숫자 3개여야 합니다.")
                break
    if cp["interpolators"] != [{"type": {"type": "catmull-rom-spline", "alpha": 0.5},
                                "properties": ["camera:rotation", "camera:position"]}]:
        errs.append("카메라 경로: interpolators 는 catmull-rom-spline(alpha 0.5) 여야 합니다.")
    if tp["keyframes"][-1]["time"] != cp["keyframes"][-1]["time"]:
        errs.append("시간 경로와 카메라 경로의 끝 시각이 다릅니다.")
    return errs


def dumps_timelines(obj: Dict[str, Any]) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


# ------------------------------------------------------------------ 요청 문장 해석
_NUM = r"(\d+(?:\.\d+)?)"


def _secs(m: Optional[str], s: Optional[str]) -> float:
    return (float(m) if m else 0.0) * 60 + (float(s) if s else 0.0)


def parse_request(text: str) -> Dict[str, Any]:
    """"시작부터 6초간 플레이어를 오른쪽에서 따라가" → {start_ms, duration_ms, side, distance}.
    모르는 부분은 넣지 않습니다(None 아님, 키 없음)."""
    out: Dict[str, Any] = {}
    if not text:
        return out
    s = str(text)
    rng = (re.search(rf"(?<![\d.]){_NUM}\s*초?\s*(?:~|–|-)\s*{_NUM}\s*초", s)
           or re.search(rf"(?<![\d.]){_NUM}\s*초\s*(?:부터|에서)\s*{_NUM}\s*초\s*까지", s))
    if rng and re.search(r"분\s*$", s[:rng.start()]):
        rng = None  # "1분 2초..." 는 아래 일반 규칙으로
    if rng and float(rng.group(2)) > float(rng.group(1)):
        out["start_ms"] = int(round(float(rng.group(1)) * 1000))
        out["duration_ms"] = int(round(float(rng.group(2)) * 1000)) - out["start_ms"]
    else:
        rng = None
    if rng is None and re.search(r"(시작|처음|맨\s*앞)\s*(부터|에서)", s):
        out["start_ms"] = 0
    m = None if rng else re.search(rf"(?:{_NUM}\s*분\s*)?(?:{_NUM}\s*초)?\s*부터", s)
    if m and (m.group(1) or m.group(2)):
        out["start_ms"] = int(round(_secs(m.group(1), m.group(2)) * 1000))
    m = None if rng else (re.search(rf"(?:{_NUM}\s*분\s*)?{_NUM}\s*초\s*(?:간|동안|정도|만큼)", s) or
                          re.search(rf"{_NUM}\s*초\s*(?:짜리|길이)", s))
    if rng:
        pass
    elif m:
        groups = m.groups()
        out["duration_ms"] = int(round(_secs(groups[0] if len(groups) > 1 else None, groups[-1]) * 1000))
    else:
        m = re.search(rf"(?:{_NUM}\s*분\s*)?{_NUM}\s*초\s*까지", s)
        if m:
            end = int(round(_secs(m.group(1), m.group(2)) * 1000))
            out["end_ms"] = end
    if re.search(r"끝까지", s):
        out["to_end"] = True
    m = re.search(rf"{_NUM}\s*(?:칸|블록|블럭|미터|m\b)", s)
    if m:
        out["distance"] = float(m.group(1))
    right = FV._consume_phrases(s, FV._RIGHT_PHRASES)
    left = FV._consume_phrases(s, FV._LEFT_PHRASES)
    if right and not left:
        out["side"] = "right"
    elif left and not right:
        out["side"] = "left"
    elif right and left:
        out["side_conflict"] = True
    elif re.search(r"(뒤에서|뒤쪽|뒤편|후방|behind)", s):
        out["view"] = "BACK"
    elif re.search(r"(앞에서|정면|앞쪽|in front)", s):
        out["view"] = "FRONT"
    return out


# ------------------------------------------------------------------ 메인 작업
@dataclass
class Result:
    source: Path
    output: Path
    source_sha256: str
    output_sha256: str
    player: str
    player_uuid: str
    view: str
    start_ms: int
    duration_ms: int
    distance: float
    keyframes: int
    first_yaw: float
    replay_duration_ms: Optional[int]
    replaced_existing_path: bool
    warnings: List[str]


def read_meta(zf: zipfile.ZipFile) -> Dict[str, Any]:
    try:
        return json.loads(zf.read("metaData.json").decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise McprError(f"metaData.json 을 읽지 못했습니다: {e}")


def check_window(track: PlayerTrack, start_ms: int, duration_ms: int, replay_ms: Optional[int]) -> None:
    end = start_ms + duration_ms
    if replay_ms is not None and end > replay_ms:
        raise McprError(f"요청 구간({start_ms/1000:g}~{end/1000:g}초)이 리플레이 길이({replay_ms/1000:g}초)보다 깁니다.")
    present = False
    for t, appear in track.presence:
        if t <= start_ms:
            present = appear
        elif t <= end:
            what = "다시 나타납니다(리스폰/차원 이동)" if appear else "장면에서 사라집니다(죽음/차원 이동 등)"
            raise Unsupported(f"{t/1000:g}초에 플레이어가 {what}. 그런 구간은 지원하지 않습니다.")
    if not present:
        raise McprError(f"{start_ms/1000:g}초에 플레이어가 장면에 없습니다.")
    for t, dim in track.dimensions:
        if start_ms < t <= end:
            raise Unsupported(f"{t/1000:g}초에 차원/월드가 바뀝니다({dim}). 중간에 차원이 바뀌는 경로는 지원하지 않습니다.")
    for t in track.config_reentries:
        if start_ms < t <= end:
            raise Unsupported(f"{t/1000:g}초에 접속 단계가 다시 시작됩니다. 그런 구간은 지원하지 않습니다.")
    first = track.positions[0][0]
    if start_ms < first:
        raise McprError(f"플레이어 위치 기록이 {first/1000:g}초부터라서 그 전부터는 따라갈 수 없습니다.")


def default_output_name(source: Path, view: str, start_ms: int, duration_ms: int) -> str:
    side = {"LEFT": "right", "RIGHT": "left", "BACK": "back", "FRONT": "front"}[view]
    dur = f"{duration_ms/1000:g}".replace(".", "_")
    tag = f"{side}{dur}s" if start_ms == 0 else f"{side}{dur}s-from{start_ms/1000:g}s".replace(".", "_")
    return f"{source.stem}.{tag}.mcpr"


def check_player(track: PlayerTrack, player: Optional[str]) -> None:
    if player and player.strip().lower() not in ("player", "플레이어", "나", "내 캐릭터", track.name.lower()):
        raise Unsupported(f"'{player}' 는 녹화한 플레이어({track.name})가 아닙니다. "
                          "지금은 녹화한 플레이어만 따라갈 수 있습니다(다른 엔티티는 미지원).")


@dataclass
class CopyResult:
    source: Path
    output: Path
    source_sha256: str
    output_sha256: str
    player: str
    player_uuid: str
    replay_duration_ms: Optional[int]
    replaced_existing_path: bool
    timeline: Dict[str, Any]


def write_timeline_copy(source: Path, out_dir: Path, out_name: str, build) -> CopyResult:
    """안전한 복사본 쓰기 (모든 .mcpr 쓰기는 여기만 지나감).

    build(track, replay_ms) → timelines.json 의 {"": [시간 경로, 카메라 경로]}.
    원본: 읽기 전용 복제 1회 → 복제본에서만 읽음 → 임시 zip → 검증 → 새 이름으로 (덮어쓰기 없음) → 원본 해시 재확인.
    """
    source = Path(source)
    out_dir = Path(out_dir)
    if not source.is_file():
        raise McprError(f"리플레이 파일이 없습니다: {source}")
    if source.suffix.lower() != ".mcpr":
        raise McprError("ReplayMod 녹화 파일(.mcpr)만 받습니다.")
    out_dir.mkdir(parents=True, exist_ok=True)
    final = unique_path(out_dir / out_name)
    if same_file(source, final):
        raise McprError("출력 파일이 원본과 같습니다. 원본에는 절대 쓰지 않습니다.")

    src_hash = sha256_file(source)
    clone = out_dir / f".{final.name}.clone.tmp"
    writing = out_dir / f".{final.name}.writing.tmp"
    for p in (clone, writing):
        if p.exists():
            raise McprError(f"이전 작업의 임시 파일이 남아 있습니다: {p}. 지우고 다시 시도하세요.")
    try:
        # 1) 원본 복제 (원본은 이 한 번, 읽기 전용으로만 열림)
        shutil.copyfile(source, clone)
        if sha256_file(clone) != src_hash:
            raise McprError("복제본이 원본과 다릅니다(디스크 문제?). 중단합니다.")
        # 2) 복제본에서 읽기
        try:
            zi = zipfile.ZipFile(clone)
        except zipfile.BadZipFile:
            raise McprError("올바른 .mcpr(zip) 파일이 아닙니다.")
        with zi:
            names = zi.namelist()
            for req in REQUIRED_ENTRIES:
                if req not in names:
                    raise McprError(f".mcpr 안에 {req} 가 없습니다.")
            if len(set(names)) != len(names):
                raise McprError(".mcpr 안에 같은 이름의 항목이 여러 개 있습니다. 중단합니다.")
            meta = read_meta(zi)
            proto = meta.get("protocol")
            if proto not in SUPPORTED_PROTOCOLS:
                raise Unsupported(f"protocol {proto} 녹화는 지원하지 않습니다 (지원: Minecraft 1.21.1 = 767).")
            replay_ms = meta.get("duration") if isinstance(meta.get("duration"), int) else None
            old_tl: Dict[str, Any] = {}
            replaced = False
            if TIMELINES in names:
                try:
                    old_tl = json.loads(zi.read(TIMELINES).decode("utf-8"))
                except Exception:
                    raise McprError("기존 timelines.json 을 읽지 못했습니다. 안전을 위해 중단합니다.")
                if not isinstance(old_tl, dict):
                    raise McprError("기존 timelines.json 모양이 예상과 다릅니다. 안전을 위해 중단합니다.")
                replaced = bool(old_tl.get(""))
            track = extract_player_track(zi.read("recording.tmcpr"))
            new_tl_root = build(track, replay_ms)
            errs = validate_timelines(new_tl_root)
            if errs:
                raise McprError("만든 경로가 검증을 통과하지 못했습니다: " + "; ".join(errs))
            merged = dict(old_tl)
            merged[""] = new_tl_root[""]        # 기본(현재) 타임라인만 바꾸고 다른 저장 타임라인은 보존
            payload = dumps_timelines(merged)
            # 3) 새 zip 을 임시 파일에 쓰기 (복제본에서 복사)
            with zipfile.ZipFile(writing, "x") as zo:
                for info in zi.infolist():
                    ni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                    ni.compress_type = info.compress_type
                    ni.external_attr = info.external_attr
                    ni.create_system = info.create_system
                    if info.filename == TIMELINES:
                        zo.writestr(ni, payload)
                    else:
                        with zi.open(info) as src_f, zo.open(ni, "w", force_zip64=info.file_size > 0x7FFFFFFF) as dst_f:
                            shutil.copyfileobj(src_f, dst_f, 1 << 20)
                if TIMELINES not in names:
                    ni = zipfile.ZipInfo(TIMELINES, date_time=zi.infolist()[-1].date_time)
                    ni.compress_type = zipfile.ZIP_DEFLATED
                    zo.writestr(ni, payload)
            src_crcs = {i.filename: (i.CRC, i.file_size) for i in zi.infolist()}
        # 4) 검증
        verify_copy(writing, src_crcs, names)
        # 5) 최종 이름으로 (덮어쓰기 없음)
        _move_no_overwrite(writing, final)
    finally:
        for p in (clone, writing):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass
    after = sha256_file(source)
    if after != src_hash:  # 일어나면 안 됨. 원본에 쓰는 코드가 없음.
        raise McprError(f"경고: 원본 sha256 이 바뀌었습니다! 전 {src_hash} 후 {after}")
    return CopyResult(source=source, output=final, source_sha256=src_hash, output_sha256=sha256_file(final),
                      player=track.name, player_uuid=track.uuid, replay_duration_ms=replay_ms,
                      replaced_existing_path=replaced, timeline=new_tl_root)


def make_follow_copy(source: Path, out_dir: Path, *, view: str, duration_ms: int, start_ms: int = 0,
                     distance: float = DEFAULT_DISTANCE, player: Optional[str] = None,
                     experimental: bool = False, out_name: Optional[str] = None) -> Result:
    """원본을 복제 → 복제본에서 플레이어 기록 추출 → 새 timelines.json 을 넣은 새 .mcpr 을 만듭니다."""
    source = Path(source)
    warnings: List[str] = []
    if view not in ("LEFT", "RIGHT", "FRONT", "BACK"):
        raise Unsupported(f"follow.view {view} 는 이 기능에서 지원하지 않습니다 (LEFT/RIGHT/FRONT/BACK 만).")
    if start_ms != 0 and not experimental:
        raise Unsupported("0초가 아닌 시작은 아직 게임에서 확인하지 않았습니다. "
                          "그래도 시험해 보려면 --experimental 을 붙이세요(결과는 미확인).")
    if start_ms < 0:
        raise McprError("시작 시각은 0 이상이어야 합니다.")
    if start_ms != 0:
        warnings.append("실험 기능: 0초가 아닌 시작은 게임에서 확인하지 않았습니다.")
    if view not in VERIFIED_VIEWS:
        warnings.append(f"follow.view {view}({SIDE_WORDS.get(view, view)}) 쪽 경로는 게임에서 아직 확인하지 않았습니다 "
                        "(확인된 것은 실제 오른쪽 = enum LEFT 뿐).")

    def build(track: PlayerTrack, replay_ms: Optional[int]) -> Dict[str, Any]:
        check_player(track, player)
        check_window(track, start_ms, duration_ms, replay_ms)
        return build_follow_timeline(track, view=view, start_ms=start_ms, duration_ms=duration_ms, distance=distance)

    name = out_name or default_output_name(source, view, start_ms, duration_ms)
    r = write_timeline_copy(source, out_dir, name, build)
    kf0 = r.timeline[""][1]["keyframes"][0]["properties"]["camera:rotation"][0]
    return Result(source=r.source, output=r.output, source_sha256=r.source_sha256, output_sha256=r.output_sha256,
                  player=r.player, player_uuid=r.player_uuid, view=view, start_ms=start_ms,
                  duration_ms=duration_ms, distance=distance,
                  keyframes=len(r.timeline[""][1]["keyframes"]), first_yaw=kf0,
                  replay_duration_ms=r.replay_duration_ms, replaced_existing_path=r.replaced_existing_path,
                  warnings=warnings)


def verify_copy(path: Path, src_crcs: Dict[str, Tuple[int, int]], src_names: List[str]) -> None:
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad is not None:
            raise McprError(f"새 파일 검사 실패: {bad}")
        names = z.namelist()
        expect = list(src_names) + ([TIMELINES] if TIMELINES not in src_names else [])
        if names != expect:
            raise McprError("새 파일의 항목 목록이 원본과 다릅니다.")
        for info in z.infolist():
            if info.filename == TIMELINES:
                continue
            if (info.CRC, info.file_size) != src_crcs[info.filename]:
                raise McprError(f"새 파일의 {info.filename} 이 원본과 다릅니다.")
        tl = json.loads(z.read(TIMELINES).decode("utf-8"))
        errs = validate_timelines(tl)
        if errs:
            raise McprError("새 timelines.json 검증 실패: " + "; ".join(errs))


def inspect_replay(source: Path) -> Dict[str, Any]:
    """읽기 전용 요약 (원본을 읽기만 함)."""
    source = Path(source)
    with zipfile.ZipFile(source) as z:
        meta = read_meta(z)
        names = z.namelist()
        tl = None
        if TIMELINES in names:
            tl = json.loads(z.read(TIMELINES).decode("utf-8"))
        track = None
        err = None
        if meta.get("protocol") in SUPPORTED_PROTOCOLS:
            try:
                track = extract_player_track(z.read("recording.tmcpr"))
            except McprError as e:
                err = str(e)
    info: Dict[str, Any] = {"entries": names, "meta": meta, "player": track.summary() if track else None}
    if err:
        info["player_error"] = err
    if tl is not None:
        paths = tl.get("") if isinstance(tl, dict) else None
        info["timelines"] = {
            "keys": list(tl) if isinstance(tl, dict) else None,
            "default_paths": [len(p.get("keyframes", [])) for p in paths] if isinstance(paths, list) else None,
        }
        try:
            info["timelines"]["first_camera_yaw"] = paths[1]["keyframes"][0]["properties"]["camera:rotation"][0]
        except Exception:
            pass
    return info
