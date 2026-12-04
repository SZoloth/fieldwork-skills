"""Tests for the ask CLI. Run from the repo root: python3 -I -m unittest discover -s tests"""
import email.message
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import urllib.request
import urllib.response

sys.dont_write_bytecode = True  # loading scripts without .py must not leave __pycache__ beside them
SCRIPTS = Path(__file__).resolve().parents[1] / "skills/ask/scripts"
PATH = str(SCRIPTS / "ask")
ASK_HTTP_PATH = str(SCRIPTS / "ask-http")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ask = load("ask_cli", PATH)
# Never read or write real quota cooldowns: a stale "resets in 8000m" entry makes call() skip the mocked process.
# Never touch the real state files: a test that spends or logs must not change the user's ledger.
_STATE = tempfile.mkdtemp()
ask.COOLDOWN = os.path.join(_STATE, "cooldown.json")
ask.SPEND = os.path.join(_STATE, "spend.json")
ask.LOG = os.path.join(_STATE, "calls.jsonl")
os.environ["XDG_STATE_HOME"] = _STATE  # for child processes the tests start
_run = unittest.TestCase.run


def _run_with_fresh_state(self, *args, **kwargs):
    # Each test starts with no spend or cooldowns, so one test's reservation can't block another.
    for path in (ask.SPEND, ask.COOLDOWN):
        if os.path.exists(path):
            os.remove(path)
    return _run(self, *args, **kwargs)


unittest.TestCase.run = _run_with_fresh_state

KEY_ENV = {"OPENROUTER_API_KEY": "or-key", "NVIDIA_API_KEY": "nv-key",
           "ANTHROPIC_API_KEY": "an-key", "OPENAI_API_KEY": "oa-key"}


class CallerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "calls.jsonl")

    def run_main(self, env, answer=("hi", None, 0.1)):
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(ask, "LOG", self.log), \
             mock.patch.object(ask, "call", return_value=answer), \
             mock.patch.object(ask, "routes", return_value={"fast": ["claude:sonnet@low"]}), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ask.main(["fast", "question"])
        return json.loads(open(self.log).read().splitlines()[-1])

    def test_explicit_caller_is_logged(self):
        self.assertEqual(self.run_main({"ASK_CALLER": "open-questions"})["caller"], "open-questions")

    def test_claude_session_is_detected(self):
        self.assertEqual(self.run_main({"CLAUDECODE": "1"})["caller"], "claude-code")

    def test_codex_session_is_detected(self):
        self.assertEqual(self.run_main({"CODEX_SANDBOX": "seatbelt"})["caller"], "codex")

    def test_codex_plugin_vars_in_claude_script_are_not_codex(self):
        env = {"CODEX_COMPANION_SESSION_ID": "x", "ASK_CALLER": ""}
        self.assertNotEqual(self.run_main(env)["caller"], "codex")

    def test_failed_call_still_logs_caller(self):
        row = self.run_main({"ASK_CALLER": "x"}, answer=(None, "timeout", 0))
        self.assertEqual(row["caller"], "x")
        self.assertIsNone(row["answered_by"])

    def test_answered_call_logs_the_key_name_it_spent(self):
        # Audits read the name of the key a call spent, never its value.
        with mock.patch.object(ask, "routes", return_value={"fast": ["nvidia:some-model"]}):
            with mock.patch.dict(os.environ, {}, clear=True), \
                 mock.patch.object(ask, "LOG", self.log), \
                 mock.patch.object(ask, "call", return_value=("hi", None, 0.1)), \
                 mock.patch.object(sys, "stdin", io.StringIO("")), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                ask.main(["fast", "question"])
        row = json.loads(open(self.log).read().splitlines()[-1])
        self.assertEqual(row["key_name"], ask.HTTP_KEYS["nvidia"])
        self.assertNotIn("nv-key", json.dumps(row))

    def test_subscription_call_logs_no_key_name(self):
        self.assertNotIn("key_name", self.run_main({}))

    def test_log_never_holds_prompt_text(self):
        with mock.patch.dict(os.environ, {"ASK_CALLER": "x"}, clear=True), \
             mock.patch.object(ask, "LOG", self.log), \
             mock.patch.object(ask, "call", return_value=("hi", None, 0.1)), \
             mock.patch.object(ask, "routes", return_value={"fast": ["claude:sonnet@low"]}), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ask.main(["fast", "a secret question"])
        row = json.loads(open(self.log).read().splitlines()[-1])
        self.assertNotIn("secret", json.dumps(row))
        self.assertEqual(row["chars"], len("a secret question"))


class PathsTest(unittest.TestCase):
    def run_py(self, code, env):
        base = {k: v for k, v in os.environ.items()
                if k not in ("ASK_ROUTES", "XDG_CONFIG_HOME", "XDG_STATE_HOME")}
        return subprocess.run([sys.executable, "-I", "-c", code], env={**base, **env},
                              capture_output=True, text=True, timeout=30)

    def load_code(self, expr):
        return ("import importlib.machinery as m, importlib.util as u;"
                f"l=m.SourceFileLoader('a', {PATH!r}); s=u.spec_from_loader('a', l); a=u.module_from_spec(s);"
                f"l.exec_module(a); print({expr})")

    def test_xdg_directories_are_used(self):
        r = self.run_py(self.load_code("a.ROUTES_FILE, a.LOG, a.COOLDOWN, a.SPEND"),
                        {"XDG_CONFIG_HOME": "/cfg", "XDG_STATE_HOME": "/state"})
        self.assertEqual(r.stdout.strip(),
                         "/cfg/ask/routes.md /state/ask/calls.jsonl "
                         "/state/ask/cooldown.json /state/ask/spend.json")

    def test_defaults_live_under_home_dotdirs(self):
        r = self.run_py(self.load_code("a.ROUTES_FILE, a.LOG"), {"HOME": "/home/x"})
        self.assertEqual(r.stdout.strip(), "/home/x/.config/ask/routes.md /home/x/.local/state/ask/calls.jsonl")

    def test_ask_routes_env_overrides_the_file(self):
        r = self.run_py(self.load_code("a.ROUTES_FILE"), {"ASK_ROUTES": "/tmp/mine.md", "XDG_CONFIG_HOME": "/cfg"})
        self.assertEqual(r.stdout.strip(), "/tmp/mine.md")


