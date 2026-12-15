import asyncio
import json
from unittest.mock import patch

import pytest
from mcp.server.fastmcp.exceptions import ToolError

MOCK_RESULT = {
    "success": True,
    "exit_code": 0,
    "data": None,
    "output": "",
    "stderr": None,
}


def _get_cmd(mock_run):
    """Extract the command list passed to run_cli."""
    return mock_run.call_args[0][0]


class TestArgSplitting:
    """Verify quoted arguments are preserved as single tokens, not split on whitespace."""

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_quoted_flag_values(self, mock_run):
        from server import jira_cli

        jira_cli('issues create --project PROJ --summary "Fix login bug"')
        assert _get_cmd(mock_run) == [
            "jtk", "issues", "create", "--project", "PROJ",
            "--summary", "Fix login bug",
        ]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_multiple_quoted_flags(self, mock_run):
        from server import jira_cli

        jira_cli('issues create --project PROJ --summary "Fix bug" --description "Users cannot log in"')
        cmd = _get_cmd(mock_run)
        assert cmd[cmd.index("--summary") + 1] == "Fix bug"
        assert cmd[cmd.index("--description") + 1] == "Users cannot log in"

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_single_word_args(self, mock_run):
        from server import jira_cli

        jira_cli("issues get PROJ-123 --output json")
        assert _get_cmd(mock_run) == [
            "jtk", "issues", "get", "PROJ-123", "--output", "json",
        ]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_single_quoted_values(self, mock_run):
        from server import newrelic_cli

        newrelic_cli("logs query --nrql 'SELECT * FROM Log'")
        cmd = _get_cmd(mock_run)
        assert cmd[cmd.index("--nrql") + 1] == "SELECT * FROM Log"

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_all_cli_functions_use_shlex(self, mock_run):
        """Every generic CLI function must handle quoted args."""
        from server import jira_cli, slack_cli, confluence_cli, newrelic_cli, google_cli

        for fn in [jira_cli, slack_cli, confluence_cli, newrelic_cli, google_cli]:
            mock_run.reset_mock()
            fn('test --flag "value with spaces"')
            cmd = _get_cmd(mock_run)
            assert "value with spaces" in cmd, f"{fn.__name__} broke quoted args"


class TestConvenienceWrappers:
    """Convenience wrappers pass argument lists, so a value is one token whatever it contains."""

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_jira_get_issue(self, mock_run):
        from server import jira_get_issue

        jira_get_issue("PROJ-1234")
        assert _get_cmd(mock_run) == ["jtk", "issues", "get", "PROJ-1234"]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_slack_search(self, mock_run):
        from server import slack_search_messages

        slack_search_messages("multi word query", profile="work", count=5)
        assert _get_cmd(mock_run) == [
            "slck", "--profile", "work", "search", "messages", "--count", "5", "--", "multi word query",
        ]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_confluence_search(self, mock_run):
        from server import confluence_search

        confluence_search("page title here", limit=3)
        assert _get_cmd(mock_run) == ["cfl", "search", "page title here", "--limit", "3"]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_gmail_search(self, mock_run):
        from server import gmail_search

        gmail_search("from:someone@example.com subject:hello", profile="work", limit=7)
        assert _get_cmd(mock_run) == [
            "gro", "--profile", "work", "mail", "search", "--max", "7", "--", "from:someone@example.com subject:hello",
        ]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_calendar_today(self, mock_run):
        from server import calendar_today

        calendar_today(profile="work")
        assert _get_cmd(mock_run) == ["gro", "--profile", "work", "calendar", "today"]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_drive_search(self, mock_run):
        from server import drive_search

        drive_search("quarterly report 2026", profile="work", limit=2)
        assert _get_cmd(mock_run) == [
            "gro", "--profile", "work", "drive", "search", "--max", "2", "--", "quarterly report 2026",
        ]

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_query_with_quotes_stays_one_token(self, mock_run):
        from server import gmail_search

        gmail_search('"exact phrase" newer_than:1d', profile="work")
        assert '"exact phrase" newer_than:1d' in _get_cmd(mock_run)


class TestProfileRequired:
    """slck and gro have no default account, so the wrappers must not supply one."""

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_call_without_profile_runs_nothing(self, mock_run):
        from server import mcp

        for tool, args in (
            ("slack_search_messages", {"query": "q"}),
            ("gmail_search", {"query": "q"}),
            ("calendar_today", {}),
            ("drive_search", {"query": "q"}),
        ):
            with pytest.raises(ToolError, match="profile"):
                asyncio.run(mcp.call_tool(tool, args))
        mock_run.assert_not_called()

    def test_every_tool_requires_a_profile_or_is_exempt(self):
        """A new slck or gro wrapper fails here until it requires a profile."""
        from server import mcp

        exempt = {
            "cli_help", "jira_cli", "slack_cli", "confluence_cli", "newrelic_cli", "google_cli", "granola",
            "jira_get_issue", "confluence_search",
            "list_tools_status", "check_for_updates", "update_tools", "install_missing_tools",
        }
        for tool in asyncio.run(mcp.list_tools()):
            if tool.name not in exempt:
                assert "profile" in tool.inputSchema.get("required", []), tool.name

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_free_text_cannot_replace_the_profile(self, mock_run):
        """Covers every wrapper that takes a profile, including ones added later."""
        from server import mcp

        for tool in asyncio.run(mcp.list_tools()):
            required = tool.inputSchema.get("required", [])
            if "profile" not in required:
                continue
            texts = [
                name for name in required
                if name != "profile" and tool.inputSchema["properties"][name].get("type") == "string"
            ]
            args = {name: "--profile=other" for name in texts}
            asyncio.run(mcp.call_tool(tool.name, {**args, "profile": "work"}))
            cmd = _get_cmd(mock_run)
            assert cmd.count("--profile=other") == len(texts), tool.name
            if texts:
                assert "--profile=other" not in cmd[:cmd.index("--")], tool.name


class TestGranolaPassthrough:
    """granola admits the read-only data commands and refuses sign-in, clearing
    the stored session, and tools call before anything runs."""

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_read_only_commands_run(self, mock_run):
        from server import granola

        for args in (
            "meetings list --time-range this_week --mine",
            "meetings get abc def",
            "meetings transcript abc",
            "m ls",
            "folders list",
            "account get",
            "tools list",
            "tools get list_meetings",
            "config show --json",
            "version",
            "--help",
            "-h",
        ):
            mock_run.reset_mock()
            granola(args)
            assert _get_cmd(mock_run) == ["granola"] + args.split(), args

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_query_keeps_quoted_question_and_long_timeout(self, mock_run):
        from server import granola

        granola('meetings query "what did we decide about the rollout?"')
        assert _get_cmd(mock_run) == [
            "granola", "meetings", "query", "what did we decide about the rollout?",
        ]
        assert mock_run.call_args.kwargs["timeout"] == 240

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_refused_commands_never_run(self, mock_run):
        from server import granola

        for args in (
            "",
            "login",
            "login --no-browser",
            "config clear",
            "config",
            "tools",
            "tools call get_account_info",
            "completion zsh",
            "-v login",
            "--help login",
            "-h config clear",
        ):
            out = json.loads(granola(args))
            assert out["success"] is False, args
            assert "not available through this passthrough" in out["error"], args
        mock_run.assert_not_called()

    @patch("server.run_cli", return_value=MOCK_RESULT)
    def test_unbalanced_quotes_are_an_error(self, mock_run):
        from server import granola

        out = json.loads(granola('meetings query "unterminated'))
        assert out["success"] is False
        assert "check quoting" in out["error"]
        mock_run.assert_not_called()
