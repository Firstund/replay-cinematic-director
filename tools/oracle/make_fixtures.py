#!/usr/bin/env python3
"""진짜 모드 코드(ShotCodec.fromJson)가 각 케이스를 받아주는지 실제로 돌려서 tests/fixtures/oracle_verdicts.json 을 만듭니다.

필요: Java 21(javac 포함), RMC 1.1.4 Fabric 1.21.1 jar, gson jar.
  python make_fixtures.py --jar rmc-1.1.4-fabric-1.21.1.jar --gson gson-2.10.1.jar

jar 받는 곳: CurseForge ReplayModCinematics 1.1.4 (Fabric 1.21.1)  file id 9862949
  sha256 b2855239768ea780cf78ba3b7fd80139bbc1a2c0cc290a080036ae2263904212
"""
import argparse
import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "replay-cinematic-director"
sys.path.insert(0, str(ROOT / "scripts"))

from rmc import presets as P  # noqa: E402
from rmc.generate_lib import build_shot  # noqa: E402

SAMPLES = ROOT / "samples"


def load(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def set_path(d, dotted, value, delete=False):
    cur = d
    parts = dotted.split(".")
    for p in parts[:-1]:
        cur = cur[int(p)] if isinstance(cur, list) else cur[p]
    last = parts[-1]
    if isinstance(cur, list):
        last = int(last)
        if delete:
            del cur[last]
        else:
            cur[last] = value
    elif delete:
        cur.pop(last, None)
    else:
        cur[last] = value


def cases():
    orbit, follow, manual = load("sample_orbit.json"), load("sample_follow.json"), load("sample_manual.json")
    out = []

    def add(name, data, kind, tag="mutation"):
        out.append({"name": name, "kind": kind, "tag": tag, "text": json.dumps(data, ensure_ascii=False)})

    # --- 정상 케이스: 샘플 + 우리 생성기의 모든 결과
    add("sample_orbit", orbit, "orbit", "valid")
    add("sample_follow", follow, "follow", "valid")
    add("sample_manual", manual, "manual", "valid")
    center = [100.5, 64.0, -200.5]
    ent = {"entity_uuid": "123e4567-e89b-12d3-a456-426614174000", "entity_name": "Zergling"}
    for pid, p in P.PRESETS.items():
        params = {"center": center} if "center" in p.needs else dict(ent)
        add(f"gen_preset_{pid}", build_shot(pid, params), p.kind, "valid")
    add("gen_orbit_cw_ellipse", build_shot("orbit", {"center": center, "radius": 6, "radius_z": 3, "radius_end": 9, "height": 2, "height_end": 5, "degrees": 180, "clockwise": True, "duration_sec": 6, "start_angle": "north", "fit_span_sec": 30, "time_of_day": "sunset", "weather": "rain"}), "orbit", "valid")
    add("gen_follow_all", build_shot("follow", dict(ent, distance=7, distance_end=4, view="front", camera_height=2, duration_sec=5, smoothing_ms=900, focal_point="head", roll=3, roll_end=-3, max_turn=120, heading="motion")), "follow", "valid")
    add("gen_path_3pt", build_shot("path", {"points": ["0,70,0", "10,72,20", "25,75,40"], "look_at": [10, 66, 15], "duration_sec": 6}), "manual", "valid")
    add("gen_path_explicit", build_shot("path", {"points": ["0,70,0,0,10", "10,72,20,-30,5,2", {"x": 25, "y": 75, "z": 40, "yaw": 170, "pitch": 0, "holdMillis": 500, "speed": 2}], "duration_sec": 6, "easing": "cubic_in_out"}), "manual", "valid")

    # --- 필수 필드 삭제 (게임이 거부해야 함)
    for base, bname, keys in (
        (orbit, "orbit", ["format", "version", "pathMode", "orientation", "orbit.center", "orbit.center.x", "orbit.center.y", "orbit.center.z", "orbit.startRadiusX", "orbit.startRadiusZ", "orbit.endRadiusX", "orbit.endRadiusZ", "orbit.startHeight", "orbit.endHeight", "orbit.startAngleDegrees", "orbit.revolutions", "orbit.clockwise", "orbit.faceCenter", "orbit.durationMillis", "orbit.keyframes", "orbit.easing", "targets.0.x", "follow.distance", "follow.enabled", "follow.view", "follow.durationMillis", "follow.keyframes", "follow.roll", "follow.startElevationDegrees", "follow.endElevationDegrees", "follow.focalPoint"]),
        (manual, "manual", ["manualPath.points", "manualPath.durationMillis", "manualPath.keyframes", "manualPath.easing", "manualPath.points.0.x", "manualPath.points.0.y", "manualPath.points.0.z", "manualPath.points.1.yaw", "manualPath.points.1.pitch", "manualPath.points.2.roll"]),
        (follow, "follow", ["trackedEntity.uuid", "trackedEntity.name", "trackedEntity.entityId", "trackedEntity.height"]),
    ):
        for k in keys:
            d = copy.deepcopy(base)
            set_path(d, k, None, delete=True)
            add(f"del_{bname}_{k}", d, bname)
    # --- 선택 필드 삭제 (게임이 받아줘야 함)
    for k in ["name", "targets", "follow", "timing", "look", "projectKey"]:
        d = copy.deepcopy(follow)
        set_path(d, k, None, delete=True)
        add(f"del_optional_{k}", d, "follow")
    for k in ["follow.smoothingMillis", "follow.endDistance", "follow.endRoll", "follow.maxTurnDegreesPerSecond", "trackedEntity.eyeHeight", "trackedEntity.width", "trackedEntity.heading", "trackedEntity.physics"]:
        d = copy.deepcopy(follow)
        set_path(d, k, None, delete=True)
        add(f"del_optional_{k}", d, "follow")

    # --- 값 범위 위반
    bad = [
        (orbit, "orbit.durationMillis", 0), (orbit, "orbit.durationMillis", -1000), (orbit, "orbit.keyframes", 1), (orbit, "orbit.keyframes", 601),
        (orbit, "orbit.keyframes", 2), (orbit, "orbit.keyframes", 600), (orbit, "orbit.durationMillis", 47), (orbit, "orbit.durationMillis", 48),
        (orbit, "orbit.startRadiusX", 0), (orbit, "orbit.endRadiusZ", -3), (orbit, "orbit.revolutions", 0), (orbit, "orbit.revolutions", -0.5),
        (orbit, "orbit.center.x", 1e9), (orbit, "orbit.center.y", -1e9), (orbit, "orbit.startHeight", 5e8),
        (orbit, "version", 2), (orbit, "version", 0), (orbit, "format", "other.thing"),
        (manual, "manualPath.points.1.holdMillis", -1), (manual, "manualPath.points.1.holdMillis", 600001), (manual, "manualPath.points.1.holdMillis", 600000),
        (manual, "manualPath.points.1.speed", 0.05), (manual, "manualPath.points.1.speed", 11), (manual, "manualPath.points.1.speed", 0.1), (manual, "manualPath.points.1.speed", 10),
        (manual, "manualPath.durationMillis", 0), (manual, "manualPath.keyframes", 1),
        (follow, "follow.distance", 0), (follow, "follow.distance", -2), (follow, "follow.endDistance", 0),
        (follow, "follow.startElevationDegrees", 80), (follow, "follow.endElevationDegrees", -71), (follow, "follow.startElevationDegrees", 70), (follow, "follow.startElevationDegrees", -70),
        (follow, "follow.smoothingMillis", -1), (follow, "follow.smoothingMillis", 10001), (follow, "follow.smoothingMillis", 10000),
        (follow, "follow.maxTurnDegreesPerSecond", 3601), (follow, "follow.maxTurnDegreesPerSecond", -1), (follow, "follow.maxTurnDegreesPerSecond", 3600),
        (follow, "follow.durationMillis", 0), (follow, "follow.keyframes", 601), (follow, "follow.keyframes", 1),
        (follow, "trackedEntity.uuid", "not-a-uuid"), (follow, "trackedEntity.uuid", ""), (follow, "trackedEntity.uuid", "0000"),
        (follow, "trackedEntity.entityId", -1), (follow, "trackedEntity.entityId", -2), (follow, "trackedEntity.entityId", 5), (follow, "trackedEntity.eyeHeight", -1), (follow, "trackedEntity.width", 0), (follow, "trackedEntity.width", -2), (follow, "trackedEntity.name", ""), (follow, "trackedEntity.height", 0), (follow, "trackedEntity.height", -3),
        (follow, "targets", [{"x": 0, "y": 0, "z": 0}] * 4), (follow, "targets", [{"x": 0, "y": 0, "z": 0}] * 3),
        (follow, "projectKey", "xyz"), (follow, "projectKey", "a" * 64),
        (follow, "timing", {"mode": "FIT", "spanMillis": 50}), (follow, "timing", {"mode": "WARP"}), (follow, "look", {"time": "CUSTOM", "ticks": 99999}),
        (follow, "name", "x" * 200),
    ]
    for base, k, v in bad:
        d = copy.deepcopy(base)
        set_path(d, k, v)
        add(f"set_{k}={json.dumps(v)[:30]}", d, "mutation")
    # 수동경로 점 개수
    for n in (0, 1, 2, 100, 101):
        d = copy.deepcopy(manual)
        pt = d["manualPath"]["points"][0]
        d["manualPath"]["points"] = [copy.deepcopy(pt) for _ in range(n)]
        d["manualPath"]["keyframes"] = 24
        add(f"manual_points_{n}", d, "manual")
    # 열거형 알 수 없는 값 (게임은 대체값으로 읽음 -> 받아줌)
    for base, k, v in ((orbit, "pathMode", "SPIRAL"), (orbit, "orientation", "WEIRD"), (orbit, "orbit.easing", "BOUNCE"), (follow, "follow.view", "DIAGONAL"), (follow, "follow.focalPoint", "TOE"), (follow, "trackedEntity.heading", "SIDEWAYS")):
        d = copy.deepcopy(base)
        set_path(d, k, v)
        add(f"enum_{k}={v}", d, "mutation")
    # 구조 이상
    d = copy.deepcopy(orbit); d["pathMode"] = "ORBIT"; d.pop("orbit"); add("orbit_mode_without_orbit", d, "mutation")
    d = copy.deepcopy(follow); d.pop("trackedEntity"); add("follow_without_entity", d, "mutation")
    d = copy.deepcopy(orbit); d["unknownTop"] = {"a": 1}; d["orbit"]["unknownNested"] = [1, 2]; add("unknown_fields", d, "mutation")
    for nm, text in (("not_object_array", "[]"), ("not_object_number", "42"), ("empty", ""), ("null", "null"), ("truncated", json.dumps(orbit)[:-20]), ("trailing_garbage", json.dumps(orbit) + "}"), ("string_only", "\"hello\"")):
        out.append({"name": nm, "kind": "syntax", "tag": "syntax", "text": text})
    # 타입 오류 (게임은 일부를 관대하게 읽음 - 우리는 엄격)
    for base, k, v in ((orbit, "orbit.revolutions", "0.5"), (orbit, "orbit.clockwise", "yes"), (orbit, "orbit.keyframes", 48.7), (orbit, "orbit.center", [1, 2, 3]), (orbit, "targets", "abc"), (orbit, "name", 5), (follow, "follow", []), (manual, "manualPath.points", {}), (orbit, "orbit.faceCenter", 1), (orbit, "orbit.easing", 3)):
        d = copy.deepcopy(base)
        set_path(d, k, v)
        add(f"type_{k}={json.dumps(v)[:20]}", d, "mutation", "type")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", required=True)
    ap.add_argument("--gson", required=True)
    ap.add_argument("--out", default=str(ROOT / "tests" / "fixtures" / "oracle_verdicts.json"))
    a = ap.parse_args()
    here = Path(__file__).resolve().parent
    cp = f"{a.jar}{os.pathsep}{a.gson}"
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        subprocess.run(["javac", "-cp", cp, "-d", str(td / "cls"), str(here / "Oracle.java")], check=True)
        cdir = td / "cases"
        cdir.mkdir()
        cs = cases()
        for i, c in enumerate(cs):
            c["file"] = f"c{i:04d}.json"
            (cdir / c["file"]).write_text(c["text"], encoding="utf-8")
        p = subprocess.run(["java", "-cp", f"{td / 'cls'}{os.pathsep}{cp}", "Oracle", "batch", str(cdir)], capture_output=True, text=True, check=True, encoding="utf-8")
        verdicts = {}
        for line in p.stdout.splitlines():
            r = json.loads(line)
            verdicts[r["file"]] = r
    for c in cs:
        r = verdicts[c["file"]]
        c["game_verdict"], c["game_message"] = r["verdict"], r["message"]
        del c["file"]
    meta = {"mod": "ReplayModCinematics 1.1.4 (Fabric 1.21.1)", "jar_sha256": "b2855239768ea780cf78ba3b7fd80139bbc1a2c0cc290a080036ae2263904212",
            "note": "game_verdict 는 모드 jar 의 ShotCodec.fromJson 을 실제로 실행한 결과입니다 (GUI 가 아님).", "cases": cs}
    Path(a.out).write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    ok = sum(1 for c in cs if c["game_verdict"] == "ok")
    print(f"{len(cs)} cases: game ok={ok}, rejected={sum(1 for c in cs if c['game_verdict'] == 'rejected')}, crash={sum(1 for c in cs if c['game_verdict'] == 'crash')} -> {a.out}")


if __name__ == "__main__":
    main()
