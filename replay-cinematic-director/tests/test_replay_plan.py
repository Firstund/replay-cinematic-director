# -*- coding: utf-8 -*-
"""카메라 계획서(자체 형식) → 리플레이 복사본 테스트. 작은 가짜 .mcpr 만 사용합니다."""
import json
import math
import os
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

from rmc import mcpr as M  # noqa: E402
from rmc import replay_plan as P  # noqa: E402
from test_replay_path import Base, make_mcpr, make_recording, sha, SCRIPTS  # noqa: E402


def plan(*segs, **top):
    d = {"format": P.PLAN_FORMAT, "version": 1, "target": "player", "segments": list(segs)}
    d.update(top)
    return d


def track():
    return M.extract_player_track(make_recording())


def cam(tl):
    return tl[""][1]["keyframes"]


class Format(unittest.TestCase):
    def test_rejects_wrong_format_and_unknown_keys(self):
        seg = {"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right"}
        with self.assertRaises(P.PlanError):
            P.normalize({"format": "replaymod", "version": 1, "segments": [seg]})
        with self.assertRaises(P.PlanError):
            P.normalize(plan(dict(seg, fov=70)))
        with self.assertRaises(P.PlanError):
            P.normalize(plan(dict(seg, move="dolly_zoom")))
        with self.assertRaises(P.PlanError):
            P.normalize(plan(seg, extra=1))

    def test_other_target_unsupported(self):
        with self.assertRaises(M.Unsupported):
            P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right"}, target="글링"))

    def test_segments_must_be_contiguous(self):
        a = {"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"}
        with self.assertRaises(P.PlanError):
            P.normalize(plan(a, {"start_sec": 4, "end_sec": 6, "move": "follow"}))
        with self.assertRaises(P.PlanError):
            P.normalize(plan(a, {"start_sec": 2, "end_sec": 6, "move": "follow"}))

    def test_move_rules(self):
        base = {"start_sec": 0, "end_sec": 4, "side": "right"}
        with self.assertRaises(P.PlanError):
            P.normalize(plan(dict(base, move="push_in", distance_from=8, distance_to=12)))
        with self.assertRaises(P.PlanError):
            P.normalize(plan(dict(base, move="pull_back", distance_from=8, distance_to=4)))
        with self.assertRaises(P.PlanError):
            P.normalize(plan({"start_sec": 0, "end_sec": 4, "move": "arc", "side_from": "left", "side_to": "right"}))
        with self.assertRaises(P.PlanError):
            P.normalize(plan(dict(base, move="crane", height_to=0)))
        with self.assertRaises(P.PlanError):
            P.normalize(plan({"start_sec": 0, "end_sec": 4, "move": "follow"}))  # 첫 구간 side 필요

    def test_inherits_previous_end(self):
        n = P.normalize(plan({"start_sec": 0, "end_sec": 3, "move": "pull_back", "side": "left",
                              "distance_from": 6, "distance_to": 12, "height_to": 2},
                             {"start_sec": 3, "end_sec": 6, "move": "follow"}))
        b = n["segments"][1]
        self.assertEqual((b["side_from"], b["dist_from"], b["h_from"]), ("left", 12, 2))

    def test_plan_is_not_a_replaymod_timeline(self):
        p = plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right"})
        self.assertTrue(M.validate_timelines(p))
        self.assertIn("ReplayMod", P.PLAN_NOTE)

    def test_korean_side_words(self):
        n = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "오른쪽"}))
        self.assertEqual(n["segments"][0]["side_from"], "right")