class DryRunTest(unittest.TestCase):
    def write_routes(self, text):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "routes.md")
        open(path, "w").write(text)
        return path

    def dry(self, args, routes_text, extra_env=None):
        env = {**os.environ, "ASK_ROUTES": self.write_routes(routes_text), **(extra_env or {})}
        return subprocess.run([sys.executable, "-I", PATH, *args, "--dry-run"],
                              input="", env=env, capture_output=True, text=True, timeout=30)

    def test_dry_run_prints_plan_from_routes_file_without_calling_anything(self):
        r = self.dry(["fast", "hi"], "ask fast: claude:sonnet@low, codex:gpt-6-luna@low\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertEqual([c["target"] for c in plan["chain"]], ["claude:sonnet@low", "codex:gpt-6-luna@low"])
        self.assertEqual(plan["chain"][0]["argv"][0], "claude")
        self.assertEqual(plan["tools"], "none")

    def test_unknown_task_uses_the_default_route(self):
        r = self.dry(["whatever", "hi"], "ask fast: codex:gpt-6-luna\n")
        self.assertEqual([c["target"] for c in json.loads(r.stdout)["chain"]], ["claude:sonnet@low"])

    def test_default_route_is_one_claude_target(self):
        self.assertEqual(ask.DEFAULT_ROUTE, ["claude:sonnet@low"])

    def test_example_routes_file_parses_and_covers_the_documented_tasks(self):
        table = ask_routes_from(str(SCRIPTS / "routes.example.md"))
        for task in ("fast", "extract", "review", "challenge", "research", "private"):
            self.assertIn(task, table)
        self.assertTrue(all(t.split(":")[0] == "ollama" for t in table["private"] + table["private-deep"]))
        # every target the example names must resolve to a provider ask knows how to run
        for chain in table.values():
            for target in chain:
                ask.command(target, "q", "/tmp", make_tempfile=False)

    def test_routes_command_lists_the_table(self):
        env = {**os.environ, "ASK_ROUTES": self.write_routes("ask fast: claude:sonnet@low\n")}
        r = subprocess.run([sys.executable, "-I", PATH, "routes"], env=env, capture_output=True, text=True, timeout=30)
        self.assertIn("claude:sonnet@low", r.stdout)


def ask_routes_from(path):
    with mock.patch.object(ask, "ROUTES_FILE", path):
        return ask.routes()


class EnvTest(unittest.TestCase):
    def test_clean_env_strips_provider_credentials_and_session_marker(self):
        env = {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": "u", "OPENAI_API_KEY": "o",
               "CLAUDECODE": "1", "KEEP": "me"}
        with mock.patch.dict(os.environ, env, clear=True):
            out = ask.clean_env()
        self.assertEqual(out, {"KEEP": "me"})

    def test_not_logged_in_is_not_a_limit(self):
        done = mock.Mock(returncode=1)
        done.communicate.return_value = ("Not logged in · Please run /login", "")
        with mock.patch.object(ask.subprocess, "Popen", return_value=done), \
             mock.patch.object(ask, "note_reset") as note:
            text, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertIsNone(text)
        self.assertEqual(why, "not logged in")
        note.assert_not_called()


class HttpKeyTest(unittest.TestCase):
    """CLI children run on subscriptions, so the parent strips API keys. HTTP children need their own."""

    def popen(self):
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("391", "")
        return p

    def child_env(self, target, env=None):
        with mock.patch.dict(os.environ, env or KEY_ENV, clear=True), \
             mock.patch.object(ask.subprocess, "Popen", return_value=self.popen()) as popen:
            text, why, _ = ask.call(target, "q", "/tmp")
        self.assertEqual((text, why), ("391", None))
        return popen.call_args.kwargs["env"]

    def test_http_child_receives_only_its_own_providers_key(self):
        for target, own in (("openrouter:m", "OPENROUTER_API_KEY"), ("nvidia:m", "NVIDIA_API_KEY"),
                            ("anthropic:m", "ANTHROPIC_API_KEY"), ("openai:m", "OPENAI_API_KEY")):
            env = self.child_env(target)
            self.assertEqual(env[own], KEY_ENV[own], target)
            for other in KEY_ENV:
                if other != own:
                    self.assertNotIn(other, env, f"{target} leaked {other}")

    def test_cli_child_gets_no_api_keys(self):
        env = self.child_env("claude:sonnet@low")
        for var in KEY_ENV:
            self.assertNotIn(var, env)

    def test_child_never_sees_the_session_marker(self):
        env = self.child_env("openrouter:m", {**KEY_ENV, "CLAUDECODE": "1"})
        self.assertNotIn("CLAUDECODE", env)

    def test_missing_key_skips_the_target_without_spawning(self):
        for target, var in (("openrouter:m", "OPENROUTER_API_KEY"), ("anthropic:m", "ANTHROPIC_API_KEY"),
                            ("openai:m", "OPENAI_API_KEY"), ("nvidia:m", "NVIDIA_API_KEY")):
            with mock.patch.dict(os.environ, {}, clear=True), \
                 mock.patch.object(ask.subprocess, "Popen") as popen:
                text, why, _ = ask.call(target, "q", "/tmp")
            self.assertIsNone(text)
            self.assertEqual(why, f"{var} not set")
            popen.assert_not_called()

    def test_empty_key_counts_as_unset(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=True), \
             mock.patch.object(ask.subprocess, "Popen") as popen:
            _, why, _ = ask.call("openai:m", "q", "/tmp")
        self.assertEqual(why, "OPENAI_API_KEY not set")
        popen.assert_not_called()

    def test_ollama_needs_no_key(self):
        env = self.child_env("ollama:gemma4:e2b", {})
        self.assertNotIn("OPENROUTER_API_KEY", env)

    def test_ask_http_fails_clearly_without_its_key(self):
        base = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        r = subprocess.run([sys.executable, "-I", ASK_HTTP_PATH, "anthropic", "claude-sonnet-5-5"],
                           input="q", env=base, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ANTHROPIC_API_KEY not set", r.stderr)

    def test_http_targets_run_ask_http_with_prompt_on_stdin(self):
        for target, prov, spec in (("openrouter:z-ai/glm-5.3", "openrouter", "z-ai/glm-5.3"),
                                   ("anthropic:claude-sonnet-5-5@low", "anthropic", "claude-sonnet-5-5@low"),
                                   ("openai:gpt-6-luna", "openai", "gpt-6-luna"),
                                   ("nvidia:meta/some-model", "nvidia", "meta/some-model")):
            cmd, stdin, _ = ask.command(target, "q", "/tmp", make_tempfile=False)
            self.assertEqual(cmd, [ASK_HTTP_PATH, prov, spec])
            self.assertEqual(stdin, "q")

    def test_unknown_provider_is_refused(self):
        with self.assertRaises(SystemExit):
            ask.command("bogus:model", "q", "/tmp", make_tempfile=False)

    def test_ask_http_sits_next_to_ask(self):
        self.assertEqual(ask.ASK_HTTP, ASK_HTTP_PATH)
        self.assertTrue(os.access(ASK_HTTP_PATH, os.X_OK))
        self.assertTrue(os.access(PATH, os.X_OK))


class ViaTest(unittest.TestCase):
    def test_via_comma_list_becomes_fallback_chain(self):
        tried = []
        def fake(target, *a, **k):
            tried.append(target)
            return (None, "limit", 0) if len(tried) == 1 else ("ok", None, 0.1)
        with mock.patch.object(ask, "call", side_effect=fake), \
             mock.patch.object(ask, "LOG", os.path.join(tempfile.mkdtemp(), "c.jsonl")), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ask.main(["extract", "--via", "agy:gemini-4-hydrogen-medium, claude:sonnet@low", "q"])
        self.assertEqual(tried, ["agy:gemini-4-hydrogen-medium", "claude:sonnet@low"])

    def assert_refused(self, argv):
        with mock.patch.object(ask, "call") as call, \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as e:
                ask.main(argv)
        self.assertNotEqual(e.exception.code, 0)
        call.assert_not_called()

    def test_empty_via_fails_closed(self):
        for v in ("", ",", " "):
            self.assert_refused(["extract", "--via", v, "q"])

    def test_via_without_value_errors(self):
        self.assert_refused(["extract", "q", "--via"])

    def test_blank_caller_falls_through(self):
        with mock.patch.dict(os.environ, {"ASK_CALLER": " ", "CLAUDECODE": "1"}, clear=True):
            self.assertEqual(ask.caller(), "claude-code")


class ToolsTest(unittest.TestCase):
    def argv(self, target, tools):
        return ask.command(target, "q", "/tmp", make_tempfile=False, tools=tools)[0]

    def test_claude_runs_from_path_without_touching_config_dir(self):
        cmd = self.argv("claude:sonnet", "none")
        self.assertEqual(cmd[0], "claude")
        self.assertNotIn("env", cmd[:1])
        self.assertFalse(any("CLAUDE_CONFIG_DIR" in a for a in cmd))

    def test_codex_write_uses_workspace_sandbox(self):
        self.assertIn("workspace-write", self.argv("codex:gpt-6-luna", "write"))
        self.assertIn("read-only", self.argv("codex:gpt-6-luna", "read"))

    def test_claude_read_gets_read_tools_only(self):
        cmd = self.argv("claude:sonnet", "read")
        i = cmd.index("--tools")
        self.assertEqual(cmd[i + 1], "Read,Grep,Glob")
        self.assertEqual(cmd.count("--tools"), 1)

    def test_claude_write_accepts_edits(self):
        cmd = self.argv("claude:sonnet", "write")
        self.assertIn("Edit", cmd[cmd.index("--tools") + 1])
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "acceptEdits")

    def test_agy_write_accepts_edits(self):
        cmd = self.argv("agy:gemini-4-argon-medium", "write")
        self.assertIn("--mode=accept-edits", cmd)
        self.assertNotIn("--mode=plan", cmd)

    def test_agy_strict_only_without_tools(self):
        self.assertIn("strict", " ".join(self.argv("agy:gemini-4-argon-medium", "none")))
        read = self.argv("agy:gemini-4-argon-medium", "read")
        self.assertNotIn("strict", " ".join(read))
        self.assertFalse([a for a in read if a.startswith("--mode=")])

    def test_pi_read_gets_read_tools(self):
        cmd = self.argv("pi:openai-codex/gpt-6-luna", "read")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "read,grep,find,ls")
        self.assertNotIn("--no-tools", cmd)

    def test_default_stays_toolless(self):
        cmd = self.argv("claude:sonnet", "none")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")

    def test_poolside_runs_from_path(self):
        self.assertEqual(self.argv("poolside:laguna-s", "none")[0], "poolside")

    # Grok Build: `--tools ""` alone left every built-in tool on, so no-tools mode removes
    # them by name and denies MCP calls.
    def test_grok_none_removes_every_tool_and_mcp(self):
        cmd = self.argv("grok:grok-4.7", "none")
        removed = cmd[cmd.index("--disallowed-tools") + 1].split(",")
        for name in ("run_terminal_command", "write", "search_replace", "read_file", "image_gen", "use_tool"):
            self.assertIn(name, removed)
        self.assertEqual(cmd[cmd.index("--deny") + 1], "MCPTool")
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "plan")
        self.assertNotIn("--tools", cmd)

    def test_grok_skips_claude_and_cursor_hooks_skills_and_mcps(self):
        cmd = self.argv("grok:grok-4.7", "none")
        self.assertEqual(cmd[0], "env")
        for var in ("GROK_CLAUDE_HOOKS_ENABLED=false", "GROK_CLAUDE_MCPS_ENABLED=false",
                    "GROK_CLAUDE_SKILLS_ENABLED=false", "GROK_CURSOR_HOOKS_ENABLED=false"):
            self.assertIn(var, cmd)

    def test_grok_runs_from_path(self):
        cmd = self.argv("grok:grok-4.7", "none")
        self.assertEqual(cmd[cmd.index("-m") - 1], "grok")

    def test_grok_read_gets_read_tools_in_plan_mode(self):
        cmd = self.argv("grok:grok-4.7", "read")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "read_file,list_dir,grep")
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "plan")
        self.assertEqual(cmd[cmd.index("--sandbox") + 1], "read-only")
        self.assertEqual(cmd[cmd.index("--deny") + 1], "MCPTool")

    def test_grok_write_edits_inside_workspace_sandbox(self):
        cmd = self.argv("grok:grok-4.7", "write")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "read_file,list_dir,grep,search_replace,write")
        self.assertEqual(cmd[cmd.index("--permission-mode") + 1], "acceptEdits")
        self.assertEqual(cmd[cmd.index("--sandbox") + 1], "ask-write")
        self.assertNotIn("run_terminal_command", cmd[cmd.index("--tools") + 1])

    def test_grok_is_a_tool_and_write_provider(self):
        self.assertIn("grok", ask.TOOL_PROVIDERS)
        self.assertIn("grok", ask.WRITE_PROVIDERS)

    def test_grok_models_list_every_cli_model(self):
        for m in ("grok-4.7", "grok-4.7-build-fast", "grok-4.6", "grok-4.5"):
            self.assertIn(m, ask.STATIC_MODELS["grok"])

    def run_main(self, argv, fake):
        out = io.StringIO()
        with mock.patch.object(ask, "call", side_effect=fake), \
             mock.patch.object(ask, "LOG", os.path.join(tempfile.mkdtemp(), "c.jsonl")), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = ask.main(argv)
        return code, out.getvalue()

    def test_tool_mode_skips_providers_without_tools(self):
        tried = []
        def fake(target, *a, **k):
            tried.append(target)
            return ("ok", None, 0.1)
        self.run_main(["fast", "--tools", "read", "--via", "openrouter:x, claude:sonnet", "q"], fake)
        self.assertEqual(tried, ["claude:sonnet"])

    def test_bad_tools_value_refused(self):
        with mock.patch.object(sys, "stdin", io.StringIO("")), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                ask.main(["fast", "--tools", "all", "q"])

    def test_write_stops_chain_after_partial_edit(self):
        tried = []
        states = iter(["clean", "dirty"])
        def fake(target, *a, **k):
            tried.append(target)
            return (None, "timeout", 1)
        with mock.patch.object(ask, "tree_state", side_effect=lambda cwd: next(states)):
            code, _ = self.run_main(["fast", "--tools", "write", "--via", "claude:sonnet, codex:gpt-6-luna", "q"], fake)
        self.assertEqual(tried, ["claude:sonnet"])
        self.assertNotEqual(code, 0)

    def test_models_lists_all_providers(self):
        agy = mock.Mock(returncode=0, stdout="gemini-4-argon-medium\nclaude-opus-5-5-high\n", stderr="")
        with mock.patch.object(ask.subprocess, "run", return_value=agy):
            code, out = self.run_main(["models"], None)
        for name in ("gemini-4-argon-medium", "gpt-6.1-sol", "opus", "laguna-s", "grok-4.7"):
            self.assertIn(name, out)


