# CLI

Installing the package provides one console script, `oh-my-tau`:

```console
oh-my-tau [TAU ARGUMENTS...]
```

## What it does

The script runs Tau with this distribution's bundled extension directory, and
passes every argument through untouched:

```console
oh-my-tau --print "explain this repo"
oh-my-tau --mode json "add tests for cli.py"
oh-my-tau sessions
```

`oh-my-tau --help` prints Tau's own help, because Tau is what runs.

## Bundled extensions

| Command | Extension | What it does |
| --- | --- | --- |
| `/omt` | `omt` | Reports the `oh-my-tau` and Tau versions |
| `/plan` | `plan_mode` | Plans without touching the working tree |
| — | `browser` | Adds the `browser_*` tools, when the optional extra is installed |
| — | `dap` | Adds the `debug_*` tools over a debug adapter |
| `OMT_DAP_ADAPTER_<LANGUAGE>` | Overrides one language's debug adapter command |
| — | `lsp` | Adds the `lsp_hover`, `lsp_definition`, `lsp_references` and `lsp_rename` tools |
| — | `memory` | Adds the `memory_add` and `memory_search` tools |
| — | `anchored_edit` | Adds the `edit_anchored` tool |
| `/approve` | `approval_gate` | Confirms `bash`, `write` and `edit` before they run |
| `/mcp` | `mcp` | Adds a tool per tool of every declared MCP server |
| — | `curated` | Curated providers, theme and distribution guidelines |
| — | `rtk` | Rewrites `bash` commands through `rtk` for token savings |
| — | `web_access` | Adds the `web_search` and `web_fetch` tools |

### mcp

