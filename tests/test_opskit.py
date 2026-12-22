import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from opskit import ledger, health, progress, plan


class HomeTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, OPSKIT_HOME=tmp.name, OPSKIT_NOW="2026-01-15T09:00")
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("RUN_LEDGER_FILE", None)


class LedgerTests(HomeTestCase):
    def test_clean_and_limit_keys(self):
        data = {"A9.b:c-d_e /中文! f": 2, "x" * 60: 3}
        row = ledger.make_row("job", "ok", counts=data, errors=data)
        for field in ("counts", "errors"):
            with self.subTest(field=field):
                self.assertEqual(row[field], {"A9.b:c-d_e_f": 2, "x" * 48: 3})

    def test_drop_non_numbers(self):
        data = {"int": 0, "float": 2.5, "str": "1", "bool": True, "null": None}
        row = ledger.make_row("job", "ok", counts=data, errors=data)
        for field in ("counts", "errors"):
            with self.subTest(field=field):
                self.assertEqual(row[field], {"int": 0, "float": 2.5})

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            ledger.make_row("job", "unknown")

    def test_unwritable_ledger(self):
        os.environ["RUN_LEDGER_FILE"] = str(self.home)
        with redirect_stderr(io.StringIO()):
            self.assertIs(ledger.log("job", "ok"), False)

    def test_duration_across_midnight(self):
        row = ledger.make_row("job", "ok", "2026-01-14T23:59:50Z", "2026-01-15T00:01:05Z")
        self.assertEqual(row["duration_s"], 75)


