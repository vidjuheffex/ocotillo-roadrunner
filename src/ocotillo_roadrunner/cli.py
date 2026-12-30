"""Roadrunner development server, application builder and production launcher."""

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .deployment import Deployment, inventory
from .transport import serve


def _ocotillo(entry, libraries, *options):
    command = [sys.executable, "-m", "ocotillo", *options]
    for library in libraries:
        command.extend(["--library-path", str(library)])
    return [*command, str(entry)]


def build(entry, output, libraries):
    """Build in a fresh directory and keep the previous artifact on failure."""
    entry = entry.resolve(strict=True)
    if output.is_symlink():
        raise ValueError("output must not be a symbolic link")
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        manifest = output / "manifest.json"
        saved = (
            json.loads(manifest.read_text(encoding="utf-8"))
            if manifest.is_file()
            else {}
        )
        if not saved.get("roadrunner") or saved.get("files") != inventory(output):
            raise ValueError(
                f"refusing to replace unrelated directory {output}, use -o"
            )
    if output == Path.cwd() or entry.is_relative_to(output):
        raise ValueError("output must not contain the entry file")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp) / "bundle"
        root.mkdir()
        subprocess.run(
            _ocotillo(entry, libraries, "build", "-o", str(root / "server")), check=True
        )
        deployment = Deployment(
            root, building=True, library_path=[*libraries, str(entry.parent)]
        )
        deployment.initialize()
        previous = Path(temp) / "previous"
        if output.exists():
            output.rename(previous)
        try:
            root.rename(output)
        except OSError:
            if previous.exists():
                previous.rename(output)
            raise
    print(
        f"Built {output} ({len(deployment.modules)} modules, {len(deployment.static)} static mounts)"
    )


def launch(directory, host, port):
    """Load a trusted application directory without invoking a compiler."""
    deployment = Deployment(directory.resolve(strict=True))
    app, default_host, default_port = deployment.initialize()
    serve(
        app,
        host if host is not None else default_host,
        port if port is not None else default_port,
    )


def _snapshot(roots):
    files = {}
    for root in roots:
        for directory, children, names in os.walk(root):
            children[:] = [
                d
                for d in children
                if not d.startswith(".")
                and d not in ("node_modules", "__pycache__", "dist", "build")
            ]
            for name in names:
                if name == "pyproject.toml" or name.endswith((".sld", ".scm", ".ss")):
                    file = Path(directory) / name
                    try:
                        files[file] = file.stat().st_mtime_ns
                    except FileNotFoundError:
                        pass
    return files


def dev(entry, libraries):
    """Restart a fresh Scheme process after edits, including after syntax errors."""
    entry = entry.resolve(strict=True)

    def shutdown(signum, frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, shutdown)
    roots = [*(Path(root).resolve() for root in libraries), entry.parent]
    env = os.environ.copy()
    search = [str(root) for root in roots]
    if env.get("OCOTILLO_LIBRARY_PATH"):
        search.append(env["OCOTILLO_LIBRARY_PATH"])
    env["OCOTILLO_LIBRARY_PATH"] = os.pathsep.join(search)
    while True:
        before = _snapshot(roots)
        child = subprocess.Popen(_ocotillo(entry, libraries), env=env)
        try:
            while True:
                time.sleep(0.4)
                if before != _snapshot(roots):
                    print("Source changed, restarting", flush=True)
                    break
                if child.poll() == 0:
                    return
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def main():
    """Dispatch the installed roadrunner command."""
    parser = argparse.ArgumentParser(prog="roadrunner")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("dev", "run and reload a Scheme program"),
        ("build", "package a trusted Scheme application"),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("entry", type=Path)
        command.add_argument(
            "--library-path", action="append", default=[], metavar="DIR"
        )
        if name == "build":
            command.add_argument("-o", "--output", type=Path, default=Path("dist"))
    command = commands.add_parser("serve", help="launch a trusted application build")
    command.add_argument("directory", type=Path)
    command.add_argument("--host")
    command.add_argument("--port", type=int)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.entry, args.output, args.library_path)
        elif args.command == "dev":
            dev(args.entry, args.library_path)
        else:
            launch(args.directory, args.host, args.port)
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"roadrunner: {exc}\n")
