# Static sites

Use the same Scheme entry point for development and static hosting. Try
[Field notes](https://github.com/vidjuheffex/ocotillo-roadrunner/blob/main/examples/site.scm)
from a Roadrunner checkout.

```sh
uv run --locked roadrunner dev examples/site.scm
```

Stop the development server, then preview the exported files.

```sh
uv run --locked roadrunner export examples/site.scm -o public
uv run python -m http.server 8080 --bind 127.0.0.1 --directory public
```

Open [the home page](http://127.0.0.1:8080/) and follow a link to an article.
The file server needs only the contents of `public/`. The default output
directory is `dist/`. Keep it separate from Python distributions and
[application bundles](deployment.md).

## Pages and collections

Each literal GET route is rendered once. Parameterized routes need an
explicit set of URLs. Put the following inside `define-app` and supply a list
of article slugs in `slugs`.

```scheme
(define-page (article request) "/articles/{slug}"
  `(html (body (h1 ,(request-path-param request "slug")))))

(static-paths (map (lambda (slug) (url-for article slug)) slugs))
```

Alternatively, repeat `--path /articles/first --path /articles/second` on the
command line. Paths are local URLs prior to adding the site prefix. Query
strings and fragments cannot identify separate files. The exporter does
not crawl links. An unenumerated parameterized route fails the export.

| GET response | Output |
| --- | --- |
| HTML at `/` | `index.html` |
| HTML at `/articles/first` | `articles/first/index.html` |
| HTML at `/404.html` with status 200 | `404.html` |
| XML at `/feed.xml` or plain text at `/robots.txt` | The named file |
| A directory mounted at `/images` | Files under `images/` |

Write feeds, sitemaps and other files with ordinary GET handlers. Choose
a filename extension the host serves with the correct media type. HTTP
headers do not travel with files. Use a UTF-8 charset declaration in HTML.

## Markdown and posts

Try the journal from a Roadrunner checkout.

```sh
uv run --locked --extra content roadrunner dev examples/journal/site.scm
uv run --locked --extra content roadrunner export examples/journal/site.scm -o public
```

The optional `content` extra supplies CommonMark, YAML and syntax highlighting.
Import `(roadrunner content)` independently of the web framework. For a CMS
or a string, use `markdown->sxml` directly.

```scheme
(import (scheme base) (roadrunner content))

(define (article title markdown)
  `(article (h1 ,title) ,@(markdown->sxml markdown)))
```

The result of `markdown->sxml` is a list of SXML children. Raw HTML becomes
text. Fenced code with a recognized language produces Pygments token spans
at build time. Unknown languages fall back to plain code. Style the tokens
with regular CSS, for example `(rule "pre .k" (color "purple"))`.

For local posts, put Markdown files in one directory. A file named
`first-note.md` can start with optional YAML metadata.

```markdown
---
title: A small Scheme procedure
date: 2026-12-30
tags: [scheme]
draft: false
---

Here is the **first** note.
```

```scheme
(define posts (collection "examples/journal/posts"))
(define first (find-post posts "first-note"))
(define body (post-body first))
```

Paths are relative to the working directory. The reader handles top-level
`.md` and `.markdown` files, skips hidden files and drafts, and sorts by
descending date, then ascending slug. Undated posts come last. The filename
stem supplies the default slug and title. Set `slug` to preserve a published
URL. Duplicate slugs are errors. `find-post` returns `#f` for a missing slug.
Read fields with `post-slug`, `post-title`, `post-date`, `post-tags` and
`post-body`. Dates are ISO strings or `#f`. To mix in a Scheme-authored post,
use `(make-post slug title date tags body)` with a list of SXML children.

Development watches Markdown under the entry directory. A standalone
server build reads collections during initialization, so deploy its content
directory alongside it. Static exports need only the generated files.

## What runs at build time

The exporter executes the trusted entry point and GET handlers. Use read-only
data sources and keep writes out of rendering code. There is no sandbox for
Scheme side effects. Every exported file is public. A static mount publishes
its entire directory. Keep secrets and source files outside those directories.

Server services, POST handlers, redirects, responses with cookies, private or
no-store responses and non-200 statuses fail the export. Plain HTML pages,
including those with a `main`, do not load Roadrunner navigation JavaScript.
Links make ordinary document requests. To keep interactive components, run
`uv run --locked --extra reactive roadrunner export examples/navigation.scm`.
The page includes its initial markup and a fingerprinted browser module.
State lasts until the document unloads. No Scheme server runs on the host.

An export builds in a temporary directory. On success it replaces an empty
directory or an unchanged earlier export. The `.roadrunner-export` file records a
fingerprint of the public files for this check. Keep it locally. If you edit
generated files, choose another output path to preserve your changes.

## Hosting at the domain root or a subpath

Serve the exported directory with any static server that supports directory
indexes. For a site at `https://example.org/`, use the default base path.

```sh
uv run roadrunner export examples/site.scm -o public
python -m http.server 8000 --directory public
```

For `https://example.org/docs/v2/`, mount the same output directory at
`/docs/v2/` on your server or reverse proxy. Build with that public prefix.

```sh
uv run roadrunner export examples/site.scm -o public --base-path /docs/v2/
```

The prefix changes public URLs. It leaves route declarations and the output
directory layout alone. A link to `/notes` becomes `/docs/v2/notes/` when
the exporter writes `notes/index.html`. The exporter
prefixes root-relative links and asset references in generated HTML and
`url()` references in generated CSS. Links to HTML directories receive a
trailing slash. Absolute and protocol-relative URLs stay as written. Use
relative paths within copied stylesheets. Copied files, JavaScript strings
and feed contents are not rewritten. For a domain served at its root,
omit `--base-path` and rebuild.

For a provider-specific example, see [Deploy to GitHub Pages](github-pages.md).
