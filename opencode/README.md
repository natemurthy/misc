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
| `opencode.jsonc` | Default model, model limits, parent and subagent agents, delegation commands, permission rules |
| `cli.json` | Hides the sidebar. `Shift+Tab` or `Shift+Right` cycles forward through agents; `Shift+Left` cycles backward. The arrow shortcuts replace prompt text selection. |
| `AGENTS.md` | Rules file shared by every tool |
| `install.sh` | Symlinks all three files into the global config directory and skips existing regular files |

## What maps to what

| | Claude Code | Codex | Antigravity (`agy`) | OpenCode |
| --- | --- | --- | --- | --- |
| Credentials | `ANTHROPIC_API_KEY` | ChatGPT sign-in (`~/.codex/auth.json`) | `GEMINI_API_KEY` | Reads both env keys as is. OpenAI needs its own `opencode auth login openai`; it does not reuse Codex's token. |
| Model | `claude-fable-5-2` | `gpt-6-luna` | Gemini 4 Hydrogen | `general` (default) and `build`: GPT-6.3 Astra (medium). `plan` and `explore`: Claude Fable 5.2 (max). |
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
opencode                                  # general, GPT-6.3 Astra (medium)
opencode run --agent neon "..."           # one-shot on another vendor
opencode run -m openai/gpt-6-luna "..."   # or pick the model directly
```

Inside a session:

- `general` can lead a session or run as a subagent. `explore` is a read-only subagent.
- Open the agent selector with `Ctrl+X` then `A`. For GPT-6.3 Astra, pick `astra-max` (max) or `astra` (medium).
- Other parent agents include `opus` (Opus 5.6, high) and `neon` (Gemini 4 Neon, xhigh).
- The vendor subagents are `claude` (Haiku 5.5), `codex` (GPT-6 Luna), and `gemini` (Gemini Helium).
- If the session already has a model selected, use `/models` to change it and `Ctrl+T` to cycle effort levels.
- `/codex <prompt>`, `/gemini <prompt>`, `/claude <prompt>` run the prompt on that vendor in a background child session
  and return the result.
- `/panel <prompt>` sends the same task to all three and reconciles the answers.

## Notes

- Connect OpenAI for `general`, `build`, `codex`, `astra`, and `astra-max`. Check the model shown in the session.
- Sessions are OpenCode's own. It does not see or resume Claude Code, Codex, or Antigravity conversation history.
- Claude Code plugins (gopls, rust-analyzer, typesafe, asset-benchmarks) and `~/.claude/settings.json` are not read by
  OpenCode. Only `CLAUDE.md` and `.claude/skills` carry over.
- No MCP servers are configured in any of the three tools today, so there is nothing to port. New ones go under
  `mcp.servers` in `opencode.jsonc`.
- `OPENCODE_DISABLE_CLAUDE_CODE=1` turns off the `CLAUDE.md` and `.claude/skills` compatibility.

## Appendix: prompt (KV) cache tradeoffs

A provider keeps the model's processed form of your prompt (the KV cache) so the next request can reuse its unchanged
start. *Warm* means that start was found; *cold* means the model processes the whole prompt again. Figures are as of
2026-12-27, at API list prices.

### Size in GB

Anthropic, OpenAI, and Google do not publish cache sizes, so there are no GB figures for the models used here. For
scale only, these are calculated from the published configs of two open-weight models, at 16 bits per value:

| Open-weight model (reference only) | Layers holding the full history | KV heads × head size | Per token | 100k-token prompt |
| --- | --- | --- | --- | --- |
| gpt-oss-120b | 18 of 36 (the rest keep 128 tokens) | 8 × 64 | 36 KiB | 3.7 GB |
| Llama 3.1 70B Instruct | 80 of 80 | 8 × 128 | 320 KiB | 33 GB |

Size is 2 (keys and values) × layers × KV heads × head size × bytes per value × tokens. It grows with the tokens in the
prompt, not with the context window, and architecture alone makes these two differ about 9×. You are billed per token,
not per GB.

### By model

| Model | Agents | Input limit → compacts at | $/MTok in / out | 100k prompt, cold / warm | First token, warm / cold | Tradeoff |
| --- | --- | --- | --- | --- | --- | --- |
| GPT-6.3 Astra | `general`, `astra-medium`, `astra-max`, `codex` | 922k → 784k | $8 / $40 | $1.00 / $0.04 | 1.3 s / 3.2 s | Default. Tolerates 30-minute pauses, but has the dearest warm read. Past 272k, input and cache cost 2× and output 1.5×. |
| GPT-6.1 Terra | `terra` | 500k → 425k | $1 / $5 | $0.125 / $0.005 | no data | An eighth of Astra's price. Past 272k, input and cache cost 2× and output 1.5×. |
| GPT-6 Luna | `luna` | 272k → 231k | $0.10 / $0.50 | $0.0125 / $0.001 | 0.5 s / — | Tied with Haiku as cheapest, and quickest to answer. For small tasks. |
| Claude Fable 5.2 | `fable` | 1M → 850k | $8 / $40 | $1.00 / $0.02 | 1.0 s / 1.4 s | Cold costs 50× warm: cheap to keep going, dear to come back to. |
| Claude Opus 5.6 | `opus`, `claude` | 1M → 850k | $4 / $20 | $0.50 / $0.02 | 1.4 s / 3.5 s | Fable's warm price at half the cold price. |
| Claude Sonnet 5.6 | `sonnet` | 1M → 850k | $2 / $10 | $0.25 / $0.01 | 1.0 s / 1.0 s | Half the price of Opus, warm or cold. |
| Claude Haiku 5.5 | `haiku` | 432k → 367k | $0.10 / $0.50 | $0.0125 / $0.001 | no data | Every rate rises 5× past 100k, long before it compacts. |
| Gemini 4 Carbon | `carbon` | 1M → 891k | $4 / $20 | $0.40 / $0.02 | 6.0 s / — | Rarely compacts. Dearest Gemini here, and slowest to answer. |
| Gemini 4 Neon | `neon`, `gemini` | 1M → 891k | $3 / $15 | $0.30 / $0.015 | 4.2 s / — | Carbon's window for 25% less. |
| Gemini Helium | `helium` | 1M → 891k | $1.50 / $7.50 | $0.15 / $0.0075 | 3.6 s / 7.4 s | Cheapest Gemini here, for long or high-volume work. |

- **Cost:** cold is a cache write on Claude and GPT, and ordinary input on Gemini.
- **Token counts differ:** right after a switch, the same session measured about 1.5× as many tokens on Claude as on
  GPT-6.3 Astra, and about 1.2× as many on Gemini 4 Neon. Scale the 100k figures to match.
- **Latency:** medians from this machine's OpenCode history (prompts over 20k tokens, mixed effort levels), not a
  benchmark. Cold times with fewer than four samples show "—", and Carbon's warm time rests on only three.
- **Limits:** Astra, Fable, Opus, and Sonnet are raised above OpenCode's defaults; see
  [Which limits to raise](#which-limits-to-raise).

### Expiration and isolation

| | Claude | GPT | Gemini |
| --- | --- | --- | --- |
| Lifetime under OpenCode's defaults | 5 minutes, renewed on each hit | At least 30 minutes, renewed on each hit | Best effort, up to 24 hours; no minimum |
| Longer option (`settings.cache.ttl`) | `1h`: writes cost 2× input | `12h`: writes cost 2.5× input | None |
| Cache write | 1.25× input | 1.25× input | No surcharge until January 12, 2027 |
| Cache read | 0.025× (Fable), 0.05× (Opus, Sonnet), 0.1× (Haiku) | 0.05× (Astra, Terra), 0.1× (Luna) | 0.05× |
| Changing effort level | Keeps the cache | Keeps the cache | Discards all of it |
| Cache reads count toward tokens per minute | No | Yes | Yes |
| Cache is private to | Organization and workspace | Organization and region | Project |

- **Gemini changes on January 12, 2027:** writes will cost 1.25× input (Carbon and Neon cold figures rise 25%) and
  entries will last at least 5 minutes. Google says "Gemini 4 models" and does not say whether Helium counts.
- **Effort:** the table shows documented behavior. Locally, only 1 of 3 Astra `medium`/`max` switches made within 30
  minutes read the cache, so do not count on it.
- **Pauses:** `1h` is worth it if you often pause 5 to 60 minutes in a large Claude session. `12h` needs at least two
  pauses over 30 minutes in one session to pay off.
- **Warming:** off by default. It keeps a top-level session's cache alive for 30 minutes after your last request by
  sending a small request every four minutes. It mostly helps Claude, where seven reads cost less than one rewrite.
  `providers.anthropic.settings.cache.warming: true` turns it on for Claude only.

### Sharing context between models

A KV cache comes from one model's weights, so no other model can use it. A switch carries over the conversation, and the
new model processes it from scratch. In this machine's history:

- All 13 switches to a model new to the session read nothing from cache.
- All 5 switches back within the earlier model's cache lifetime read most or all of its earlier history again. Claude
  only looks back 20 content blocks for an earlier entry, so a long stretch on another model can still lose it.

Subagents, including those behind `/claude`, `/codex`, `/gemini`, and `/panel`, run in their own sessions and build
their own caches. A Claude parent that waits more than 5 minutes for one also starts its next turn cold.

### Compaction

OpenCode's compaction defaults apply to every model; `opencode.jsonc` only raises some model limits (below):

- It starts at the input limit minus 15% (at least 16k), keeps about 15k recent tokens, and summarizes the rest with the
  session's model. `Ctrl+X` then `C` compacts by hand.
- The summary request reads the existing cache. The next request writes the new, shorter history. The summary is lossy.
- A larger limit means fewer summaries, but more tokens to re-read each turn and to rewrite after a cache expires.
  Compacting a large session before a long break makes the restart cheaper.
- A cheaper `agents.compaction.model` has to read the whole history cold, which can cancel the saving.
- OpenAI's server-side compaction (`settings.compaction`) leaves a checkpoint only the same model can read. After a
  switch, the session goes back to the full conversation.

### Which limits to raise

`opencode.jsonc` raises four models, under `providers`, so long sessions compact later:

- **Claude Fable 5.2, Opus 5.6, Sonnet 5.6:** 432k to 1M, compacting at 850k instead of 367k, at the same price per
  token.
- **GPT-6.3 Astra:** 272k input to 922k, compacting at 784k instead of 231k. Above 272k input tokens, the whole request
  costs 2× for input and cache and 1.5× for output.

Big sessions are expensive. At 700k tokens, the input for one request costs about $14 cold or $0.56 warm on Astra, and
$3.50 or $0.14 on Opus. Switching such a session to a model with a smaller limit forces a compaction, and if the history
does not fit, OpenCode shortens it first and may leave out the oldest exchanges.

Whether to raise the other models too:

| Model | Compacts at | Raise it? |
| --- | --- | --- |
| Gemini 4 Carbon, Gemini 4 Neon, Gemini Helium | 891k | No room: already at the 1M maximum. |
| GPT-6.1 Terra | 425k | No. It could go to 922k input, but 425k is already later than Claude Code's default, and past 272k costs more. |
| GPT-6 Luna | 231k | Only if long sessions keep compacting. It could go to 922k input; past 272k costs more but is still cheap. |
| Claude Haiku 5.5 | 367k | No: every rate is 5× past 100k. For long sessions, lower it: a `limit.context` of 117000 compacts at about 99k. |

Sources: [Anthropic](https://platform.claude.com/docs/en/build-with-claude/prompt-caching),
[OpenAI](https://developers.openai.com/api/docs/guides/prompt-caching), and
[Gemini](https://ai.google.dev/gemini-api/docs/caching) caching docs; OpenCode
[compaction](https://opencode.ai/docs/compaction), [models](https://opencode.ai/docs/models), and
[warming](https://opencode.ai/docs/warming) docs; model configs for
[gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b/blob/main/config.json) and
[Llama 3.1 70B](https://huggingface.co/unsloth/Meta-Llama-3.1-70B-Instruct/blob/main/config.json); limits and long
prompt prices from [OpenAI's model pages](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and
[Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing).
