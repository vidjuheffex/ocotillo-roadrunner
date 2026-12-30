#!/bin/sh
# Exercise the installed library, not the source checkout.
set -eu
version=$(uv version --short)
project_python=$(uv python find --show-version)
wheel="$PWD/dist/ocotillo_roadrunner-$version-py3-none-any.whl"
test -f "$PWD/dist/ocotillo_roadrunner-$version.tar.gz"
test -f "$wheel"
consumer=$(mktemp -d)
trap 'rm -rf "$consumer"' EXIT
cp -R tests examples "$consumer/"
unset OCOTILLO_LIBRARY_PATH PYTHONPATH
export UV_PYTHON="$project_python"
cd "$consumer"
# Test the bare wheel import, then exercise the same HTTP integration suite.
uv run --isolated --with "$wheel" python -c 'import ocotillo; assert ocotillo.eval("(import (scheme base) (roadrunner)) (text-response \"hello\")").body == b"hello"'
uv run --isolated --with "$wheel" --with 'ocotillo-roadrunner[content]' --with 'httpx>=0.28,<1' python -m unittest discover -s tests -v
