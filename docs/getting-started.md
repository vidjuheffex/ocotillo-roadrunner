# Run the counters

Try clicking each button. The counters keep separate scores.

<iframe width="230" height="48" style="border:0" title="Two independent Roadrunner counters" src="../preview/index.html"></iframe>

With [uv](https://docs.astral.sh/uv/) installed, create a project and add Roadrunner. The `reactive` extra gives the buttons their live labels.

```sh
uv init --bare --python 3.13 counters
cd counters
uv add 'ocotillo-roadrunner[reactive]'
```

Save [the counter source](https://github.com/vidjuheffex/ocotillo-roadrunner/blob/main/examples/quickstart.scm) as `app.scm`.

<!-- quickstart -->

```sh
uv run roadrunner dev app.scm
```

Open [127.0.0.1:8000](http://127.0.0.1:8000/). Click either button, then view the page source. Both buttons still say “Clicks 0” in the HTML the server sent.

## Read the template

The backtick starts a Scheme list representing HTML. A comma evaluates an expression inside that list. In `,(counter)` the expression produces a button. In `,count` it supplies the label. The `@` list holds HTML attributes, including the click handler.

## Give each counter a head start

Replace the counter definition with one that accepts a starting value.

```scheme
(define-client (counter start)
  (define-reactive count start)
  `(button (@ (onclick ,(lambda (event) (set! count (+ count 1)))))
     "Clicks " ,count))
```

Then change the page body to `(body ,(counter 5) ,(counter 10))`. Save and refresh. Each button now starts at the value the page gave it.

## Export the page

Stop the server with Ctrl+C. This page needs no server after it loads.

```sh
uv run roadrunner export app.scm -o public
uv run python -m http.server 8080 --bind 127.0.0.1 --directory public
```

Try [the exported page](http://127.0.0.1:8080/). For an app that reads or writes data on the server, try [calling a service](rpc.md) next.

## Run the guide examples

Commands that mention `examples/` run from a [Roadrunner checkout](https://github.com/vidjuheffex/ocotillo-roadrunner).

```sh
git clone https://github.com/vidjuheffex/ocotillo-roadrunner
cd ocotillo-roadrunner
uv run --extra reactive roadrunner dev examples/issues/app.scm
```

Open [Flight](http://127.0.0.1:8000/) to see [layouts](layouts.md), [forms](forms.md) and [scoped styles](styling.md) in a working issue tracker.
