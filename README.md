# NETCORE Community Edition

A compact, self-hosted network health monitor for home labs, mini PCs and small server fleets.

**Status:** 0.1.0 release candidate. This is the independent monitoring edition of NETCORE, not a public copy of the complete private infrastructure management system.

## Features
- Explicitly configured IPv4/IPv6 endpoints (no network discovery or port-range scanning).
- TCP availability and Linux ICMP checks, bounded timeouts and configurable sampling interval.
- SQLite history and state-transition tracking.
- Recent reply rate, elapsed check time and a compact offline HTML dashboard.
- JSON output for integrations. No API credentials, cloud dependency, telemetry or external dashboard scripts.

## Quick start

Python 3.10+; no pip dependencies. Linux is required for ICMP (the system's `ping` command must be installed). TCP works without it.

Clone or extract this directory. Copy `targets.example.json` into `targets.json`. The example points only to a loopback service.

Start a local demo in one terminal:

```bash
python -m http.server 8765 --bind 127.0.0.1
```

In another terminal:

```bash
python -m netcore run --config targets.example.json --once --data-dir ./data
python -m netcore report --config targets.example.json --data-dir ./data --output ./reports/status.html
```

Open `reports/status.html` in your browser. To run continuously, omit `--once`; stop with Ctrl+C. To get JSON, add `--format json`. For a real setup, use a separate `targets.json` with authorized endpoints.

## Configuration

Each target requires a name, literal IP address, check type (`tcp` or `icmp`) and, for TCP only, a single explicit port. Maximum 64 targets, intervals 5–86400 seconds, timeout 1–10 seconds. A timeout / refusal is not proof a machine is powered off; a TCP probe checks service availability, and ICMP may be blocked. The HTML reply rate excludes probe errors and covers at most 120 recent samples; it is not continuous uptime or an SLA. ICMP elapsed time includes process overhead, not raw network RTT.

History stays in the specified data directory; it grows over time. Do not publish real target files, reports, timestamps or databases. Keep monitoring data separate from other NETCORE installations. The dashboard is a static local snapshot, not an authenticated public web service.

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests include a real TCP loopback listener and isolated test databases. ICMP is mocked in the test suite. Linux TCP was verified; actual ICMP and Windows/macOS have not yet been independently verified.

## Roadmap
- Add bounded database retention, health trends and accessible export.
- Add explicitly configured local notification hooks and optional authenticated dashboard.
- Expand cross-platform tests and distribution packages.
- Assess safe, separate connection-management features without exporting operational credentials or modifying live routes.

## Contributing

Issues and PRs should include reproducible examples against local fixtures, unit tests and the affected Python/OS version. Never attach credentials, actual server configurations, VPN profiles or private network logs.

RU: [Описание на русском](README.ru.md).

**License:** [MIT](LICENSE).
