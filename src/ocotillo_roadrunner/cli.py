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

from ocotillo import libraries as resolver

from .deployment import Deployment, inventory
from .transport import serve


def _ocotillo(entry, libraries, *options):
    command = [sys.executable, "-m", "ocotillo", *options]
    for library in libraries:
        command.extend(["--library-path", str(library)])
    return [*command, str(entry)]


def compile_entry(entry, root, libraries, factory=Deployment):
    """Compile and initialize an application in a private staging directory."""
    subprocess.run(
        _ocotillo(entry, libraries, "build", "-o", str(root / "server")), check=True
    )
    # Generated view files live outside the source project. Resolve
    # imports from the application entry before its launcher runs.
    settings = resolver.source_settings(entry, library_path=libraries)
    deployment = factory(
        root,
        building=True,
        library_path=settings.library_path + settings.package_path,
    )
    deployment.initialize()
    return deployment


def install_directory(root, output):
    """Swap a staged directory into place, restoring the prior tree on failure."""
    previous = root.parent / "previous"
    if output.exists():
        output.rename(previous)
    try:
        root.rename(output)
    except OSError:
        if previous.exists():
            previous.rename(output)
        raise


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
        deployment = compile_entry(entry, root, libraries)
        install_directory(root, output)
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
                if name == "pyproject.toml" or name.endswith((".sld", ".scm", ".ss", ".md", ".markdown")):
                    file = Path(directory) / name
                    try:
                        files[file] = file.stat().st_mtime_ns
                    except FileNotFoundError:
                        pass
    return files


def dev(entry, libraries, port=None):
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
    env["RR_DEV_ENTRY"] = str(entry)
    if port is not None:
        if not 1 <= port <= 65535:
            raise ValueError("dev: expected port in 1–65535")
        env["RR_DEV_PORT"] = str(port)
    with tempfile.TemporaryDirectory() as temp:
        env["RR_DEV_ADDRESS"] = str(Path(temp) / "port")
        _supervise(entry, libraries, env)


def _supervise(entry, libraries, env):
    """Rediscover configured Scheme roots on each generation."""
    command = [sys.executable, "-m", "ocotillo_roadrunner.development", *libraries]
    project = next(
        (
            p / "pyproject.toml"
            for p in entry.parents
            if (p / "pyproject.toml").is_file()
        ),
        None,
    )
    env["RR_DEV_ROOTS"] = str(Path(env["RR_DEV_ADDRESS"]).with_name("roots"))
    extra = Path(env["RR_DEV_ROOTS"])
    while True:
        roots = {entry.parent, *(Path(p).resolve() for p in libraries)}
        try:
            settings = resolver.source_settings(entry, library_path=libraries)
            roots.update(settings.library_path + settings.package_path)
        except (resolver.Error, ValueError, OSError):
            # The child reports the configuration error to the browser.
            pass
        extra.write_text("")
        before = _snapshot(roots)
        config = project.stat().st_mtime_ns if project and project.exists() else None
        env["RR_DEV_GENERATION"] = str(time.time_ns())
        child = subprocess.Popen(command, env=env)
        try:
            while True:
                time.sleep(0.4)
                # A program can pass additional paths to compile-client-module.
                discovered = {Path(p) for p in extra.read_text().splitlines()} - roots
                if discovered:
                    roots.update(discovered)
                    before.update(_snapshot(discovered))
                modified = (
                    project.stat().st_mtime_ns if project and project.exists() else None
                )
                if config != modified or before != _snapshot(roots):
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
        ("export", "render a static site for a file host"),
        ("build", "package a trusted Scheme application"),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("entry", type=Path)
        command.add_argument(
            "--library-path", action="append", default=[], metavar="DIR"
        )
        if name == "dev":
            command.add_argument("--port", type=int)
        if name == "export":
            command.add_argument("--base-path", default="/", help="site prefix, e.g. /my-project/")
            command.add_argument("--path", action="append", default=[], help="concrete page URL")
        if name in ("build", "export"):
            command.add_argument("-o", "--output", type=Path, default=Path("dist"))
    command = commands.add_parser("serve", help="launch a trusted application build")
    command.add_argument("directory", type=Path)
    command.add_argument("--host")
    command.add_argument("--port", type=int)
    args = parser.parse_args()
    try:
        if args.command == "export":
            from .export import export_site

            export_site(args.entry, args.output, args.library_path, args.base_path, args.path)
        elif args.command == "build":
            build(args.entry, args.output, args.library_path)
        elif args.command == "dev":
            dev(args.entry, args.library_path, args.port)
        else:
            launch(args.directory, args.host, args.port)
    except KeyboardInterrupt:
        return 130
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"roadrunner: {exc}\n")
