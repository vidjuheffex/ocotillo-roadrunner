# Static sites

Export a site to ordinary files. Interactive components keep working in the
browser, but server procedures need a running application. Try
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

;; Write one HTML file for each slug.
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

For posts stored in files, see [Markdown and posts](content.md).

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
