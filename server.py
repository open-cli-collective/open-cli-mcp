#!/usr/bin/env python3
"""
Open CLI MCP Server

Exposes CLI tools from the open-cli-collective as MCP tools for Claude Code.
Provides both convenience wrappers for common operations and generic access
to full CLI functionality.
"""

import json
import logging
import shlex
import subprocess
from typing import Optional

from mcp.server.fastmcp import FastMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

mcp = FastMCP("open-cli-mcp")

# CLI configuration - only open-cli-collective tools
# All tools installed via: brew install --cask open-cli-collective/tap/<name>
CLI_CONFIG = {
    "jtk": {
        "path": "jtk",
        "version_cmd": ["--version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/jtk",
    },
    "slck": {
        "path": "slck",
        "version_cmd": ["--version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/slck",
    },
    "cfl": {
        "path": "cfl",
        "version_cmd": ["--version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/cfl",
    },
    "nrq": {
        "path": "nrq",
        "version_cmd": ["--version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/nrq",
    },
    "gro": {
        "path": "gro",
        "version_cmd": ["--version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/gro",
    },
    # The cask is granola-cli because Homebrew's own "granola" cask is the
    # Granola desktop app. The passthrough admits only the read-only commands
    # in allowed_verbs: it refuses login (a browser sign-in this stdio server
    # cannot complete), config clear (removes the stored session), and tools
    # call, whose read-only check lives in the granola binary rather than here.
    "granola": {
        "path": "granola",
        "version_cmd": ["version"],
        "source": "cask",
        "cask": "open-cli-collective/tap/granola-cli",
        # meetings query waits on Granola's server to search and write an
        # answer; the CLI's own --timeout defaults to 3m.
        "timeout": 240,
        "allowed_verbs": {
            "meetings",
            "meeting",
            "m",
            "folders",
            "folder",
            "account",
            "tools list",
            "tools get",
            "config show",
            "version",
            "--help",
            "-h",
        },
    },
}


def verb_allowed(argv: list[str], allowed: set[str]) -> bool:
    """Whether a passthrough invocation is on the allowlist.

    An entry may be one token ("folders") or two ("config show"), which admits
    a group for one subcommand while its siblings (config clear) are refused.
    A two-token entry matches only when both tokens are present; a one-token
    verb entry matches the first token, admitting the group and everything
    under it.

    A flag entry ("--help", "-h") matches only a bare, single-token invocation;
    otherwise a leading flag would admit the whole argv and let a refused
    subcommand ride behind it ("-h login").
    """
    if not argv:
        return False
    first = argv[0]
    if first in allowed:
        if first.startswith("-"):
            return len(argv) == 1
        return True
    return len(argv) >= 2 and " ".join(argv[:2]) in allowed


def run_cli(cmd: list[str], timeout: int = 60) -> dict:
    """Run a CLI command and return structured output."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        output = result.stdout.strip()
        stderr = result.stderr.strip()

        # Try to parse as JSON
        try:
            data = json.loads(output) if output else None
        except json.JSONDecodeError:
            data = None

        return {
            "success": result.returncode == 0,
            "exit_code": result.returncode,
            "data": data,
            "output": output if not data else None,
            "stderr": stderr if stderr else None,
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": f"Command timed out after {timeout}s"}
    except FileNotFoundError as e:
        return {"success": False, "error": f"CLI not found: {e}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# =============================================================================
# GENERIC CLI ACCESS - Full functionality for any CLI
# =============================================================================


@mcp.tool()
def cli_help(cli: str, subcommand: Optional[str] = None) -> str:
    """
    Get help documentation for a CLI or its subcommands.
    Use this to discover available commands and options.

    cli: CLI name (jtk, slck, cfl, nrq, gro, granola)
    subcommand: Optional subcommand path (e.g., "issues create" or "page list")

    Examples:
    - cli_help("jtk") - Get top-level help
    - cli_help("jtk", "issues") - Get issues subcommands
    - cli_help("cfl", "page list") - Get specific command help
    - cli_help("gro", "mail") - Get Gmail subcommands
    - cli_help("granola", "meetings list") - Get Granola meeting-list flags
    """
    if cli not in CLI_CONFIG:
        return json.dumps(
            {"error": f"Unknown CLI: {cli}. Available: {list(CLI_CONFIG.keys())}"}
        )

    config = CLI_CONFIG[cli]
    cmd = [config["path"]]

    if subcommand:
        cmd.extend(subcommand.split())

    cmd.append("--help")
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def jira_cli(args: str) -> str:
    """
    Run any jtk (Jira) command. Full access to Jira functionality.

    args: Space-separated arguments (e.g., "issues get PROJ-1234")

    Common commands:
    - issues get <key>
    - issues create --project <key> --summary "Title" --type Task
    - issues search --jql "project = <key> AND status = 'In Progress'"
    - sprints list --board <id>
    - sprints issues <sprint-id>
    - transitions do <key> "In Progress"
    - comments add <key> --body "Comment text"
    - me (show current user)

    Use cli_help("jtk") to discover all available commands.
    """
    config = CLI_CONFIG["jtk"]
    cmd = [config["path"]] + shlex.split(args)
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def slack_cli(args: str) -> str:
    """
    Run any slck (Slack) command. Full access to Slack functionality.

    args: Space-separated arguments (e.g., "--profile work messages history general --limit 50")

    Every command that touches an account needs --profile <name>; slck has no
    default. "profiles list" prints the names and needs no profile.

    Common commands:
    - profiles list
    - --profile <name> channels list [--limit N]
    - --profile <name> channels get <name-or-id>
    - --profile <name> messages history <channel> --limit N
    - --profile <name> messages send <channel> "Message"
    - --profile <name> search messages "query" [--count N]
    - --profile <name> users list
    - --profile <name> users get <user-id>
    - --profile <name> workspace info

    Use cli_help("slck") to discover all available commands.
    """
    config = CLI_CONFIG["slck"]
    cmd = [config["path"]] + shlex.split(args)
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def confluence_cli(args: str) -> str:
    """
    Run any cfl (Confluence) command. Full access to Confluence functionality.

    args: Space-separated arguments (e.g., "page view <page-id>")

    Common commands:
    - search "query" [--limit N]
    - page view <page-id>
    - page list --space <key>
    - page create --space <key> --title "Title" --file content.md
    - space list
    - space view <key>
    - attachment list --page <id>

    Use cli_help("cfl") to discover all available commands.
    """
    config = CLI_CONFIG["cfl"]
    cmd = [config["path"]] + shlex.split(args)
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def newrelic_cli(args: str) -> str:
    """
    Run any nrq (New Relic) command. Full access to New Relic functionality.

    args: Space-separated arguments (e.g., "logs query --nrql 'SELECT * FROM Log'")

    Common commands:
    - nrql "SELECT count(*) FROM Transaction SINCE 1 hour ago"
    - nrql --link "SELECT count(*) FROM Transaction SINCE 1 hour ago"
    - logs link 'entity.name:"my-service" level:"ERROR"' --since "30 minutes ago"
    - entities search "name LIKE 'prod%'" --link --since "1 hour ago"
    - apps list
    - apps get <id>
    - nerdgraph query "GraphQL query"
    - deployments list <app-id> --since "7 days ago"
    - dashboards list
    - alerts policies list

    Use cli_help("nrq") to discover all available commands.
    """
    config = CLI_CONFIG["nrq"]
    cmd = [config["path"]] + shlex.split(args)
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def google_cli(args: str) -> str:
    """
    Run any gro (google-readonly) command. Read-only access to Google services.

    args: Space-separated arguments (e.g., "--profile work calendar today")

    Every command that touches an account needs --profile <name>; gro has no
    default. "profiles list" prints the names and needs no profile.

    Gmail commands:
    - --profile <name> mail search "from:someone@example.com"
    - --profile <name> mail read <message-id>
    - --profile <name> mail thread <message-id>
    - --profile <name> mail labels

    Calendar commands:
    - --profile <name> calendar list
    - --profile <name> calendar events --calendar <id>
    - --profile <name> calendar today
    - --profile <name> calendar week

    Contacts commands:
    - --profile <name> contacts list
    - --profile <name> contacts search "name"
    - --profile <name> contacts get <id>
    - --profile <name> contacts groups

    Drive commands:
    - --profile <name> drive list [--folder <id>]
    - --profile <name> drive search "query"
    - --profile <name> drive get <file-id>
    - --profile <name> drive download <file-id> --output <path>
    - --profile <name> drive tree [--folder <id>]

    Use cli_help("gro") to discover all available commands.
    """
    config = CLI_CONFIG["gro"]
    cmd = [config["path"]] + shlex.split(args)
    result = run_cli(cmd)
    return json.dumps(result, indent=2)


@mcp.tool()
def granola(args: str) -> str:
    """
    Run read-only granola commands. granola reads your Granola meeting notes,
    transcripts, and folders through Granola's hosted MCP server and prints the
    server's text output as written (--json prints the raw tool result).

    args: Shell-style arguments; quote multiword values (e.g., 'meetings query "what did we decide about the rollout?"').

    Common commands:
    - meetings list [--time-range this_week|last_week|last_30_days] [--mine]
      [--folder <id>] [--json] : meetings with IDs, titles, dates,
      participants (default range last_30_days)
    - meetings get <meeting-id>... : AI summary, private notes, attendees
      (up to 10 IDs per call)
    - meetings transcript <meeting-id> : verbatim transcript (paid plans)
    - meetings query "<question>" [--meeting <id>] : natural-language search;
      Granola's server answers with citation links. This is the only search
      the server offers (no keyword or date-range search).
    - folders list : folder IDs and note counts (paid plans)
    - account get : signed-in account, workspace, note-access scopes
    - tools list / tools get <name> : the server's raw MCP tools and their
      input schemas (tools call is refused here; the first-class commands
      above wrap each read tool)

    Notes:
    - Auth: `granola login` is a one-time browser sign-in; the session lives
      in the OS keychain and refreshes silently. Login is refused here; run it
      in a terminal. `config show` reports whether a session is stored.
    - Plan limits come from Granola: the free plan returns only the last 30
      days, and transcripts and folders exit 5 with the server's refusal.
    Use cli_help("granola") to discover all available commands.
    """
    config = CLI_CONFIG["granola"]
    try:
        argv = shlex.split(args)
    except ValueError as e:
        return json.dumps(
            {"success": False, "error": f"Could not parse args ({e}); check quoting: {args}"},
            indent=2,
        )
    allowed = config["allowed_verbs"]
    if not verb_allowed(argv, allowed):
        return json.dumps(
            {
                "success": False,
                "error": f"'granola {' '.join(argv) or '(no command)'}' is not available through this "
                f"passthrough; allowed: {', '.join(sorted(allowed))}. "
                "Sign-in and destructive commands run in a terminal.",
            },
            indent=2,
        )
    result = run_cli([config["path"]] + argv, timeout=config["timeout"])
    return json.dumps(result, indent=2)


# =============================================================================
# CONVENIENCE WRAPPERS - Common operations with better ergonomics
# =============================================================================


def _run_argv(cli: str, argv: list[str]) -> str:
    """Run a CLI with an argument list built by a wrapper, so values are never re-parsed.

    A wrapper for a CLI that takes --profile puts free text after "--". The last
    --profile wins, so a query of "--profile=other" would otherwise switch accounts.
    """
    result = run_cli([CLI_CONFIG[cli]["path"]] + argv)
    return json.dumps(result, indent=2)


@mcp.tool()
def jira_get_issue(issue_key: str) -> str:
    """Get a Jira issue by key (e.g., PROJ-1234)."""
    return _run_argv("jtk", ["issues", "get", issue_key])


@mcp.tool()
def slack_search_messages(query: str, profile: str, count: int = 20) -> str:
    """
    Search Slack messages.

    profile: The slck profile (account) to search; there is no default.
             slack_cli("profiles list") prints the names.
    """
    return _run_argv("slck", ["--profile", profile, "search", "messages", "--count", str(count), "--", query])


@mcp.tool()
def confluence_search(query: str, limit: int = 25) -> str:
    """Search Confluence pages."""
    return _run_argv("cfl", ["search", query, "--limit", str(limit)])


@mcp.tool()
def gmail_search(query: str, profile: str, limit: int = 20) -> str:
    """
    Search Gmail messages.

    profile: The gro profile (account) to read; there is no default.
             google_cli("profiles list") prints the names.
    """
    return _run_argv("gro", ["--profile", profile, "mail", "search", "--max", str(limit), "--", query])


@mcp.tool()
def calendar_today(profile: str) -> str:
    """
    Get today's calendar events.

    profile: The gro profile (account) to read; there is no default.
             google_cli("profiles list") prints the names.
    """
    return _run_argv("gro", ["--profile", profile, "calendar", "today"])


@mcp.tool()
def drive_search(query: str, profile: str, limit: int = 20) -> str:
    """
    Search Google Drive files.

    profile: The gro profile (account) to read; there is no default.
             google_cli("profiles list") prints the names.
    """
    return _run_argv("gro", ["--profile", profile, "drive", "search", "--max", str(limit), "--", query])


# =============================================================================
# TOOL MANAGEMENT - Updates and status
# =============================================================================


def get_brew_path() -> str:
    """Get the brew binary path based on platform."""
    import platform

    if platform.machine() == "arm64":
        return "/opt/homebrew/bin/brew"
    return "/usr/local/bin/brew"


@mcp.tool()
def list_tools_status() -> str:
    """
    List all available CLI tools, their versions, and update status.
    Shows which CLIs are installed and whether updates are available.
    """
    status = {}
    brew = get_brew_path()

    for name, config in CLI_CONFIG.items():
        tool_status = {"source": config["source"], "cask": config["cask"]}

        # Check if installed and get version
        try:
            cmd = [config["path"]] + config["version_cmd"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            version_output = result.stdout.strip() or result.stderr.strip()
            tool_status["installed"] = True
            tool_status["version"] = version_output.split("\n")[0]
        except Exception as e:
            tool_status["installed"] = False
            tool_status["error"] = str(e)
            status[name] = tool_status
            continue

        # Check for updates via brew
        try:
            cask_name = config["cask"].split("/")[-1]
            brew_result = subprocess.run(
                [brew, "outdated", "--cask", "--greedy"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if brew_result.returncode == 0:
                tool_status["update_available"] = cask_name in brew_result.stdout
        except Exception:
            pass

        status[name] = tool_status

    return json.dumps(status, indent=2)


@mcp.tool()
def check_for_updates() -> str:
    """
    Check if any CLI tools have updates available.
    Returns a summary of tools that can be updated.
    """
    updates_available = []
    brew = get_brew_path()

    try:
        brew_result = subprocess.run(
            [brew, "outdated", "--cask", "--greedy"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if brew_result.returncode == 0:
            outdated_lines = brew_result.stdout.strip().split("\n")
            for name, config in CLI_CONFIG.items():
                cask_name = config["cask"].split("/")[-1]
                for line in outdated_lines:
                    if cask_name in line:
                        parts = line.split()
                        updates_available.append(
                            {
                                "cli": name,
                                "cask": cask_name,
                                "current": parts[1] if len(parts) > 1 else "unknown",
                                "latest": parts[-1] if len(parts) > 2 else "unknown",
                                "source": "cask",
                            }
                        )
                        break
    except Exception as e:
        logger.warning(f"Failed to check cask updates: {e}")

    return json.dumps(
        {
            "updates_available": len(updates_available) > 0,
            "tools": updates_available,
            "message": (
                f"{len(updates_available)} tool(s) have updates available"
                if updates_available
                else "All tools are up to date"
            ),
        },
        indent=2,
    )


@mcp.tool()
def update_tools(tools: Optional[list[str]] = None) -> str:
    """
    Update CLI tools to their latest versions.

    tools: Optional list of specific tools to update. If not provided, updates all tools with available updates.
           Valid names: jtk, slck, cfl, nrq, gro, granola

    All tools are updated via Homebrew casks from open-cli-collective/tap.
    """
    results = []
    brew = get_brew_path()

    # Determine which tools to update
    if tools:
        tools_to_update = [t for t in tools if t in CLI_CONFIG]
    else:
        # Check what has updates
        check_result = json.loads(check_for_updates())
        tools_to_update = [t["cli"] for t in check_result.get("tools", [])]

    if not tools_to_update:
        return json.dumps({"message": "No tools to update", "results": []})

    # All tools are cask-based
    casks = [CLI_CONFIG[t]["cask"] for t in tools_to_update]
    try:
        upgrade_result = subprocess.run(
            [brew, "upgrade", "--cask"] + casks,
            capture_output=True,
            text=True,
            timeout=300,
        )
        results.append(
            {
                "tools": tools_to_update,
                "source": "homebrew cask",
                "success": upgrade_result.returncode == 0,
                "output": (
                    upgrade_result.stdout
                    if upgrade_result.returncode == 0
                    else upgrade_result.stderr
                ),
            }
        )
    except Exception as e:
        results.append(
            {
                "tools": tools_to_update,
                "source": "homebrew cask",
                "success": False,
                "error": str(e),
            }
        )

    return json.dumps(
        {
            "updated": tools_to_update,
            "results": results,
        },
        indent=2,
    )


@mcp.tool()
def install_missing_tools() -> str:
    """
    Install any CLI tools that are missing.
    All tools are installed via Homebrew casks from open-cli-collective/tap.
    """
    results = []
    missing = []
    brew = get_brew_path()

    # Check what's missing
    for name, config in CLI_CONFIG.items():
        try:
            subprocess.run(
                [config["path"]] + config["version_cmd"],
                capture_output=True,
                timeout=5,
            )
        except FileNotFoundError:
            missing.append(name)

    if not missing:
        return json.dumps({"message": "All tools are installed", "missing": []})

    # Ensure tap is added
    subprocess.run(
        [brew, "tap", "open-cli-collective/tap"], capture_output=True, timeout=60
    )

    casks = [CLI_CONFIG[t]["cask"] for t in missing]
    try:
        install_result = subprocess.run(
            [brew, "install", "--cask"] + casks,
            capture_output=True,
            text=True,
            timeout=300,
        )
        results.append(
            {
                "tools": missing,
                "source": "homebrew cask",
                "success": install_result.returncode == 0,
                "output": (
                    install_result.stdout[:500]
                    if install_result.returncode == 0
                    else install_result.stderr[:500]
                ),
            }
        )
    except Exception as e:
        results.append(
            {
                "tools": missing,
                "source": "homebrew cask",
                "success": False,
                "error": str(e),
            }
        )

    return json.dumps(
        {
            "missing_tools": missing,
            "results": results,
        },
        indent=2,
    )


if __name__ == "__main__":
    logger.info("Starting Open CLI MCP Server...")
    mcp.run(transport="stdio")
