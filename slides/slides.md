---
theme: default
title: "oh-my-tau: Building a Batteries-included Agent on Tau as a Library"
info: |
  Talk by Tetsuo Koyama.
  How to build a batteries-included coding agent on top of Tau without forking it,
  by using Tau as a library and adding only extensions.
class: text-center
highlighter: shiki
transition: slide-left
mdc: true
fonts:
  sans: M PLUS 1p
  mono: JetBrains Mono
  weights: 300,400,500,700
addons:
  - slidev-addon-i18nb
layout: cover
---

# {{ $t("cover.title") }}

<div class="text-2xl font-light opacity-80">{{ $t("cover.subtitle") }}</div>

<div class="text-sm opacity-70 mt-10 mx-auto max-w-xl">
{{ $t("cover.tagline") }}
</div>

<div class="abs-bl mx-14 my-12 flex items-center gap-3 text-base opacity-80">
  <div>{{ $t("cover.event") }}</div>
  <div class="opacity-40">·</div>
  <div>{{ $t("cover.speaker") }}</div>
</div>

<!-- One message: you can assemble a batteries-included agent on top of Tau without forking it. -->

---
class: text-left
---

# {{ $t("agenda.title") }}

<div class="text-sm opacity-70 mb-6">{{ $t("agenda.subtitle") }}</div>

<div class="grid grid-cols-2 gap-4">
  <div class="p-4 rounded-lg bg-gray-100 dark:bg-gray-800">
    <div class="font-semibold">{{ $t("agenda.item1.title") }}</div>
    <div class="text-sm opacity-75">{{ $t("agenda.item1.body") }}</div>
  </div>
  <div class="p-4 rounded-lg bg-gray-100 dark:bg-gray-800">
    <div class="font-semibold">{{ $t("agenda.item2.title") }}</div>
    <div class="text-sm opacity-75">{{ $t("agenda.item2.body") }}</div>
  </div>
  <div class="p-4 rounded-lg bg-gray-100 dark:bg-gray-800">
    <div class="font-semibold">{{ $t("agenda.item3.title") }}</div>
    <div class="text-sm opacity-75">{{ $t("agenda.item3.body") }}</div>
  </div>
  <div class="p-4 rounded-lg bg-gray-100 dark:bg-gray-800">
    <div class="font-semibold">{{ $t("agenda.item4.title") }}</div>
    <div class="text-sm opacity-75">{{ $t("agenda.item4.body") }}</div>
  </div>
</div>

<!-- One message: four steps — what Tau gives you, how to use it as a library, what to build, how to keep up. -->

---
---

# {{ $t("assemble.title") }}

<div class="grid grid-cols-2 gap-8 mt-4">
<div>

{{ $t("assemble.left") }}

- {{ $t("assemble.point1") }}
- {{ $t("assemble.point2") }}
- {{ $t("assemble.point3") }}

</div>
<div>

{{ $t("assemble.right") }}

- {{ $t("assemble.answer1") }}
- {{ $t("assemble.answer2") }}
- {{ $t("assemble.answer3") }}

</div>
</div>

<!-- One message: agents are becoming something you assemble, and assembling means choosing a foundation. -->

---
---

# {{ $t("layers.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("layers.subtitle") }}</div>

```text
tau_coding   CLI, TUI, tools, settings, sessions
tau_agent    the portable brain: messages, tools, events, the loop
tau_ai       provider-neutral model layer
```

- {{ $t("layers.point1") }}
- {{ $t("layers.point2") }}
- {{ $t("layers.point3") }}

<!-- One message: the middle layer is portable, so Tau is a library and not only an application. -->

---
---

# {{ $t("events.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("events.subtitle") }}</div>

- {{ $t("events.point1") }}
- {{ $t("events.point2") }}
- {{ $t("events.point3") }}

```python
# Use the harness in your own application
from tau_agent import AgentHarness

harness = AgentHarness(provider=..., tools=[...])
async for event in harness.run("add tests for cli.py"):
    render(event)
```

<!-- One message: the typed event stream is the contract, so the frontend is replaceable. -->