class HealthTests(HomeTestCase):
    def test_failed_run(self):
        self.assertEqual(health.judge_run({}, {"status": "fail"}), ["运行失败"])

    def test_late_completion(self):
        task = {"slo": {"done_by": "04:30"}}
        run = {"started": "2026-01-15T04:00", "ended": "2026-01-15T04:30:01"}
        self.assertEqual(health.judge_run(task, run), ["晚于 04:30 跑完"])

    def test_too_long(self):
        task = {"slo": {"max_minutes": 5}}
        self.assertEqual(health.judge_run(task, {"duration_s": 301}), ["超过 5 分钟"])

    def test_too_many_failed_items(self):
        task = {"slo": {"max_failed_items": 2}}
        run = {"errors": {"timeout": 2, "missing": 1}}
        self.assertEqual(health.judge_run(task, run), ["失败项 3 > 2"])

    def test_zero_items(self):
        task = {"slo": {"min_items": 1}}
        misses = health.judge_run(task, {"counts": {"items_total": 0}})
        self.assertEqual(len(misses), 1)
        self.assertIn("处理量 0 少于 1", misses[0])

    def test_exact_limits_pass(self):
        task = {"slo": {"done_by": "00:05", "max_minutes": 10,
                        "max_failed_items": 1, "min_items": 3}}
        run = ledger.make_row("job", "ok", "2026-01-14T23:55", "2026-01-15T00:05",
                              counts={"items_total": 3}, errors={"timeout": 1})
        self.assertEqual(health.judge_run(task, run), [])

    def test_missed_run_is_critical(self):
        tasks = {"tasks": [{"id": "daily", "every_h": 24}]}
        (self.home / "tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
        self.assertTrue(ledger.log("daily", "ok", "2026-01-13T09:00", "2026-01-13T09:01"))
        with patch.object(health, "launchctl_status", return_value={}):
            alerts = health.summarize()["attention"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["task"], "daily")
        self.assertEqual(alerts[0]["level"], "crit")
        self.assertIn("漏跑", alerts[0]["what"])


class ProgressTests(HomeTestCase):
    def command(self, *args):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(progress.main(args), 0)

    def test_project_lifecycle(self):
        self.command("add", "--id", "blog", "--name", "博客", "--stage", "设计", "--stage", "上线")
        self.assertEqual(progress.state("blog")["current"]["name"], "设计")
        self.command("log", "--project", "blog", "--stage", "设计", "--status", "done")
        self.command("ask", "--project", "blog", "--question", "用哪个域名？")
        self.assertEqual(len(progress.state("blog")["asks_open"]), 1)
        self.command("resolve", "--project", "blog", "--id", "q1", "--answer", "example.org")
        state = progress.state("blog")
        stages = [(s["name"], s["status"]) for s in state["stages_state"]]
        self.assertEqual(stages, [("设计", "done"), ("上线", "todo")])
        self.assertEqual(state["done"], 1)
        self.assertEqual(state["current"]["name"], "上线")
        self.assertEqual(state["asks_open"], [])
        self.assertEqual(state["asks_closed"][0]["answer"], "example.org")

    def test_order_reorders_and_keeps_unnamed(self):
        for pid in ("a", "b", "c", "d"):
            self.command("add", "--id", pid, "--name", pid.upper())
        self.command("log", "--project", "b", "--stage", "写", "--status", "doing")
        self.command("order", "--set", "c,nope,a,c")
        self.assertEqual(list(progress.load_projects()), ["c", "a", "b", "d"])
        self.assertEqual(progress.state("b")["current"]["name"], "写")   # events untouched
        html = open(progress.render_page(os.path.join(os.environ["OPSKIT_HOME"], "cache")), encoding="utf-8").read()
        self.assertLess(html.index("data-id='c'"), html.index("data-id='a'"))
        self.assertIn("id=sortbtn", html)

    def test_unknown_project_exits_cleanly(self):
        result = subprocess.run(
            [sys.executable, "-B", progress.__file__, "log", "--project", "unknown",
             "--stage", "设计", "--status", "doing"],
            capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("不认识的项目", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class PlanTests(HomeTestCase):
    date = "2026-01-15"

    def setUp(self):
        super().setUp()
        self.day = self.home / "plan" / self.date
        self.day.mkdir(parents=True)
        self.audit = self.day / "log.md"
        data = {
            "date": self.date,
            "sections": [{"name": "工作", "items": [{"id": "pr", "text": "审阅"}]}],
            "order": [{"what": "审阅"}, {"what": "测试"}, {"what": "发布"}],
        }
        (self.day / "plan.json").write_text(json.dumps(data), encoding="utf-8")

    def command(self, *args, expected=0):
        with redirect_stdout(io.StringIO()) as output:
            code = plan.main(args)
        self.assertEqual(code, expected, output.getvalue())
        return output.getvalue()

    def test_agent_cannot_change_user_mark(self):
        plan.set_mark(self.date, "pr", "done", "user")
        before = plan.load(self.date)[1]
        for mark in ("cross", None):
            with self.subTest(mark=mark):
                with self.assertRaises(plan.Refused):
                    plan.set_mark(self.date, "pr", mark, "codex", "调整")
                self.assertEqual(plan.load(self.date)[1], before)

    def test_repeat_tick_preserves_user_mark(self):
        plan.set_mark(self.date, "pr", "done", "user")
        before = self.audit.read_bytes()
        message = plan.set_mark(self.date, "pr", "done", "codex")
        self.assertIn("保留用户的勾", message)
        tick = plan.load(self.date)[1]["pr"]
        self.assertEqual((tick["mark"], tick["by"]), ("done", "user"))
        self.assertEqual(self.audit.read_bytes(), before)

    def test_cli_rejects_user(self):
        self.command("tick", "pr", "--by", "user", expected=2)
        self.assertEqual(plan.load(self.date)[1], {})
        self.assertFalse(self.audit.exists())

    def test_cross_requires_reason(self):
        output = self.command("cross", "pr", "--by", "codex", expected=2)
        self.assertIn("--reason", output)
        self.assertEqual(plan.load(self.date)[1], {})
        self.assertFalse(self.audit.exists())

    def test_order_move(self):
        self.command("order-move", "3", "--to-row", "1", "--by", "codex", "--reason", "提前")
        order = plan.load(self.date)[0]["order"]
        self.assertEqual([row["what"] for row in order], ["发布", "审阅", "测试"])

    def test_order_add(self):
        self.command("order-add", "--after", "1", "--when", "上午", "--what", "开会",
                     "--dur", "15 分钟", "--by", "codex", "--reason", "同步进度")
        self.assertEqual(plan.load(self.date)[0]["order"], [
            {"what": "审阅"}, {"when": "上午", "what": "开会", "dur": "15 分钟"},
            {"what": "测试"}, {"what": "发布"},
        ])

    def test_one_audit_line_per_change(self):
        previous = []
        for args in [
            ("tick", "pr"),
            ("clear", "pr"),
            ("cross", "pr", "--reason", "取消"),
            ("order-move", "2", "--to-row", "1", "--reason", "提前"),
            ("order-add", "--what", "复盘", "--reason", "总结"),
        ]:
            with self.subTest(args=args):
                self.command(*args, "--by", "codex")
                lines = self.audit.read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), len(previous) + 1)
                self.assertEqual(lines[:-1], previous)
                self.assertIn("codex", lines[-1])
                previous = lines
