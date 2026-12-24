# AGENTS.md

Baseline instructions for LLM coding agents from any vendor, in every repository on this machine. It holds only the
rules that are true everywhere. `install.sh --share-rules` links this file into each tool's global location.


## Precedence

- A repository's own `AGENTS.md` is the source of truth for that repository and wins over this file. Per-directory
  `AGENTS.md` files add to or override it for their subtree (closest file wins).
- Vendor files (`CLAUDE.md`, `GEMINI.md`) hold vendor-specific notes only. They point at `AGENTS.md` and do not
  duplicate it.


## Code style and conventions

- **Line length:** wrap at 120 characters in every file agents create or edit, including Markdown, YAML, TOML, shell,
  Dockerfiles, and other config or docs. Exceptions: tables, URLs, and code blocks where wrapping would change meaning
  or break rendering. Where a repository's formatter is configured for a different width, the formatter wins.
- **Formatting and linting:** use the formatter and linter the repository already configures. Do not hand-format and
  do not add other formatters or linters.
- **Generated code:** never hand-edit generated files (protobuf stubs, lockfiles, workspace-hack crates). Run the
  generator instead.


## CLI commands

- Use `python` for every Python command, not `python3`. `python` is already linked to Python 3 through pyenv.


## Secrets

- Never commit `.env` files, credentials, or keys, and never hardcode them. Read them from the environment or the
  secret store the repository names.
