# -*- coding: utf-8 -*-
"""리플레이(.mcpr) 복사본 경로 쓰기 테스트.

진짜 24MB 리플레이는 쓰지 않습니다. 작은 가짜 .mcpr(zip)을 임시 폴더에 만들어 씁니다.
(선택) 환경변수 RMC_REAL_MCPR 에 진짜 파일 경로를 주면, 그 파일을 임시 폴더로 **복사한 뒤** 복사본으로만 회귀 테스트합니다.
"""
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid as uuidlib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from rmc import mcpr as M  # noqa: E402

UUID = uuidlib.UUID("68f1d16f-498b-493a-9611-fb4e04d223b2")
REAL_DIR = ROOT / "samples" / "real"
VERIFIED_SHA = "9c9de4deaad90b40775448c40db80fbea725b4ce2d31ab38f62389017cfe2a46"


# ------------------------------------------------------------------ 가짜 녹화 만들기
def vi(n):
    n &= 0xFFFFFFFF
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def st(s):
    b = s.encode("utf-8")
    return vi(len(b)) + b


def ang(deg):
    return bytes([int(round(deg * 256 / 360)) & 0xFF])


def pkt(t, pid, body):
    data = vi(pid) + body
    return struct.pack(">ii", t, len(data)) + data


def login_play(dim="minecraft:overworld"):
    return (struct.pack(">i", -158) + b"\x00" + vi(1) + st(dim) + vi(20) + vi(10) + vi(10)
            + b"\x00\x01\x00" + vi(0) + st(dim))


def make_recording(eid=157, yaw=0.0, speed=1.0, seconds=10, extra=None, name="sune5"):
    """t=0 에 (0,64,0) 에서 스폰, yaw 방향으로 초당 speed 블록 이동, 머리 yaw 고정."""
    out = pkt(0, 0x02, UUID.bytes + st(name) + vi(0) + b"\x01")
    out += pkt(0, 0x03, b"")
    out += pkt(0, 0x2B, login_play())
    spawn = (vi(eid) + UUID.bytes + vi(128) + struct.pack(">ddd", 0.0, 64.0, 0.0)
             + ang(0) + ang(yaw) + ang(yaw) + vi(0) + struct.pack(">hhh", 0, 0, 0))
    out += pkt(0, 0x01, spawn)
    out += pkt(0, 0x48, vi(eid) + ang(yaw))
    a = math.radians(yaw)
    step = speed / 10.0
    dx, dz = -math.sin(a) * step, math.cos(a) * step
    for k in range(1, seconds * 10 + 1):
        t = k * 100
        body = vi(eid) + struct.pack(">hhh", int(round(dx * 4096)), 0, int(round(dz * 4096))) + ang(yaw) + ang(0) + b"\x01"
        out += pkt(t, 0x2F, body)
        if extra and t in extra:
            out += extra[t]
    return out


TL_EXISTING = {
    "": [
        {"keyframes": [{"time": 0, "properties": {"timestamp": 0}}, {"time": 1000, "properties": {"timestamp": 1000}}],
         "segments": [0], "interpolators": [{"type": "linear", "properties": ["timestamp"]}]},
        {"keyframes": [{"time": 0, "properties": {"camera:rotation": [1.0, -0.0, 0.0], "camera:position": [1.0, 2.0, 3.0]}},
                       {"time": 1000, "properties": {"camera:rotation": [2.0, -0.0, 0.0], "camera:position": [1.0, 2.0, 4.0]}}],
         "segments": [0], "interpolators": [{"type": {"type": "catmull-rom-spline", "alpha": 0.5},
                                             "properties": ["camera:rotation", "camera:position"]}]},
    ],
    "saved-by-user": [{"keyframes": [], "segments": [], "interpolators": []}],
}


def make_mcpr(path, recording=None, protocol=767, duration=10000, timelines=TL_EXISTING):
    rec = recording if recording is not None else make_recording()
    meta = {"singleplayer": True, "serverName": "테스트", "duration": duration, "mcversion": "1.21.1",
            "fileFormat": "MCPR", "fileFormatVersion": 14, "protocol": protocol,
            "generator": "ReplayMod v1.21-2.6.28", "selfId": -1, "players": []}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metaData.json", json.dumps(meta, ensure_ascii=False))
        z.writestr("recording.tmcpr", rec)
        z.writestr("mods.json", '{"requiredMods":[]}')
        z.writestr("recording.tmcpr.crc32", "123456789")
        z.writestr("markers.json", "[]")
        if timelines is not None:
            z.writestr("timelines.json", json.dumps(timelines))
    return path


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rcd-mcpr-"))
        self.src = make_mcpr(self.tmp / "리플레이.mcpr")
        self.out = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def follow(self, **kw):
        kw.setdefault("view", "LEFT")
        kw.setdefault("duration_ms", 6000)
        return M.make_follow_copy(self.src, self.out, **kw)


