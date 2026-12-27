# Add an Extension

Bundled extensions live in `src/oh_my_tau/extensions/`, one directory per
extension, and are loaded with `tau --extension <dir>`.

## Write the extension

An extension is a Python file that defines `setup(tau)`. Tau hands it the
extension API, and everything the extension offers is registered through it:

```python
"""An example extension."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tau_coding.extensions import ExtensionAPI, ExtensionCommandContext


def _greet(_args: str, _context: ExtensionCommandContext) -> str:
    return "hello from the example extension"


def setup(tau: ExtensionAPI) -> None:
    """Register this extension's commands with the running session."""
    tau.register_command("greet", _greet, description="Say hello.")
```

Save it as `src/oh_my_tau/extensions/example/extension.py`. The directory name
becomes the extension name in `/extensions`.

## What the API offers

The same API Tau documents for any extension:

| What you want | Where it goes |
| --- | --- |
| A tool the model can call | `tau.register_tool(...)` |
| A slash command | `tau.register_command(...)` |
| A permission gate or audit hook | `tau.on("tool_call", ...)` |
| Always-on context for the model | `tau.add_prompt_section(...)`, `tau.add_prompt_guideline(...)` |
| A replacement for a built-in tool | register the new tool, then `tau.set_disabled_tools({"edit"})` |
| A model provider | `tau.register_provider(...)`, `tau.register_local_backend(...)` |
| A command in headless mode | `tau.register_rpc_command(...)` |

See the [Tau extension guide](https://twotimespi.dev/guides/extensions/) for the
full surface.

## Test it

```console
uv run pytest tests/ src/
```

The bundled `/omt` extension and its tests are the smallest worked example:
`src/oh_my_tau/extensions/omt/extension.py` and `tests/test_extension.py`.

## Ship it

Bundled extensions ship inside the wheel, because the whole
`src/oh_my_tau/extensions/` tree is part of the package. Nothing extra is
needed to publish one.
