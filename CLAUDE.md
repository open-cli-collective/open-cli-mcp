# Open CLI MCP Server

This is an MCP server that exposes open-cli-collective CLI tools to Claude Code.

## Architecture

- `server.py` - FastMCP-based server exposing CLI tools as MCP tools
- All CLIs are installed via Homebrew casks from `open-cli-collective/tap`

## Included CLIs

| Binary | Cask | Description |
|--------|------|-------------|
| `jtk` | jtk | Jira Cloud management |
| `slck` | slack-chat-cli | Slack workspace interaction |
| `cfl` | cfl | Confluence CLI |
| `newrelic-cli` | newrelic-cli | New Relic observability |
| `gro` | google-readonly | Read-only Google services (Gmail, Calendar, Contacts, Drive) |
| `granola` | granola-cli | Read-only Granola meeting notes; passthrough limited to `allowed_verbs` |

## Making Changes

When adding new tools:
1. Add to `CLI_CONFIG` dict with path, version_cmd, source, and cask
2. Create a dedicated tool function (e.g., `@mcp.tool() def new_cli(args: str)`)
3. Optionally add convenience wrappers for common operations
4. Update README with the new tool

When a CLI requires `--profile`, give each of its wrappers a required `profile` argument. Do not add a default or a server setting that picks one: those CLIs have no default so that a call cannot act on the wrong account. Put free text such as a query after `--`: the last `--profile` wins, so a query of `--profile=other` would otherwise switch accounts.

## Testing

Run the server directly to test:
```bash
python3 server.py
```

The server uses stdio transport and will wait for MCP protocol messages.