# ------------------------------------------------------------------ 원본 보호
class CloneSafety(Base):
    def test_original_bytes_unchanged(self):
        before = self.src.read_bytes()
        st_before = os.stat(self.src)
        res = self.follow()
        self.assertEqual(self.src.read_bytes(), before)
        self.assertEqual(os.stat(self.src).st_mtime_ns, st_before.st_mtime_ns)
        self.assertEqual(res.source_sha256, hashlib.sha256(before).hexdigest())
        self.assertNotEqual(res.output.resolve(), self.src.resolve())
        self.assertTrue(res.output.is_file())

    def test_only_timelines_changes(self):
        res = self.follow()
        with zipfile.ZipFile(self.src) as a, zipfile.ZipFile(res.output) as b:
            self.assertEqual(a.namelist(), b.namelist())
            for name in a.namelist():
                if name != "timelines.json":
                    self.assertEqual(a.read(name), b.read(name), name)
            self.assertNotEqual(a.read("timelines.json"), b.read("timelines.json"))
            new = json.loads(b.read("timelines.json"))
        self.assertEqual(new["saved-by-user"], TL_EXISTING["saved-by-user"])  # 다른 타임라인 보존

    def test_never_overwrites(self):
        first = self.follow().output
        first_bytes = first.read_bytes()
        second = self.follow().output
        self.assertNotEqual(first, second)
        self.assertTrue(second.name.endswith("-2.mcpr"))
        self.assertEqual(first.read_bytes(), first_bytes)

    def test_output_into_source_folder_with_same_name_keeps_source(self):
        before = sha(self.src)
        res = M.make_follow_copy(self.src, self.tmp, view="LEFT", duration_ms=6000, out_name=self.src.name)
        self.assertEqual(sha(self.src), before)
        self.assertNotEqual(res.output.resolve(), self.src.resolve())

    def test_failure_leaves_source_and_no_partial_files(self):
        bad = make_mcpr(self.tmp / "bad.mcpr", recording=make_recording() + b"\x00\x00\x00\x05\x00\x00\xff\xff")
        before = sha(bad)
        with self.assertRaises(M.McprError):
            M.make_follow_copy(bad, self.out, view="LEFT", duration_ms=6000)
        self.assertEqual(sha(bad), before)
        self.assertEqual(list(self.out.iterdir()), [])  # 임시/반쪽 파일 없음

    def test_not_a_zip(self):
        fake = self.tmp / "fake.mcpr"
        fake.write_bytes(b"not a zip")
        with self.assertRaises(M.McprError):
            M.make_follow_copy(fake, self.out, view="LEFT", duration_ms=6000)
        self.assertEqual(fake.read_bytes(), b"not a zip")
        self.assertEqual([p.name for p in self.out.iterdir()], [])

    def test_source_never_opened_for_writing(self):
        import builtins
        real_open = builtins.open
        src = str(self.src.resolve())

        def guarded(file, mode="r", *a, **k):
            if os.path.abspath(str(file)) == src and any(c in mode for c in "wax+"):
                raise AssertionError("원본을 쓰기 모드로 열었습니다")
            return real_open(file, mode, *a, **k)
        builtins.open = guarded
        try:
            self.follow()
        finally:
            builtins.open = real_open

    def test_creates_timelines_when_missing(self):
        src = make_mcpr(self.tmp / "no_tl.mcpr", timelines=None)
        res = M.make_follow_copy(src, self.out, view="LEFT", duration_ms=6000)
        with zipfile.ZipFile(res.output) as z:
            self.assertEqual(z.namelist()[-1], "timelines.json")
            self.assertEqual(M.validate_timelines(json.loads(z.read("timelines.json"))), [])
        self.assertFalse(res.replaced_existing_path)


