.PHONY: reactive-dev test demo reference docs docs-serve dist check-wheel check
.PHONY: release-initial release-patch release-minor release-major

test:
	uv run --locked ruff check src tests
	uv run --locked --extra content python -m unittest discover -s tests -v

reactive-dev:
	uv sync --locked --inexact
	uv pip install --no-deps --editable ../ocotillo-reactive

demo:
	uv run --locked ocotillo examples/hello.scm

reference:
	uv run --locked ocotillo docs --source src/ocotillo_roadrunner/scheme --output docs/api-reference.md
	uv run --locked --extra reactive roadrunner export examples/quickstart.scm -o build/preview

docs: reference
	uvx --from mkdocs==1.6.1 --with pygments==2.19.2 mkdocs build --strict

docs-serve: reference
	uvx --from mkdocs==1.6.1 --with pygments==2.19.2 mkdocs serve --strict

dist:
	uv build

check-wheel: dist
	sh tools/check-wheel.sh

check: test docs check-wheel

release-initial release-patch release-minor release-major:
	sh tools/release.sh $(@:release-%=%) $(ARGS)
