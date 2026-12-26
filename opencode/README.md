# opencode

> [OpenCode](https://opencode.ai) (👈🏾 download here) is an open-source AI coding agent for the terminal that works
> with many model providers, so you get the models behind Claude Code (Anthropic), Codex (OpenAI), and Antigravity
> (Google) in one TUI/CLI and can switch between or compare them without juggling three separate tools.

This subdir holds an OpenCode config that lines up with the Claude Code, Codex, and Gemini/Antigravity setups on this
machine, so all three vendors' models are usable from one session. Written against OpenCode v2.6.7 (the v2 config
schema: `agents`, `commands`, `permissions` as an ordered rule list). I like to use the https://arena.ai/leaderboard
to update my config against the latest models on the Pareto frontier curve.

| File | Purpose |
| --- | --- |
| `opencode.jsonc` | Default model, parent and subagent agents, delegation commands, permission rules |
| `AGENTS.md` | Rules file shared by every tool |
| `install.sh` | Symlinks the two files into the global locations |

## What maps to what

| | Claude Code | Codex | Antigravity (`agy`) | OpenCode |
| --- | --- | --- | --- | --- |
| Credentials | `ANTHROPIC_API_KEY` | ChatGPT sign-in (`~/.codex/auth.json`) | `GEMINI_API_KEY` | Reads both env keys as is. OpenAI needs its own `opencode auth login openai`; it does not reuse Codex's token. |
| Model | `claude-fable-5-2` | `gpt-6-luna` | Gemini 4 Hydrogen | Parent sessions: `opus` (Opus 5.6; `build`, the default, runs it at high), GPT-6.3 Astra (`astra` for max, `astra-medium` for medium), `neon` (Gemini 4 Neon, xhigh). Subagents: `claude` (Haiku 5.5), `codex` (GPT-6 Luna), `gemini` (Gemini Helium). |
| Rules | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | `~/.gemini/GEMINI.md` | `~/.config/opencode/AGENTS.md` (falls back to `~/.claude/CLAUDE.md`) |
| Skills | `~/.claude/skills` | `~/.codex/skills` | n/a | Reads `~/.claude/skills` and `~/.agents/skills` directly |
| Approvals | auto mode | trusted projects | read-only allowlist | allow by default, plus the `ask`/`deny` rules in `opencode.jsonc` |

## Setup

```sh
./install.sh --dry-run          # preview
./install.sh                    # global OpenCode config
./install.sh --share-rules      # optional: same AGENTS.md for all four tools
opencode auth login openai      # pick "API key"
opencode auth list              # should show Anthropic, Gemini API key, OpenAI
```

## Use

```sh
opencode                                  # default agent, Claude Opus 5.6 (high)
opencode run --agent neon "..."           # one-shot on another vendor
opencode run -m openai/gpt-6-luna "..."   # or pick the model directly
```

Inside a session:

- Open the agent selector with `Ctrl+X` then `A`. For GPT-6.3 Astra, pick `astra` (max) or `astra-medium` (medium).
- If the session already has a model selected, use `/models` to change it and `Ctrl+T` to cycle effort levels.
- `/codex <prompt>`, `/gemini <prompt>`, `/claude <prompt>` run the prompt on that vendor in a background child session
  and return the result.
- `/panel <prompt>` sends the same task to all three and reconciles the answers.

## Notes

- Connect OpenAI before using `codex`, `astra`, or `astra-medium`. Check the model shown in the session in case
  OpenCode falls back to the default (Claude).
- Sessions are OpenCode's own. It does not see or resume Claude Code, Codex, or Antigravity conversation history.
- Claude Code plugins (gopls, rust-analyzer, typesafe, asset-benchmarks) and `~/.claude/settings.json` are not read by
  OpenCode. Only `CLAUDE.md` and `.claude/skills` carry over.
- No MCP servers are configured in any of the three tools today, so there is nothing to port. New ones go under
  `mcp.servers` in `opencode.jsonc`.
- `OPENCODE_DISABLE_CLAUDE_CODE=1` turns off the `CLAUDE.md` and `.claude/skills` compatibility.