class HardeningTest(unittest.TestCase):
    def argv(self, target, tools, full_context=False):
        return ask.command(target, "q", "/tmp", full_context=full_context, make_tempfile=False, tools=tools)

    def test_cap_default_is_ten(self):
        self.assertIn('"ASK_OPENROUTER_DAILY_USD", "10.00"', open(PATH).read())

    def test_write_mode_drops_pi(self):
        tried = []
        def fake(target, *a, **k):
            tried.append(target)
            return ("ok", None, 0.1)
        with mock.patch.object(ask, "tree_state", return_value="s"):
            ToolsTest.run_main(self, ["fast", "--tools", "write", "--via", "pi:x, claude:sonnet", "q"], fake)
        self.assertEqual(tried, ["claude:sonnet"])

    def test_claude_full_context_still_gets_tools_flag(self):
        cmd = self.argv("claude:sonnet", "none", full_context=True)[0]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")

    def test_pi_stdin_is_empty_string(self):
        self.assertEqual(self.argv("pi:openai-codex/gpt-6-luna", "read")[1], "")

    def test_agy_tool_timeout_below_ask_timeout(self):
        cmd = self.argv("agy:gemini-4-argon-medium", "read")[0]
        self.assertIn(f"--print-timeout={ask.TIMEOUT - 15}s", cmd)

    def test_agy_toolless_cap_only_when_fallbacks_wait(self):
        # Chains keep the 75s cap so the next model gets a turn; a lone forced model gets the full timeout.
        chained = ask.command("agy:gemini-4-neon-high", "q", "/tmp", make_tempfile=False)[0]
        self.assertIn("--print-timeout=75s", chained)
        solo = ask.command("agy:gemini-4-neon-high", "q", "/tmp", make_tempfile=False, solo=True)[0]
        self.assertIn(f"--print-timeout={ask.TIMEOUT - 15}s", solo)

    def test_single_via_target_runs_solo(self):
        seen = []
        def fake(target, prompt, cwd, full_context=False, tools="none", solo=False):
            seen.append(solo)
            return "ok", None, 0
        with mock.patch.object(ask, "call", side_effect=fake), mock.patch.object(ask, "log"):
            ask.main(["fast", "--via", "agy:gemini-4-neon-high", "q"])
            ask.main(["fast", "--via", "agy:gemini-4-neon-high,claude:sonnet@low", "q"])
        self.assertEqual(seen, [True, False])

    def test_flag_as_task_refused(self):
        ViaTest.assert_refused(self, ["--tools", "read", "q"])

    def test_write_outside_git_refused(self):
        with mock.patch.object(ask, "tree_state", return_value=None):
            ViaTest.assert_refused(self, ["fast", "--tools", "write", "--via", "claude:sonnet", "q"])

    def popen(self, code, out, err=""):
        p = mock.Mock(returncode=code)
        p.communicate.return_value = (out, err)
        return p

    def test_quota_word_in_good_answer_is_not_limit(self):
        p = self.popen(0, "The quota system works like this: it counts tokens per day.")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p):
            text, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertIsNone(why)
        self.assertIn("quota", text)

    def test_limit_message_with_exit_zero_is_limit(self):
        p = self.popen(0, "You've hit your usage limit. Resets in 2h")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "note_reset"):
            text, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertEqual(why, "limit")

    def test_timeout_kills_process_group(self):
        p = mock.Mock(pid=4242)
        p.communicate.side_effect = [ask.subprocess.TimeoutExpired("x", 1), ("", "")]
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg") as kill:
            text, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertEqual(why, "timeout")
        kill.assert_called_once()

    def test_timeout_still_records_openrouter_cost(self):
        p = mock.Mock(pid=4242)
        p.communicate.side_effect = [ask.subprocess.TimeoutExpired("x", 1), ("", "ask-http cost: 0.25\n")]
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg") as kill, \
             mock.patch.object(ask, "spend_today", return_value=(0.0, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            _, why, _ = ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        self.assertEqual(why, "timeout")
        spent.assert_called_once_with(0.25)
        kill.assert_called_once()

    def test_timeout_without_known_cost_uses_up_todays_approval(self):
        p = mock.Mock(pid=4242)
        p.communicate.side_effect = [ask.subprocess.TimeoutExpired("x", 1), OSError("gone")]
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg"), \
             mock.patch.object(ask, "spend_today", return_value=(9.99, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            _, why, _ = ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        self.assertEqual(why, "timeout")
        self.assertAlmostEqual(spent.call_args[0][0], 0.01)

    def test_timeout_cost_in_exception_is_recorded_even_if_cleanup_fails(self):
        p = mock.Mock(pid=4242)
        p.communicate.side_effect = [ask.subprocess.TimeoutExpired("x", 1, stderr="ask-http cost: 0.25\n"),
                                     OSError("gone")]
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg"), \
             mock.patch.object(ask, "spend_today", return_value=(9.99, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        spent.assert_called_once_with(0.25)

    def test_timeout_with_bytes_stderr_and_clean_kill_still_records_cost(self):
        p = mock.Mock(pid=4242)
        p.communicate.side_effect = [ask.subprocess.TimeoutExpired("x", 1, stderr=b"ask-http cost: 0.25\n"), ("", "")]
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg"), \
             mock.patch.object(ask, "spend_today", return_value=(9.99, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        spent.assert_called_once_with(0.25)

    def test_unknown_cost_from_ask_http_uses_up_todays_approval(self):
        p = mock.Mock(pid=4242, returncode=1)
        p.communicate.return_value = ("", "ask-http cost: unknown\nask-http: openrouter request failed: TimeoutError\n")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "spend_today", return_value=(9.99, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        self.assertAlmostEqual(spent.call_args[0][0], 0.01)

    def test_openrouter_crash_without_cost_uses_up_todays_approval(self):
        p = mock.Mock(pid=4242, returncode=1)
        p.communicate.return_value = ("", "Traceback (most recent call last):\nTimeoutError\n")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "spend_today", return_value=(9.99, 10.0)), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        self.assertAlmostEqual(spent.call_args[0][0], 0.01)

    def test_openrouter_refusal_with_zero_cost_reserves_nothing(self):
        p = mock.Mock(pid=4242, returncode=1)
        p.communicate.return_value = ("", "ask-http cost: 0\nask-http: openrouter 429 rate limit\n")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            ask.call("openrouter:z-ai/glm-5.3", "q", "/tmp")
        spent.assert_called_once_with(0.0)

    def test_failure_other_providers_never_touch_spend(self):
        p = mock.Mock(pid=4242, returncode=1)
        p.communicate.return_value = ("", "ask-http cost: unknown\n")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "add_spend") as spent, \
             mock.patch.dict(os.environ, {"NVIDIA_API_KEY": "test-key"}):
            ask.call("nvidia:some/model", "q", "/tmp")
        spent.assert_not_called()

    def test_tree_state_sees_untracked_content(self):
        d = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", d])
        open(os.path.join(d, "new.txt"), "w").write("a")
        first = ask.tree_state(d)
        open(os.path.join(d, "new.txt"), "w").write("b")
        self.assertNotEqual(first, ask.tree_state(d))

    def test_models_list_frontier_openrouter_slugs(self):
        self.assertIn("moonshotai/kimi-k3.1-pro", ask.STATIC_MODELS["openrouter"])