The `mcp` extension gives the agent the tools of an external
[Model Context Protocol](https://modelcontextprotocol.io/) server. Servers are
declared in `<Tau home>/mcp.json` and `<project>/.tau/mcp.json`, the project
file overriding the user file by server name:

```json
{
  "servers": {
    "github": { "command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"] },
    "design": { "url": "https://mcp.example.com/mcp", "headers": { "Authorization": "Bearer ..." } }
  }
}
```

A `command` runs a local server over stdio; a `url` reaches a streamable-HTTP
one. Either way the extension asks the server for its tool list and registers
one agent tool per tool it offers, named `mcp_<server>_<tool>` with the
server's own JSON schema as the tool's parameters. The prefix is what keeps a
server's `bash` tool from replacing the built-in one: Tau merges an extension
tool over a built-in of the same name, so a name without a prefix would be a
silent substitution. Two servers whose names come to the same prefix are
reported in `/mcp` rather than silently dropped.

The servers are connected while the session loads, because that is the only
moment at which a tool can still reach the model: Tau composes its tool list
once, right after the extensions load. A server that does not answer therefore
delays the session by up to `OMT_MCP_TIMEOUT` instead of failing quietly in the
background. The project file is read from the directory Tau was started in,
which is known then; a session running elsewhere is told so in `/mcp`.

A tool call is execute-level, so it goes through the `approval_gate` extension
as the key `mcp:<server>`: approve the server once and every tool it offers is
approved. A server that cannot be reached is reported as a notification and in
`/mcp`, with its command line and what went wrong; a request that is never
answered fails on the timeout instead of hanging, and every server started by
a session is terminated with it. `OMT_MCP=off` turns the extension off for one
run.

### curated

The `curated` extension is the distribution's opinion about day-one defaults.
It ships a provider catalog fragment, a theme and a prompt guideline.

The catalog fragment adds the providers worth having without hunting for a
`base_url`: Ollama, Perplexity, Alibaba DashScope and DeepInfra, in Tau's own
user-catalog format. The extension merges them into `<Tau home>/catalog.toml`
once. A provider the user already defined there, or one Tau already ships, is
never touched, so the fragment cannot override a user's own configuration; from
the first merge on the entries belong to the user's file.

The theme is `oh-my-tau`, shipped in the package and copied into
`<Tau home>/themes`. It is selected in `tui.json` while the user has not chosen
a theme of their own, and left alone once they have.

The prompt guideline tells the model that `oh-my-tau` is a distribution of Tau
rather than a fork, so it describes this project correctly when asked.

Every write is atomic and idempotent, and a read-only Tau home does not fail
the session.

### approval_gate

The `approval_gate` extension stops `bash`, `write` and `edit` on a `tool_call`
hook and asks before they run. Read-only tools are never gated.

An approval is a `tool:subject` key: the command for `bash`, the file path for
`write` and `edit`. A "yes" approves that key for the rest of the process;
`/approve add bash:git status` writes it to `<Tau home>/approvals.json`, where
it survives the session. `/approve` lists the durable entries, and
`/approve remove <key>` and `/approve clear` take them away.

Without an interactive UI the gate fails closed: the call is blocked and the
reason names the key that would allow it. `OMT_APPROVAL_GATE=off` turns the
gate off for a run that is already trusted, such as CI.

### anchored_edit

The `anchored_edit` extension adds `edit_anchored`, which edits a file against
the content the model expects to find. Every `edits[].anchor` must match exactly
one place in the file, ignoring surrounding whitespace; a missing or ambiguous
anchor is an error that quotes the anchor back, and the file is left unchanged.
That makes a stale or reformatted file an error rather than a wrong edit.

The replacement is written verbatim, except that a replacement whose first line
carries no indentation inherits the indentation of the line it replaces. Edits
in one call apply in order, and a failure in any of them leaves the file
untouched.

The built-in `edit` tool stays registered, so both ways to edit a file are
available. Disable `edit` with `set_disabled_tools({"edit"})` from another
extension to make the anchored tool the only one.

### memory

The `memory` extension keeps conclusions across sessions. `memory_add` records
a note, `memory_search` finds one again — a case-insensitive substring search
over the note and its tags, newest first, with an empty query listing the
newest notes.

Notes live in a JSONL file per project under `<Tau home>/memory`, keyed by the
project directory, so the project itself stays clean and a note outlives the
session that wrote it. At session start the newest notes are added to the system
prompt as a `Project memory` section. That section is capped at 4000
characters, and when notes are left out it says how many, so the limit is never
crossed silently.

### lsp

The `lsp` extension reads code the way an editor does. `lsp_hover`,
`lsp_definition`, `lsp_references` and `lsp_rename` ask the language server for
the file's language, so an answer comes from the compiler rather than from a
text search. Positions are 1-based, the way a model counts lines, and are
converted to LSP's 0-based UTF-16 positions by the extension.

A server is discovered per file type — `pyright-langserver` or `pylsp` for
Python, `typescript-language-server` for TypeScript and JavaScript,
`rust-analyzer`, `gopls`, `clangd` — started on first use, kept for the
session, and shut down with it. When none is installed the tool says which
commands it looked for, so a missing server is a next step rather than a hang.
Every request has a timeout, and a server that misses one is stopped instead of
being waited on.

`lsp_rename` applies the server's `WorkspaceEdit` and reports the files it
changed. A server that asks to create, rename or delete files is refused,
because that is a decision for the user rather than a side effect of a tool
call.

### dap

The `dap` extension runs a program under a debug adapter and reports what
actually happened. `debug_launch` starts the adapter for a language, launches a
program and returns the first stop; `debug_breakpoint` adds breakpoints,
`debug_continue` and `debug_step` resume it, `debug_stack` lists the frames of
the stopped thread, `debug_evaluate` evaluates an expression in a frame, and
`debug_terminate` ends the session.

The adapter command comes from a table keyed by language: `python -m debugpy.adapter` for Python, `dlv dap` for Go, and `lldb-dap` for Rust, C and
C++. `OMT_DAP_ADAPTER_<LANGUAGE>` overrides one language for a run, for the
adapters whose path this distribution cannot guess. An unknown language is
refused with the list of known ones.

One adapter runs per session. It is terminated by `debug_terminate`, by the
next launch, or by the session ending, and any tool that finds the adapter
broken or hung stops it before reporting the failure, so an adapter is never
left running behind an error.

### browser

The `browser` extension drives a headless Chromium page. `browser_navigate`
opens a URL and returns the text after scripts have run, `browser_read` returns
the rendered text of the page or of one element, `browser_click` and
`browser_type` operate the page, and `browser_screenshot` returns the screenshot
as image content rather than as a file the model has to open.

Playwright is an optional extra, because it is heavy and most sessions do not
need it:

```console
uv tool install --force 'oh-my-tau[browser]'
playwright install chromium
```

The tools register only when the extra is importable; a session without it is
told how to get them instead of being handed tools that fail. One Chromium page
serves the session and is closed with it.

### plan_mode

The `plan_mode` extension adds `/plan`, which turns the session into a
planning session: the `edit` and `write` tools are hidden through Tau's
disabled-tool set, so the model cannot change the working tree while it works
out what to change. `/plan off` leaves the mode and restores the tools.
`/plan status` reports the current mode. Plan mode is a property of one
session; a second session in the same process starts outside it.

The extension registers a prompt section that explains the mode and says that
plan mode is on exactly when `edit` and `write` are missing from the tool list.
Tau's extension API can add a prompt section but not remove one, so the section
is always present rather than added and dropped with the mode.

### web_access

The `web_access` extension gives the agent two tools. `web_search` queries the
[DuckDuckGo instant answer API](https://duckduckgo.com/), which needs no API
key, and `web_fetch` reads a page and reduces it to text. Search results are
thinner than a paid search API and JavaScript-rendered pages are out of reach;
both tools say so rather than pretending otherwise.

### rtk

The `rtk` extension asks [`rtk rewrite`](https://github.com/rtk-ai/rtk) for a
cheaper equivalent of every `bash` call and passes the rewrite to Tau. It is
inert unless `rtk` 0.23.0 or newer is on `PATH`, and `RTK_DISABLED=1` turns the
rewrite off for a session. Every rewrite rule lives in `rtk` itself; this
extension only delegates.

## Environment

| Variable | Effect |
| --- | --- |
| `TAU_HOME` | Where Tau keeps sessions, credentials and state (default `~/.tau`) |
| `TAU_DISABLED_EXTENSIONS` | Extensions to skip for one run |
| `OMT_APPROVAL_GATE` | `off` turns the `approval_gate` extension off for one run |
| `OMT_MCP` | `off` turns the `mcp` extension off for one run |
| `OMT_MCP_TIMEOUT` | Seconds to wait for one MCP request (default `60`) |
| `PATH` | `oh-my-tau` puts its own environment first, so the Tau it was tested with runs |

See the [Tau CLI reference](https://twotimespi.dev/reference/cli/) for the
arguments themselves.
