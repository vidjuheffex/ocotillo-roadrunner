<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/vidjuheffex/ocotillo-roadrunner/main/docs/assets/logo-dark.png">
    <img alt="Ocotillo" width="160" src="https://raw.githubusercontent.com/vidjuheffex/ocotillo-roadrunner/main/docs/assets/logo.png">
  </picture>
</p>

# Ocotillo Roadrunner

Roadrunner is a multitier, full-stack web framework for [Ocotillo Scheme](https://github.com/vidjuheffex/ocotillo).
You can use it to build web applications, HTTP APIs, and static sites.

You describe pages with SXML, a way to represent HTML as Scheme lists.
Roadrunner renders those pages on the server or at build time. If a page
needs interactive controls, you can write their event handlers in Scheme
too. Ocotillo compiles that code to JavaScript for the browser.

This page uses the same counter twice. Each button keeps its own count.

```scheme
(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter)
    (define-reactive count 0)
    `(button
       (@ (onclick
            ,(lambda (e)
               (set! count
                 (+ count 1)))))
       "Clicks " ,count))

  (define-page (index)
    `(html
       (body ,(counter) ,(counter)))))

(serve app)
```

[Try it live](https://vidjuheffex.github.io/ocotillo-roadrunner/getting-started/) · [Start a project](docs/getting-started.md) · [API reference](https://vidjuheffex.github.io/ocotillo-roadrunner/api-reference/)

## Run from this checkout

With [uv](https://docs.astral.sh/uv/) installed, run one example at a time and open http://127.0.0.1:8000/.

```sh
uv run --extra reactive roadrunner dev examples/quickstart.scm
```

| Example | What to try |
| --- | --- |
| [Greeting](examples/greeting.scm) | [Call a server procedure](docs/rpc.md) from a click handler. |
| [Newsletter](examples/forms.scm) | [Submit a form](docs/forms.md) with JavaScript disabled. |
| [Flight](examples/issues/app.scm) | Filter issues, edit one in two tabs and [inspect the layout](docs/layouts.md). |
| [Field notes](examples/site.scm) | [Export a static site](docs/static-sites.md) with `uv run roadrunner export examples/site.scm -o public`. |

For a server application, [build a bundle](docs/deployment.md) with the Python program and compiled browser modules.

[Testing and releases](docs/development.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
