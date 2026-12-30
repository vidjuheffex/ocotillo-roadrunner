;; Shared document rules and two independent component styles.
(define-library (flight)
  (export flight centered-row)
  (import (scheme base) (css))
  (begin
    ;; A comma selects Scheme evaluation. Without it, even display, flex and
    ;; var are CSS vocabulary. No Scheme bindings for CSS properties are needed.
    (define ink "#1c263f")
    (define danger "#a02341")

    (define-style centered-row
      (display flex)
      (align-items center))

    (define-style surface
      (background white)
      (border 1px solid (var --line))
      (border-radius 1rem)
      (box-shadow 0 .25rem 1.2rem "#16295a07"))

    ;; Composition happens where the style appears, in declaration order.
    ;; A nested state applies to each selector in the group.
    (define-style primary
      (border none)
      (border-radius .6rem)
      (padding .7rem 1.1rem)
      (background (var --blue))
      (color white)
      (font inherit)
      (font-weight 600)
      (cursor pointer)
      ("&:hover"
        (background "#32299d")
        (text-decoration none)))

    (define flight
      (stylesheet
        ;; Keep CSS custom properties in CSS. Here ink is a Scheme value
        ;; shared by two declarations, while (var --ink) is a browser lookup.
        (rule ":root"
          (color-scheme light)
          (font "16px/1.5 system-ui, sans-serif")
          (color ,ink)
          (background "#f6f7fb")
          (--ink ,ink)
          (--blue "#4339bd")
          (--line "#dce0ed")
          (--muted "#5b657d"))

        (rule "*" (box-sizing border-box))
        (rule "body, h1, h2, ul" (margin 0))
        (rule "a"
          (color (var --blue))
          (text-decoration none)
          (font-weight 600)
          ("&:hover" (text-decoration underline)))
        (rule ":focus-visible"
          (outline 3px solid "#887df8")
          (outline-offset 3px))

        ;; Shared layout
        (rule "header"
          (background white)
          (border-bottom 1px solid (var --line)))
        (rule "nav, main"
          (width (min 62rem 92%))
          (margin auto))
        (rule "nav, .brand, .tools, .filters, .pair" ,centered-row)
        (rule "nav, .tools"
          (justify-content space-between)
          (gap 1rem)
          (flex-wrap wrap))
        (rule "nav" (min-height 5rem))
        (rule ".brand"
          (color (var --ink))
          (font-weight 800)
          (font-size 1.4rem)
          (letter-spacing -.04em)
          (gap .55rem))
        (rule ".brand span"
          (background (var --blue))
          (color white)
          (width 1.6em)
          (text-align center)
          (border-radius .5rem))
        (rule "button, .primary" ,primary)
        (rule "button:disabled" (opacity .6) (cursor progress))
        (rule "main"
          (padding-block (clamp 2rem 5vw 4rem))
          (outline none)
          ("&:focus" (outline none)))

        ;; Typography and filter controls
        (rule "h1"
          (font-size (clamp 2rem 5vw 2.8rem))
          (letter-spacing -.035em)
          (margin-bottom 1.4rem))
        (rule "small"
          (color (var --muted))
          (font-size .875rem)
          (font-weight 550)
          (font-variant-numeric tabular-nums))
        (rule "h1 small"
          (background "#e4e7f2")
          (border-radius 1rem)
          (padding .25rem .65rem)
          (vertical-align middle)
          (letter-spacing 0))
        (rule ".filters" (gap .2rem) (flex-wrap wrap))
        (rule ".filters small" (margin-right .5rem))
        (rule ".filters a"
          (border-radius .5rem)
          (font-size .9rem)
          (padding .4rem .65rem)
          (color (var --muted)))
        (rule ".filters a[aria-current]"
          (background "#e6e4ff")
          (color (var --blue)))

        ;; The list, empty state and editor share a surface. Keep the group
        ;; intact so its position in the cascade is obvious.
        (rule "ul, .empty, .editor > form" ,surface)
        (rule "ul, .empty" (overflow hidden) (margin-top 1.4rem) (list-style none) (padding 0))
        (rule ".empty" (padding 4rem 1.2rem) (text-align center))
        (rule ".empty span" (font-size 2rem) (color (var --blue)))
        (rule ".empty p, details p" (color (var --muted)))
        (rule ".empty h2" (letter-spacing -.04em) (margin-bottom .6rem))
        (rule "li + li" (border-top 1px solid (var --line)))
        (rule ".row"
          (display grid)
          (grid-template-columns 4rem 1fr 6rem 6rem)
          (align-items center)
          (gap .8rem)
          (padding 1.15rem 1.4rem)
          (color (var --ink)))
        (rule ".row strong, output" (overflow-wrap anywhere))
        (rule ".row:hover" (background "#f7f8ff"))
        (rule ".row:hover strong" (color (var --blue)))

        ;; CSS strings need actual quotes in the output. In contrast, Scheme
        ;; strings such as "#dda13a" supply literal CSS tokens without quotes.
        (rule ".rank" (font-size .85rem))
        (rule ".rank" (color (var --muted)))
        (rule ".rank::before"
          (content (quoted ""))
          (display inline-block)
          (width .6rem)
          (height .6rem)
          (border-radius 50%)
          (background "#dda13a")
          (margin-right .45rem))
        (rule "[data-level=High]::before" (background "#ce4651"))
        (rule "[data-level=Low]::before" (background "#8294b3"))
        ;; Editing and validation
        (rule ".editor" (max-width 42rem))
        (rule ".editor h1" (margin-top .7rem))
        (rule ".editor > form" (padding (clamp 1rem 4vw 2rem)))
        (rule ".fields, label" (display grid))
        (rule ".fields" (gap 1.2rem) (margin-bottom 1.6rem))
        (rule "label"
          (flex 1)
          (gap .4rem)
          (font-weight 600)
          (font-size .95rem)
          (min-width 0))
        (rule ".pair" (gap 1rem))
        (rule "input, select, textarea"
          (width 100%)
          (min-width 0)
          (font "400 1rem/1.5 system-ui")
          (color inherit)
          (background white)
          (border 1px solid "#bfc6da")
          (padding .7rem)
          (border-radius .5rem))
        (rule "textarea" (resize vertical))
        (rule "details" (margin-top 2rem))
        (rule "summary" (cursor pointer) (color ,danger))
        (rule ".danger, .danger:hover" (background ,danger))
        (rule "output" (display block) (margin-top .8rem))
        (rule "output:empty" (display none))
        (rule "output[data-rr-field]" (margin-top -.9rem))
        (rule "[data-rr-state=invalid] output, [data-rr-state=error] output"
          (color ,danger))
        (rule "[aria-invalid=true]" (border-color ,danger))

        ;; Media conditions and selectors use native CSS syntax. Slashes in
        ;; grid-area are ordinary tokens. There is no implicit pixel conversion.
        (media "(max-width: 38rem)"
          (rule ".row"
            (grid-template-columns 1fr auto auto)
            (gap .6rem)
            (padding 1rem))
          (rule ".row strong" (grid-area 1 / 1 / 2 / 4))
          (rule ".filters a" (padding-inline .45rem)))))))