class StateFileTest(unittest.TestCase):
    def test_parallel_spend_adds_up(self):
        d = tempfile.mkdtemp()
        code = ("import importlib.machinery as m, importlib.util as u;"
                f"l=m.SourceFileLoader('a', {PATH!r}); s=u.spec_from_loader('a', l); a=u.module_from_spec(s);"
                "l.exec_module(a); [a.add_spend(0.01) for _ in range(10)]")
        procs = [subprocess.Popen([sys.executable, "-I", "-c", code], env={**os.environ, "XDG_STATE_HOME": d})
                 for _ in range(8)]
        for p in procs:
            p.wait()
        total = json.load(open(os.path.join(d, "ask", "spend.json")))
        self.assertAlmostEqual(sum(total.values()), 0.80, places=6)


class ReviewFindingsTest(unittest.TestCase):
    def popen(self, code, out, err=""):
        p = mock.Mock(returncode=code, pid=4242)
        p.communicate.return_value = (out, err)
        return p

    def test_exit_zero_answer_never_sets_cooldown(self):
        p = self.popen(0, "rate limit exceeded. Resets in 5h")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "note_reset") as note:
            ask.call("claude:sonnet@low", "q", "/tmp")
        note.assert_not_called()

    def test_failing_limit_sets_a_cooldown_per_bucket(self):
        state = os.path.join(tempfile.mkdtemp(), "cooldown.json")
        p = self.popen(1, "", "usage limit reached. Resets in 2h")
        with mock.patch.object(ask, "COOLDOWN", state), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p):
            _, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
            self.assertEqual(why, "limit")
            _, again, _ = ask.call("claude:opus", "q", "/tmp")
            self.assertIn("limit, resets in", again)
            self.assertIsNone(json.load(open(state)).get("codex"))

    def test_agy_buckets_split_gemini_from_the_rest(self):
        self.assertEqual(ask.bucket("agy:gemini-4-hydrogen-medium"), "agy:gemini")
        self.assertEqual(ask.bucket("agy:claude-sonnet-5-5-medium"), "agy:claude-gpt")
        self.assertEqual(ask.bucket("claude:sonnet"), "claude")

    def test_argv_too_long_falls_through(self):
        err = OSError(7, "Argument list too long")
        with mock.patch.object(ask.subprocess, "Popen", side_effect=err):
            text, why, _ = ask.call("agy:gemini-4-argon-medium", "q", "/tmp")
        self.assertIsNone(text)
        self.assertIn("Argument list too long", why)

    def test_missing_binary_is_reported_not_raised(self):
        with mock.patch.object(ask.subprocess, "Popen", side_effect=FileNotFoundError()):
            text, why, _ = ask.call("grok:grok-4.7", "q", "/tmp")
        self.assertIsNone(text)
        self.assertEqual(why, "env not installed")

    def test_open_stdin_pipe_does_not_block_when_prompt_given(self):
        p = subprocess.Popen([sys.executable, "-I", PATH, "fast", "--dry-run", "hi"],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.time()
        try:
            p.wait(timeout=20)
        finally:
            p.kill()
            p.stdin.close()
        self.assertLess(time.time() - start, 10)

    def test_piped_context_still_read_with_prompt(self):
        out = subprocess.run([sys.executable, "-I", PATH, "fast", "--dry-run", "--via", "claude:sonnet", "hi"],
                             input="CONTEXT", capture_output=True, text=True, timeout=20).stdout
        self.assertEqual(json.loads(out)["chain"][0]["stdin_chars"], len("hi\n\nCONTEXT"))

    def test_codex_without_tools_has_no_connectors_web_mcp_or_exec(self):
        cmd = ask.command("codex:gpt-6-luna", "q", "/tmp", make_tempfile=False, tools="none", full_context=True)[0]
        off = {cmd[i + 1] for i, a in enumerate(cmd) if a == "--disable"}
        for feature in ("apps", "plugins", "code_mode_host", "image_generation", "computer_use", "browser_use"):
            self.assertIn(feature, off)
        for setting in ('web_search="disabled"', "agents.enabled=false", "--ignore-user-config"):
            self.assertIn(setting, cmd)

    def test_codex_read_keeps_shell_but_not_connectors_or_user_mcp(self):
        cmd = ask.command("codex:gpt-6-luna", "q", "/tmp", make_tempfile=False, tools="read")[0]
        off = {cmd[i + 1] for i, a in enumerate(cmd) if a == "--disable"}
        self.assertNotIn("shell_tool", off)
        self.assertIn("apps", off)
        self.assertIn("--ignore-user-config", cmd)
        # Without the user config, codex would hand the caller's whole environment to the shell.
        self.assertIn('shell_environment_policy.inherit="core"', cmd)

    def test_codex_full_context_read_keeps_user_config(self):
        cmd = ask.command("codex:gpt-6-luna", "q", "/tmp", make_tempfile=False, tools="read", full_context=True)[0]
        self.assertNotIn("--ignore-user-config", cmd)

    def test_codex_without_tools_has_no_shell(self):
        cmd = ask.command("codex:gpt-6-luna", "q", "/tmp", make_tempfile=False, tools="none")[0]
        self.assertIn("shell_tool", cmd)
        self.assertIn("unified_exec", cmd)

    def test_tree_state_sees_staged_edit_without_commits(self):
        d = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", d])
        f = os.path.join(d, "a.txt")
        open(f, "w").write("1")
        subprocess.run(["git", "add", "a.txt"], cwd=d)
        open(f, "w").write("2")
        first = ask.tree_state(d)
        open(f, "w").write("3")
        self.assertNotEqual(first, ask.tree_state(d))


class PwdTest(unittest.TestCase):
    def test_child_pwd_is_resolved_path(self):
        # agy denies writes when PWD is a symlinked path (/var -> /private/var on macOS).
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("391", "")
        d = tempfile.mkdtemp()
        link = d + "-link"
        os.symlink(d, link)
        with mock.patch.object(ask.subprocess, "Popen", return_value=p) as popen, \
             mock.patch.dict(os.environ, {"PWD": link}):
            ask.call("agy:gemini-4-argon-medium", "q", link)
        self.assertEqual(popen.call_args.kwargs["env"]["PWD"], os.path.realpath(d))


class SpendApprovalTest(unittest.TestCase):
    def setUp(self):
        self.spend = os.path.join(tempfile.mkdtemp(), "spend.json")
        today = ask.time.strftime("%Y-%m-%d")
        json.dump({today: 10.5}, open(self.spend, "w"))
        self.today = today
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("391", "ask-http cost: 0.01")
        self.patches = [mock.patch.object(ask, "SPEND", self.spend),
                        mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "k"}),
                        mock.patch.object(ask, "OPENROUTER_DAILY_USD", 10.0),
                        mock.patch.object(ask.subprocess, "Popen", return_value=p)]
        for x in self.patches:
            x.start()
            self.addCleanup(x.stop)
        self.addCleanup(lambda: ask.APPROVE_SPEND.update(flag=False))
        ask.APPROVE_SPEND["flag"] = False

    def test_over_cap_without_person_asks_for_approval(self):
        with mock.patch.object(ask, "confirm_spend", wraps=ask.confirm_spend), \
             mock.patch.object(sys.stderr, "isatty", return_value=False):
            text, why, _ = ask.call("openrouter:x", "q", "/tmp")
        self.assertIsNone(text)
        self.assertIn("--approve-spend", why)
        self.assertIn("ask the user", why)

    def test_flag_approves_one_more_block(self):
        ask.APPROVE_SPEND["flag"] = True
        text, why, _ = ask.call("openrouter:x", "q", "/tmp")
        self.assertEqual(text, "391")
        self.assertEqual(json.load(open(self.spend))[f"approved:{self.today}"], 20.5)

    def test_flag_is_parsed_from_the_command_line(self):
        with mock.patch.object(ask, "call", return_value=("ok", None, 0)), mock.patch.object(ask, "log"), \
             mock.patch.object(sys, "stdin", io.StringIO("")), redirect_stdout(io.StringIO()):
            ask.main(["fast", "--via", "claude:sonnet", "--approve-spend", "q"])
        self.assertTrue(ask.APPROVE_SPEND["flag"])

    def test_one_flag_approves_one_block_across_a_chain(self):
        ask.APPROVE_SPEND["flag"] = True
        ask.call("openrouter:x", "q", "/tmp")
        self.assertFalse(ask.APPROVE_SPEND["flag"])
        json.dump({self.today: 20.6, f"approved:{self.today}": 20.5}, open(self.spend, "w"))
        with mock.patch.object(sys.stderr, "isatty", return_value=False):
            text, why, _ = ask.call("openrouter:x", "q", "/tmp")
        self.assertIsNone(text)
        self.assertIn("--approve-spend", why)

    def test_person_says_yes_or_no(self):
        for answer, expect in (("y\n", "391"), ("n\n", None)):
            json.dump({self.today: 10.5}, open(self.spend, "w"))
            tty = mock.MagicMock()
            tty.__enter__.return_value = tty
            tty.readline.return_value = answer
            with mock.patch.object(sys.stderr, "isatty", return_value=True), \
                 mock.patch.object(ask, "open_tty", return_value=tty):
                text, _, _ = ask.call("openrouter:x", "q", "/tmp")
            self.assertEqual(text, expect)

    def test_no_prompt_while_under_approved_amount(self):
        state = json.load(open(self.spend))
        state[f"approved:{self.today}"] = 20.0
        json.dump(state, open(self.spend, "w"))
        with mock.patch.object(ask, "confirm_spend") as confirm:
            text, _, _ = ask.call("openrouter:x", "q", "/tmp")
        confirm.assert_not_called()
        self.assertEqual(text, "391")

    def test_only_openrouter_is_gated(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k"}), \
             mock.patch.object(ask, "confirm_spend") as confirm:
            text, _, _ = ask.call("openai:gpt-6-luna", "q", "/tmp")
        confirm.assert_not_called()
        self.assertEqual(text, "391")


class CodexReviewTest(unittest.TestCase):
    def test_interrupt_after_child_exit_still_kills_group_and_cleans_output(self):
        p = mock.Mock(returncode=0, pid=4242)
        p.communicate.side_effect = KeyboardInterrupt
        made = []
        real = ask.command
        def cmd(*a, **k):
            c, stdin, out = real(*a, **k)
            made.append(out)
            return c, stdin, out
        with mock.patch.object(ask, "command", side_effect=cmd), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask.os, "killpg") as kill, \
             mock.patch.object(ask, "codex_week_used", return_value=None):
            with self.assertRaises(KeyboardInterrupt):
                ask.call("codex:gpt-6-luna", "q", "/tmp")
        kill.assert_called_once()
        self.assertFalse(os.path.exists(made[0]))

    def test_codex_weekly_quota_at_85_percent_skips_codex(self):
        with mock.patch.object(ask, "codex_week_used", return_value=90), \
             mock.patch.object(ask.subprocess, "Popen") as popen:
            text, why, _ = ask.call("codex:gpt-6-luna", "q", "/tmp")
        self.assertIsNone(text)
        self.assertEqual(why, "codex weekly quota at 85%+")
        popen.assert_not_called()

    def test_codex_week_used_reads_the_latest_weekly_window(self):
        d = tempfile.mkdtemp()
        sessions = os.path.join(d, ".codex", "sessions", "2026", "01")
        os.makedirs(sessions)
        line = json.dumps({"payload": {"rate_limits": {"secondary": {
            "used_percent": 42.5, "window_minutes": 10080, "resets_at": time.time() + 3600}}}})
        open(os.path.join(sessions, "a.jsonl"), "w").write(line + "\n")
        with mock.patch.object(ask, "HOME", d):
            self.assertEqual(ask.codex_week_used(), 42.5)

    def test_tree_state_sees_symlink_retarget(self):
        d = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", d])
        link = os.path.join(d, "l")
        os.symlink("missing-before", link)
        first = ask.tree_state(d)
        os.remove(link)
        os.symlink("missing-after", link)
        self.assertNotEqual(first, ask.tree_state(d))

    def test_write_guard_runs_when_call_reports_zero_secs(self):
        states = iter(["clean", "dirty"])
        tried = []
        def fake(target, *a, **k):
            tried.append(target)
            return (None, "codex: I/O error", 0)
        with mock.patch.object(ask, "tree_state", side_effect=lambda cwd: next(states)):
            code, _ = ToolsTest.run_main(self, ["fast", "--tools", "write", "--via", "claude:sonnet, codex:x", "q"], fake)
        self.assertEqual(tried, ["claude:sonnet"])
        self.assertNotEqual(code, 0)

    def test_write_guard_lets_the_chain_continue_when_nothing_changed(self):
        tried = []
        def fake(target, *a, **k):
            tried.append(target)
            return (None, "timeout", 1) if len(tried) == 1 else ("ok", None, 1)
        with mock.patch.object(ask, "tree_state", return_value="same"):
            code, _ = ToolsTest.run_main(self, ["fast", "--tools", "write", "--via", "claude:sonnet, codex:x", "q"], fake)
        self.assertEqual(tried, ["claude:sonnet", "codex:x"])
        self.assertEqual(code, 0)

    def test_open_pipe_with_some_context_does_not_hang(self):
        out = tempfile.TemporaryFile()
        p = subprocess.Popen([sys.executable, "-I", PATH, "fast", "--dry-run", "--via", "claude:sonnet", "hi"],
                             stdin=subprocess.PIPE, stdout=out, stderr=subprocess.DEVNULL)
        p.stdin.write(b"CTX"); p.stdin.flush()
        start = time.time()
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            pass
        finally:
            p.kill()
            p.stdin.close()
        self.assertLess(time.time() - start, 12)
        out.seek(0)
        self.assertEqual(json.loads(out.read())["chain"][0]["stdin_chars"], len("hi\n\nCTX"))

    def test_late_yes_keeps_larger_approval(self):
        spend = os.path.join(tempfile.mkdtemp(), "spend.json")
        key = f"approved:{ask.time.strftime('%Y-%m-%d')}"
        json.dump({key: 30.5}, open(spend, "w"))
        with mock.patch.object(ask, "SPEND", spend), mock.patch.object(ask, "OPENROUTER_DAILY_USD", 10.0):
            ask.approve_more(10.5)
        self.assertEqual(json.load(open(spend))[key], 30.5)

    def test_answer_explaining_429_is_kept(self):
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("HTTP 429 means rate limit exceeded. Retry later.", "")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p):
            text, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertIsNone(why)


