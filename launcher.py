"""Windows CLI. No subcommand resolves a project and prints one interpreter path."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def emit_json(data):
    print(json.dumps(data, ensure_ascii=True, indent=2))


def dispatch(argv):
    from discovery import load
    from language import translate
    t = translate if load("options.json", {}).get("lang") == "en" else str
    parser = argparse.ArgumentParser(prog="py-cuff", description="Resolve a project interpreter, or manage Python and CUDA.")
    from version import VERSION
    parser.add_argument("--version", action="version", version="py-cuff " + VERSION)
    parser.add_argument("--project", default=".", help="Project directory (default: current directory)")
    parser.add_argument("--json", action="store_true", help="Structured output for doctor, list or init")
    sub = parser.add_subparsers(dest="mode")
    for mode, help_text in (("begin", "Back up a project venv before making changes"),
                            ("diff", "Compare local packages with the checkpoint"),
                            ("history", "Show recent changes, including sandbox experiments"),
                            ("commit", "Keep the environment and release its backup"),
                            ("rollback", "Preview restoring the entire project venv")):
        cmd = sub.add_parser(mode, help=help_text)
        cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        cmd.add_argument("--project", default=argparse.SUPPRESS)
        if mode == "begin":
            cmd.add_argument("--label", default="", help="Session label, for example Codex")
        elif mode == "rollback":
            cmd.add_argument("--apply", action="store_true", help="Replace the entire venv with its backup")
        elif mode == "history":
            cmd.add_argument("--limit", type=int, default=30)
            cmd.add_argument("--all", action="store_true", help="Show changes across projects")
    gui = sub.add_parser("gui", help="Open the graphical interface")
    gui.add_argument("--no-browser", action="store_true")
    gui.add_argument("--port", type=int, default=0)
    for mode, help_text in (("init","Resolve the interpreter for this project"),
                            ("sync","Reconcile project dependencies with the shared environment"),
                            ("venv","Create a local uv .venv with access to the shared packages"),
                            ("doctor","Check Python, pip, CUDA and PATH"),
                            ("list","List indexed environments")):
        cmd = sub.add_parser(mode, help=help_text)
        cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        cmd.add_argument("--project", default=argparse.SUPPRESS)
    clean = sub.add_parser("clean", help="Preview old venvs and possible replacements. Never removes files.")
    clean.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    python = sub.add_parser("python", help="List, inspect or uninstall an independent Python")
    modes = python.add_subparsers(dest="operation", required=True)
    for action in ("list", "usage", "remove"):
        cmd = modes.add_parser(action)
        if action != "list":
            cmd.add_argument("target", help="Unique version, ID or full path to python.exe")
        if action != "remove":
            cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    purge = sub.add_parser("purge", help="Archive inventories and permanently remove specific old environments")
    purge.add_argument("paths", nargs="+", help="Exact absolute project venv or named Conda child paths")
    purge.add_argument("--apply", action="store_true", help="Permanently delete these environment folders after verification, without the Recycle Bin")
    updates = sub.add_parser("updates", help="Check py-cuff, Python, PyTorch and CUDA releases without installing")
    updates.add_argument("--auto", choices=["on", "off"], help="Set automatic checks in the GUI and TUI")
    updates.add_argument("--cached", action="store_true", help="Read the last check offline")
    updates.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    self_cmd = sub.add_parser("self-update", help="Update py-cuff itself from the latest stable GitHub Release")
    self_cmd.add_argument("--check", action="store_true", help="Check GitHub without installing")
    self_cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    upgrade = sub.add_parser("upgrade", help="Preview a side-by-side Python, CUDA and GPU PyTorch release")
    mode_group = upgrade.add_mutually_exclusive_group()
    mode_group.add_argument("--apply", action="store_true", help="Install and verify the pinned release")
    mode_group.add_argument("--check", action="store_true", help="Verify the installed GPU runtime")
    upgrade.add_argument("--default", action="store_true", help="Use this release for new projects after --apply")
    upgrade.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    sub.add_parser("tui", help="Open the terminal menu")
    sub.add_parser("uninstall", help="Remove the per-user launchers")
    use = sub.add_parser("use", help="Link an existing environment to this project")
    use.add_argument("environment", help="Unique environment name, ID, folder or python.exe")
    box = sub.add_parser("sandbox", help="Run trusted code with disposable uv dependencies",
                         usage="py-cuff sandbox run [--with PACKAGE]... SCRIPT [ARGS ...]")
    box.add_argument("command", choices=["run"])
    box.add_argument("arguments", nargs=argparse.REMAINDER)
    run = sub.add_parser("run", help="Run project Python with the remaining arguments")
    run.add_argument("arguments", nargs=argparse.REMAINDER)
    # Keep CPython options such as -m and -c untouched.
    first = 0
    while first < len(argv):
        if argv[first] == "--project":
            first += 2
        elif argv[first] == "--json" or argv[first].startswith("--project="):
            first += 1
        else:
            break
    if first + 1 < len(argv) and argv[first] == "run" and argv[first+1] not in ("--help","-h","--"):
        argv = [*argv[:first+1], "--", *argv[first+1:]]
    args = parser.parse_args(argv)
    mode = args.mode or "init"
    if mode in ("begin", "diff", "history", "commit", "rollback"):
        import changes
        limit = getattr(args, "limit", 30)
        if not 1 <= limit <= 500:
            parser.error("--limit must be between 1 and 500")
        if getattr(args, "all", False):
            result = dict(events=changes.recent(limit))
        else:
            result = changes.manage(args.project, mode, label=getattr(args, "label", ""),
                                    apply=getattr(args, "apply", False), limit=limit)
        if args.json:
            emit_json(result)
        else:
            changes.display(result, t)
    elif mode == "uninstall":
        from discovery import BUNDLED, ROOT
        if BUNDLED:
            subprocess.Popen([str(ROOT.parent / "Uninstall.exe")], cwd=Path.home())
            return
        from install import configure
        configure(remove=True)
    elif mode in ("init", "sync"):
        from changes import observe
        from project_sync import prepare
        with observe(args.project, mode):
            result = prepare(args.project, checkpoint=True)
        if args.json:
            emit_json(result)
        else:
            if result["checkpoint"]["state"] == "skipped":
                print(t("此環境不支援自動檢查點。"), t(result["checkpoint"]["reason"]), file=sys.stderr)
            print(result["python"])
    elif mode == "venv":
        from changes import ensure_checkpoint, observe
        from project_context import shared_venv
        from project_sync import register_packages
        from workspace import Workspace
        with observe(args.project, mode):
            result = shared_venv(Workspace(), args.project)
            target = Path(result["python"]).parent.parent
            register_packages(Path(result["shared"]), target)
            result["checkpoint"] = ensure_checkpoint(target.parent, target)
        if args.json:
            emit_json(result)
        else:
            print(result["python"])
            print(t("共用套件來源"), result["shared"])
            print(t("專案套件優先。請用 py-cuff run -m pip install 安裝專案套件。"))
    elif mode == "sandbox":
        from sandbox import experiment
        values = args.arguments
        extras = []
        while values and (values[0] == "--with" or values[0].startswith("--with=")):
            item = values.pop(0)
            if item == "--with" and not values:
                box.error("--with requires a package")
            extras.append(values.pop(0) if item == "--with" else item.partition("=")[2])
        if values in (["--help"], ["-h"]):
            box.print_help()
            return
        if values[:1] == ["--"]:
            values = values[1:]
        raise SystemExit(experiment(args.project, values, extras))
    elif mode == "run":
        from changes import observe
        from sandbox import run_project
        arguments = args.arguments
        if arguments[:1] == ["--"]:
            arguments = arguments[1:]
        with observe(args.project, mode) as result:
            result[0] = run_project(args.project, arguments)
        raise SystemExit(result[0])
    elif mode == "gui":
        import py_cuff
        sys.argv[1:] = ["--port", str(args.port)] + (["--no-browser"] if args.no_browser else [])
        py_cuff.main()
    elif mode == "tui":
        from tui import Terminal
        Terminal().main()
    elif mode == "self-update":
        import self_update
        if args.check:
            latest, _ = self_update.latest()
            upstream, here = self_update.number(latest), self_update.number(VERSION)
            result = dict(version=latest, state="available" if upstream > here else
                          "ahead" if upstream < here else "current")
        else:
            result = self_update.apply()
        if args.json:
            emit_json(dict(result, installed=VERSION))
        else:
            print(f"py-cuff {VERSION} / GitHub {result['version']} / {result['state']}")
            if result["state"] == "restarting":
                print(t("正在套用更新，請稍後重新開啟 py-cuff。"))
    elif mode == "updates":
        import updates
        if args.auto:
            updates.set_auto(args.auto == "on")
        elif not args.cached:
            updates.check()
        result = updates.report()
        if args.json:
            emit_json(result)
        else:
            updates.display(result, t)
    elif mode == "upgrade":
        import runtime_upgrade
        if args.default and not args.apply:
            parser.error("--default requires --apply")
        def progress(line):
            print(line, file=sys.stderr, end="", flush=True)
        if args.apply:
            from workspace import Workspace
            result = runtime_upgrade.upgrade(Workspace(), progress, args.default)
        elif args.check:
            result = runtime_upgrade.verify(progress)
        else:
            result = runtime_upgrade.plan()
        if args.json:
            emit_json(result)
        else:
            for key, value in result.items():
                print(f"{key:14} {value}")
            if not args.check and not args.apply:
                print("Preview only. Run py-cuff upgrade --apply to install and verify.")
    elif mode == "python":
        import interpreters
        from workspace import Workspace
        ws = Workspace()
        if args.operation == "list":
            systems = [e for e in ws.data["envs"] if e["kind"] == "system"]
            if args.json:
                emit_json(systems)
            else:
                for e in systems:
                    print(f"{e['id']} {e['version']:10} {e['exe']}")
        else:
            report = interpreters.preview(ws, args.target)
            if args.operation == "remove":
                if args.json:
                    parser.error("Use python usage for JSON; removal requires interactive confirmation")
                interpreters.interactive_remove(ws, report, t)
            elif args.json:
                emit_json(report)
            else:
                interpreters.display(report, t)
    elif mode == "purge":
        from purge import execute
        from workspace import Workspace
        execute(Workspace(), args.paths, apply=args.apply, output=lambda line: print(line, flush=True))
    elif mode == "clean":
        from cleanup import preview
        from research import reuse_options
        from workspace import Workspace
        ws = Workspace()
        rows = []
        for row in preview(ws):
            e = ws.environment(row["id"])
            rec = dict(id=e["id"], path=e["path"], project=e["project"], reason=t(row["reason"]),
                       target=row.get("target"), candidates=[])
            if not rec["target"] and not any(Path(p["path"]) == Path(e["project"])
                                             for p in ws.options.get("profiles", [])):
                rec["candidates"] = [ws.environment(r["id"])["path"] for r in reuse_options(ws, e["id"])]
            rows.append(rec)
        if args.json:
            emit_json(rows)
        else:
            print(t("只檢查資格，不變更任何檔案。清理前還會重新驗證。"))
            for row in rows:
                print("\n" + row["path"])
                print("  " + (row["reason"] or t("可進一步檢查")))
                if row["target"]:
                    print("  " + t("保留的環境"), row["target"])
                for path in row["candidates"]:
                    print("  " + t("可沿用候選"), path)
            print("\n" + t("可進一步檢查"), sum(not r["reason"] for r in rows), "/", len(rows))
    elif mode == "list":
        from workspace import Workspace
        rows = Workspace().data["envs"]
        if args.json:
            emit_json(rows)
        else:
            for row in rows:
                print(f"{row['id']} {row['tool']:8} {row['version']:10} {row['path']}")
    elif mode == "doctor":
        from diagnostics import report, display
        from project_context import project
        data = report()
        state = project(args.project, next(iter(data["commands"]["python"]), ""))
        data["project"] = state
        if args.json:
            emit_json(data)
        else:
            print(state["project"], state["python"] or "—", sep="\n")
            for issue in state["issues"]:
                print("!", t(issue))
            display(data, t)
    else:
        from project_context import resolve
        env, toolkit = resolve(args.project, getattr(args, "environment", None))
        if args.json:
            emit_json({"python":env["exe"], "id":env["id"], "toolkit":toolkit})
        else:
            print(env["exe"])


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        dispatch(sys.argv[1:] if argv is None else argv)
    except (KeyboardInterrupt, EOFError):
        raise SystemExit(130)
    except (ValueError, OSError, StopIteration, subprocess.SubprocessError) as exc:
        from discovery import load
        from language import translate
        message = str(exc) or "Environment unavailable"
        print(translate(message) if load("options.json", {}).get("lang") == "en" else message, file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
