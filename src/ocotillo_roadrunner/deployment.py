"""Application initialization for ahead-of-time builds and their launchers."""

import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from contextvars import ContextVar
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import ocotillo

from .urls import SiteURLs

current = ContextVar("roadrunner_deployment", default=None)


def digest(data):
    """Return a stable fingerprint of an asset's exact bytes."""
    return sha256(data).hexdigest()


def inventory(root):
    """List bundle files so a rebuild cannot silently discard unrelated files."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path != root / "manifest.json" and (path.is_symlink() or not path.is_dir())
    )


def _check_public(directory, names):
    """Reject links and special files instead of dereferencing them during copy."""
    for name in names:
        path = Path(directory) / name
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"unsupported static file: {path}")
    return []


class Deployment:
    """A single build or launch, scoped to the compiled entry point."""

    exporting = False

    def __init__(self, root, *, building=False, library_path=(), urls=None):
        self.urls = urls or SiteURLs()
        self.root = root
        self.building = building
        self.library_path = library_path
        self.server = None
        self.modules = {}
        self.static = {}
        self.styles = {}
        self.views = {}
        self.renderers = {}
        self.sources = {}
        self.metadata = {
            "format": 1,
            "ocotillo": ocotillo.__version__,
            "roadrunner": version("ocotillo-roadrunner"),
        }
        self.manifest = root / "manifest.json"
        if building:
            self.saved = {}
        else:
            self.saved = json.loads(self.manifest.read_text(encoding="utf-8"))
            for key, value in self.metadata.items():
                if self.saved.get(key) != value:
                    raise ValueError(
                        f"incompatible {key} version, rebuild the application"
                    )

    def stylesheet(self, url, data):
        """Package a sheet once and verify the relocated copy before serving."""
        if self.server is not None:
            raise ValueError("styles must be declared before serve")
        if url in self.styles:
            return
        file = self.root / "styles" / url.rsplit("/", 1)[1]
        if self.building:
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(data)
        elif file.read_bytes() != data:
            raise ValueError(f"modified stylesheet: {url}")
        self.styles[url] = digest(data)

    def module(self, path, source, compile_js):
        """Compile once during packaging or load the matching file at launch."""
        if self.server is not None:
            raise ValueError("client modules must be declared before serve")
        if path in self.modules:
            raise ValueError(f"duplicate client module: {path}")
        source_hash = digest(source.encode())
        if self.building:
            data = compile_js().encode()
            fingerprint = digest(data)
            stem = path.removesuffix(".mjs")
            url = f"{stem}.{fingerprint[:16]}.mjs"
            file = self.root / "modules" / url[1:]
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        else:
            entry = self.saved["modules"].get(path)
            if not entry or entry["source"] != source_hash:
                raise ValueError(f"unbuilt client module: {path}")
            url = entry["url"]
            if url != f"{path.removesuffix('.mjs')}.{entry['sha256'][:16]}.mjs":
                raise ValueError(f"invalid client URL: {path}")
            data = (self.root / "modules" / url[1:]).read_bytes()
            fingerprint = digest(data)
            if fingerprint != entry["sha256"]:
                raise ValueError(f"modified client module: {path}")
        self.modules[path] = {"url": url, "source": source_hash, "sha256": fingerprint}
        return data.decode()

    def renderer(self, page, source):
        """Collect trusted page programs at build time, or reuse a compiled entry."""
        key = digest(source.encode())
        self.views[page] = key
        if self.building:
            self.sources[key] = source
            return False
        if self.saved.get("views", {}).get(page) != key or key not in self.renderers:
            raise ValueError(f"unbuilt server view: {page}")
        return self.renderers[key]

    def _build_views(self):
        """Build all renderers together so they share compiled dependencies."""
        with tempfile.TemporaryDirectory(dir=self.root.parent) as work:
            command = [
                sys.executable,
                "-m",
                "ocotillo",
                "build",
                "-o",
                str(self.root / "views"),
            ]
            for directory in self.library_path:
                command.extend(["--library-path", str(directory)])
            for key, source in self.sources.items():
                entry = Path(work) / f"{key}.scm"
                entry.write_text(source, encoding="utf-8")
                command.append(str(entry))
            # The app launcher selects its prebuilt tree for child processes.
            # This build needs source libraries from the original project.
            env = os.environ.copy()
            env.pop("OCOTILLO_PREBUILT", None)
            subprocess.run(command, check=True, env=env)

    def _load_views(self):
        """Load trusted prebuilt views before the app selects its own library tree."""
        root = self.root / "views"
        programs = json.loads((root / "ocotillo.json").read_text(encoding="utf-8"))
        expected = set(self.saved["views"].values())
        for program in programs["programs"]:
            key = Path(program["source"]).stem
            path = root / program["file"]
            if key not in expected or path.parent != root or not path.is_file():
                raise ValueError("invalid server view entry")
            self.renderers[key] = runpy.run_path(str(path), run_name="__main__")[
                "render"
            ]

    def static_directory(self, prefix, directory):
        """Snapshot explicitly mounted directories and resolve them after relocation."""
        if self.server is not None:
            raise ValueError("static routes must be declared before serve")
        if prefix in self.static:
            raise ValueError(f"duplicate static prefix: {prefix}")
        relative = f"static/{len(self.static)}"
        target = self.root / relative
        if self.building:
            source = directory.resolve(strict=True)
            if self.root.is_relative_to(source):
                raise ValueError("build output cannot be inside a static directory")
            shutil.copytree(source, target, ignore=_check_public)
        elif self.saved["static"].get(prefix) != relative:
            raise ValueError(f"unbuilt static route: {prefix}")
        self.static[prefix] = relative
        return target

    def initialize(self):
        """Run the Ocotillo launcher and intercept the application's serve call."""
        token = current.set(self)
        previous = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            if self.saved.get("views"):
                self._load_views()
            launcher = self.root / "server" / "__main__.py"
            if not launcher.is_file():
                raise ValueError("missing application launcher")
            runpy.run_path(str(launcher.parent), run_name="__main__")
        finally:
            sys.dont_write_bytecode = previous
            current.reset(token)
        if self.server is None:
            raise ValueError("application entry must call (serve app)")
        if self.sources:
            self._build_views()
        app, host, port = self.server
        manifest = dict(
            self.metadata,
            modules=self.modules,
            static=self.static,
            routes=app.routes,
            files=inventory(self.root),
        )
        if self.styles:
            manifest["styles"] = self.styles
        if self.views:
            manifest["views"] = self.views
        if self.building:
            self.manifest.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
        elif manifest != self.saved:
            raise ValueError(
                "application declarations changed, rebuild the application"
            )
        return app, host, port
