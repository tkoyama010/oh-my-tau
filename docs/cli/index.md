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

## Environment

| Variable | Effect |
| --- | --- |
| `TAU_HOME` | Where Tau keeps sessions, credentials and state (default `~/.tau`) |
| `TAU_DISABLED_EXTENSIONS` | Extensions to skip for one run |
| `PATH` | `oh-my-tau` puts its own environment first, so the Tau it was tested with runs |

See the [Tau CLI reference](https://twotimespi.dev/reference/cli/) for the
arguments themselves.
