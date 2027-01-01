"""NETCORE Community desktop launcher. No external calls until the user starts checks."""
from contextlib import closing
import json
import os
from pathlib import Path
import queue
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from netcore.__main__ import load_config, connect_db, probe, save_sample, summary, html_report, write_private

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
EXAMPLE = {"interval_sec": 60, "timeout_sec": 2, "targets": [
    {"name": "Local demo", "address": "127.0.0.1", "method": "tcp", "port": 8765}
]}

def app_data():
    base = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" and os.environ.get("LOCALAPPDATA") else Path.home()/".local/share"
    path = base/"NETCORE-Community"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path

def build_route_page(directory):
    html = (ROOT/"planner/index.html").read_text(encoding="utf-8")
    core = (ROOT/"planner/core.js").read_text(encoding="utf-8")
    marker = '<script src="core.js"></script>'
    if html.count(marker) != 1:
        raise ValueError("Unexpected Route Lab template")
    # core.js is bundled application code, not user input.
    path = directory/"route-lab.html"
    write_private(path, html.replace(marker, "<script>\n"+core+"\n</script>"))
    return path

def run_monitor(directory, config, stop, repeat, send):
    try:
        targets, interval, timeout = load_config(config)
        if os.name == "nt" and any(t.method != "tcp" for t in targets):
            raise ValueError("Windows desktop supports TCP checks. ICMP remains Linux-only.")
        with closing(connect_db(directory/"monitor.sqlite3")) as db:
            while not stop.is_set():
                started = time.monotonic()
                for target in targets:
                    if stop.is_set():
                        break
                    state, latency, detail = probe(target, timeout)
                    save_sample(db, target, state, latency, detail)
                    send(("result", target.name, state, latency))
                write_private(directory/"status.html", html_report(summary(db, targets)))
                if not repeat or stop.wait(max(0, interval-(time.monotonic()-started))):
                    break
    except Exception as exc:
        send(("error", str(exc)))
    finally:
        send(("done",))

def self_test():
    from tkinter import TclVersion
    assert TclVersion >= 8.6
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as service:
        directory=Path(tmp)
        service.bind(("127.0.0.1",0)); service.listen(2)
        config=directory/"targets.json"
        write_private(config,json.dumps({"targets":[{"name":"Local QA","address":"127.0.0.1","method":"tcp","port":service.getsockname()[1]}]}))
        messages=[]
        run_monitor(directory,config,threading.Event(),False,messages.append)
        assert any(m[0]=="result" and m[2]=="up" for m in messages), messages
        assert messages[-1] == ("done",)
        assert "1 of 1 targets up" in (directory/"status.html").read_text(encoding="utf-8")
        page=build_route_page(directory).read_text(encoding="utf-8")
        assert "NetcorePlanner" in page and '<script src="core.js"></script>' not in page
    return 0

