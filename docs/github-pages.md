# Deploy to GitHub Pages

For a project at `https://owner.github.io/project/`, use
`--base-path /project/`. For a custom domain served at its root, omit the
flag. See [static hosting](static-sites.md) for the general deployment model.

Here is a workflow for a site repository with a locked uv project containing
an export-capable Roadrunner and a `site.scm` entry. Select GitHub Actions
as the repository's Pages source. Save this as `.github/workflows/pages.yml`
and adjust the entry path as needed.

```yaml
name: Publish site
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: pages
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d
        with:
          python-version: "3.12"
      - run: uv run --locked roadrunner export site.scm -o public --base-path "/${{ github.event.repository.name }}/"
      - uses: actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9
        with:
          path: public
  deploy:
    needs: build
    runs-on: ubuntu-latest
    permissions:
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346
```
