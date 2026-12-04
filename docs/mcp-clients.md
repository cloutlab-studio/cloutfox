# MCP clients

Where each client keeps its MCP configuration and how CloutFox connects it. Checked on 03.12.2026 against the documentation links below. Client formats change: re-check this table when a release adds or updates a client.

| Client | File or command | Transport key | Connect |
| --- | --- | --- | --- |
| Claude Code | `claude mcp add --scope user ...` | `--transport http` | Command |
| Codex | `~/.codex/config.toml` | `[mcp_servers.cloutfox]`, `url`, `http_headers` | File |
| Gemini CLI | `~/.gemini/settings.json` | `mcpServers`, `httpUrl`, `headers` | File |
| OpenCode | `~/.config/opencode/opencode.json` | `mcp.servers`, `type: remote`, `oauth: false` | `opencode mcp add` |
| Cursor | `~/.cursor/mcp.json` | `mcpServers`, `url`, `headers` | File |
| VS Code and Copilot | `~/.copilot/mcp-config.json` | `mcpServers`, `type: http`, `tools` | File |
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json`, `~/Library/Application Support/Claude/claude_desktop_config.json`, `~/.config/Claude/claude_desktop_config.json` | `mcpServers`, stdio via `cloutfox_mcp.py` | File |
| Cline | `~/.cline/data/settings/cline_mcp_settings.json` | `mcpServers`, `type: streamableHttp` | File |
| Roo Code | `.roo/mcp.json` or the global `mcp_settings.json` | `mcpServers`, `type: streamable-http` | Manual |
| Kilo Code | `~/.config/kilo/kilo.jsonc` | `mcp`, `type: remote`, `oauth: false` | `kilo mcp add` |
| Kiro | `~/.kiro/settings/mcp.json` | `mcpServers`, `url`, `headers` | File |
| Zed | `~/.config/zed/settings.json` | `context_servers`, `url`, `headers` | Manual |
| Windsurf and Devin | `~/.config/devin/mcp_config.json`; old `~/.codeium/windsurf/mcp_config.json` with `serverUrl` | `mcpServers`, `url`, `headers` | File |
| Qwen Code | `~/.qwen/settings.json` | `mcpServers`, `httpUrl`, `headers` | File |
| Amp | `~/.config/amp/settings.json` | `amp.mcpServers`, `url`, `headers` | File |
| LM Studio | in-app `mcp.json` | `mcpServers`, `url`, `headers` | Manual |

Documentation:

- Claude Code: https://code.claude.com/docs/en/mcp
- Codex: https://developers.openai.com/codex/mcp/
- Gemini CLI: https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md
- OpenCode: https://opencode.ai/docs/mcp-servers/
- Cursor: https://cursor.com/docs/context/mcp
- VS Code and Copilot: https://code.visualstudio.com/docs/agents/reference/mcp-configuration
- Copilot CLI: https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers
- Claude Desktop: https://modelcontextprotocol.io/docs/develop/connect-local-servers
- Cline: https://docs.cline.bot/mcp/connecting-to-a-remote-server
- Roo Code: https://docs.roocode.com/features/mcp/using-mcp-in-roo
- Kilo Code: https://kilo.ai/docs/automate/mcp/using-in-kilo-code
- Kiro: https://kiro.dev/docs/mcp/configuration/
- Zed: https://zed.dev/docs/ai/mcp
- Devin Desktop: https://docs.devin.ai/desktop/devin-local/overview
- Qwen Code: https://qwenlm.github.io/qwen-code-docs/en/users/features/mcp/
- Amp: https://ampcode.com/docs/customize/mcp
- LM Studio: https://lmstudio.ai/docs/app/mcp

Connect writes only these paths, under the user's home folder. Roo Code, Zed and LM Studio keep their MCP settings in the app or in JSONC files with comments, so they stay copy-only.