class Gating(unittest.TestCase):
    def reasons(self, *segs):
        return P.experimental_reasons(P.normalize(plan(*segs)))

    def test_verified_single_follow_is_not_experimental(self):
        self.assertEqual(self.reasons({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right"}), [])

    def test_verified_on_2026_11_30(self):
        # 0초가 아닌 시작, 여러 구간 이어 붙이기: 게임 확인 → 실험 아님
        self.assertEqual(self.reasons({"start_sec": 3, "end_sec": 6, "move": "follow", "side": "right"}), [])
        self.assertEqual(self.reasons({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                                      {"start_sec": 3, "end_sec": 6, "move": "follow", "distance": 8}), [])

    def test_experimental_cases(self):
        self.assertTrue(self.reasons({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right", "height": 2}))
        for move in ("hold",):
            self.assertTrue(self.reasons({"start_sec": 0, "end_sec": 6, "move": move, "side": "right"}))
        self.assertTrue(self.reasons({"start_sec": 0, "end_sec": 6, "move": "push_in", "side": "right",
                                      "distance_from": 10, "distance_to": 8}))
        self.assertTrue(self.reasons({"start_sec": 0, "end_sec": 6, "move": "arc", "side_from": "back", "side_to": "right"}))
        # 재생은 확인됐지만 가려짐 때문에 아직 실험 플래그 필요
        r = self.reasons({"start_sec": 0, "end_sec": 6, "move": "pull_back", "side": "right", "distance_to": 10})
        self.assertTrue(r and "가려" in r[0])
        self.assertTrue(self.reasons({"start_sec": 0, "end_sec": 6, "move": "crane", "side": "right", "height_to": 3}))

    def test_status_labels(self):
        n = P.normalize(plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                             {"start_sec": 3, "end_sec": 6, "move": "pull_back", "distance_to": 10}))
        text = "\n".join(P.describe_plan(n))
        self.assertIn("재생 확인", text)
        self.assertIn("가려질 수", text)
        self.assertIn("✅", text)


class Occlusion(unittest.TestCase):
    def test_default_max_distance_is_10(self):
        self.assertEqual(P.DEFAULT_MAX_DISTANCE, 10.0)
        for _, pl in P.suggest_combos(0, 6):
            self.assertLessEqual(P.max_distance(P.normalize(pl)), 10.0)
        a = dict(P.suggest_combos(0, 6))["A_follow_then_pullback_rise"]
        self.assertEqual(a["segments"][1]["distance_to"], 10.0)

    def test_max_distance_option(self):
        a = dict(P.suggest_combos(0, 6, max_dist=12))["A_follow_then_pullback_rise"]
        self.assertEqual(a["segments"][1]["distance_to"], 12.0)
        with self.assertRaises(P.PlanError):
            P.suggest_combos(0, 6, max_dist=8)
        n = P.normalize(a)
        with self.assertRaises(P.PlanError):
            P.check_max_distance(n, 10)
        P.check_max_distance(n, 12)

    def test_warnings(self):
        pb = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "pull_back", "side": "right", "distance_to": 9}))
        self.assertTrue(P.occlusion_notes(pb))
        far = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right", "distance": 16}))
        self.assertTrue(P.occlusion_notes(far))
        near = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right", "distance": 8}))
        self.assertEqual(P.occlusion_notes(near), [])

    def test_left_is_warning_not_experimental(self):
        n = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "left"}))
        self.assertEqual(P.experimental_reasons(n), [])
        self.assertTrue(P.unverified_notes(n))


