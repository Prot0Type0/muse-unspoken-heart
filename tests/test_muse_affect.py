"""Unit and CLI integration tests for muse-unspoken-heart."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from engine import (  # noqa: E402
    LABELS_JA,
    LABELS_ZH,
    VALID_MOODS,
    background,
    detect_lang,
    initial,
    parse,
    protocol,
    tick,
    transition,
    wrap,
)


class EngineTests(unittest.TestCase):
    def test_twenty_moods_complete_japanese_and_chinese(self) -> None:
        self.assertEqual(len(VALID_MOODS), 20)
        self.assertEqual(VALID_MOODS, set(LABELS_JA))
        self.assertEqual(VALID_MOODS, set(LABELS_ZH))
        for mood in VALID_MOODS:
            self.assertEqual(parse(f"⟦AD:e={mood}⟧"), {"e": mood})
            state = transition(initial(0), {"e": mood}, 0)
            snap = wrap(state)
            high_snap = {**snap, "affect": {**state, "moodIntensity": 80.0, "turnsSinceLastEvent": 0}}
            ja_bg = background(high_snap, 0, lang="ja")
            zh_bg = background(high_snap, 0, lang="zh")
            self.assertIn(LABELS_JA[mood], ja_bg)
            self.assertIn("話し方のトーン：", ja_bg)
            self.assertIn(LABELS_ZH[mood], zh_bg)
            self.assertIn("情绪说话方式：", zh_bg)

    def test_japanese_first_defaults_and_explicit_desire(self) -> None:
        self.assertIn("率直かつ具体的な表現", protocol())
        self.assertNotIn("率直かつ具体的な表現", protocol(explicit_desire_language=False))
        self.assertEqual(detect_lang("おはよう、ねね"), "ja")
        self.assertEqual(detect_lang("今天想你了"), "zh")
        self.assertEqual(detect_lang("ok"), "ja")
        self.assertEqual(detect_lang("看看 ~/workspace/custom-skills/unspoken-heart"), "zh")

        base = initial(0)
        base.update(
            mood="yearning",
            moodIntensity=80.0,
            desire=85.0,
            restraint=15.0,
            desireFocus="intimacy",
            turnsSinceLastEvent=0,
        )
        explicit_bg = background(wrap(base), 0, lang="ja", explicit_desire_language=True)
        restrained_bg = background(wrap(base), 0, lang="ja", explicit_desire_language=False)
        self.assertIn("具体的で色気のある自然な言葉", explicit_bg)
        self.assertNotIn("具体的で色気のある自然な言葉", restrained_bg)

    def test_negative_tension_rules_in_japanese(self) -> None:
        base = initial(0)
        base.update(
            moodIntensity=80.0,
            desire=90.0,
            restraint=5.0,
            desireFocus="intimacy",
            turnsSinceLastEvent=0,
        )
        hurt = background(wrap({**base, "mood": "hurt"}), 0, lang="ja")
        jealous = background(wrap({**base, "mood": "jealous"}), 0, lang="ja")
        self.assertNotIn("遠慮してブレーキをかけない", hurt)
        self.assertIn("遠慮してブレーキをかけない", jealous)

    def test_time_decay_partition_invariance_and_afterglow_pause(self) -> None:
        state = transition(initial(0), {"f": "intimacy", "a": "1"}, 0)
        # During 2.5h afterglow, desire does not decay
        at_2h = tick(state, 2 * 3_600_000)
        self.assertEqual(at_2h["desire"], state["desire"])

        once = tick(state, 72 * 3_600_000)
        split = state
        for hour in range(1, 73):
            split = tick(split, hour * 3_600_000)
        for key in ("moodIntensity", "desire", "restraint"):
            self.assertAlmostEqual(once[key], split[key], places=6)


class CliTests(unittest.TestCase):
    def _run_cli(self, args: list[str], db_path: Path, expect_ok: bool = True) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["UNSPOKEN_HEART_DB"] = str(db_path)
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "affect.py"), *args],
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=env,
            cwd=str(REPO_ROOT),
            check=False,
        )
        if expect_ok and proc.returncode != 0:
            self.fail(f"CLI failed ({proc.returncode}): {proc.stderr}\n{proc.stdout}")
        return proc

    def test_turn_status_autonomous_decay_history_reset_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "affect.sqlite3"

            # 1) Turn with explicit intimacy + afterglow in Japanese
            p1 = self._run_cli(
                [
                    "--now-ms", "0",
                    "turn",
                    "-e", "yearning",
                    "-f", "intimacy",
                    "-w", "もっと近くで触れたい",
                    "-a", "1",
                    "--json",
                ],
                db_path,
            )
            data1 = json.loads(p1.stdout)
            st1 = data1["snapshot"]["affect"]
            self.assertEqual(st1["mood"], "yearning")
            self.assertEqual(st1["desireFocus"], "intimacy")
            self.assertEqual(st1["want"], "もっと近くで触れたい")
            self.assertEqual(st1["turnsSinceLastEvent"], 0)
            self.assertIn("余韻：残っている", data1["rendered"])

            # 2) Autonomous status peek 1 hour later -> read-only, does NOT advance turnsSinceLastEvent
            p2 = self._run_cli(["--now-ms", str(3_600_000), "status", "--json"], db_path)
            data2 = json.loads(p2.stdout)
            st2 = data2["snapshot"]["affect"]
            self.assertEqual(st2["turnsSinceLastEvent"], 0)
            self.assertEqual(st2["desire"], st1["desire"])  # paused by afterglow

            # 3) Explicit quiet user turn decay -> advances turnsSinceLastEvent to 1
            p3 = self._run_cli(["--now-ms", str(3_600_000), "decay", "--json"], db_path)
            st3 = json.loads(p3.stdout)["snapshot"]["affect"]
            self.assertEqual(st3["turnsSinceLastEvent"], 1)

            # 4) Compact tag in Chinese mode
            p4 = self._run_cli(
                [
                    "--now-ms", str(4_000_000),
                    "turn",
                    "--lang", "zh",
                    "--tag", "⟦AD:e=jealous;f=closeness;w=不许夸别人⟧",
                    "--json",
                ],
                db_path,
            )
            data4 = json.loads(p4.stdout)
            self.assertEqual(data4["snapshot"]["affect"]["mood"], "jealous")
            self.assertIn("【当前心境快照】", data4["rendered"])
            self.assertIn("醋意", data4["rendered"])

            # 5) History shows 2 recorded events
            p5 = self._run_cli(["history", "--limit", "5", "--json"], db_path)
            hist = json.loads(p5.stdout)
            self.assertEqual(len(hist), 2)
            self.assertEqual(hist[0]["mood"], "jealous")

            # 6) Invalid mood returns exit code 2 without corrupting state
            bad = self._run_cli(["turn", "-e", "not_a_mood"], db_path, expect_ok=False)
            self.assertEqual(bad.returncode, 2)

            # 7) Reset restores calm baseline
            p6 = self._run_cli(["reset", "--json"], db_path)
            reset_st = json.loads(p6.stdout)
            self.assertEqual(reset_st["mood"], "calm")
            self.assertEqual(reset_st["moodIntensity"], 40.0)


if __name__ == "__main__":
    unittest.main()
