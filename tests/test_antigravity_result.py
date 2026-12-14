import io
import json
import threading
import unittest
from unittest.mock import Mock, patch

from wans_app import harness


class AntigravityResultTest(unittest.TestCase):
    def run_events(self, events, *, permission="read_only"):
        process = Mock(stdin=io.StringIO(), stdout=[json.dumps(e) for e in events])
        process.wait.return_value = process.poll.return_value = 0
        emit = Mock()
        agent = {"harness": "antigravity", "model": "", "permission": permission}
        with patch.object(harness, "executable", return_value="agy"), patch.object(harness.subprocess, "Popen", return_value=process) as popen:
            text, session, usage = harness.run(agent, ".", "ping", None, 1, threading.Event(), emit)
        return text, session, usage, emit, popen.call_args.args[0]

    def run_result(self, result):
        text, session, usage, emit, _ = self.run_events([{"event": "result", "result": result}])
        emit.assert_called_once_with("message", text)
        return text, session, usage

    def test_complete_response(self):
        text, session, usage = self.run_result({
            "status": "SUCCESS", "response": "保存期间仅提交一次。", "conversation_id": "conversation-42",
            "usage": {"input_tokens": 100, "output_tokens": 10, "cache_read_tokens": 40},
        })
        self.assertEqual((text, session), ("保存期间仅提交一次。", "conversation-42"))
        self.assertEqual((usage["input"], usage["output"], usage["cached"]), (100, 10, 40))

    def test_command_flags_include_sandbox_and_skip_permissions(self):
        _, _, _, _, cmd = self.run_events(
            [{"event": "result", "result": {"status": "SUCCESS", "response": "ok"}}],
            permission="workspace_write",
        )
        self.assertIn("--sandbox", cmd)
        self.assertIn("--dangerously-skip-permissions", cmd)
        self.assertIn("accept-edits", cmd)

    def test_step_update_tool_lifecycle_and_agent_messages(self):
        events = [
            {"event": "init", "conversation_id": "conv-1"},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 0, "state": "DONE", "step_type": "user_input"}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 1, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "先检查"}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 1, "state": "DONE", "step_type": "agent_response", "text_delta": "仓库。"}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 2, "state": "ACTIVE", "step_type": "tool", "tool_name": "read_file", "tool_info": {"name": "read_file", "parameters": {"Path": "/repo/a.py"}}}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 2, "state": "ACTIVE", "step_type": "tool", "tool_name": "read_file", "tool_info": {"name": "read_file", "parameters": {"Path": "/repo/a.py"}}}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 2, "state": "DONE", "step_type": "tool", "tool_name": "read_file", "tool_info": {"name": "read_file", "parameters": {"Path": "/repo/a.py"}, "output": "10 lines"}}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 3, "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command", "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git status"}}}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 3, "state": "ERROR", "step_type": "tool", "tool_name": "run_command", "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git status"}, "error": {"type": "TOOL_ERROR", "message": "exit 1"}}}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 4, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "已完成"}},
            {"event": "step_update", "step_update": {"conversation_id": "conv-1", "step_index": 4, "state": "DONE", "step_type": "agent_response", "text_delta": "\n"}},
            {"event": "result", "result": {"conversation_id": "conv-1", "status": "SUCCESS", "response": "已完成\n", "usage": {"input_tokens": 50, "output_tokens": 5, "cache_read_tokens": 10}}},
        ]
        text, session, _, emit, _ = self.run_events(events)
        self.assertEqual((text, session), ("已完成\n", "conv-1"))
        self.assertEqual(
            [(c.args, c.kwargs) for c in emit.call_args_list],
            [
                (("message", "先检查仓库。"), {}),
                (("tool_start", "/repo/a.py"), {"call_id": "step-2", "tool_name": "read_file"}),
                (("tool", "10 lines"), {"call_id": "step-2", "tool_name": "read_file"}),
                (("tool_start", "git status"), {"call_id": "step-3", "tool_name": "run_command"}),
                (("tool", "[ERROR] exit 1"), {"call_id": "step-3", "tool_name": "run_command"}),
                (("message", "已完成\n"), {}),
            ],
        )

    def test_step_update_tool_done_without_active_and_dict_params(self):
        events = [
            {"event": "step_update", "step_update": {"step_index": 1, "state": "DONE", "step_type": "tool", "tool_name": "grep_search", "tool_info": {"parameters": {"Query": "foo"}, "output": ""}}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "ok"}},
        ]
        _, _, _, emit, _ = self.run_events(events)
        self.assertEqual(
            [(c.args, c.kwargs) for c in emit.call_args_list],
            [
                (("tool", '{"Query": "foo"}'), {"call_id": "step-1", "tool_name": "grep_search"}),
                (("message", "ok"), {}),
            ],
        )

    def test_denied_actions_with_blank_response_surfaces_cause(self):
        events = [
            {"event": "step_update", "step_update": {"step_index": 1, "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command", "tool_info": {"parameters": {"CommandLine": "git status"}}}},
            {"event": "step_update", "step_update": {"step_index": 1, "state": "ERROR", "step_type": "tool", "tool_name": "run_command", "tool_info": {"parameters": {"CommandLine": "git status"}, "error": {"type": "TOOL_ERROR", "message": "permission check failed"}}}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "", "denied_actions": [{"action": "command", "display_name": "Bash"}]}},
        ]
        with self.assertRaisesRegex(ValueError, "权限被拒（Bash）.*permission check failed"):
            self.run_events(events)

    def test_failed_result_even_with_zero_exit_code(self):
        with self.assertRaisesRegex(ValueError, "model unavailable"):
            self.run_result({"status": "ERROR", "error": "model unavailable", "response": "partial"})

    def test_blank_response_is_not_a_handoff(self):
        with self.assertRaisesRegex(ValueError, "缺少回复正文"):
            self.run_result({"status": "SUCCESS", "response": " "})

    def test_dsh_patch_includes_provider_with_model(self):
        for configured, expected in [
            ("deepseek-flash", {"provider": "deepseek-official", "model": "deepseek-flash"}),
            ("custom-provider/custom-model", {"provider": "custom-provider", "model": "custom-model"}),
        ]:
            captured = {}
            process = Mock(stdin=io.StringIO(), stdout=[json.dumps({"type": "final", "text": "ok"})])
            process.wait.return_value = process.poll.return_value = 0

            def fake_popen(cmd, **kwargs):
                patch_path = cmd[cmd.index("--patch") + 1]
                with open(patch_path, encoding="utf-8") as fh:
                    captured["patches"] = json.load(fh)
                return process

            agent = {"harness": "dsh", "model": configured, "permission": "workspace_write"}
            with patch.object(harness, "executable", return_value="dsh"), patch.object(harness.subprocess, "Popen", side_effect=fake_popen):
                text, _, _ = harness.run(agent, ".", "ping", None, 1, threading.Event(), Mock())
            self.assertEqual(text, "ok")
            entry = next(p for p in captured["patches"] if p["id"] == "agent-default-model")
            self.assertEqual(entry["config"], expected)
