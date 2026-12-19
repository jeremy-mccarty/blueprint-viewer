"""Headless command line over the same command registry the UI uses. Run as `python -m app.cli`.

All output is JSON on stdout; errors are JSON on stderr with a nonzero exit.
"""
import argparse
import json
import sys
from pathlib import Path

from app.agent import client, registry


def fail(code, message, status=1):
    print(json.dumps({"ok": False, "error": {"code": code, "message": message}}), file=sys.stderr)
    return status


def pair_commands(argv) -> list:
    """argparse cannot repeat paired options: walk argv, attaching each --params to the preceding --cmd."""
    out, i = [], 0
    while i < len(argv):
        if argv[i] == "--cmd" and i + 1 < len(argv):
            out.append([argv[i + 1], {}])
            i += 2
        elif argv[i] == "--params" and i + 1 < len(argv):
            if not out:
                raise ValueError("--params must follow a --cmd")
            out[-1][1] = json.loads(argv[i + 1])
            i += 2
        else:
            i += 1
    return out


def run_steps(win, steps) -> tuple:
    """-> (results, ok). Stops at the first failing step."""
    from app.agent import headless
    results = []
    for cmd, params in steps:
        try:
            results.append({"cmd": cmd, "ok": True, "result": headless.run(win, cmd, params)})
        except registry.CommandError as exc:
            results.append({"cmd": cmd, "ok": False, "error": {"code": exc.code, "message": exc.message}})
            return results, False
    return results, True


def cmd_list(a):
    rows = registry.describe()
    if not a.json:
        rows = [{"id": r["id"], "title": r["title"], "doc": r["doc"]} for r in rows]
    print(json.dumps(rows, indent=2))
    return 0


def cmd_run(a, argv):
    from app.agent import headless
    try:
        steps = pair_commands(argv)
    except ValueError as exc:
        return fail("bad_request", str(exc))
    if a.out and Path(a.out).suffix.lower() == ".png":
        steps.append(["file.exportPng", {"path": a.out}])
    elif a.out and Path(a.out).suffix.lower() == ".svg":
        steps.append(["file.exportSvg", {"path": a.out}])
    elif a.out and Path(a.out).suffix.lower() != ".json":
        return fail("bad_request", "--out must end in .png, .svg or .json")
    win = headless.open_window()
    loaded, ok = run_steps(win, [["graph.load", {"path": a.file}]])
    results = []
    if ok:  # the load result is the whole state (with code); only report it when it failed
        results, ok = run_steps(win, steps)
    else:
        results = loaded
    print(json.dumps(results, indent=2))
    if a.out and a.out.lower().endswith(".json"):
        Path(a.out).write_text(json.dumps(results, indent=2))
    if not ok:
        return fail("failed", f"{results[-1]['cmd']}: {results[-1]['error']['message']}")
    return 0


def cmd_batch(a):
    from app.agent import headless
    actions = [[x["cmd"], x.get("params", {})] for x in json.loads(Path(a.actions).read_text())]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    win = headless.open_window()
    failed = 0
    for f in sorted(Path(a.in_dir).glob("*.txt")):
        png = out / f"{f.stem}.png"
        setup = [["graph.load", {"path": str(f)}], ["code.setDialect", {"value": "cpp"}], ["code.setStyle", {"value": "allman"}]]
        results, ok = run_steps(win, setup)
        if ok:
            results, ok = run_steps(win, actions + [["file.exportPng", {"path": str(png)}]])
        (out / f"{f.stem}.json").write_text(json.dumps(results, indent=2))
        print(json.dumps({"file": f.name, "ok": ok, "png": str(png) if ok else None, "json": str(out / f"{f.stem}.json")}))
        failed += not ok
    return 1 if failed else 0


def cmd_send(a):
    try:
        params = json.loads(a.params) if a.params else {}
        reply = client.call(a.command, params, conn=client.discover(a.control_file))
    except (ConnectionError, ValueError) as exc:
        return fail("no_app" if isinstance(exc, ConnectionError) else "bad_request", str(exc))
    print(json.dumps(reply, indent=2))
    return 0 if reply.get("ok") else 1


def cmd_mcp(a):
    from app.agent import mcp
    backend = mcp.Backend(connect=a.connect, control_file=a.control_file)
    mcp.serve(backend)
    return 0


def cmd_plan(a):
    from app.agent.plans import Session, run_plan
    failed = 0
    for f in a.files:
        plan = json.loads(Path(f).read_text())
        with Session(f"cli-{plan['name']}", a.display) as s:
            fails = run_plan(s, plan)
        print(json.dumps({"plan": plan["name"], "ok": not fails, "failures": fails}))
        failed += bool(fails)
    return 1 if failed else 0


def build_parser():
    ap = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__)
    sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("list", help="list commands")
    p.add_argument("--json", action="store_true", help="full descriptions with parameter schemas")
    p = sub.add_parser("run", help="headless: load FILE, run commands in order",
                       description="Load FILE, then run each --cmd ID in order; a --params JSON attaches to the preceding --cmd.")
    p.add_argument("file")
    p.add_argument("--cmd", action="append", metavar="ID", help="command id (repeatable)")
    p.add_argument("--params", action="append", metavar="JSON", help="params for the preceding --cmd")
    p.add_argument("--out", help="x.png / x.svg: export at the end; x.json: also write the results there")
    p = sub.add_parser("batch", help="run an actions file over every *.txt in a directory")
    p.add_argument("--actions", required=True, help='JSON file: [{"cmd": ..., "params": {...}}, ...]')
    p.add_argument("--in", dest="in_dir", required=True, help="directory of *.txt Blueprint exports")
    p.add_argument("--out", required=True, help="output directory (<stem>.png and <stem>.json per input)")
    p = sub.add_parser("send", help="send one command to a running app")
    p.add_argument("command")
    p.add_argument("--params", help="JSON object")
    p.add_argument("--control-file")
    p = sub.add_parser("mcp", help="stdio MCP server")
    p.add_argument("--connect", action="store_true", help="bridge to a running app instead of a headless window")
    p.add_argument("--control-file")
    p = sub.add_parser("plan", help="run JSON plans against a fresh app process each")
    p.add_argument("files", nargs="+")
    p.add_argument("--display", action="store_true", help="use the real display instead of offscreen")
    return ap


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    a = build_parser().parse_args(argv)
    if a.verb == "run":
        return cmd_run(a, argv)
    return {"list": cmd_list, "batch": cmd_batch, "send": cmd_send, "mcp": cmd_mcp, "plan": cmd_plan}[a.verb](a)


if __name__ == "__main__":
    sys.exit(main())
