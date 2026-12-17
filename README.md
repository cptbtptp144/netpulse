# netpulse

[![CI](https://github.com/cptbtptp144/Module/actions/workflows/ci.yml/badge.svg)](https://github.com/cptbtptp144/Module/actions/workflows/ci.yml)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE) · [简体中文](README_ZH.md)

**Check service health from the terminal or CI.** netpulse 2.0.0 runs concurrent HTTP, TLS, TCP and DNS checks with the Python standard library. No runtime packages, daemon or account required.

## Install

From a checkout, with Python 3.9 or newer:

```sh
python3 -m pip install .
netpulse --version
netpulse check dns://127.0.0.1
```

To run without installing or downloading build tools:

```sh
PYTHONPATH=src python3 -m netpulse.cli check dns://127.0.0.1
```

## Check your services

```sh
netpulse check https://example.com/ tcp://example.com:443 dns://example.com
netpulse init -f targets.json
netpulse check -f targets.json --timeout 3 --concurrency 4 --warn-cert-days 30
netpulse check -f targets.json --watch 60 --no-color
```

Example table (illustrative timings and certificate lifetime):

```text
Target                 Type  State  ms     Detail
Website                HTTP  OK     82.12  HTTP 200; TLS 76d
tcp://example.com:443  TCP   OK     20.03  Connected
dns://example.com      DNS   OK     1.34   192.0.2.1
3 checked, 0 failed
```

| Target | Success condition |
| --- | --- |
| `http://host/path` | HTTP/1.x GET returns 200–399. Reads headers only; does not follow redirects. |
| `https://host/path` | Same, with certificate chain and hostname verification using the system trust store. |
| `tcp://host:port` | TCP connection established; no application data sent. |
| `dns://host` | System resolver returns at least one IPv4 or IPv6 address. Local hosts entries count. |

Use brackets for IPv6, e.g. `tcp://[::1]:8080`. Use ASCII URLs, percent-encode paths as needed and omit credentials and fragments. Reports include target URLs; avoid secrets in query strings.

## Configuration

`netpulse init` creates `targets.json` without overwriting existing files. See [examples/targets.json](examples/targets.json):

```json
{
  "targets": [
    {"name": "Website", "target": "https://example.com/", "timeout": 5},
    "tcp://example.com:443",
    "dns://example.com"
  ]
}
```

Each entry is a URL string or an object with a required `target`, optional display `name` and optional positive `timeout` in seconds overriding the CLI default. File entries precede positional targets. Results keep that order even when probes finish out of order.

| `netpulse check` option | Default | Meaning |
| --- | --- | --- |
| `-f`, `--file PATH` | none | Load a non-empty JSON target list. |
| `--format FORMAT` | `table` | `table`, `json`, `markdown` or `prometheus`. |
| `--concurrency N` | `10` | Maximum active checks. |
| `--timeout SECONDS` | `5` | Per-check deadline, excluding queue time. |
| `--warn-cert-days N` | `14` | Warn at or below N whole days remaining. |
| `--watch SECONDS` | off | Wait between rounds until Ctrl+C. Each round prints a separate report. |
| `--no-color` | auto | Disable ANSI colors. Also disabled for redirected output or `NO_COLOR`. |

**Exit codes:** `0` all passed, `1` at least one failed, `2` invalid arguments or configuration, `130` interrupted watch. An approaching TLS expiry is a warning, not a failure. An expired or untrusted certificate fails verification. A timed-out system resolver call may continue in a worker thread and delay process shutdown.

## Export results

```sh
netpulse check -f targets.json --format json > report.json
netpulse check -f targets.json --format markdown > health.md
netpulse check -f targets.json --format prometheus > health.prom
```

JSON includes `total`, `failed` and detailed `results` with latency in milliseconds. Prometheus text exposes `netpulse_success`, `netpulse_duration_seconds` and, where available, `netpulse_http_status_code`, `netpulse_tls_days_remaining` and `netpulse_tls_warning`. Labels identify the target, name, kind and zero-based input index.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE) © 2022–2026 cptbtptp144
