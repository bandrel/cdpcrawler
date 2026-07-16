# cdpcrawler

Crawl a network via CDP (Cisco Discovery Protocol) over SSH — with optional Telnet fallback —
and produce an inventory spreadsheet and optional neighbor graph.

## Install

Requires Python **>= 3.10**. This project uses [uv](https://docs.astral.sh/uv/) for
dependency management.

```sh
# Install uv (macOS / Linux)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Sync the project (creates .venv, installs runtime + dev + graph extras)
uv sync --all-extras
```

Two console entry points are exposed after sync:

- `cdpscanner` — the crawler
- `cdpcrawler-graph` — render a PNG from an xlsx workbook produced by `cdpscanner`

Run them with `uv run`:

```sh
uv run cdpscanner --help
uv run cdpcrawler-graph scan.xlsx scan.png
```

Or activate the venv the usual way:

```sh
source .venv/bin/activate
cdpscanner --help
```

If you'd rather use plain pip: `pip install '.[graph]'` still works — the project is a
standard PEP 621 package with a hatchling backend; uv is not required.

## Usage

```sh
uv run cdpscanner --help
```

Common examples:

```sh
# Seed from a file (one host per line, # starts a comment)
uv run cdpscanner -i hosts.txt -u admin --strict-host-keys -o scan.xlsx

# Seed from CLI, enable telnet fallback (WARNING: cleartext)
uv run cdpscanner -H 10.0.0.1,10.0.0.2 -u admin -t

# Exclude a subnet + a single host
uv run cdpscanner -H 10.0.0.1 -e 10.0.0.0/24,192.168.1.5

# Read password from an env var instead of prompting
CDP_PW='...' uv run cdpscanner -H 10.0.0.1 -u admin --password-from-env CDP_PW

# Also emit CSV or JSON
uv run cdpscanner -H 10.0.0.1 --format json -o scan.xlsx

# Render a PNG at the end
uv run cdpscanner -H 10.0.0.1 -o scan.xlsx -g scan.png
```

## Security notes

- **Passwords via argv (`-p`) are not supported** — they leak to `ps`, shell history, and
  EDR argv capture. Use `--password-from-env`, `--password-file`, or the interactive prompt.
- **Host-key verification** is off by default (netmiko TOFU/auto-add) for parity with prior
  behavior. Pass `--strict-host-keys` to require verification.
- **Telnet fallback** sends credentials in cleartext and is off by default. `-t` enables it
  and prints a warning at startup. It is **not** attempted on SSH authentication failures
  (to avoid account lockouts) — only on timeouts/connection refused.
- **Excel formula injection** — remote-supplied hostnames that begin with `= + - @` are
  prefixed with a `'` before being written to xlsx.

## Dependencies

Runtime:
- [netmiko](https://github.com/ktbyers/netmiko) — SSH/Telnet client
- [openpyxl](https://openpyxl.readthedocs.io/) — xlsx output
- [pydot](https://pypi.org/project/pydot/) + system [graphviz](https://graphviz.org/) —
  optional graph rendering (install via `uv sync --extra graph`)

Locked exact versions live in `uv.lock` (committed).

## Development

```sh
uv sync --all-extras
uv run pre-commit install
uv run ruff check .
uv run bandit -r cdpcrawler -c pyproject.toml
uv run uv-secure uv.lock
uv run pytest
```

CI runs, on Python 3.10 – 3.13 via [`astral-sh/setup-uv`](https://github.com/astral-sh/setup-uv):

- `ruff check` + `ruff format --check` (lint, incl. bandit-equivalent `S` ruleset)
- `bandit -r cdpcrawler` (SAST)
- `uv-secure uv.lock` (CVE scan against locked deps)
- `pytest`
