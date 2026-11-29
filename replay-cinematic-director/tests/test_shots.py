# -*- coding: utf-8 -*-
"""replay-cinematic-director 테스트 (표준 라이브러리 unittest).

실행:  python -m unittest discover -s tests -v      (스킬 폴더에서)
       python tests/test_shots.py
"""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from rmc import builders as B  # noqa: E402
from rmc import presets as P  # noqa: E402
from rmc import schema  # noqa: E402
from rmc import safecopy  # noqa: E402
from rmc.follow_view import explain_spoken_request, resolve_follow_view  # noqa: E402
from rmc.generate_lib import generate, load_spec, make_template, build_shot  # noqa: E402
from rmc.geometry import look_at, orbit_position, parse_angle  # noqa: E402
from rmc.inspect_lib import describe  # noqa: E402
from rmc.shotio import (ShotIOError, decode_share_code, encode_share_code, ensure_output, guard_not_replay,  # noqa: E402
                        load_shot_file, parse_json_text, slugify, to_json_text, write_new_file)

SAMPLES = ROOT / "samples"
CENTER = [100.5, 64.0, -200.5]
ENT = {"entity_uuid": "123e4567-e89b-12d3-a456-426614174000", "entity_name": "Zergling"}


def sample(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def run_cli(script, *args, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, encoding="utf-8", cwd=cwd, env=env)
    return p.returncode, p.stdout + p.stderr


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rcd 테스트 "))  # 공백 + 한글 경로
        self.out = self.tmp / "output"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---------------------------------------------------------------- 1. 정상 입력
class ValidInput(TmpCase):
    def test_samples_validate(self):
        for n, kind in (("sample_orbit.json", "orbit"), ("sample_follow.json", "follow"), ("sample_manual.json", "manual")):
            rep = schema.validate_shot(sample(n))
            self.assertTrue(rep.ok, (n, [f.message for f in rep.errors]))
            self.assertEqual(rep.shot_kind, kind)

    def test_all_presets_generate_valid_shots(self):
        self.assertEqual(len(P.PRESETS), 8)
        for pid, p in P.PRESETS.items():
            params = {"center": CENTER} if "center" in p.needs else dict(ENT)
            shot = build_shot(pid, params)
            rep = schema.validate_shot(shot)
            self.assertTrue(rep.ok, (pid, [f.message for f in rep.errors]))
            self.assertEqual(rep.shot_kind, p.kind)

    def test_preset_names_match_spec(self):
        names = {p.name_ko for p in P.PRESETS.values()}
        for expected in ("캐릭터 소개용 오빗", "캐릭터 추적", "던전 입구 전경", "보스 등장 와이드샷", "전투 측면샷",
                         "느린 카메라 접근", "뒤로 물러나는 카메라", "로우앵글 영웅샷"):
            self.assertIn(expected, names)

    def test_orbit_geometry_matches_mod_formula(self):
        shot = build_shot("orbit", {"center": [10, 60, 20], "radius": 5, "height": 2, "revolutions": 0.5, "duration_sec": 4, "start_angle": "east"})
        o = shot["orbit"]
        self.assertEqual((o["startAngleDegrees"], o["revolutions"], o["clockwise"]), (0.0, 0.5, False))
        x, y, z = orbit_position((10, 60, 20), 5, 5, 2, 0)
        self.assertAlmostEqual(x, 15.0)
        self.assertAlmostEqual(y, 62.0)
        self.assertAlmostEqual(z, 20.0)
        # 남쪽(+Z)에 있는 카메라가 중심(북쪽)을 보면 yaw=180(북), 같은 높이면 pitch=0
        yaw, pitch = look_at((0, 0, 5), (0, 0, 0))
        self.assertAlmostEqual(abs(yaw), 180.0)
        self.assertAlmostEqual(pitch, 0.0)
        yaw, pitch = look_at((0, 0, 0), (0, 0, 5))  # +Z 를 보면 yaw 0
        self.assertAlmostEqual(yaw, 0.0)
        yaw, pitch = look_at((0, 0, 0), (5, 0, 0))  # +X(동쪽) 를 보면 yaw -90
        self.assertAlmostEqual(yaw, -90.0)
        _, pitch = look_at((0, 0, 0), (0, -3, 3))   # 아래를 보면 pitch 양수
        self.assertGreater(pitch, 0)

    def test_follow_camera_height_converts_to_elevation(self):
        shot = build_shot("follow", dict(ENT, distance=10, camera_height=5, duration_sec=5))
        self.assertAlmostEqual(shot["follow"]["startElevationDegrees"], 30.0, places=3)

    def test_manual_path_auto_direction_and_yaw_unwrap(self):
        shot = build_shot("path", {"points": ["0,70,0,170,0", "5,70,5,-170,0"], "duration_sec": 4})
        pts = shot["manualPath"]["points"]
        self.assertAlmostEqual(pts[1]["yaw"], 190.0)  # -170 -> 190 (170 에서 가장 가까운 등가 각도)
        shot = build_shot("path", {"points": ["0,70,0", "0,70,10"], "duration_sec": 4})
        self.assertAlmostEqual(shot["manualPath"]["points"][0]["yaw"], 0.0)

    def test_generate_writes_shot_and_reports(self):
        res = generate("orbit", {"center": CENTER, "radius": 6, "height": 2, "revolutions": 0.5, "duration_sec": 8, "name": "글링 반 바퀴"}, self.out, want_share_code=True)
        self.assertTrue(res.ok, res.message)
        self.assertTrue(res.shot_path.exists())
        self.assertEqual(res.shot_path.parent, self.out / "generated_shots")
        self.assertTrue(any(p.suffix == ".json" for p in (self.out / "validation_reports").iterdir()))
        data, _ = load_shot_file(res.shot_path)
        self.assertEqual(data["name"], "글링 반 바퀴")
        raw = res.shot_path.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM 없이 저장")
        self.assertNotIn(b"\r\n", raw)
        self.assertEqual(json.loads(decode_share_code(res.share_code)), data)

    def test_timing_fit_and_look(self):
        shot = build_shot("orbit", {"center": CENTER, "radius": 6, "height": 2, "revolutions": 0.5, "duration_sec": 8, "fit_span_sec": 30, "time_of_day": "sunset", "weather": "rain"})
        self.assertEqual(shot["timing"], {"mode": "FIT", "spanMillis": 30000})
        self.assertEqual(shot["look"], {"time": "SUNSET", "weather": "RAIN"})
        self.assertTrue(schema.validate_shot(shot).ok)


# ---------------------------------------------------------------- 2. 깨진 JSON
class BrokenJson(TmpCase):
    def test_syntax_errors_are_readable(self):
        for text in ("", "   ", "{", '{"a": }', "[1,2", "{'a': 1}", '{"a": NaN}', '{"a": Infinity}'):
            with self.assertRaises(ShotIOError, msg=text):
                parse_json_text(text)

    def test_not_an_object(self):
        for text in ("[]", "42", "null", '"hi"'):
            data, _ = parse_json_text(text)
            rep = schema.validate_shot(data)
            self.assertFalse(rep.ok)
            self.assertEqual(rep.errors[0].code, "not_object")

    def test_wrong_format_and_version(self):
        s = sample("sample_orbit.json")
        s["format"] = "something.else"
        self.assertIn("bad_format", {f.code for f in schema.validate_shot(s).errors})
        s = sample("sample_orbit.json")
        s["version"] = 2
        self.assertIn("newer_version", {f.code for f in schema.validate_shot(s).errors})

    def test_cli_validate_broken_file_exit_code(self):
        bad = self.tmp / "깨진 샷.json"
        bad.write_text('{"format": "replaymodcinematics.shot", ', encoding="utf-8")
        rc, out = run_cli("validate_shot.py", str(bad), "--output-dir", str(self.out))
        self.assertEqual(rc, 2)
        self.assertIn("JSON 문법 오류", out)

    def test_bom_and_duplicate_keys_tolerated_with_note(self):
        text = "\ufeff" + json.dumps(sample("sample_orbit.json"))
        data, notes = parse_json_text(text)
        self.assertTrue(notes.get("bom"))
        self.assertTrue(schema.validate_shot(data).ok)
        data, notes = parse_json_text('{"a": 1, "a": 2}')
        self.assertEqual(notes["duplicate_keys"], ["a"])

    def test_non_utf8_file_rejected(self):
        f = self.tmp / "cp949.json"
        f.write_bytes('{"name": "글링"}'.encode("cp949"))
        with self.assertRaises(ShotIOError):
            load_shot_file(f)

    def test_oversized_file_rejected(self):
        f = self.tmp / "big.json"
        f.write_text(" " * (schema.MAX_FILE_BYTES + 10), encoding="utf-8")
        with self.assertRaises(ShotIOError):
            load_shot_file(f)

    def test_broken_share_code(self):
        for code in ("RMC1:", "RMC1:!!!!", "RMC1:eNpLTEwEAAH7AWk", "XYZ:abc"):
            with self.assertRaises(ShotIOError, msg=code):
                decode_share_code(code)


# ---------------------------------------------------------------- 3. 좌표/값 누락
class MissingCoordinates(TmpCase):
    def test_orbit_without_center_makes_template_not_shot(self):
        res = generate("orbit", {"radius": 6, "height": 2, "revolutions": 0.5, "duration_sec": 8}, self.out)
        self.assertFalse(res.ok)
        self.assertIsNone(res.shot)
        self.assertIn("center", res.missing)
        self.assertTrue(res.template_path.exists())
        spec = json.loads(res.template_path.read_text(encoding="utf-8"))
        self.assertEqual(spec["params"]["center"], [None, None, None])
        self.assertFalse((self.out / "generated_shots").exists(), "좌표가 없으면 샷 파일을 만들지 않는다")

    def test_partial_center_rejected(self):
        with self.assertRaises(B.MissingInput):
            B.build_orbit({"center": [1, None, 3], "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5})

    def test_follow_without_entity_never_guesses_uuid(self):
        res = generate("follow", {"distance": 6, "duration_sec": 5}, self.out)
        self.assertIsNone(res.shot)
        self.assertEqual(set(res.missing), {"entity_uuid", "entity_name"})

    def test_follow_entity_validation(self):
        with self.assertRaises(B.BadInput):
            B.build_follow({"entity_uuid": "nope", "entity_name": "x", "distance": 5, "duration_sec": 5})
        with self.assertRaises(B.BadInput):
            B.build_follow({"entity_uuid": schema.NIL_UUID, "entity_name": "x", "distance": 5, "duration_sec": 5})
        with self.assertRaises(B.MissingInput):
            B.build_follow({"entity_uuid": ENT["entity_uuid"], "distance": 5, "duration_sec": 5})

    def test_path_needs_two_points(self):
        for pts in (None, [], ["0,70,0"]):
            with self.assertRaises(B.MissingInput):
                B.build_manual({"points": pts, "duration_sec": 5})
        with self.assertRaises(B.MissingInput):
            B.build_manual({"points": [{"x": 0, "y": 1}, {"x": 1, "y": 1, "z": 1}], "duration_sec": 5})

    def test_validator_flags_missing_fields(self):
        s = sample("sample_orbit.json")
        del s["orbit"]["center"]["y"]
        rep = schema.validate_shot(s)
        self.assertIn("missing_field", {f.code for f in rep.errors})
        s = sample("sample_manual.json")
        del s["manualPath"]["points"][1]["x"]
        self.assertFalse(schema.validate_shot(s).ok)
        s = sample("sample_manual.json")
        s["manualPath"]["points"] = s["manualPath"]["points"][:1]
        self.assertIn("need_two_points", {f.code for f in schema.validate_shot(s).errors})
        s = sample("sample_follow.json")
        del s["trackedEntity"]
        self.assertIn("missing_entity", {f.code for f in schema.validate_shot(s).errors})
        s = sample("sample_orbit.json")
        del s["orbit"]
        self.assertIn("missing_orbit", {f.code for f in schema.validate_shot(s).errors})

    def test_bad_coordinate_values(self):
        s = sample("sample_orbit.json")
        s["orbit"]["center"]["x"] = "abc"
        self.assertIn("bad_type", {f.code for f in schema.validate_shot(s).errors})
        s = sample("sample_orbit.json")
        s["orbit"]["center"]["z"] = 1e12
        self.assertIn("out_of_range", {f.code for f in schema.validate_shot(s).errors})
        with self.assertRaises(B.BadInput):
            B.as_xyz([1, float("nan"), 3], "center")
        with self.assertRaises(B.BadInput):
            B.as_xyz([1, "x", 3], "center")

    def test_template_for_every_kind_and_preset(self):
        for k in list(("orbit", "follow", "path")) + list(P.PRESETS):
            p = make_template(k, self.out)
            spec = json.loads(p.read_text(encoding="utf-8"))
            self.assertIn("params", spec)
            self.assertNotIn("format", spec, "템플릿은 샷 JSON 이 아니라 요청서")

    def test_spec_roundtrip_from_template(self):
        t = make_template("orbit", self.out)
        spec = json.loads(t.read_text(encoding="utf-8"))
        spec["params"].update({"center": CENTER, "radius": 5, "height": 2, "revolutions": 0.5, "duration_sec": 6})
        filled = self.tmp / "채운 요청서.json"
        filled.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        items = load_spec(filled)
        res = generate(items[0]["kind"], items[0]["params"], self.out)
        self.assertTrue(res.ok, res.message)
        # 아직 비어 있는 템플릿은 다시 템플릿으로 돌아간다
        items = load_spec(t)
        res = generate(items[0]["kind"], items[0]["params"], self.out)
        self.assertFalse(res.ok)
        self.assertTrue(res.missing)


# ---------------------------------------------------------------- 4. 잘못된 시간값
class BadTimeValues(TmpCase):
    def test_zero_and_negative_duration_rejected_by_generator(self):
        for d in (0, -1, -8.5):
            with self.assertRaises(B.BadInput, msg=d):
                B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": d})
        with self.assertRaises(B.BadInput):
            B.build_follow(dict(ENT, distance=5, duration_sec=0))
        with self.assertRaises(B.BadInput):
            B.build_manual({"points": ["0,0,0", "1,1,1"], "duration_sec": -2})

    def test_missing_duration_is_missing_input(self):
        with self.assertRaises(B.MissingInput):
            B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1})

    def test_keyframe_limits(self):
        for k in (0, 1, 601, 2.5):
            with self.assertRaises(B.BadInput, msg=k):
                B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5, "keyframes": k})

    def test_duration_too_short_for_keyframes(self):
        with self.assertRaises(B.BadInput):
            B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_ms": 10, "keyframes": 48})

    def test_validator_time_rules(self):
        for key, val, code in (("durationMillis", 0, "bad_duration"), ("durationMillis", -5000, "bad_duration"),
                               ("keyframes", 1, "bad_keyframes"), ("keyframes", 601, "bad_keyframes"),
                               ("durationMillis", 10, "duration_too_short")):
            s = sample("sample_orbit.json")
            s["orbit"][key] = val
            self.assertIn(code, {f.code for f in schema.validate_shot(s).errors}, (key, val))
        s = sample("sample_orbit.json")
        s["orbit"]["durationMillis"] = 80  # 단위 실수(초를 ms 로) 경고
        s["orbit"]["keyframes"] = 2
        self.assertIn("very_short", {f.code for f in schema.validate_shot(s).warnings})

    def test_orbit_revolutions_and_radius(self):
        s = sample("sample_orbit.json")
        s["orbit"]["revolutions"] = 0
        self.assertIn("bad_revolutions", {f.code for f in schema.validate_shot(s).errors})
        s = sample("sample_orbit.json")
        s["orbit"]["startRadiusX"] = -1
        self.assertIn("bad_radius", {f.code for f in schema.validate_shot(s).errors})

    def test_hold_speed_ranges(self):
        for k, v, code in (("holdMillis", -1, "bad_hold"), ("holdMillis", 600001, "bad_hold"), ("speed", 0.05, "bad_speed"), ("speed", 11, "bad_speed")):
            s = sample("sample_manual.json")
            s["manualPath"]["points"][1][k] = v
            self.assertIn(code, {f.code for f in schema.validate_shot(s).errors})

    def test_follow_ranges(self):
        for k, v, code in (("distance", 0, "bad_distance"), ("startElevationDegrees", 80, "bad_elevation"),
                           ("smoothingMillis", 20000, "bad_smoothing"), ("maxTurnDegreesPerSecond", 4000, "bad_turn_limit")):
            s = sample("sample_follow.json")
            s["follow"][k] = v
            self.assertIn(code, {f.code for f in schema.validate_shot(s).errors}, k)

    def test_fit_span_bounds(self):
        with self.assertRaises(B.BadInput):
            build_shot("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5, "fit_span_sec": 0})

    def test_replay_start_flag_validation(self):
        rc, out = run_cli("generate_shot.py", "orbit", "--center", "1", "2", "3", "--radius", "5", "--height", "1", "--revolutions", "1",
                          "--duration-sec", "5", "--replay-start", "abc", "--output-dir", str(self.out))
        self.assertEqual(rc, 2)
        self.assertIn("MM:SS", out)


# ---------------------------------------------------------------- 5. 파일 충돌 / 원본 보호
class FileConflicts(TmpCase):
    def test_write_new_file_never_overwrites(self):
        d = self.tmp / "d"
        a = write_new_file(d, "shot", ".json", "A")
        b = write_new_file(d, "shot", ".json", "B")
        c = write_new_file(d, "shot", ".json", "C")
        self.assertEqual([a.name, b.name, c.name], ["shot.json", "shot-2.json", "shot-3.json"])
        self.assertEqual(a.read_text(), "A")

    def test_generate_twice_same_second_keeps_both(self):
        p = {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5, "name": "같은 이름"}
        r1 = generate("orbit", p, self.out)
        r2 = generate("orbit", p, self.out)
        self.assertNotEqual(r1.shot_path, r2.shot_path)
        self.assertTrue(r1.shot_path.exists() and r2.shot_path.exists())

    def test_mcpr_is_never_touched(self):
        f = self.tmp / "리플레이.mcpr"
        f.write_bytes(b"PK\x03\x04dummy")
        before = f.read_bytes()
        with self.assertRaises(ShotIOError):
            guard_not_replay(f)
        with self.assertRaises(ShotIOError):
            load_shot_file(f)
        res = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out, base_path=str(f))
        self.assertIsNone(res.shot)
        self.assertEqual(f.read_bytes(), before)

    def test_output_inside_shot_library_refused(self):
        lib = self.tmp / "config" / "replaymodcinematics" / "shots"
        lib.mkdir(parents=True)
        with self.assertRaises(ShotIOError):
            ensure_output(lib, "generated_shots")

    def make_library(self, n=2):
        lib = self.tmp / "인스턴스" / "config" / "replaymodcinematics" / "shots"
        lib.mkdir(parents=True)
        for i in range(n):
            (lib / f"existing{i}.json").write_text(json.dumps(sample("sample_orbit.json")), encoding="utf-8")
        return lib

    def test_install_dry_run_changes_nothing(self):
        lib = self.make_library()
        shot = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out).shot_path
        before = sorted(p.name for p in lib.iterdir())
        rc, out = run_cli("install_shots.py", str(shot), "--shots-dir", str(lib), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertIn("미리보기", out)
        self.assertEqual(sorted(p.name for p in lib.iterdir()), before)

    def test_install_apply_backs_up_and_never_overwrites(self):
        lib = self.make_library()
        originals = {p.name: p.read_bytes() for p in lib.iterdir()}
        shot = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out).shot_path
        # 같은 이름의 기존 파일이 이미 있는 상황 만들기
        clash = lib / shot.name
        clash.write_text("기존 내용 - 지우면 안 됨", encoding="utf-8")
        originals[clash.name] = clash.read_bytes()
        rc, out = run_cli("install_shots.py", str(shot), "--shots-dir", str(lib), "--output-dir", str(self.out), "--apply")
        self.assertEqual(rc, 0, out)
        for name, data in originals.items():
            self.assertEqual((lib / name).read_bytes(), data, f"{name} 이 바뀜")
        new_files = [p for p in lib.iterdir() if p.name not in originals]
        self.assertEqual(len(new_files), 1)
        self.assertTrue(new_files[0].name.endswith("-2.json"))
        backups = list((self.out / "backups").glob("shots-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual({p.name for p in backups[0].glob("*.json")} - {"MANIFEST.json"}, set(originals))
        manifests = list((self.out / "backups").glob("install-manifest-*.json"))
        self.assertEqual(len(manifests), 1)
        # 롤백: 추가한 파일만 backups/rolled-back-* 으로 이동(삭제 아님)
        rc, out = run_cli("install_shots.py", "--rollback", str(manifests[0]), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertEqual({p.name for p in lib.iterdir()}, set(originals))
        moved = list((self.out / "backups").glob("rolled-back-*/*.json"))
        self.assertEqual(len(moved), 1)

    def test_rollback_leaves_modified_files(self):
        lib = self.make_library(0)
        shot = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out).shot_path
        plan = safecopy.plan_install([shot], lib)
        m = safecopy.apply_install(plan, lib, self.out)
        installed = lib / m["copied"][0]["name"]
        installed.write_text(installed.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # 사용자가 수정
        r = safecopy.rollback_install(Path(m["manifest_path"]), self.out)
        self.assertEqual(r["moved"], [])
        self.assertTrue(installed.exists())

    def test_install_rejects_invalid_and_non_json(self):
        lib = self.make_library(0)
        bad = self.tmp / "bad.json"
        s = sample("sample_orbit.json")
        s["orbit"]["durationMillis"] = -1
        bad.write_text(json.dumps(s), encoding="utf-8")
        txt = self.tmp / "memo.txt"
        txt.write_text("hi", encoding="utf-8")
        mcpr = self.tmp / "a.mcpr"
        mcpr.write_bytes(b"x")
        plan = safecopy.plan_install([bad, txt, mcpr], lib)
        self.assertEqual([i["status"] for i in plan], ["rejected"] * 3)
        rc, out = run_cli("install_shots.py", str(bad), "--shots-dir", str(lib), "--output-dir", str(self.out), "--apply")
        self.assertEqual(rc, 1, out)
        self.assertEqual(list(lib.iterdir()), [])

    def test_install_missing_dir(self):
        shot = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out).shot_path
        ghost = self.tmp / "없는폴더" / "config" / "replaymodcinematics" / "shots"
        rc, out = run_cli("install_shots.py", str(shot), "--shots-dir", str(ghost), "--output-dir", str(self.out), "--apply")
        self.assertEqual(rc, 2)
        self.assertIn("샷 폴더가 없습니다", out)
        self.assertFalse(ghost.exists())

    def test_backup_and_restore_without_overwrite(self):
        lib = self.make_library(2)
        rc, out = run_cli("backup_shots.py", "--shots-dir", str(lib), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        bdir = next((self.out / "backups").glob("shots-*"))
        (lib / "existing0.json").write_text("{}", encoding="utf-8")  # 변경
        (lib / "existing1.json").unlink()                              # 삭제
        rc, out = run_cli("backup_shots.py", "--shots-dir", str(lib), "--restore", str(bdir), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertEqual((lib / "existing0.json").read_text(encoding="utf-8"), "{}")  # 충돌 파일은 덮어쓰지 않음
        self.assertTrue((lib / "existing1.json").exists())                            # 없는 파일은 복원
        self.assertIn("건너뜀", out)

    def test_korean_and_windows_style_names(self):
        self.assertTrue(slugify("글링 소개").startswith("shot_"))
        self.assertTrue(slugify("글링 소개").isascii())
        self.assertEqual(slugify("My Shot #1"), "my_shot_1" if slugify("My Shot #1").startswith("my_shot_1") else "x")
        for reserved in ("CON", "nul", "COM1"):
            self.assertNotIn(slugify(reserved).lower(), {"con", "nul", "com1"})
        self.assertNotRegex(slugify('a<b>:"c/d\\e|f?g*h'), r'[<>:"/\\|?*]')
        data = sample("sample_orbit.json")
        data["name"] = "한글 이름 🎬"
        txt = to_json_text(data)
        self.assertIn("한글 이름", txt)  # 이스케이프 없이 UTF-8 그대로
        f = write_new_file(self.tmp / "폴더 이름 공백", "한글샷", ".json", txt)
        self.assertEqual(load_shot_file(f)[0]["name"], "한글 이름 🎬")
        # 따옴표/공백/한글 포함 경로 CLI
        rc, out = run_cli("inspect_shots.py", str(f))
        self.assertEqual(rc, 0, out)
        self.assertIn("한글 이름", out)

    def test_windows_path_strings_are_handled(self):
        from pathlib import PureWindowsPath
        p = PureWindowsPath(r"C:\Users\홍길동\AppData\Roaming\.minecraft\config\replaymodcinematics\shots")
        self.assertEqual([x.lower() for x in p.parts[-2:]], ["replaymodcinematics", "shots"])
        from rmc.shotio import looks_like_shot_library
        lib = self.tmp / "config" / "ReplayModCinematics" / "SHOTS"
        lib.mkdir(parents=True)
        self.assertTrue(looks_like_shot_library(lib))


# ---------------------------------------------------------------- 6. 지원하지 않는 형식/종류
class Unsupported(TmpCase):
    def test_unknown_kind_and_preset(self):
        with self.assertRaises(B.BadInput):
            build_shot("spiral_crane", {})
        with self.assertRaises(B.BadInput):
            P.build_preset("nope", {})
        res = generate("spiral_crane", {}, self.out)
        self.assertFalse(res.ok)
        self.assertIn("알 수 없는", res.message)

    def test_unsupported_enums_rejected_by_generator(self):
        with self.assertRaises(B.BadInput):
            B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5, "easing": "bounce"})
        with self.assertRaises(B.BadInput):
            B.build_follow(dict(ENT, distance=5, duration_sec=5, view="DIAGONAL"))
        with self.assertRaises(B.BadInput):
            B.build_follow(dict(ENT, distance=5, duration_sec=5, focal_point="TOE"))
        with self.assertRaises(B.BadInput):
            B.build_manual({"points": ["0,0,0", "1,1,1"], "duration_sec": 5, "orientation": "TRACK_ENTITY"})
        with self.assertRaises(B.BadInput):
            B.build_orbit({"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5, "clockwise": "maybe"})

    def test_unsupported_follow_offsets(self):
        # 모드에는 '임의 좌우 오프셋'이 없고 고도각 -70~70 만 있음
        with self.assertRaises(B.BadInput):
            B.build_follow(dict(ENT, distance=5, duration_sec=5, elevation=85))
        with self.assertRaises(B.BadInput):
            B.build_follow(dict(ENT, distance=5, duration_sec=5, camera_height=9))

    def test_validator_warns_on_unknown_enum_like_game_falls_back(self):
        s = sample("sample_orbit.json")
        s["orbit"]["easing"] = "BOUNCE"
        rep = schema.validate_shot(s)
        self.assertTrue(rep.ok)
        self.assertIn("unknown_enum", {f.code for f in rep.warnings})

    def test_non_json_file_argument(self):
        f = self.tmp / "샷.txt"
        f.write_text("hello", encoding="utf-8")
        rc, out = run_cli("validate_shot.py", str(f), "--no-report")
        self.assertEqual(rc, 2)

    def test_missing_file(self):
        rc, out = run_cli("inspect_shots.py", str(self.tmp / "없음.json"))
        self.assertEqual(rc, 2)
        self.assertIn("찾을 수 없습니다", out)


# ---------------------------------------------------------------- 7. 미확인 필드 보존
class PreserveUnknown(TmpCase):
    def test_base_unknown_fields_survive(self):
        base = sample("sample_orbit.json")
        base["futureField"] = {"keep": [1, 2, 3]}
        base["orbit"]["extraNested"] = "stay"
        b = self.tmp / "기준 샷.json"
        b.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
        res = generate("orbit", {"center": CENTER, "radius": 7, "height": 3, "revolutions": 0.75, "duration_sec": 6, "name": "복제"}, self.out, base_path=str(b))
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.shot["futureField"], {"keep": [1, 2, 3]})
        self.assertEqual(res.shot["orbit"]["extraNested"], "stay")
        self.assertEqual(res.shot["orbit"]["startRadiusX"], 7.0)
        self.assertEqual(res.shot["name"], "복제")
        self.assertEqual(base["orbit"]["startRadiusX"], 8, "기준 파일 dict 는 그대로")
        self.assertEqual(json.loads(b.read_text(encoding="utf-8"))["orbit"]["startRadiusX"], 8, "기준 파일 자체도 그대로")
        self.assertIn("unknown_fields", {f.code for f in res.report.infos})

    def test_follow_from_base_reuses_entity_and_replay_link(self):
        base = sample("sample_follow.json")
        base["projectKey"] = "ab" * 32
        base["trackedEntity"]["entityId"] = 77
        base["trackedEntity"]["eyeHeight"] = 0.8
        base["trackedEntity"]["modded"] = "x"
        b = self.tmp / "follow base.json"
        b.write_text(json.dumps(base), encoding="utf-8")
        res = generate("follow", {"distance": 9, "duration_sec": 6, "view": "left"}, self.out, base_path=str(b))
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.shot["trackedEntity"]["uuid"], base["trackedEntity"]["uuid"])
        self.assertEqual(res.shot["trackedEntity"]["modded"], "x")
        self.assertEqual(res.shot["projectKey"], base["projectKey"])
        self.assertEqual(res.shot["follow"]["view"], "LEFT")
        self.assertNotIn("timing", res.shot, "base 의 timing 은 새 샷에 끌려오지 않음")

    def test_orbit_from_follow_base_disables_follow(self):
        b = self.tmp / "f.json"
        b.write_text(json.dumps(sample("sample_follow.json")), encoding="utf-8")
        res = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out, base_path=str(b))
        self.assertTrue(res.ok, res.message)
        self.assertFalse(res.shot["follow"]["enabled"])
        self.assertNotIn("trackedEntity", res.shot)
        self.assertNotIn("projectKey", res.shot)

    def test_invalid_base_is_refused(self):
        s = sample("sample_orbit.json")
        del s["orbit"]["center"]
        b = self.tmp / "bad base.json"
        b.write_text(json.dumps(s), encoding="utf-8")
        res = generate("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5}, self.out, base_path=str(b))
        self.assertIsNone(res.shot)
        self.assertIn("--base", res.message)

    def test_inspect_is_read_only(self):
        f = self.tmp / "ro.json"
        data = sample("sample_follow.json")
        data["mystery"] = 1
        f.write_text(json.dumps(data), encoding="utf-8")
        before = f.read_bytes()
        rc, out = run_cli("inspect_shots.py", str(f))
        self.assertEqual(rc, 0, out)
        self.assertIn("mystery", out)
        self.assertEqual(f.read_bytes(), before)

    def test_share_code_roundtrip(self):
        for n in ("sample_orbit.json", "sample_follow.json", "sample_manual.json"):
            d = sample(n)
            self.assertEqual(json.loads(decode_share_code(encode_share_code(d))), d)
        self.assertTrue(encode_share_code(sample("sample_orbit.json")).startswith("RMC1:"))


# ---------------------------------------------------------------- 8. 모드 실제 코드(ShotCodec)와의 일치
class OracleAgreement(unittest.TestCase):
    """tools/oracle 로 '진짜 jar 의 ShotCodec.fromJson' 을 돌려 기록한 판정(tests/fixtures/oracle_verdicts.json)과 비교.
    - 게임이 거부한 케이스를 우리가 통과시키면(false accept) 실패
    - 우리가 게임보다 엄격한 경우는 허용 목록(의도된 의미 검사/타입 엄격)만 허용"""

    STRICTER_ALLOWED = {"need_two_points", "missing_points", "missing_orbit", "missing_entity", "bad_type", "missing_field", "placeholder_uuid"}

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((HERE / "fixtures" / "oracle_verdicts.json").read_text(encoding="utf-8"))

    def verdict(self, text):
        try:
            data, _ = parse_json_text(text)
        except ShotIOError:
            return False, {"syntax"}
        rep = schema.validate_shot(data)
        return rep.ok, {f.code for f in rep.errors}

    def test_fixture_is_meaningful(self):
        cases = self.data["cases"]
        self.assertGreaterEqual(len(cases), 150)
        self.assertGreater(sum(c["game_verdict"] == "ok" for c in cases), 30)
        self.assertGreater(sum(c["game_verdict"] == "rejected" for c in cases), 50)
        self.assertEqual(sum(c["game_verdict"] == "crash" for c in cases), 0)

    def test_no_false_accepts(self):
        bad = []
        for c in self.data["cases"]:
            if c["game_verdict"] == "rejected":
                ok, _ = self.verdict(c["text"])
                if ok:
                    bad.append((c["name"], c["game_message"]))
        self.assertEqual(bad, [], "게임이 거부하는데 우리 검증이 통과시킨 케이스")

    def test_generated_shots_are_accepted_by_real_codec(self):
        valid = [c for c in self.data["cases"] if c["tag"] == "valid"]
        self.assertGreaterEqual(len(valid), 14)
        for c in valid:
            self.assertEqual(c["game_verdict"], "ok", c["name"])
            self.assertTrue(self.verdict(c["text"])[0], c["name"])

    def test_extra_strictness_is_only_the_intended_kind(self):
        for c in self.data["cases"]:
            if c["game_verdict"] == "ok":
                ok, codes = self.verdict(c["text"])
                if not ok:
                    self.assertTrue(codes <= self.STRICTER_ALLOWED, (c["name"], codes))

    def test_live_oracle_if_available(self):
        jar, gson = os.environ.get("RMC_JAR"), os.environ.get("RMC_GSON")
        if not (jar and gson and shutil.which("java") and shutil.which("javac")):
            self.skipTest("RMC_JAR / RMC_GSON / java 가 없어 실시간 오라클 대조는 건너뜀 (기록된 판정으로 위 테스트는 수행됨)")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cp = f"{jar}{os.pathsep}{gson}"
            subprocess.run(["javac", "-cp", cp, "-d", str(td / "cls"), str(ROOT.parent / "tools" / "oracle" / "Oracle.java")], check=True)
            for name in ("shot_a",):
                shot = build_shot("orbit", {"center": CENTER, "radius": 5, "height": 1, "revolutions": 1, "duration_sec": 5})
                f = td / f"{name}.json"
                f.write_text(to_json_text(shot), encoding="utf-8")
                p = subprocess.run(["java", "-cp", f"{td / 'cls'}{os.pathsep}{cp}", "Oracle", "check", str(f)], capture_output=True, text=True, encoding="utf-8")
                self.assertTrue(p.stdout.startswith("OK"), p.stdout + p.stderr)


# ---------------------------------------------------------------- 9. CLI 연기 테스트 + 스킬 구조
class CliAndSkill(TmpCase):
    def test_cli_preset_end_to_end(self):
        rc, out = run_cli("generate_shot.py", "preset", "boss_reveal_wide", "--center", "10", "64", "-5", "--name", "보스 등장", "--output-dir", str(self.out), "--replay-start", "12:30")
        self.assertEqual(rc, 0, out)
        self.assertIn("12분 30초", out)
        self.assertIn("아직", out)  # '게임에서 작동함' 이라고 주장하지 않음
        files = list((self.out / "generated_shots").glob("*.json"))
        self.assertEqual(len(files), 1)
        rc, out = run_cli("validate_shot.py", str(files[0]), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        rc, out = run_cli("inspect_shots.py", str(files[0]))
        self.assertEqual(rc, 0, out)

    def test_cli_missing_coordinates_creates_template_exit_2(self):
        rc, out = run_cli("generate_shot.py", "preset", "low_angle_hero", "--output-dir", str(self.out))
        self.assertEqual(rc, 2)
        self.assertIn("추측하지 않습니다", out)
        self.assertEqual(len(list((self.out / "templates").glob("*.json"))), 1)
        self.assertFalse((self.out / "generated_shots").exists())

    def test_cli_bad_time(self):
        rc, out = run_cli("generate_shot.py", "orbit", "--center", "1", "2", "3", "--radius", "5", "--height", "1", "--revolutions", "1", "--duration-sec", "-3", "--output-dir", str(self.out))
        self.assertEqual(rc, 2)
        self.assertIn("0보다", out)

    def test_cli_batch_from_spec(self):
        spec = {"common": {"params": {"center": CENTER}}, "shots": [
            {"preset": "character_intro_orbit", "params": {"name": "A"}},
            {"preset": "slow_push_in", "params": {"name": "B"}},
            {"kind": "path", "params": {"name": "C", "points": ["0,70,0", "10,72,20"], "duration_sec": 4}}]}
        f = self.tmp / "배치 요청서.json"
        f.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        rc, out = run_cli("generate_shot.py", "from-spec", str(f), "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(list((self.out / "generated_shots").glob("*.json"))), 3)

    def test_cli_stdout_mode_writes_no_shot_file(self):
        rc, out = run_cli("generate_shot.py", "orbit", "--center", "1", "2", "3", "--radius", "5", "--height", "1", "--revolutions", "1", "--duration-sec", "5", "--stdout", "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertIn('"format": "replaymodcinematics.shot"', out)
        self.assertFalse((self.out / "generated_shots").exists())

    def test_skill_md_frontmatter(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        fm = text.split("---\n")[1]
        self.assertRegex(fm, r"(?m)^name: replay-cinematic-director$")
        self.assertRegex(fm, r"(?m)^description: .+")

    def test_scripts_use_only_stdlib(self):
        import ast
        stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
        for path in list(SCRIPTS.glob("*.py")) + list((SCRIPTS / "rmc").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    mods = [node.module.split(".")[0]]
                for m in mods:
                    if m == "rmc":
                        continue
                    if stdlib is not None:
                        self.assertIn(m, stdlib, f"{path.name}: 표준 라이브러리가 아닌 import {m}")


# ---------------------------------------------------------------- 9. 말한 쪽 ↔ 게임 enum (RMC 1.1.4, 2026-11-29 게임 확인)
class FollowSideMapping(TmpCase):
    """오른쪽/왼쪽은 캐릭터 기준이고 게임 enum 과 반대다. --view 의 LEFT/RIGHT 는 enum 그대로."""

    def _shot(self, **extra):
        params = dict(ENT, distance=8, duration_sec=6)
        params.update(extra)
        return B.build_follow(params)

    def test_spoken_right_is_enum_left(self):
        for raw in ("오른쪽", "우측", "오른손", "실제 오른쪽", "right", "RIGHT", "from the right",
                    "from-the-right", "from_the_right", "true right", "character's right", "right side",
                    "on the right"):
            self.assertEqual(self._shot(side=raw)["follow"]["view"], "LEFT", raw)
            self.assertTrue(schema.validate_shot(self._shot(side=raw)).ok, raw)

    def test_spoken_left_is_enum_right(self):
        for raw in ("왼쪽", "좌측", "왼손", "실제왼쪽", "left", "LEFT", "from the left",
                    "from-the-left", "true left", "character-left", "left of the character"):
            self.assertEqual(self._shot(side=raw)["follow"]["view"], "RIGHT", raw)

    def test_view_keeps_raw_enum_including_lowercase(self):
        self.assertEqual(self._shot(view="RIGHT")["follow"]["view"], "RIGHT")
        self.assertEqual(self._shot(view="right")["follow"]["view"], "RIGHT")
        self.assertEqual(self._shot(view="LEFT")["follow"]["view"], "LEFT")
        self.assertEqual(self._shot(view="left")["follow"]["view"], "LEFT")
        self.assertEqual(self._shot(view="birds-eye")["follow"]["view"], "BIRDS_EYE")
        self.assertEqual(self._shot(view="FRONT")["follow"]["view"], "FRONT")
        self.assertEqual(resolve_follow_view(None, None), "BACK")

    def test_view_accepts_spoken_phrases_but_not_bare_right_left(self):
        self.assertEqual(self._shot(view="오른쪽")["follow"]["view"], "LEFT")
        self.assertEqual(self._shot(view="왼쪽")["follow"]["view"], "RIGHT")
        self.assertEqual(self._shot(view="from-the-right")["follow"]["view"], "LEFT")
        self.assertEqual(self._shot(view="from-the-left")["follow"]["view"], "RIGHT")
        # 짧은 right/left 는 --view 에서 게임 enum 이름이다 (위 테스트).

    def test_side_overrides_battle_side_default_enum(self):
        bare = build_shot("battle_side", dict(ENT))
        self.assertEqual(bare["follow"]["view"], "RIGHT", "프리셋 기본값은 게임 enum RIGHT (실제 왼쪽)")
        self.assertEqual(build_shot("battle_side", dict(ENT, side="오른쪽"))["follow"]["view"], "LEFT")
        self.assertEqual(build_shot("battle_side", dict(ENT, side="왼쪽"))["follow"]["view"], "RIGHT")
        self.assertEqual(build_shot("battle_side", dict(ENT, side="right"))["follow"]["view"], "LEFT")
        self.assertEqual(build_shot("character_follow", dict(ENT))["follow"]["view"], "BACK")
        self.assertEqual(build_shot("character_follow", dict(ENT, side="왼쪽"))["follow"]["view"], "RIGHT")

    def test_disagreeing_side_and_view_is_rejected(self):
        with self.assertRaises(B.BadInput):
            self._shot(view="RIGHT", side="오른쪽")
        with self.assertRaises(B.BadInput):
            build_shot("battle_side", dict(ENT, view="RIGHT", side="right"))

    def test_agreeing_side_and_raw_view_is_ok(self):
        self.assertEqual(self._shot(view="LEFT", side="오른쪽")["follow"]["view"], "LEFT")
        self.assertEqual(self._shot(view="right", side="왼쪽")["follow"]["view"], "RIGHT")

    def test_unknown_side_and_view_are_rejected(self):
        with self.assertRaises(B.BadInput):
            self._shot(side="diagonal")
        with self.assertRaises(B.BadInput):
            self._shot(side="앞")
        with self.assertRaises(B.BadInput):
            self._shot(view="DIAGONAL")

    def test_explain_spoken_request(self):
        right = explain_spoken_request("글링 오른쪽에서 따라가")
        self.assertIn("follow.view LEFT", right)
        self.assertIn("--side right", right)
        left = explain_spoken_request("from the left")
        self.assertIn("follow.view RIGHT", left)
        self.assertIn("--side left", left)
        self.assertEqual(explain_spoken_request("뒤에서 따라가"), "")
        both = explain_spoken_request("오른쪽이랑 왼쪽")
        self.assertIn("한쪽만", both)
        diagonal = explain_spoken_request("오른쪽 뒤에서")
        self.assertIn("대각선", diagonal)
        self.assertIn("LEFT", diagonal)

    def test_inspect_caption_states_the_hand(self):
        right = "\n".join(describe(self._shot(view="RIGHT"))["summary"])
        left = "\n".join(describe(self._shot(side="오른쪽"))["summary"])
        self.assertIn("enum RIGHT", right)
        self.assertIn("실제 왼쪽", right)
        self.assertIn("enum LEFT", left)
        self.assertIn("실제 오른쪽", left)

    def test_cli_side_and_raw_view(self):
        def shot_json(*args):
            rc, out = run_cli("generate_shot.py", *args, "--entity-uuid", ENT["entity_uuid"], "--entity-name", "Zergling",
                              "--distance", "8", "--duration-sec", "6", "--stdout", "--output-dir", str(self.out))
            self.assertEqual(rc, 0, out)
            body = out.split("  ※", 1)[0]
            return json.loads(body)

        self.assertEqual(shot_json("follow", "--side", "오른쪽")["follow"]["view"], "LEFT")
        self.assertEqual(shot_json("follow", "--side", "왼쪽")["follow"]["view"], "RIGHT")
        self.assertEqual(shot_json("follow", "--side", "from-the-right")["follow"]["view"], "LEFT")
        self.assertEqual(shot_json("follow", "--view", "RIGHT")["follow"]["view"], "RIGHT")
        self.assertEqual(shot_json("follow", "--view", "left")["follow"]["view"], "LEFT")
        self.assertEqual(shot_json("follow", "--view", "오른쪽")["follow"]["view"], "LEFT")
        self.assertEqual(shot_json("preset", "battle_side", "--side", "right")["follow"]["view"], "LEFT")
        self.assertEqual(shot_json("preset", "battle_side")["follow"]["view"], "RIGHT")
        rc, out = run_cli("generate_shot.py", "follow", "--entity-uuid", ENT["entity_uuid"], "--entity-name", "Zergling",
                          "--distance", "8", "--duration-sec", "6", "--view", "RIGHT", "--side", "오른쪽",
                          "--stdout", "--output-dir", str(self.out))
        self.assertEqual(rc, 2, out)
        self.assertIn("LEFT", out)
        rc, out = run_cli("generate_shot.py", "list-presets", "--suggest", "글링을 오른쪽에서 따라가")
        self.assertEqual(rc, 0, out)
        self.assertIn("battle_side", out)
        self.assertIn("follow.view LEFT", out)

    def test_from_spec_side_without_view(self):
        spec = {"preset": "battle_side", "params": {"entity_uuid": ENT["entity_uuid"], "entity_name": "Zergling",
                                                    "side": "오른쪽", "duration_sec": 6}}
        f = self.tmp / "side-spec.json"
        f.write_text(json.dumps(spec), encoding="utf-8")
        rc, out = run_cli("generate_shot.py", "from-spec", str(f), "--stdout", "--output-dir", str(self.out))
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out.split("  ※", 1)[0])["follow"]["view"], "LEFT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