def launch():
    import tkinter as tk
    from tkinter import ttk, messagebox
    directory=app_data()
    config=directory/"targets.json"
    root=tk.Tk()
    root.title("NETCORE Community 0.2.1")
    root.geometry("850x650")
    root.minsize(620,520)
    root.configure(background="#0b0f16")
    style=ttk.Style(root)
    style.theme_use("clam")
    style.configure(".",background="#111b26",foreground="#eaf1f8",font=("Segoe UI",10))
    style.configure("TButton",padding=8)
    style.configure("Title.TLabel",font=("Segoe UI",23,"bold"),foreground="#57e6bf")
    style.configure("TEntry",fieldbackground="#182330",foreground="#eaf1f8")
    frame=ttk.Frame(root,padding=16);frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="NETCORE / COMMUNITY",style="Title.TLabel").pack(anchor="w")
    ttk.Label(frame,text="Offline Route Lab and local TCP monitoring. No administrator rights needed.",wraplength=730).pack(anchor="w",pady=(4,14))
    def route():
        try:
            if not webbrowser.open(build_route_page(directory).resolve().as_uri()):
                raise RuntimeError("Could not open default browser.")
        except Exception as exc: messagebox.showerror("Route Lab",str(exc),parent=root)
    def report():
        path=directory/"status.html"
        if not path.exists():
            messagebox.showinfo("Report","Run your checks first.",parent=root);return
        if not webbrowser.open(path.resolve().as_uri()):
            messagebox.showerror("Report","Could not open default browser.",parent=root)
    buttons=ttk.Frame(frame);buttons.pack(fill="x")
    ttk.Button(buttons,text="Open Route Lab",command=route).pack(side="left",padx=(0,8))
    ttk.Button(buttons,text="Open local report",command=report).pack(side="left")
    ttk.Label(frame,text="Targets (your own IPs and TCP ports only; edit JSON below)",wraplength=730).pack(anchor="w",pady=(16,5))
    editor=tk.Text(frame,height=12,wrap="none",bg="#0b131e",fg="#eaf1f8",insertbackground="#eaf1f8",font=("Consolas",11))
    editor.pack(fill="both",expand=True)
    try: content=config.read_text(encoding="utf-8")
    except OSError: content=json.dumps(EXAMPLE,indent=2)
    editor.insert("1.0",content)
    controls=ttk.Frame(frame);controls.pack(fill="x",pady=8)
    state=tk.StringVar(value="Idle. Checks run only after you press Start.")
    results=tk.Text(frame,height=7,state="disabled",bg="#0b131e",fg="#eaf1f8",font=("Consolas",10))
    results.pack(fill="x")
    ttk.Label(frame,textvariable=state,wraplength=730).pack(anchor="w",pady=(6,0))
    events=queue.Queue();stop=threading.Event();active=False
    def append(line):
        results.configure(state="normal");results.insert("end",line+"\n");results.see("end")
        if int(results.index("end-1c").split(".")[0])>300: results.delete("1.0","50.0")
        results.configure(state="disabled")
    def start(repeat):
        nonlocal active,stop
        if active:return
        try:
            # Validate the current editor contents before writing the permanent file.
            with tempfile.TemporaryDirectory() as tmp:
                scratch=Path(tmp)/"targets.json"
                scratch.write_text(editor.get("1.0","end-1c"),encoding="utf-8")
                targets,_,_=load_config(scratch)
                if os.name=="nt" and any(t.method!="tcp" for t in targets):
                    raise ValueError("Windows desktop supports TCP checks only.")
            write_private(config,editor.get("1.0","end-1c"))
        except (ValueError,OSError) as exc:
            messagebox.showerror("Configuration",str(exc),parent=root);return
        active=True;stop=threading.Event()
        once.configure(state="disabled");continuous.configure(state="disabled");halt.configure(state="normal")
        state.set("Monitoring… (Stop to end after the current check)")
        threading.Thread(target=run_monitor,args=(directory,config,stop,repeat,events.put),daemon=True).start()
    def halt_monitor():
        stop.set();state.set("Stopping…")
    once=ttk.Button(controls,text="Run once",command=lambda:start(False));once.pack(side="left",padx=(0,6))
    continuous=ttk.Button(controls,text="Start continuous",command=lambda:start(True));continuous.pack(side="left",padx=(0,6))
    halt=ttk.Button(controls,text="Stop",command=halt_monitor,state="disabled");halt.pack(side="left")
    def poll():
        nonlocal active
        while True:
            try: msg=events.get_nowait()
            except queue.Empty: break
            if msg[0]=="result":
                _,name,status,latency=msg
                append(f"{name}: {status}"+(f" ({latency}ms)" if latency is not None else ""))
            elif msg[0]=="error": append("Error: "+msg[1])
            elif msg[0]=="done":
                active=False;once.configure(state="normal");continuous.configure(state="normal");halt.configure(state="disabled");state.set("Checks stopped. The latest report is local.")
        root.after(100,poll)
    def close():
        stop.set();root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    root.after(100,poll);root.mainloop()
    return 0

if __name__=="__main__":
    if "--self-test" in sys.argv:
        try: raise SystemExit(self_test())
        except Exception: raise SystemExit(1)
    raise SystemExit(launch())