# ------------------------------------------------------------------ 스키마 모양
class Schema(Base):
    def tl(self, **kw):
        res = self.follow(**kw)
        with zipfile.ZipFile(res.output) as z:
            return json.loads(z.read("timelines.json"))[""], res

    def test_shape_matches_verified_file(self):
        tl, res = self.tl()
        ref = json.loads((REAL_DIR / "timelines.right6s_verified.json").read_text(encoding="utf-8"))[""]
        self.assertEqual(len(tl), 2)
        for mine, theirs in zip(tl, ref):
            self.assertEqual(set(mine), set(theirs))
            self.assertEqual(mine["interpolators"], theirs["interpolators"])
            self.assertEqual(set(mine["keyframes"][0]["properties"]), set(theirs["keyframes"][0]["properties"]))
        self.assertEqual(tl[0]["keyframes"], ref[0]["keyframes"])  # 0→0, 6000→6000
        self.assertEqual([k["time"] for k in tl[1]["keyframes"]], [k["time"] for k in ref[1]["keyframes"]])
        self.assertEqual(len(tl[1]["keyframes"]), 36)
        self.assertEqual(tl[1]["segments"], [0] * 35)

    def test_validator_accepts_files_replaymod_wrote(self):
        for name in ("timelines.ingame_place_path.json", "timelines.right6s_verified.json"):
            obj = json.loads((REAL_DIR / name).read_text(encoding="utf-8"))
            self.assertEqual(M.validate_timelines(obj), [], name)

    def test_validator_rejects_invented_fields(self):
        tl, _ = self.tl()
        bad = json.loads(json.dumps({"": tl}))
        bad[""][1]["keyframes"][0]["properties"]["camera:fov"] = 70
        self.assertTrue(M.validate_timelines(bad))
        bad = json.loads(json.dumps({"": tl}))
        bad[""][1]["interpolators"][0]["type"]["alpha"] = 1.0
        self.assertTrue(M.validate_timelines(bad))
        bad = json.loads(json.dumps({"": tl}))
        bad[""][0]["keyframes"][1]["time"] = 5000
        self.assertTrue(M.validate_timelines(bad))

    def test_true_right_geometry(self):
        # yaw 0 = +Z(남쪽)을 봄 → 실제 오른쪽(오른손)은 -X(서쪽). enum LEFT.
        tl, _ = self.tl()
        k0 = tl[1]["keyframes"][0]["properties"]
        x, y, z = k0["camera:position"]
        self.assertAlmostEqual(x, -8.0, places=6)
        self.assertAlmostEqual(z, 0.0, places=6)
        self.assertAlmostEqual(y, 64 + M.FOCUS_HEIGHT - M.CAMERA_EYE, places=6)
        self.assertAlmostEqual(k0["camera:rotation"][0], -90.0, places=6)  # +X 쪽(플레이어)을 봄
        last = tl[1]["keyframes"][-1]["properties"]["camera:position"]
        self.assertAlmostEqual(last[2], 6.0, delta=0.01)  # 6초 동안 +Z 로 6블록 따라감

    def test_left_is_mirror(self):
        tl, res = self.tl(view="RIGHT")
        self.assertAlmostEqual(tl[1]["keyframes"][0]["properties"]["camera:position"][0], 8.0, places=6)
        self.assertTrue(any("확인하지 않았" in w for w in res.warnings))


# ------------------------------------------------------------------ 지원 범위
class Limits(Base):
    def test_nonzero_start_is_verified_now(self):
        # 2026-11-30 게임 확인 (오른쪽, 3초부터): --experimental 없이 됨, 경고 없음
        res = self.follow(start_ms=2000)
        with zipfile.ZipFile(res.output) as z:
            tp = json.loads(z.read("timelines.json"))[""][0]["keyframes"]
        self.assertEqual([k["properties"]["timestamp"] for k in tp], [2000, 8000])
        self.assertEqual(res.warnings, [])
        self.follow(start_ms=2000, experimental=True)  # 예전 플래그도 그대로 받음

    def test_other_entity_refused(self):
        with self.assertRaises(M.Unsupported):
            self.follow(player="좀비")
        self.follow(player="sune5")
        self.follow(player="플레이어")

    def test_dimension_change_in_window_refused(self):
        respawn = pkt(3000, 0x47, vi(2) + st("minecraft:the_nether"))
        src = make_mcpr(self.tmp / "dim.mcpr", recording=make_recording(extra={3000: respawn}))
        with self.assertRaises(M.Unsupported):
            M.make_follow_copy(src, self.out, view="LEFT", duration_ms=6000)
        M.make_follow_copy(src, self.out, view="LEFT", duration_ms=2000)  # 바뀌기 전 구간은 됨

    def test_removed_in_window_refused(self):
        remove = pkt(2500, 0x42, vi(1) + vi(157))
        src = make_mcpr(self.tmp / "rm.mcpr", recording=make_recording(extra={2500: remove}))
        with self.assertRaises(M.Unsupported):
            M.make_follow_copy(src, self.out, view="LEFT", duration_ms=6000)

    def test_longer_than_replay_refused(self):
        with self.assertRaises(M.McprError):
            self.follow(duration_ms=20000)

    def test_other_protocol_refused(self):
        src = make_mcpr(self.tmp / "old.mcpr", protocol=763)
        with self.assertRaises(M.Unsupported):
            M.make_follow_copy(src, self.out, view="LEFT", duration_ms=6000)

    def test_birds_eye_refused(self):
        with self.assertRaises(M.Unsupported):
            self.follow(view="BIRDS_EYE")


