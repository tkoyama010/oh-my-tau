# Install

`oh-my-tau` is installed with [uv](https://docs.astral.sh/uv/), which also
installs the Tau version it was tested against:

```console
uv tool install oh-my-tau
```

Tau itself is a dependency, and the copy installed next to this package is the
one that runs. Provider credentials and sessions stay in Tau's own home
(`~/.tau`), so a Tau you already configured keeps working.

To upgrade later:

```console
uv tool upgrade oh-my-tau
```

## Run

Start a session:

```console
oh-my-tau
```

Every Tau flag and subcommand passes through unchanged, so anything you already
do with `tau` works with `oh-my-tau`:

```console
oh-my-tau --print "explain this repo"
oh-my-tau --mode json "add tests for cli.py"
```

Inside a session, `/omt` reports which distribution is running.

## Optional extras

The browser tools need Playwright, which is not installed by default because it
is heavy. Ask for the extra and install a browser:

```console
uv tool install --force 'oh-my-tau[browser]'
playwright install chromium
```

Without the extra the browser tools are not registered, and a session says so
rather than failing when they are called.
