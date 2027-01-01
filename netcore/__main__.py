"""CLI: python -m netcore {run,report} --config targets.json."""
import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from ipaddress import ip_address
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time

@dataclass(frozen=True)
class Target:
    name: str
    address: str
    method: str
    port: int | None = None

    @property
    def key(self):
        return f"{self.method}:{self.address}:{self.port or 0}"

def load_config(path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) - {"targets", "interval_sec", "timeout_sec"}:
        raise ValueError("Invalid configuration fields")
    interval = raw.get("interval_sec", 60)
    timeout = raw.get("timeout_sec", 2)
    if type(interval) is not int or not 5 <= interval <= 86400:
        raise ValueError("interval_sec must be an integer between 5 and 86400")
    if type(timeout) is not int or not 1 <= timeout <= 10:
        raise ValueError("timeout_sec must be an integer between 1 and 10")
    entries = raw.get("targets")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 64:
        raise ValueError("Provide 1 to 64 explicitly authorized targets")
    result = []
    keys = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {"name", "address", "method", "port"}:
            raise ValueError("Invalid target fields")
        name, address, method, port = (entry.get(k) for k in ("name", "address", "method", "port"))
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise ValueError("Invalid target name")
        if not isinstance(address, str):
            raise ValueError("Target address must be an IP literal")
        ip = ip_address(address)
        if ip.is_multicast or ip.is_unspecified or str(ip) == "255.255.255.255":
            raise ValueError("Multicast, unspecified and broadcast addresses are not supported")
        if method not in ("tcp", "icmp"):
            raise ValueError("Target method must be tcp or icmp")
        if method == "tcp" and (type(port) is not int or not 1 <= port <= 65535):
            raise ValueError("TCP port must be an integer between 1 and 65535")
        if method == "icmp" and port is not None:
            raise ValueError("ICMP does not use a port")
        target = Target(name.strip(), str(ip), method, port)
        if target.key in keys:
            raise ValueError("Duplicate target")
        keys.add(target.key)
        result.append(target)
    return result, interval, timeout

def probe(target, timeout=2):
    started = time.monotonic()
    try:
        if target.method == "tcp":
            with socket.create_connection((target.address, target.port), timeout=timeout):
                pass
            state = "up"
        elif target.method == "icmp":
            if not sys.platform.startswith("linux"):
                return "error", None, "ICMP currently requires Linux"
            result = subprocess.run(
                ["ping", "-n", "-c", "1", "-W", str(timeout), target.address],
                capture_output=True, text=True, timeout=timeout+2, check=False,
            )
            state = "up" if result.returncode == 0 else (
                "down" if result.returncode == 1 and not result.stderr.strip() else "error"
            )
        else:
            return "error", None, "Unsupported method"
    except (TimeoutError, ConnectionRefusedError):
        return "down", None, "Connection refused or timed out"
    except subprocess.TimeoutExpired:
        return "error", None, "Ping process timed out"
    except OSError as exc:
        # Error category only: avoid copying local paths or host details.
        return "error", None, type(exc).__name__
    elapsed = round((time.monotonic() - started) * 1000, 1)
    return state, elapsed if state == "up" else None, ""

