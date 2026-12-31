# Styling

Import [Ocotillo CSS](https://vidjuheffex.github.io/ocotillo-css/) with
`(css)` and use a style directly in a class attribute. A server-only page
needs no Reactive dependency, JavaScript or separate CSS build command.

## A scoped component

```scheme
(import (scheme base) (css) (roadrunner))

(define-app app
  (define-style chip
    (display inline-block)
    (padding .25rem .65rem)
    (border-radius 1rem)
    (background "#edf0ff")
    ("&:hover" (background "#dedcff")))

  ;; Roadrunner substitutes the generated class name for chip.
  (define (badge text)
    `(span (@ (class ,chip)) ,text))

  (define-page (index)
    `(html (body (h1 "Inbox") ,(badge "Unread")))))

(serve app)
```

Save this as `inbox.scm` and run `uv run roadrunner dev inbox.scm`.
Inspect the span to see its generated class. The document includes a head
with the stylesheet link. Roadrunner also preserves existing head content.

Declare document-wide rules explicitly inside `define-app`. For example,
`(styles (rule "body" (font "1rem system-ui")))` applies to every page.
You can also import a complete stylesheet and write `(styles flight)`.

## Composition and conditions

Combine style values with strings, lists and conditional expressions.
Roadrunner skips false entries and keeps the first occurrence of each name.

```scheme
(define-style primary (background "navy") (color white))
(define-style busy (opacity .6) (cursor wait))

(define (save-button busy?)
  `(button (@ (class ,(list "save" primary (and busy? busy))))
     "Save"))
```

As in ordinary HTML, the cascade resolves conflicting properties. Class
list order does not affect priority. Use CSS composition to place a group
of declarations at a particular position, as in
`(define-style compact ,primary (padding .25rem))`.

## Live custom properties

Use `--extra reactive` for client views. Place these declarations inside
`define-app`. The client receives the generated class names for styles
referenced in its class expressions. No CSS compiler runs in the browser.

```scheme
(define-style swatch
  (background (var --fill "#4339bd"))
  (color white)
  (padding 1rem))
(define-style selected (outline 2px solid "orange"))

(define-client (switch-color)
  (define-reactive warm? #f)
  `(button (@ (class ,(list swatch (and warm? selected)))
              (ref ,(css-vars (--fill (if warm? "#a02341" "#4339bd"))))
              (onclick ,(lambda (event) (set! warm? (not warm?)))))
     "Switch color"))
```

Mount it with `,(switch-color)` in the page body. Each `css-vars` entry
pairs a literal custom property name with an expression. Use strings
with explicit units, numbers for unitless values, or `#f` to remove a
property. The ref installs its watches after hydration and removes its
properties and subscriptions on disposal. CSS fallbacks cover the first
server render.

## Delivery

Styles declared directly inside `define-app` and global `styles` declarations
form one application sheet in declaration order. Identical serialized rules
share a class and identical fragments appear once. A production build writes
CSS under `styles/`, records its SHA-256 digest in the manifest and verifies
the file at launch. The URL under `/_rr/` has a one-year immutable cache
lifetime. Use root-relative URLs for fonts and images served by `static-route`.

Server helpers can return styles too.

```scheme
(define (tint color) (style (background ,color)))
(define (notice message)
  `(aside (@ (class ,(tint "lavender"))) ,message))
```

A style first encountered during rendering, including a top-level or imported
style outside the application sheet, goes into a deduplicated inline
`<style>` for that response. It creates no server route. If your content
security policy disallows inline CSS, declare the fixed variants inside
`define-app` or include imported styles in `(styles ...)`. Keep CSS source
trusted and choose dynamic values from known options. For live values such
as percentages, use custom properties.

For manual delivery, `(define-styles theme chip)` registers a separate
sheet, `,(style-link theme)` places its link, and `(style-class chip)`
returns a class string. These remain available for layouts that select
different sheets per page.

[Flight](layouts.md#issue-tracker) combines global rules, scoped status chips
and a reactive progress bar in one sheet.