class Geometry(unittest.TestCase):
    def test_single_follow_matches_verified_builder_exactly(self):
        tr = track()
        n = P.normalize(plan({"start_sec": 0, "end_sec": 6, "move": "follow", "side": "right", "distance": 8}))
        a = M.dumps_timelines(P.build_plan_timeline(tr, n))
        b = M.dumps_timelines(M.build_follow_timeline(tr, view="LEFT", start_ms=0, duration_ms=6000))
        self.assertEqual(a, b)

    def test_shape_and_time_path(self):
        tr = track()
        n = P.normalize(plan({"start_sec": 2, "end_sec": 4, "move": "follow", "side": "right"},
                             {"start_sec": 4, "end_sec": 7, "move": "pull_back", "distance_to": 12, "height_to": 3}))
        tl = P.build_plan_timeline(tr, n)
        self.assertEqual(M.validate_timelines(tl), [])
        self.assertEqual([k["properties"]["timestamp"] for k in tl[""][0]["keyframes"]], [2000, 7000])
        self.assertEqual(tl[""][0]["keyframes"][1]["time"], 5000)
        times = [k["time"] for k in cam(tl)]
        self.assertEqual(times[0], 0)
        self.assertEqual(times[-1], 5000)
        self.assertEqual(len(times), len(set(times)))
        self.assertIn(2000, times)  # 구간 경계

    def _end_offset(self, tl, t_ms, tr):
        k = cam(tl)[-1]["properties"]
        x, y, z = M._position_at(tr, t_ms)
        ex, ey, ez = k["camera:position"][0], k["camera:position"][1] + M.CAMERA_EYE, k["camera:position"][2]
        return math.hypot(ex - x, ez - z), ey - (y + M.FOCUS_HEIGHT), k["camera:rotation"]

    def test_pull_back_and_rise(self):
        tr = track()
        n = P.normalize(plan({"start_sec": 0, "end_sec": 4, "move": "pull_back", "side": "right",
                              "distance_from": 8, "distance_to": 14, "height_from": 0, "height_to": 4}))
        d, h, rot = self._end_offset(P.build_plan_timeline(tr, n), 4000, tr)
        self.assertAlmostEqual(d, 14, places=6)
        self.assertAlmostEqual(h, 4, places=6)
        self.assertAlmostEqual(rot[1], math.degrees(math.atan2(4, 14)), places=6)  # 아래를 봄(양수)

    def test_push_in_and_crane(self):
        tr = track()
        d, h, _ = self._end_offset(P.build_plan_timeline(tr, P.normalize(plan(
            {"start_sec": 0, "end_sec": 4, "move": "push_in", "side": "right", "distance_from": 14, "distance_to": 5}))), 4000, tr)
        self.assertAlmostEqual(d, 5, places=6)
        d, h, _ = self._end_offset(P.build_plan_timeline(tr, P.normalize(plan(
            {"start_sec": 0, "end_sec": 4, "move": "crane", "side": "right", "height_from": 0, "height_to": 6}))), 4000, tr)
        self.assertAlmostEqual((d, h), (8, 6), places=6)

    def test_arc_back_to_right(self):
        tr = track()  # yaw 0 → +Z 로 걸음. 뒤 = -Z, 실제 오른쪽 = -X
        tl = P.build_plan_timeline(tr, P.normalize(plan(
            {"start_sec": 0, "end_sec": 4, "move": "arc", "side_from": "back", "side_to": "right", "distance": 8})))
        k0, k1 = cam(tl)[0]["properties"]["camera:position"], cam(tl)[-1]["properties"]["camera:position"]
        self.assertAlmostEqual(k0[0], 0, places=6)
        self.assertAlmostEqual(k0[2], -8, places=6)
        p = M._position_at(tr, 4000)
        self.assertAlmostEqual(k1[0], p[0] - 8, places=6)
        self.assertAlmostEqual(k1[2], p[2], places=6)

    def test_hold_keeps_position(self):
        tr = track()
        tl = P.build_plan_timeline(tr, P.normalize(plan({"start_sec": 0, "end_sec": 4, "move": "hold", "side": "right"})))
        pos = {tuple(k["properties"]["camera:position"]) for k in cam(tl)}
        self.assertEqual(len(pos), 1)
        yaws = [k["properties"]["camera:rotation"][0] for k in cam(tl)]
        self.assertGreater(max(yaws) - min(yaws), 1)  # 고개는 돌림

    def test_boundary_jump_detected(self):
        tr = track()
        n = P.normalize(plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                             {"start_sec": 3, "end_sec": 6, "move": "follow", "side": "back"}))
        self.assertTrue(P.boundary_jumps(tr, n))
        n = P.normalize(plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                             {"start_sec": 3, "end_sec": 6, "move": "arc", "side_to": "back"}))
        self.assertEqual(P.boundary_jumps(tr, n), [])

    def test_suggested_combos_are_valid_continuous_and_experimental(self):
        tr = track()
        for side in ("right", "left", "back"):
            combos = P.suggest_combos(1, 7, side, "할리우드처럼")
            self.assertEqual(len(combos), 3)
            for _, pl in combos:
                n = P.normalize(pl)
                self.assertTrue(P.experimental_reasons(n))
                self.assertEqual(P.boundary_jumps(tr, n), [])
                self.assertEqual(M.validate_timelines(P.build_plan_timeline(tr, n)), [])
                self.assertEqual(pl["kind"], "abstract")


