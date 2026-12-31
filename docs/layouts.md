# Layouts and navigation

A layout is an ordinary Scheme procedure. Pass the changing template as
its last argument so Roadrunner can discover forms and event handlers.

```scheme
(define (layout name content)
  `(html (head (title ,name))
         (body (header (a (@ (href ,(url-for index))) "Flight"))
               ,content)))

;; Only the contents of main vary between these pages.
(define-page (create) "/new"
  (layout "New issue"
    `(main
       (h1 "New issue")
       (form (@ (action ,create-issue))
         (label "Title" (input (@ (name "title"))))
         ,(feedback 'title)
         (button "Create issue")))))
```

A literal `main` on a server-rendered page enables enhanced navigation.
For ordinary same-origin links between compatible pages, Roadrunner replaces
the main region, updates the document title, moves focus and supports Back
and Forward. The header and other shared elements stay mounted. The browser
loads a fresh document if the surrounding markup differs or either page
includes additional scripts. Modified clicks,
fragment links and downloads retain browser behavior. All routes also work
as direct requests. A page may return an explicit response such as
`(sxml-response missing-page 404)`.

## Reactive layouts

Run `uv run --extra reactive roadrunner dev examples/navigation.scm`. Click both counters, open Notes, type a draft and use
Back and Forward. The shared counter keeps its value. Each page visit gets
a fresh counter and the draft starts empty.

```scheme
;; Inside define-app, with counter declared by define-client.
(define (layout title content)
  `(html
     (head (title ,title))
     (body
       (header ,(counter "Shared")
               (a (@ (href ,(url-for index))) "Home")
               (a (@ (href ,(url-for notes))) "Notes"))
       ,content)))

(define-page (index)
  (layout "Home" `(main (h1 "Home") ,(counter "Home"))))

(define-page (notes)
  (layout "Notes" `(main (h1 "Notes") ,(counter "Notes"))))
```

Put shared components outside `main` and page-specific components inside.
Define the layout procedure inside `define-app` so the compiler can discover
its literal component calls. A retained component keeps its DOM nodes,
subscriptions and local state. Its mount hook runs only on the first visit.
Keep references to page-specific elements inside page-specific components.

Roadrunner compares the original server markup outside `main` with the
destination, including component identities and inputs. Changes made in
the browser to a shared counter do not affect that comparison. On a match,
Roadrunner loads the destination module, runs outgoing component cleanup,
replaces `main` and hydrates the new views. A different layout or changed
shared inputs cause a regular page load. Page-level client setup, event
handlers or reactive bindings outside component lifetimes also use a full
load. Handlers inside components are supported.

## Issue tracker

From the repository root, run `uv run --extra reactive roadrunner dev examples/issues/app.scm`
and open [Flight](http://127.0.0.1:8000/). Switch between active and closed counts to see [reactive styling](styling.md#live-custom-properties).
Create an issue, change its priority, then filter the list. The filters live
in the URL. Try opening an issue in two tabs. After one tab saves, a write
with the older revision fails. Reload the older tab to see the new version.

The tracker creates `roadrunner-issues.sqlite3` in the server's working
directory. A build includes the stylesheet and browser modules. The database
stays separate. This is a shared local demo with no accounts or permissions.