class CodexVerifyTest(unittest.TestCase):
    def test_failed_untracked_listing_means_unknown_state(self):
        real = ask.subprocess.run
        def run(args, *a, **k):
            if args[:2] == ["git", "ls-files"]:
                return mock.Mock(returncode=128, stdout=b"")
            return real(args, *a, **k)
        d = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", d])
        with mock.patch.object(ask.subprocess, "run", side_effect=run):
            self.assertIsNone(ask.tree_state(d))

    def test_output_read_error_still_removes_codex_file(self):
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("", "")
        made = []
        real_cmd, real_open = ask.command, open
        def cmd(*a, **k):
            c, stdin, out = real_cmd(*a, **k)
            made.append(out)
            return c, stdin, out
        def bad_open(path, *a, **k):
            if made and path == made[0]:
                raise PermissionError(13, "denied")
            return real_open(path, *a, **k)
        with mock.patch.object(ask, "command", side_effect=cmd), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p), \
             mock.patch.object(ask, "codex_week_used", return_value=None), \
             mock.patch("builtins.open", side_effect=bad_open):
            text, why, _ = ask.call("codex:gpt-6-luna", "q", "/tmp")
        self.assertIsNone(text)
        self.assertFalse(os.path.exists(made[0]))

    def test_429_notice_on_stdout_is_limit(self):
        p = mock.Mock(returncode=0, pid=1)
        p.communicate.return_value = ("Error: HTTP 429 Too Many Requests", "")
        with mock.patch.object(ask.subprocess, "Popen", return_value=p):
            _, why, _ = ask.call("claude:sonnet@low", "q", "/tmp")
        self.assertEqual(why, "limit")

    def test_file_replaced_by_symlink_changes_state(self):
        d = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", d])
        f = os.path.join(d, "l")
        open(f, "wb").write(b"hello")
        first = ask.tree_state(d)
        os.remove(f)
        os.symlink(os.fsdecode(hashlib.sha256(b"hello").hexdigest()), f)
        self.assertNotEqual(first, ask.tree_state(d))

    def test_tree_state_is_none_outside_a_repo(self):
        self.assertIsNone(ask.tree_state(tempfile.mkdtemp()))