class ApplySafety(Base):
    PL = plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
              {"start_sec": 3, "end_sec": 6, "move": "pull_back", "distance_to": 14, "height_to": 4})

    def test_needs_experimental(self):
        with self.assertRaises(M.Unsupported):
            P.apply_plan(self.PL, self.src, self.out, experimental=False)
        self.assertFalse(self.out.exists() and list(self.out.iterdir()))

    def test_clone_only_and_schema(self):
        before = self.src.read_bytes()
        res, n, notes = P.apply_plan(self.PL, self.src, self.out, experimental=True)
        self.assertEqual(self.src.read_bytes(), before)
        self.assertTrue(any("실험" in x for x in notes))
        with zipfile.ZipFile(self.src) as a, zipfile.ZipFile(res.output) as b:
            for name in a.namelist():
                if name != "timelines.json":
                    self.assertEqual(a.read(name), b.read(name))
            self.assertEqual(M.validate_timelines(json.loads(b.read("timelines.json"))), [])
        res2, _, _ = P.apply_plan(self.PL, self.src, self.out, experimental=True)
        self.assertNotEqual(res.output, res2.output)

    def test_window_beyond_replay_and_jump_fail_without_output(self):
        long = plan({"start_sec": 0, "end_sec": 30, "move": "follow", "side": "right"})
        with self.assertRaises(M.McprError):
            P.apply_plan(long, self.src, self.out, experimental=True)
        jump = plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                    {"start_sec": 3, "end_sec": 6, "move": "follow", "side": "front"})
        with self.assertRaises(P.PlanError):
            P.apply_plan(jump, self.src, self.out, experimental=True)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_dimension_change_refused(self):
        from test_replay_path import pkt, vi, st
        src = make_mcpr(self.tmp / "dim.mcpr", recording=make_recording(extra={4000: pkt(4000, 0x47, vi(2) + st("minecraft:the_nether"))}))
        with self.assertRaises(M.Unsupported):
            P.apply_plan(self.PL, src, self.out, experimental=True)


class Cli(Base):
    def run_cli(self, *args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(SCRIPTS / "replay_plan.py"), *args], capture_output=True,
                           text=True, encoding="utf-8", env=env, cwd=self.tmp)
        return p.returncode, p.stdout + p.stderr

    def test_flow(self):
        rc, out = self.run_cli("moves")
        self.assertEqual(rc, 0)
        rc, out = self.run_cli("suggest", "--request", "0~6초를 할리우드 영화처럼 무빙해줘")
        self.assertEqual(rc, 0, out)
        plans = sorted((self.tmp / "output" / "plans").glob("*.plan.json"))
        self.assertEqual(len(plans), 3)
        self.assertIn("확인 받기 전에는 apply 하지 마세요", out)
        self.assertIn("가려", out)
        rc, out = self.run_cli("preview", str(plans[0]), "--replay", str(self.src))
        self.assertEqual(rc, 0, out)
        self.assertIn("가려짐 주의", out)
        rc, out = self.run_cli("preview", str(plans[0]), "--max-distance", "9")
        self.assertEqual(rc, 1, out)
        before = sha(self.src)
        rc, out = self.run_cli("apply", str(plans[0]), str(self.src), "--experimental")
        self.assertEqual(rc, 2, out)  # --confirmed 없으면 적용 안 함
        self.assertFalse((self.tmp / "output" / "replay_copies").exists())
        rc, out = self.run_cli("apply", str(plans[0]), str(self.src), "--confirmed")
        self.assertEqual(rc, 2, out)  # 실험 플래그 없음
        rc, out = self.run_cli("apply", str(plans[0]), str(self.src), "--confirmed", "--experimental")
        self.assertEqual(rc, 0, out)
        self.assertIn("replay_recordings", out)
        self.assertEqual(sha(self.src), before)
        rc, out = self.run_cli("suggest", "--start-sec", "0", "--end-sec", "6")
        self.assertEqual(len(list((self.tmp / "output" / "plans").glob("*.plan.json"))), 6)  # 덮어쓰지 않음

    def test_preview_reports_errors(self):
        bad = self.tmp / "bad.plan.json"
        bad.write_text(json.dumps(plan({"start_sec": 0, "end_sec": 3, "move": "follow", "side": "right"},
                                       {"start_sec": 3, "end_sec": 6, "move": "follow", "side": "back"})), encoding="utf-8")
        rc, out = self.run_cli("preview", str(bad), "--replay", str(self.src))
        self.assertEqual(rc, 1, out)
        self.assertIn("튑니다", out)


class RangeRequest(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(M.parse_request("3~8초 플레이어를 왼쪽에서 바라보며 따라가"),
                         {"start_ms": 3000, "duration_ms": 5000, "side": "left"})
        self.assertEqual(M.parse_request("3초에서 8초까지 오른쪽")["duration_ms"], 5000)
        self.assertEqual(M.parse_request("3초부터 4초간 뒤에서")["duration_ms"], 4000)
        self.assertEqual(M.parse_request("1분 2초부터 5초간 오른쪽")["start_ms"], 62000)


if __name__ == "__main__":
    unittest.main()