def connect_db(path):
    # A private directory and file; never alter an existing production DB.
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Symlinked data paths are not supported")
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise ValueError("Data file must not be readable by other users (chmod 600)")
    db = sqlite3.connect(path, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS samples (
        id INTEGER PRIMARY KEY, ts TEXT NOT NULL, target TEXT NOT NULL,
        state TEXT NOT NULL, latency_ms REAL, detail TEXT NOT NULL, changed INTEGER NOT NULL
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS samples_target_id ON samples(target,id)")
    return db

def save_sample(database, target, state, latency, detail):
    # State-transition and SQLite history pattern adapted from original NETCORE monitor.
    with database:
        previous = database.execute(
            "SELECT state FROM samples WHERE target=? ORDER BY id DESC LIMIT 1", (target.key,)
        ).fetchone()
        database.execute(
            "INSERT INTO samples(ts,target,state,latency_ms,detail,changed) VALUES(?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), target.key, state, latency, detail,
             int(previous is not None and previous[0] != state))
        )

def summary(db, targets, limit=120):
    rows = []
    for target in targets:
        samples = db.execute(
            "SELECT ts,state,latency_ms,detail,changed FROM samples WHERE target=? ORDER BY id DESC LIMIT ?",
            (target.key, limit)
        ).fetchall()
        attempted = sum(s[1] in ("up","down") for s in samples)
        availability = round(100*sum(s[1]=="up" for s in samples)/attempted, 1) if attempted else None
        rows.append({"name":target.name, "method":target.method,
                     "address":target.address, "port":target.port,
                     "state":samples[0][1] if samples else "unknown",
                     "latency_ms":samples[0][2] if samples else None,
                     "last_check":samples[0][0] if samples else None,
                     "sample_count":len(samples), "availability_pct":availability,
                     "changes":sum(s[4] for s in samples),
                     "recent":[{"ts":s[0],"state":s[1],"latency_ms":s[2],"detail":s[3],"changed":bool(s[4])} for s in samples[:20]]})
    return rows

def html_report(rows):
    up = sum(r["state"]=="up" for r in rows)
    cards = []
    for r in rows:
        klass = r["state"]
        if klass not in {"up","down","error","unknown"}: klass = "unknown"
        avail = "—" if r["availability_pct"] is None else f'{r["availability_pct"]}%'
        latency = "—" if r["latency_ms"] is None else f'{r["latency_ms"]} ms'
        address = r["address"] + (f':{r["port"]}' if r["port"] else "")
        timeline = "".join(f'<span class="dot {s["state"] if s["state"] in {"up","down","error"} else "unknown"}" title="{escape(s["ts"],quote=True)}"></span>' for s in reversed(r["recent"]))
        cards.append(f'''<article><div class="top"><small>{escape(r["method"].upper())}</small><span class="badge {klass}">{klass.upper()}</span></div>
        <h2>{escape(r["name"])}</h2><p>{escape(address)}</p><div class="metrics"><div><small>CHECK TIME</small><strong>{latency}</strong></div><div><small>REPLY RATE</small><strong>{avail}</strong></div></div>
        <div class="timeline" aria-label="Recent check history">{timeline or "No checks yet"}</div><p>{r["sample_count"]} samples · {r["changes"]} transitions</p><small>{escape(r["last_check"] or "Not checked")}</small></article>''')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>NETCORE · Community Edition</title><style>
:root{color-scheme:dark;--bg:#0b0f16;--card:#111b26;--muted:#9ba9b8;--accent:#57e6bf}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#eaf1f8;font:15px system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:28px}header{border-bottom:1px solid #26374b;padding:18px 0 30px}
.eyebrow{letter-spacing:.18em;color:var(--accent);font-weight:700;font-size:12px}
h1{font-size:clamp(28px,6vw,48px);letter-spacing:-.06em;margin:8px 0}p,small{color:var(--muted)}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px;margin-top:24px}
article{background:var(--card);border:1px solid #26374b;border-radius:14px;padding:20px;overflow-wrap:anywhere}
.top,.metrics{display:flex;justify-content:space-between;gap:12px}.metrics{padding:10px 0}
strong{display:block;font-size:22px}.badge{border-radius:8px;padding:4px 8px;font-size:11px;font-weight:bold}
.up{background:#1b604e}.down{background:#9e3b4b}.error{background:#926021}.unknown{background:#495665}
.timeline{display:flex;gap:4px;flex-wrap:wrap;margin:15px 0}.dot{display:block;width:9px;height:20px;border-radius:3px}
footer{color:var(--muted);margin:24px 0}h2{font-size:20px;margin:12px 0 0}
</style><main><header><div class="eyebrow">NETCORE / COMMUNITY EDITION 0.1</div><h1>Network health</h1><p>Local monitoring · '''+str(up)+''' of '''+str(len(rows))+''' targets up</p></header><section>'''+ "".join(cards)+'''</section><footer>Snapshot only. Reply rate uses recent completed probes, not a measured continuous SLA. ICMP elapsed time includes process overhead. No external scripts or telemetry.</footer></main></html>'''

def write_private(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise ValueError("Refusing to overwrite symlink")
    fd = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as handle:
        handle.write(content)
    if os.name == "posix":
        os.chmod(path,0o600)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run","report"])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path.home()/".local/share/netcore-community")
    parser.add_argument("--once", action="store_true", help="Run one monitoring cycle")
    parser.add_argument("--format", choices=["json","html"], default="html")
    parser.add_argument("--output", type=Path, help="Local report output; default stdout")
    args = parser.parse_args(argv)
    try:
        targets, interval, timeout = load_config(args.config)
        with closing(connect_db(args.data_dir/"monitor.sqlite3")) as db:
            if args.command == "report":
                rows = summary(db, targets)
                result = json.dumps(rows,ensure_ascii=False,indent=2) if args.format=="json" else html_report(rows)
                if args.output:
                    write_private(args.output,result)
                else:
                    print(result)
                return 0
            while True:
                started = time.monotonic()
                for target in targets:
                    state, latency, detail = probe(target,timeout)
                    save_sample(db,target,state,latency,detail)
                    print(f"{target.name}: {state}" + (f" ({latency}ms)" if latency is not None else ""),flush=True)
                if args.once:
                    return 0
                time.sleep(max(0,interval-(time.monotonic()-started)))
    except KeyboardInterrupt:
        return 0
    except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
        print(f"NETCORE: {exc}",file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