# ------------------------------------------------------------------ 요청 문장
class Request(unittest.TestCase):
    def test_phrases(self):
        P = M.parse_request
        self.assertEqual(P("시작부터 6초간 플레이어를 오른쪽에서 따라가"),
                         {"start_ms": 0, "duration_ms": 6000, "side": "right"})
        self.assertEqual(P("처음부터 8초 동안 왼쪽에서 10칸 떨어져서"),
                         {"start_ms": 0, "duration_ms": 8000, "side": "left", "distance": 10.0})
        self.assertEqual(P("3초부터 4초간 뒤에서")["start_ms"], 3000)
        self.assertEqual(P("1분 2초부터 5초간 오른쪽")["start_ms"], 62000)
        self.assertEqual(P("시작부터 6초까지 오른쪽")["end_ms"], 6000)
        self.assertTrue(P("끝까지 오른쪽에서").get("to_end"))
        self.assertTrue(P("오른쪽 왼쪽").get("side_conflict"))


# ------------------------------------------------------------------ CLI
class Cli(Base):
    def run_cli(self, *args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(SCRIPTS / "replay_path.py"), *args], capture_output=True,
                           text=True, encoding="utf-8", env=env, cwd=self.tmp)
        return p.returncode, p.stdout + p.stderr

    def test_korean_request(self):
        before = sha(self.src)
        rc, out = self.run_cli("follow", str(self.src), "--request", "시작부터 6초간 플레이어를 오른쪽에서 따라가")
        self.assertEqual(rc, 0, out)
        self.assertIn("replay_recordings", out)
        self.assertIn("원본을 덮어쓰지 마세요", out)
        made = list((self.tmp / "output" / "replay_copies").glob("*.mcpr"))
        self.assertEqual([p.name for p in made], ["리플레이.right6s.mcpr"])
        self.assertEqual(sha(self.src), before)

    def test_missing_side_or_duration(self):
        rc, out = self.run_cli("follow", str(self.src), "--request", "6초간 따라가")
        self.assertEqual(rc, 1, out)
        rc, out = self.run_cli("follow", str(self.src), "--side", "right")
        self.assertEqual(rc, 1, out)
        self.assertFalse((self.tmp / "output" / "replay_copies").exists()
                         and list((self.tmp / "output" / "replay_copies").iterdir()))

    def test_unsupported_exit_2(self):
        rc, out = self.run_cli("follow", str(self.src), "--request", "3초부터 2초간 오른쪽에서", "--player", "좀비")
        self.assertEqual(rc, 2, out)
        rc, out = self.run_cli("follow", str(self.src), "--request", "3~8초 플레이어를 오른쪽에서 따라가")
        self.assertEqual(rc, 0, out)

    def test_inspect_read_only(self):
        before = sha(self.src)
        rc, out = self.run_cli("inspect", str(self.src))
        self.assertEqual(rc, 0, out)
        self.assertIn("sune5", out)
        self.assertEqual(sha(self.src), before)


# ------------------------------------------------------------------ (선택) 진짜 리플레이 회귀
@unittest.skipUnless(os.environ.get("RMC_REAL_MCPR"), "RMC_REAL_MCPR 가 없으면 건너뜀")
class RealReplay(unittest.TestCase):
    def test_reproduces_in_game_verified_copy(self):
        real = Path(os.environ["RMC_REAL_MCPR"])
        before = sha(real)
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / real.name
            shutil.copyfile(real, copy)  # 진짜 파일은 읽기만, 작업은 임시 복사본으로
            res = M.make_follow_copy(copy, Path(d) / "out", view="LEFT", duration_ms=6000)
            self.assertEqual(res.output_sha256, VERIFIED_SHA)
            self.assertAlmostEqual(res.first_yaw, -98.4375, places=3)
        self.assertEqual(sha(real), before)


if __name__ == "__main__":
    unittest.main()
