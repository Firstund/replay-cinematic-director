# -*- coding: utf-8 -*-
"""게임(RMC 1.1.4)에서 실제로 저장한 Follow 샷(samples/real/sample_follow.json) 회귀 테스트 + 엔티티 등록부 테스트."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from rmc import builders as B  # noqa: E402
from rmc import entities as E  # noqa: E402
from rmc import schema  # noqa: E402
from rmc.generate_lib import build_shot, generate  # noqa: E402
from rmc.inspect_lib import describe  # noqa: E402
from rmc.shotio import ShotIOError, encode_share_code, load_shot_any, to_json_text  # noqa: E402

REAL = ROOT / "samples" / "real" / "sample_follow.json"
EXAMPLE_REG = ROOT / "samples" / "real" / "entities.example.json"
UUID = "68f1d16f-498b-493a-9611-fb4e04d223b2"


def real():
    return json.loads(REAL.read_text(encoding="utf-8"))


def run_cli(script, *args, env_extra=None, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", **(env_extra or {}))
    p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True,
                       encoding="utf-8", env=env, cwd=cwd)
    return p.returncode, p.stdout + p.stderr


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rcd 실제 "))
        self.reg = self.tmp / "등록부" / "entities.json"
        self.out = self.tmp / "output"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class RealGameSave(Tmp):
    """2026-11-29 사용자가 게임 안에서 저장한 실제 파일. 우리 도구와 게임이 같은 구조라는 증거."""

    def test_validator_accepts_with_no_findings(self):
        rep = schema.validate_shot(real())
        self.assertTrue(rep.ok, [f.message for f in rep.errors])
        self.assertEqual(rep.shot_kind, "follow")
        self.assertEqual([f for f in rep.findings if f.level in ("error", "warning")], [])

    def test_real_file_has_expected_shape(self):
        d = real()
        self.assertEqual(list(d), ["format", "version", "name", "projectKey", "pathMode", "orientation", "targets", "follow", "trackedEntity"])
        for absent in ("manualPath", "orbit", "timing", "look"):
            self.assertNotIn(absent, d)  # 게임은 기본값(REALTIME/RECORDED)이면 timing/look 을 쓰지 않는다
        self.assertEqual(d["pathMode"], "MANUAL")
        self.assertEqual(d["orientation"], "TRACK_ENTITY")
        self.assertEqual(list(d["follow"]), ["enabled", "distance", "view", "durationMillis", "keyframes", "roll", "startElevationDegrees",
                                             "endElevationDegrees", "focalPoint", "smoothingMillis", "maxTurnDegreesPerSecond"])
        self.assertEqual(list(d["trackedEntity"]), ["uuid", "name", "entityId", "eyeHeight", "height", "width", "heading"])

    def test_our_writer_reproduces_the_games_bytes(self):
        text = REAL.read_text(encoding="utf-8")
        self.assertEqual(to_json_text(json.loads(text)).rstrip("\n"), text.rstrip("\n"))

    def test_share_code_round_trip(self):
        code = encode_share_code(real())
        data, _ = load_shot_any(code)
        self.assertEqual(data, real())

    def test_inspect_describes_it(self):
        txt = "\n".join(describe(real())["summary"])
        self.assertIn("sune5", txt)
        self.assertIn(UUID, txt)

    def test_generator_reproduces_the_games_follow_shot(self):
        """게임의 기본 Follow 설정(거리 8, BACK, 9초, 37 키프레임, 고도 0)으로 --base 생성하면 실제 파일과 같다 (키 순서 포함)."""
        got = build_shot("follow", {"distance": 8, "view": "BACK", "duration_sec": 9, "keyframes": 37, "elevation": 0, "name": "sample_follow"}, real())
        self.assertEqual(got, real())
        self.assertEqual(list(got), list(real()))
        self.assertEqual(list(got["follow"]), list(real()["follow"]))
        self.assertEqual(list(got["trackedEntity"]), list(real()["trackedEntity"]))

    def test_generated_follow_without_base_has_same_field_set_and_order(self):
        ent = real()["trackedEntity"]
        got = build_shot("follow", {"_entity": ent, "distance": 8, "view": "BACK", "duration_sec": 9, "keyframes": 37, "name": "sample_follow"})
        want = real()
        want.pop("projectKey")  # 다른 리플레이에서도 쓰도록 projectKey 는 일부러 넣지 않음 -> 게임이 UUID 로 다시 찾음
        self.assertEqual(got, want)
        self.assertEqual(list(got), list(want))

    def test_game_default_turn_limit_is_written_and_zero_removes_it(self):
        g = build_shot("follow", {"_entity": real()["trackedEntity"], "distance": 5, "duration_sec": 5})
        self.assertEqual(g["follow"]["maxTurnDegreesPerSecond"], 120.0)  # 게임이 새 Follow 샷에 넣는 값
        g0 = build_shot("follow", {"_entity": real()["trackedEntity"], "distance": 5, "duration_sec": 5, "max_turn": 0})
        self.assertNotIn("maxTurnDegreesPerSecond", g0["follow"])  # 게임은 0(제한 없음)이면 키를 저장하지 않음

    def test_base_follow_user_turn_limit_is_respected_and_stale_keys_not_kept(self):
        base = real()
        base["follow"]["maxTurnDegreesPerSecond"] = 45.0
        base["follow"]["endDistance"] = 3.0
        g = build_shot("follow", {"distance": 8, "duration_sec": 6}, base)
        self.assertEqual(g["follow"]["maxTurnDegreesPerSecond"], 45.0)
        self.assertNotIn("endDistance", g["follow"])  # base 의 낡은 endDistance 가 새 distance 와 섞이면 안 됨
        del base["follow"]["maxTurnDegreesPerSecond"]  # 키 없음 = 사용자가 제한 없음(0)
        g2 = build_shot("follow", {"distance": 8, "duration_sec": 6}, base)
        self.assertNotIn("maxTurnDegreesPerSecond", g2["follow"])

    def test_plain_follow_default_elevation_matches_game_default(self):
        g = build_shot("follow", {"_entity": real()["trackedEntity"], "distance": 8, "duration_sec": 9})
        self.assertEqual((g["follow"]["startElevationDegrees"], g["follow"]["endElevationDegrees"]), (0.0, 0.0))

    def test_entity_key_order_for_hand_entered_uuid(self):
        g = build_shot("follow", {"entity_uuid": UUID, "entity_name": "sune5", "entity_eye_height": 1.62, "entity_width": 0.6,
                                  "entity_height": 1.8, "distance": 8, "duration_sec": 6})
        self.assertEqual(list(g["trackedEntity"]), ["uuid", "name", "entityId", "eyeHeight", "height", "width", "heading"])

    @unittest.skipUnless(os.environ.get("RMC_JAR") and os.environ.get("RMC_GSON") and shutil.which("java") and shutil.which("javac"),
                         "RMC_JAR / RMC_GSON / java 가 없어 실시간 대조는 건너뜀")
    def test_live_codec_accepts_real_and_generated_and_resave_is_identical(self):
        jar, gson = os.environ["RMC_JAR"], os.environ["RMC_GSON"]
        cp = f"{jar}{os.pathsep}{gson}"
        cls = self.tmp / "cls"
        subprocess.run(["javac", "-cp", cp, "-d", str(cls), str(ROOT.parent / "tools" / "oracle" / "Oracle.java")], check=True)
        gen = self.tmp / "gen.json"
        gen.write_text(to_json_text(build_shot("follow", {"_entity": real()["trackedEntity"], "distance": 8, "view": "RIGHT", "duration_sec": 6})), encoding="utf-8")
        for f in (REAL, gen):
            resaved = self.tmp / ("re_" + f.name)
            p = subprocess.run(["java", "-cp", f"{cls}{os.pathsep}{cp}", "Oracle", "check", str(f), str(resaved)], capture_output=True, text=True, encoding="utf-8")
            self.assertTrue(p.stdout.startswith("OK"), p.stdout + p.stderr)
            self.assertEqual(json.loads(resaved.read_text(encoding="utf-8")), json.loads(f.read_text(encoding="utf-8")))


class EntityRegistry(Tmp):
    def test_register_from_file_keeps_all_fields_and_korean_name(self):
        res = E.register("글링", str(REAL), self.reg)
        self.assertEqual(res.entity, real()["trackedEntity"])
        reg = json.loads(self.reg.read_text(encoding="utf-8"))
        self.assertEqual(reg["entities"]["글링"]["trackedEntity"], real()["trackedEntity"])
        self.assertEqual(reg["entities"]["글링"]["projectKey"], real()["projectKey"])
        self.assertIn("글링", self.reg.read_text(encoding="utf-8"))  # 한글이 \u 로 깨지지 않고 저장

    def test_register_from_share_code_and_json_string(self):
        E.register("코드", encode_share_code(real()), self.reg)
        E.register("제이슨", json.dumps(real()), self.reg)
        self.assertEqual(E.resolve("코드", self.reg), real()["trackedEntity"])
        self.assertEqual(E.resolve("제이슨", self.reg), real()["trackedEntity"])

    def test_unknown_entity_fields_are_kept(self):
        d = real()
        d["trackedEntity"]["physics"] = "0.08,0.02,0.8"
        d["trackedEntity"]["futureField"] = {"a": 1}
        E.register("물리", json.dumps(d), self.reg)
        te = E.resolve("물리", self.reg)
        self.assertEqual(te["futureField"], {"a": 1})
        self.assertEqual(te["physics"], "0.08,0.02,0.8")

    def test_no_silent_overwrite_and_replace_keeps_history(self):
        E.register("글링", str(REAL), self.reg)
        other = real()
        other["trackedEntity"]["uuid"] = "11111111-2222-4333-8444-555555555555"
        other["trackedEntity"]["name"] = "Zergling"
        before = self.reg.read_text(encoding="utf-8")
        with self.assertRaises(ShotIOError):
            E.register("글링", json.dumps(other), self.reg)
        self.assertEqual(self.reg.read_text(encoding="utf-8"), before)  # 거절 시 파일 변화 없음
        res = E.register("글링", json.dumps(other), self.reg, replace=True)
        self.assertTrue(res.replaced)
        self.assertIsNotNone(res.backup)
        self.assertTrue(res.backup.exists())
        self.assertEqual(res.backup.read_text(encoding="utf-8"), before)
        reg = json.loads(self.reg.read_text(encoding="utf-8"))
        self.assertEqual(reg["entities"]["글링"]["trackedEntity"]["name"], "Zergling")
        self.assertEqual(reg["entities"]["글링"]["history"][0]["trackedEntity"]["uuid"], UUID)

    def test_same_content_is_a_noop_and_name_match_is_normalized(self):
        E.register("Gling", str(REAL), self.reg)
        res = E.register("gling", str(REAL), self.reg)  # 대소문자만 다름 + 같은 내용
        self.assertTrue(res.warnings)
        self.assertEqual(len(json.loads(self.reg.read_text(encoding="utf-8"))["entities"]), 1)
        self.assertEqual(E.resolve("GLING", self.reg)["uuid"], UUID)

    def test_unicode_normalization_nfc_vs_nfd(self):
        import unicodedata
        E.register("글링", str(REAL), self.reg)
        self.assertEqual(E.resolve(unicodedata.normalize("NFD", "글링"), self.reg)["uuid"], UUID)

    def test_rejects_shot_without_entity_nil_uuid_bad_name(self):
        with self.assertRaises(ShotIOError):
            E.register("x", str(ROOT / "samples" / "sample_orbit.json"), self.reg)
        d = real()
        d["trackedEntity"]["uuid"] = "00000000-0000-0000-0000-000000000000"
        with self.assertRaises(ShotIOError):
            E.register("x", json.dumps(d), self.reg)
        d = real()
        d["trackedEntity"]["height"] = -1
        with self.assertRaises(ShotIOError):
            E.register("x", json.dumps(d), self.reg)
        for bad in ("", "  ", "a\nb", "x" * 65):
            with self.assertRaises(ShotIOError):
                E.register(bad, str(REAL), self.reg)
        self.assertFalse(self.reg.exists())

    def test_replay_files_and_broken_json_rejected(self):
        with self.assertRaises(ShotIOError):
            E.register("x", str(self.tmp / "a.mcpr"), self.reg)
        with self.assertRaises(ShotIOError):
            E.register("x", "{ not json", self.reg)
        with self.assertRaises(ShotIOError):
            E.register("x", "RMC1:!!!!", self.reg)

    def test_corrupt_registry_is_never_overwritten(self):
        self.reg.parent.mkdir(parents=True)
        self.reg.write_text("{ this is not json", encoding="utf-8")
        with self.assertRaises(ShotIOError):
            E.register("글링", str(REAL), self.reg)
        self.assertEqual(self.reg.read_text(encoding="utf-8"), "{ this is not json")

    def test_unknown_name_error_lists_registered_names(self):
        E.register("글링", str(REAL), self.reg)
        with self.assertRaises(E.EntityNotRegistered) as cm:
            E.resolve("보스", self.reg)
        self.assertIn("글링", str(cm.exception))

    def test_example_registry_is_bundled_read_only_fallback(self):
        self.assertTrue(EXAMPLE_REG.exists())
        ex = json.loads(EXAMPLE_REG.read_text(encoding="utf-8"))
        self.assertEqual(ex["entities"]["글링"]["trackedEntity"], real()["trackedEntity"])
        self.assertEqual(E.resolve("글링", self.reg)["uuid"], UUID)  # 사용자 등록부가 비어 있어도 예제로 조회됨
        mine = real()
        mine["trackedEntity"]["uuid"] = "11111111-2222-4333-8444-555555555555"
        E.register("글링", json.dumps(mine), self.reg)  # 예제와 같은 이름도 사용자 등록부에는 등록 가능 (예제를 가림)
        self.assertEqual(E.resolve("글링", self.reg)["uuid"], "11111111-2222-4333-8444-555555555555")
        self.assertEqual(json.loads(EXAMPLE_REG.read_text(encoding="utf-8")), ex)  # 예제 파일은 그대로


class EntityInGeneration(Tmp):
    def setUp(self):
        super().setUp()
        E.register("글링", str(REAL), self.reg)

    def test_follow_with_entity_name(self):
        shot = build_shot("follow", {"entity": "글링", "entity_registry": str(self.reg), "view": "RIGHT", "distance": 8, "duration_sec": 6})
        self.assertEqual(shot["trackedEntity"], real()["trackedEntity"])
        self.assertNotIn("projectKey", shot)  # 리플레이에 묶지 않음
        self.assertTrue(schema.validate_shot(shot).ok)

    def test_presets_accept_entity(self):
        for pid in ("character_follow", "battle_side"):
            shot = build_shot(pid, {"entity": "글링", "entity_registry": str(self.reg)})
            self.assertEqual(shot["trackedEntity"]["uuid"], UUID)
            self.assertTrue(schema.validate_shot(shot).ok, pid)

    def test_registry_entity_beats_base_entity_and_drops_replay_link(self):
        other = real()
        other["trackedEntity"].update(uuid="11111111-2222-4333-8444-555555555555", name="Zergling", entityId=5)
        E.register("저그", json.dumps(other), self.reg)
        shot = build_shot("follow", {"entity": "저그", "entity_registry": str(self.reg), "distance": 8, "duration_sec": 6}, real())
        self.assertEqual(shot["trackedEntity"]["name"], "Zergling")
        self.assertNotIn("projectKey", shot)  # 다른 엔티티의 entityId 가 base 의 projectKey 와 섞이면 안 됨

    def test_unknown_entity_makes_template_not_guess(self):
        res = generate("follow", {"entity": "보스", "entity_registry": str(self.reg), "distance": 8, "duration_sec": 6}, self.out)
        self.assertIsNone(res.shot)
        self.assertEqual(res.missing, ["entity"])
        self.assertTrue(res.template_path and res.template_path.exists())
        self.assertIn("register", res.message)

    def test_entity_on_orbit_is_rejected(self):
        res = generate("orbit", {"entity": "글링", "entity_registry": str(self.reg), "center": [1, 2, 3], "radius": 4, "height": 1,
                                 "revolutions": 1, "duration_sec": 5}, self.out)
        self.assertIsNone(res.shot)

    def test_cli_register_list_show_and_generate(self):
        env = {"RMC_ENTITY_REGISTRY": str(self.tmp / "cli등록부.json")}
        rc, out = run_cli("entities.py", "register", "글링", str(REAL), env_extra=env)
        self.assertEqual(rc, 0, out)
        rc, out = run_cli("entities.py", "register", "글링", str(REAL), "--note", "x", env_extra=env)
        self.assertEqual(rc, 0, out)  # 같은 내용 -> 변화 없음
        other = self.tmp / "other.json"
        d = real()
        d["trackedEntity"]["uuid"] = "11111111-2222-4333-8444-555555555555"
        other.write_text(json.dumps(d), encoding="utf-8")
        rc, out = run_cli("entities.py", "register", "글링", str(other), env_extra=env)
        self.assertEqual(rc, 1, out)
        self.assertIn("덮어쓰지 않았습니다", out)
        rc, out = run_cli("entities.py", "list", env_extra=env)
        self.assertEqual(rc, 0)
        self.assertIn(UUID, out)
        rc, out = run_cli("entities.py", "show", "글링", "--json", env_extra=env)
        self.assertEqual(json.loads(out)["trackedEntity"]["name"], "sune5")
        rc, out = run_cli("entities.py", "show", "없는이름", env_extra=env)
        self.assertEqual(rc, 2, out)
        rc, out = run_cli("generate_shot.py", "follow", "--entity", "글링", "--view", "RIGHT", "--distance", "8", "--duration-sec", "6",
                          "--output-dir", str(self.out), "--share-code", env_extra=env)
        self.assertEqual(rc, 0, out)
        self.assertIn("RMC1:", out)
        files = list((self.out / "generated_shots").glob("*.json"))
        self.assertEqual(len(files), 1)
        self.assertEqual(json.loads(files[0].read_text(encoding="utf-8"))["trackedEntity"]["uuid"], UUID)
        rc, out = run_cli("generate_shot.py", "follow", "--entity", "없음", "--view", "RIGHT", "--distance", "8", "--duration-sec", "6",
                          "--output-dir", str(self.out), env_extra=env)
        self.assertEqual(rc, 2, out)

    def test_cli_register_from_stdin(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", RMC_ENTITY_REGISTRY=str(self.tmp / "stdin.json"))
        p = subprocess.run([sys.executable, str(SCRIPTS / "entities.py"), "register", "글링", "-"], input=encode_share_code(real()),
                           capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
