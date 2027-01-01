# NETCORE Community Edition

A compact, self-hosted network health monitor for home labs, mini PCs and small server fleets.

**Status:** 0.2.0 release candidate. Independent monitoring and offline route-planning modules; not a public copy of the production control plane.

## Features
- Explicitly configured IPv4/IPv6 endpoints (no network discovery or port-range scanning).
- TCP availability and Linux ICMP checks, bounded timeouts and configurable sampling interval.
- SQLite history and state-transition tracking.
- Recent reply rate, elapsed check time and a compact offline HTML dashboard.
- JSON output for integrations. No API credentials, cloud dependency, telemetry or external dashboard scripts.
- **Route Lab:** visual directed topology, parallel alternative paths and cascades (2–5 nodes), validation, modeled failure and failover, dry-run export.

## Windows desktop preview

Download the portable Windows x64 EXE from [Releases](https://github.com/kazam901-cell/NETCORE-Community/releases). Open Route Lab or configure your own TCP endpoints, run checks once or continuously, and open the local HTML report. No Python installation is needed for the EXE. The binary is unsigned; verify the SHA256SUMS.txt checksum and build provenance. Windows desktop does not yet support ICMP. Data are stored locally under NETCORE-Community in the user application-data directory.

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

## Route Lab

Open `planner/index.html` locally in a browser. Edit the JSON to add abstract nodes and directed links. Define alternative paths with the same entry and destination; lower priority wins, then lower estimated link cost, then route ID. Each path is cycle-free and has at most five nodes. Toggle node/link failures to see the selected alternative and export a dry-run manifest. No live networking, credentials, config generation, DNS or system changes. Estimated latency is the sum of user-provided link costs, not live RTT.

The UI draws a topology graph and models availability and shared internal failure points. It does not configure or heal real connections. The public route module is separate from the private operational project.

## Configuration

Each target requires a name, literal IP address, check type (`tcp` or `icmp`) and, for TCP only, a single explicit port. Maximum 64 targets, intervals 5–86400 seconds, timeout 1–10 seconds. A timeout / refusal is not proof a machine is powered off; a TCP probe checks service availability, and ICMP may be blocked. The HTML reply rate excludes probe errors and covers at most 120 recent samples; it is not continuous uptime or an SLA. ICMP elapsed time includes process overhead, not raw network RTT.

History stays in the specified data directory; it grows over time. Do not publish real target files, reports, timestamps or databases. Keep monitoring data separate from other NETCORE installations. The dashboard is a static local snapshot, not an authenticated public web service.

## Tests

```bash
python -m unittest discover -s tests -v
node --test planner/*.test.js
```

Tests include a real TCP loopback listener and isolated test databases. ICMP is mocked in the test suite. Linux TCP was verified; actual ICMP and Windows/macOS have not yet been independently verified. Route Lab has separate Node.js tests of deterministic selection, topology validation and modeled failures.

## Roadmap
- Add bounded database retention, health trends and accessible export.
- Add explicitly configured local notification hooks and optional authenticated dashboard.
- Expand cross-platform tests and distribution packages.
- Improve Route Lab ergonomics, large-topology layout and validation diagnostics.
- Assess safe connection-management features without exporting operational credentials or modifying live routes.

## Contributing

Issues and PRs should include reproducible examples against local fixtures, unit tests and the affected Python/OS version. Never attach credentials, actual server configurations, VPN profiles or private network logs.

RU: [Описание на русском](README.ru.md).

**License:** [MIT](LICENSE).