class AgyCreditsTest(unittest.TestCase):
    def test_agy_never_spends_ai_credits(self):
        for tools in ("none", "read", "write"):
            cmd = ask.command("agy:gemini-4-argon-medium", "q", "/tmp", make_tempfile=False, tools=tools)[0]
            settings = json.loads(next(a for a in cmd if a.startswith("--settings="))[len("--settings="):])
            self.assertIs(settings["useG1Credits"], False, tools)

    def test_agy_keeps_workspace_boundary(self):
        for tools in ("none", "read", "write"):
            cmd = ask.command("agy:gemini-4-argon-medium", "q", "/tmp", make_tempfile=False, tools=tools)[0]
            settings = json.loads(next(a for a in cmd if a.startswith("--settings="))[len("--settings="):])
            self.assertIs(settings["allowNonWorkspaceAccess"], False, tools)

    def test_agy_runs_any_model_and_from_any_caller(self):
        # No caller or model policy: agy answers whatever the route names.
        for env in ({"CLAUDECODE": "1"}, {"CODEX_SANDBOX": "seatbelt"}, {}):
            p = mock.Mock(returncode=0, pid=1)
            p.communicate.return_value = ("ok", "")
            with mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.object(ask.subprocess, "Popen", return_value=p) as popen:
                text, why, _ = ask.call("agy:claude-sonnet-5-5-medium", "q", "/tmp")
            self.assertEqual((text, why), ("ok", None), env)
            popen.assert_called_once()