---
---

# {{ $t("api.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("api.subtitle") }}</div>

| {{ $t("api.what") }} | {{ $t("api.where") }} |
| --- | --- |
| {{ $t("api.tool") }} | `tau.register_tool(...)` |
| {{ $t("api.command") }} | `tau.register_command(...)` |
| {{ $t("api.hook") }} | `tau.on("tool_call", ...)` |
| {{ $t("api.prompt") }} | `tau.add_prompt_section(...)` |
| {{ $t("api.provider") }} | `tau.register_provider(...)` |
| {{ $t("api.rpc") }} | `tau.register_rpc_command(...)` |

<!-- One message: the extension API is the supported seam, and it covers tools, commands, hooks, prompts, providers and RPC. -->

---
---

# {{ $t("distribution.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("distribution.subtitle") }}</div>

```toml
dependencies = ["tau>=0.5,<0.6"]
```

- {{ $t("distribution.point1") }}
- {{ $t("distribution.point2") }}
- {{ $t("distribution.point3") }}
- {{ $t("distribution.point4") }}

<!-- One message: a dependency plus an extension directory beats a fork. -->

---
---

# {{ $t("shipped.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("shipped.subtitle") }}</div>

<div class="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
<div>

- `rtk` — {{ $t("shipped.rtk") }}
- `web_access` — {{ $t("shipped.web") }}
- `plan_mode` — {{ $t("shipped.plan") }}
- `approval_gate` — {{ $t("shipped.approval") }}
- `anchored_edit` — {{ $t("shipped.edit") }}
- `memory` — {{ $t("shipped.memory") }}

</div>
<div>

- `lsp` — {{ $t("shipped.lsp") }}
- `dap` — {{ $t("shipped.dap") }}
- `browser` — {{ $t("shipped.browser") }}
- `curated` — {{ $t("shipped.curated") }}
- `omt` — {{ $t("shipped.omt") }}

</div>
</div>

<!-- One message: eleven extensions ship in the box, and each one is a separate, testable unit. -->

---
---

# {{ $t("upstream.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("upstream.subtitle") }}</div>

- {{ $t("upstream.point1") }}
- {{ $t("upstream.point2") }}
- {{ $t("upstream.point3") }}
- {{ $t("upstream.point4") }}

<!-- One message: keeping up with upstream is a mechanism, not a habit. -->

---
---

# {{ $t("quality.title") }}

<div class="text-sm opacity-70 mb-4">{{ $t("quality.subtitle") }}</div>

- {{ $t("quality.point1") }}
- {{ $t("quality.point2") }}
- {{ $t("quality.point3") }}
- {{ $t("quality.point4") }}

<!-- One message: the same machinery a library-based project needs — gates, releases, docs, repository settings. -->

---
---

# {{ $t("takeaway.title") }}

- {{ $t("takeaway.point1") }}
- {{ $t("takeaway.point2") }}
- {{ $t("takeaway.point3") }}
- {{ $t("takeaway.point4") }}

<div class="mt-8 text-sm opacity-70">{{ $t("takeaway.closing") }}</div>

<!-- One message: read the library, find the seam, build your agent on it. -->

---
layout: center
class: text-center
---

# {{ $t("links.title") }}

<div class="grid grid-cols-2 gap-8 mt-6 text-left">
<div>

- [Tau](https://github.com/huggingface/tau)
- [oh-my-tau](https://github.com/tkoyama010/oh-my-tau)
- [oh-my-tau docs](https://oh-my-tau.readthedocs.io/)

</div>
<div>

- [Tau extension guide](https://twotimespi.dev/guides/extensions/)
- [ADR-0001: distribution, not a fork](https://github.com/tkoyama010/oh-my-tau/blob/main/docs/decisions/0001-ship-as-a-distribution-not-a-fork.md)
- [The slides](https://tkoyama010.github.io/oh-my-tau/slides/)

</div>
</div>

<div class="mt-10 text-sm opacity-70">{{ $t("links.thanks") }}</div>

<!-- One message: the links are the takeaway; the deck is public. -->