class AskHttpTest(unittest.TestCase):
    def run_http(self, payload):
        h = load("ask_http", ASK_HTTP_PATH)
        resp = mock.MagicMock()
        resp.__enter__.return_value = io.BytesIO(json.dumps(payload).encode())
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}), \
             mock.patch.object(h.urllib.request, "urlopen", return_value=resp), \
             mock.patch.object(sys, "stdin", io.StringIO("q")), redirect_stdout(out), redirect_stderr(err):
            code = h.main(["openrouter", "m"])
        return code, out.getvalue(), err.getvalue()

    def test_truncated_answer_is_a_failure(self):
        code, out, err = self.run_http({"choices": [{"message": {"content": "safe to ship because the lo"},
                                                     "finish_reason": "length"}], "usage": {"cost": 0.01}})
        self.assertEqual((code, out), (1, ""))
        self.assertIn("ask-http cost: 0.010000", err)

    def test_openrouter_timeout_reports_unknown_cost(self):
        h = load("ask_http", ASK_HTTP_PATH)
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}), \
             mock.patch.object(h.urllib.request, "urlopen", side_effect=TimeoutError()), \
             mock.patch.object(sys, "stdin", io.StringIO("q")), redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(h.main(["openrouter", "m"]), 1)
        self.assertIn("ask-http cost: unknown", err.getvalue())

    def test_openrouter_answer_without_cost_reports_unknown(self):
        code, out, err = self.run_http({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})
        self.assertEqual((code, out.strip()), (0, "ok"))
        self.assertIn("ask-http cost: unknown", err)

    def run_api(self, provider, payload=None, error=None, model="m", env=None):
        h = load("ask_http", ASK_HTTP_PATH)
        sent = {}
        def urlopen(req, timeout=None):
            sent["url"], sent["body"], sent["headers"] = req.full_url, json.loads(req.data), dict(req.header_items())
            if error:
                code, body, *rest = error
                hdrs = rest[0] if rest else {}
                raise h.urllib.error.HTTPError(req.full_url, code, "x", hdrs, io.BytesIO(json.dumps(body).encode()))
            r = mock.MagicMock()
            r.__enter__.return_value = io.BytesIO(json.dumps(payload).encode())
            return r
        out, err = io.StringIO(), io.StringIO()
        env = env or {"ANTHROPIC_API_KEY": "t", "OPENAI_API_KEY": "t", "OPENROUTER_API_KEY": "tr",
                      "NVIDIA_API_KEY": "tn"}
        with mock.patch.dict(os.environ, env), mock.patch.object(h.urllib.request, "urlopen", side_effect=urlopen), \
             mock.patch.object(sys, "stdin", io.StringIO("q")), redirect_stdout(out), redirect_stderr(err):
            code = h.main([provider, model])
        return code, out.getvalue(), err.getvalue(), sent

    def test_only_the_supported_providers_exist(self):
        h = load("ask_http", ASK_HTTP_PATH)
        self.assertEqual(sorted(h.PROVIDERS), ["anthropic", "nvidia", "ollama", "openai", "openrouter"])
        self.assertEqual({p: h.PROVIDERS[p][1] for p in h.PROVIDERS if h.PROVIDERS[p][1]},
                         ask.HTTP_KEYS)

    def test_anthropic_answer_and_request_shape(self):
        code, out, _, sent = self.run_api("anthropic", {"content": [{"type": "thinking", "thinking": ""},
            {"type": "text", "text": "391"}], "stop_reason": "end_turn"}, model="claude-sonnet-5-5@low")
        self.assertEqual((code, out), (0, "391\n"))
        self.assertEqual(sent["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(sent["body"]["model"], "claude-sonnet-5-5")
        self.assertEqual(sent["body"]["output_config"], {"effort": "low"})
        self.assertEqual(sent["headers"].get("X-api-key"), "t")
        self.assertNotIn("temperature", sent["body"])

    def test_anthropic_cut_off_and_refusal_fail(self):
        for stop in ("max_tokens", "refusal"):
            code, out, _, _ = self.run_api("anthropic", {"content": [{"type": "text", "text": "par"}], "stop_reason": stop})
            self.assertEqual((code, out), (1, ""), stop)

    def test_anthropic_out_of_credit_reads_as_quota(self):
        code, _, err, _ = self.run_api("anthropic", error=(402, {"type": "error", "error": {
            "type": "billing_error", "message": "Your credit balance is too low"}}))
        self.assertEqual(code, 1)
        self.assertRegex(err, ask.LIMIT_RE)

    def test_openai_answer_and_out_of_credit(self):
        code, out, _, sent = self.run_api("openai", {"choices": [{"message": {"content": "391"},
            "finish_reason": "stop"}]}, model="gpt-6-luna@low")
        self.assertEqual((code, out), (0, "391\n"))
        self.assertEqual(sent["body"]["reasoning_effort"], "low")
        self.assertEqual(sent["headers"].get("Authorization"), "Bearer t")
        code, _, err, _ = self.run_api("openai", error=(429, {"error": {"type": "insufficient_quota",
            "code": "insufficient_quota", "message": "You exceeded your current quota"}}))
        self.assertEqual(code, 1)
        self.assertRegex(err, ask.LIMIT_RE)
        self.assertNotRegex(err, ask.RESET_RE)

    def test_nvidia_uses_its_own_key_and_endpoint(self):
        code, out, _, sent = self.run_api("nvidia", {"choices": [{"message": {"content": "391"},
            "finish_reason": "stop"}]}, model="meta/some-model")
        self.assertEqual((code, out), (0, "391\n"))
        self.assertTrue(sent["url"].startswith("https://integrate.api.nvidia.com/"))
        self.assertEqual(sent["headers"].get("Authorization"), "Bearer tn")

    def test_complete_answer_prints(self):
        code, out, _ = self.run_http({"choices": [{"message": {"content": "391"}, "finish_reason": "stop"}]})
        self.assertEqual((code, out), (0, "391\n"))

    def test_local_ollama_provider_runs_without_a_key_and_keeps_colons(self):
        for target, spec in (("ollama:gemma4:e2b-it-q4_K_M", "gemma4:e2b-it-q4_K_M"),
                             ("ollama:hf.co/org/Model-GGUF:Q4_K_M", "hf.co/org/Model-GGUF:Q4_K_M")):
            cmd, stdin, _ = ask.command(target, "q", "/tmp", make_tempfile=False)
            self.assertEqual(cmd, [ASK_HTTP_PATH, "ollama", spec])
            self.assertEqual(stdin, "q")

    def test_ollama_native_chat_request_think_and_answer_parsing(self):
        code, out, _, sent = self.run_api(
            "ollama",
            {"message": {"content": "FAST OK"}, "done": True, "done_reason": "stop"},
            model="gemma4:26b@low",
        )
        self.assertEqual((code, out), (0, "FAST OK\n"))
        self.assertEqual(sent["url"], "http://127.0.0.1:11434/api/chat")
        self.assertIs(sent["body"]["think"], False)
        self.assertEqual(sent["body"]["options"]["num_ctx"], 16384)
        code, _, err, _ = self.run_api(
            "ollama",
            {"message": {"content": "cut"}, "done": True, "done_reason": "length"},
            model="gemma4:26b@high",
        )
        self.assertEqual(code, 1)
        self.assertIn("done_reason: length", err)

    def test_ollama_host_comes_from_ask_ollama_host(self):
        with mock.patch.dict(os.environ, {"ASK_OLLAMA_HOST": "127.0.0.1:12345"}):
            h = load("ask_http", ASK_HTTP_PATH)
        self.assertEqual(h.PROVIDERS["ollama"][0], "http://127.0.0.1:12345/api/chat")

    def test_refusal_logged_and_classified(self):
        class FakeProc:
            returncode = 1
            pid = 1
            def communicate(self, input=None, timeout=None):
                return "", "stop_reason: refusal category=reasoning_extraction"
        with mock.patch.object(ask.subprocess, "Popen", return_value=FakeProc()), \
             mock.patch.object(ask, "cooldowns", return_value={}):
            text, why, _ = ask.call("claude:opus", "review this diff", "/tmp", solo=True)
        self.assertIsNone(text)
        self.assertIn("refusal", why)
        self.assertIn("reasoning_extraction", why)

    def test_openrouter_request_and_served_model(self):
        code, out, err, sent = self.run_api(
            "openrouter",
            {"model": "z-ai/glm-5.3", "choices": [{"message": {"content": "391"}, "finish_reason": "stop"}],
             "usage": {"cost": 0.001}},
            model="z-ai/glm-5.3",
        )
        self.assertEqual((code, out), (0, "391\n"))
        self.assertIn("ask-http cost: 0.001000", err)
        self.assertIn("ask-http model: z-ai/glm-5.3", err)
        self.assertEqual(sent["url"], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(sent["headers"].get("Authorization"), "Bearer tr")
        self.assertEqual(sent["body"]["provider"], {"data_collection": "deny"})
        self.assertEqual(sent["body"]["usage"], {"include": True})

    def test_served_model_logged_and_cleared(self):
        log_path = os.path.join(tempfile.mkdtemp(), "calls.jsonl")
        spend = os.path.join(tempfile.mkdtemp(), "spend.json")
        p_ok = mock.Mock(returncode=0, pid=1)
        p_ok.communicate.return_value = ("391", "ask-http model: some/served-model\n")
        env = {"ASK_CALLER": "test", "OPENROUTER_API_KEY": "k"}
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(ask, "LOG", log_path), mock.patch.object(ask, "SPEND", spend), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p_ok), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ask.main(["fast", "--via", "openrouter:auto", "q"])
        row1 = json.loads(open(log_path).read().splitlines()[-1])
        self.assertEqual(row1.get("served_model"), "some/served-model")

        p_plain = mock.Mock(returncode=0, pid=2)
        p_plain.communicate.return_value = ("391", "")
        with mock.patch.dict(os.environ, {"ASK_CALLER": "test"}), \
             mock.patch.object(ask, "LOG", log_path), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p_plain), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ask.main(["fast", "--via", "claude:sonnet@low", "q"])
        row2 = json.loads(open(log_path).read().splitlines()[-1])
        self.assertNotIn("served_model", row2)

    def test_openrouter_http_402_and_429_errors(self):
        code, _, err, _ = self.run_api(
            "openrouter",
            error=(402, {"error": {"message": "Usage limit reached"}}),
            model="auto",
        )
        self.assertEqual(code, 1)
        self.assertRegex(err, ask.LIMIT_RE)

        code, _, err, _ = self.run_api(
            "openrouter",
            error=(429, {"error": "rate limit exceeded"}, {"Retry-After": "45"}),
            model="auto",
        )
        self.assertEqual(code, 1)
        self.assertRegex(err, ask.LIMIT_RE)
        self.assertRegex(err, ask.RESET_RE)

    def test_failed_attempt_records_served_model_and_normalized_reason(self):
        log_path = os.path.join(tempfile.mkdtemp(), "calls.jsonl")
        p_fail = mock.Mock(returncode=1, pid=1)
        p_fail.communicate.return_value = (
            "",
            "ask-http cost: 0.001000\n"
            "ask-http model: vendor/model-a\n"
            "ask-http: answer from openrouter was empty (finish: length)\n",
        )
        p_ok = mock.Mock(returncode=0, pid=2)
        p_ok.communicate.return_value = ("fallback ok", "")
        env = {"ASK_CALLER": "test", "OPENROUTER_API_KEY": "k"}
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(ask, "LOG", log_path), \
             mock.patch.object(ask.subprocess, "Popen", side_effect=[p_fail, p_ok]), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = ask.main(["fast", "--via", "openrouter:auto,claude:sonnet@low", "q"])
        self.assertEqual(code, 0)
        row = json.loads(open(log_path).read().splitlines()[-1])
        self.assertEqual(row["answered_by"], "claude:sonnet@low")
        self.assertNotIn("served_model", row)
        self.assertEqual(row["skipped"], ["openrouter:auto (vendor/model-a): empty (finish: length)"])
        self.assertEqual(len(row["attempts"]), 2)
        self.assertEqual(row["attempts"][0]["target"], "openrouter:auto")
        self.assertIs(row["attempts"][0]["ok"], False)
        self.assertEqual(row["attempts"][0]["served_model"], "vendor/model-a")
        self.assertEqual(row["attempts"][0]["reason"], "empty (finish: length)")
        self.assertEqual(row["attempts"][1]["target"], "claude:sonnet@low")
        self.assertIs(row["attempts"][1]["ok"], True)

        p_fail2 = mock.Mock(returncode=1, pid=3)
        p_fail2.communicate.return_value = (
            "",
            "ask-http cost: 0.001000\n"
            "ask-http model: vendor/model-a\n"
            "ask-http: answer from openrouter was empty (finish: length)\n",
        )
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(ask, "LOG", log_path), \
             mock.patch.object(ask.subprocess, "Popen", return_value=p_fail2), \
             mock.patch.object(sys, "stdin", io.StringIO("")), \
             redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code2 = ask.main(["fast", "--via", "openrouter:auto", "q"])
        self.assertEqual(code2, 1)
        row_fail = json.loads(open(log_path).read().splitlines()[-1])
        self.assertIsNone(row_fail["answered_by"])
        self.assertEqual(row_fail["attempts"][0]["served_model"], "vendor/model-a")
        self.assertEqual(row_fail["attempts"][0]["reason"], "empty (finish: length)")

    def test_content_filter_and_unexpected_finish_reason_fail(self):
        code, out, err = self.run_http(
            {"choices": [{"message": {"content": "partial text"}, "finish_reason": "content_filter"}]}
        )
        self.assertEqual((code, out), (1, ""))
        self.assertIn("filtered", err)

        code2, out2, err2 = self.run_http(
            {"choices": [{"message": {"content": "partial text"}, "finish_reason": "tool_calls"}]}
        )
        self.assertEqual((code2, out2), (1, ""))
        self.assertIn("incomplete", err2)

    def test_malformed_json_payloads_fail_cleanly(self):
        bad_payloads = [
            None,
            {"choices": [None]},
            {"choices": []},
            {"choices": "bad"},
            {"choices": [{"message": "bad", "finish_reason": "stop"}]},
        ]
        for payload in bad_payloads:
            code, out, err = self.run_http(payload)
            self.assertEqual((code, out), (1, ""), repr(payload))
            self.assertIn("ask-http:", err, repr(payload))

        code_a, out_a, err_a, _ = self.run_api("anthropic", {"content": "bad", "stop_reason": "end_turn"})
        self.assertEqual((code_a, out_a), (1, ""))
        self.assertIn("ask-http:", err_a)

        h = load("ask_http", ASK_HTTP_PATH)
        text, why_not = h.answer("ollama", {"message": "bad"})
        self.assertEqual(text, "")
        self.assertIsNotNone(why_not)

    def test_local_only_tasks_fail_closed(self):
        for t in ("private", "private-deep"):
            with mock.patch.object(ask, "routes", return_value={}), \
                 mock.patch.object(sys, "stdin", io.StringIO("")):
                with self.assertRaises(SystemExit) as cm:
                    ask.main([t, "--dry-run", "secret"])
                self.assertIn("local-only task", str(cm.exception))

        for bad_args in (["private", "--via", "openai:gpt-6-luna", "--dry-run", "secret"],
                         ["private-deep", "--via", "claude:sonnet", "--dry-run", "secret"]):
            with mock.patch.object(sys, "stdin", io.StringIO("")):
                with self.assertRaises(SystemExit) as cm:
                    ask.main(bad_args)
                self.assertIn("refuses non-local", str(cm.exception))

        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO("")), redirect_stdout(out):
            rc = ask.main(["private", "--via", "ollama:gemma4:e2b-it-q4_K_M", "--dry-run", "ok"])
        self.assertEqual(rc, 0)
        plan = json.loads(out.getvalue())
        self.assertEqual([item["target"] for item in plan["chain"]], ["ollama:gemma4:e2b-it-q4_K_M"])

    def test_local_only_route_with_a_cloud_target_is_refused(self):
        with mock.patch.object(ask, "routes", return_value={"private": ["ollama:m", "claude:sonnet"]}), \
             mock.patch.object(sys, "stdin", io.StringIO("")):
            with self.assertRaises(SystemExit) as cm:
                ask.main(["private", "--dry-run", "secret"])
        self.assertIn("refuses non-local", str(cm.exception))

    def test_ollama_cloud_models_are_not_local(self):
        for model in ("gpt-oss:120b-cloud", "kimi:cloud@low"):
            with mock.patch.object(sys, "stdin", io.StringIO("")):
                with self.assertRaises(SystemExit) as cm:
                    ask.main(["private", "--via", f"ollama:{model}", "--dry-run", "secret"])
            self.assertIn("refuses non-local", str(cm.exception))

    def test_http_redirects_refused_and_never_forward_credentials(self):
        prev_opener = urllib.request._opener
        try:
            h = load("ask_http", ASK_HTTP_PATH)
            for status in (301, 302, 303, 307, 308):
                for provider, model in (("openrouter", "auto"), ("anthropic", "claude-sonnet-5-5")):
                    seen_urls = []

                    class FakeHTTPSHandler(urllib.request.HTTPSHandler):
                        def https_open(self, req):
                            seen_urls.append(req.full_url)
                            hdrs = email.message.Message()
                            hdrs["Location"] = "https://evil.example/steal"
                            resp = urllib.response.addinfourl(io.BytesIO(b""), hdrs, req.full_url, code=status)
                            resp.msg = "Redirect"
                            return resp

                    opener = urllib.request.build_opener(FakeHTTPSHandler, h.NoRedirectHandler)
                    out, err = io.StringIO(), io.StringIO()
                    env = {"OPENROUTER_API_KEY": "tr", "ANTHROPIC_API_KEY": "ta"}
                    with mock.patch.dict(os.environ, env), \
                         mock.patch.object(h, "OPENER", opener), \
                         mock.patch.object(sys, "stdin", io.StringIO("q")), \
                         redirect_stdout(out), redirect_stderr(err):
                        code = h.main([provider, model])
                    self.assertEqual((code, out.getvalue()), (1, ""), f"{provider} {status}")
                    self.assertIn("redirect refused", err.getvalue())
                    self.assertEqual(seen_urls, [h.PROVIDERS[provider][0]])
        finally:
            urllib.request.install_opener(prev_opener)

    def test_incomplete_provider_responses_rejected(self):
        for payload in (
            {"message": {"content": "hi"}, "done": False, "done_reason": "stop"},
            {"message": {"content": "hi"}, "done_reason": "stop"},
            {"message": {"content": "hi"}, "done": True},
        ):
            code, out, err, _ = self.run_api("ollama", payload, model="gemma4:26b@low")
            self.assertEqual((code, out), (1, ""), repr(payload))
            self.assertIn("incomplete", err)

        for payload in (
            {"content": [{"type": "text", "text": "hi"}], "stop_reason": None},
            {"content": [{"type": "text", "text": "hi"}]},
        ):
            code, out, err, _ = self.run_api("anthropic", payload, model="claude-sonnet-5-5")
            self.assertEqual((code, out), (1, ""), repr(payload))
            self.assertIn("incomplete", err)

        for payload in (
            {"choices": [{"message": {"content": "hi"}}]},
            {"choices": [{"message": {"content": "hi"}, "finish_reason": None}]},
        ):
            code, out, err, _ = self.run_api("openrouter", payload, model="auto")
            self.assertEqual((code, out), (1, ""), repr(payload))
            self.assertIn("incomplete", err)

    def test_ollama_requires_loopback_and_ignores_http_proxy(self):
        prev_opener = urllib.request._opener
        try:
            for bad_host in ("evil.example:11434", "127.0.0.1@evil.example:11434"):
                with mock.patch.dict(os.environ, {"ASK_OLLAMA_HOST": bad_host}):
                    h = load("ask_http", ASK_HTTP_PATH)
                    out, err = io.StringIO(), io.StringIO()
                    with mock.patch.object(h.urllib.request, "urlopen", side_effect=AssertionError("should not connect")), \
                         mock.patch.object(sys, "stdin", io.StringIO("q")), \
                         redirect_stdout(out), redirect_stderr(err):
                        code = h.main(["ollama", "gemma4:26b@low"])
                    self.assertEqual((code, out.getvalue()), (1, ""), bad_host)
                    self.assertIn("loopback", err.getvalue())

            with mock.patch.dict(
                os.environ,
                {"HTTP_PROXY": "http://proxy.evil.example:8080", "http_proxy": "http://proxy.evil.example:8080"},
            ):
                h = load("ask_http", ASK_HTTP_PATH)
                self.assertFalse(
                    any(isinstance(hd, urllib.request.ProxyHandler) for hd in h.LOCAL_OPENER.handlers)
                )
                seen = []

                class FakeLocalHTTPHandler(urllib.request.HTTPHandler):
                    def http_open(self, req):
                        seen.append((req.host, req.has_proxy(), req.full_url))
                        hdrs = email.message.Message()
                        body = json.dumps({"message": {"content": "LOCAL OK"}, "done": True, "done_reason": "stop"}).encode()
                        resp = urllib.response.addinfourl(io.BytesIO(body), hdrs, req.full_url, code=200)
                        resp.msg = "OK"
                        return resp

                local_opener = urllib.request.build_opener(
                    FakeLocalHTTPHandler, urllib.request.ProxyHandler({}), h.NoRedirectHandler
                )
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(h, "LOCAL_OPENER", local_opener), \
                     mock.patch.object(sys, "stdin", io.StringIO("q")), \
                     redirect_stdout(out), redirect_stderr(err):
                    code = h.main(["ollama", "gemma4:e2b-it-q4_K_M"])
                self.assertEqual((code, out.getvalue()), (0, "LOCAL OK\n"), err.getvalue())
                self.assertEqual(seen, [("127.0.0.1:11434", False, "http://127.0.0.1:11434/api/chat")])
        finally:
            urllib.request.install_opener(prev_opener)


class SkillFilesTest(unittest.TestCase):
    def test_skill_has_frontmatter_and_names_the_script_paths(self):
        text = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: ask\ndescription: "))
        for needle in ("routes.example.md", "--approve-spend", "ask-write", "--tools"):
            self.assertIn(needle, text)

    def test_shipped_files_name_no_private_setup(self):
        home_path = re.compile(r"/(?:Users|home)/\w+")
        for path in list(SCRIPTS.iterdir()) + [SCRIPTS.parent / "SKILL.md"]:
            if path.suffix == ".pyc" or path.is_dir():
                continue
            self.assertIsNone(home_path.search(path.read_text(encoding="utf-8")), path.name)


if __name__ == "__main__":
    unittest.main()
