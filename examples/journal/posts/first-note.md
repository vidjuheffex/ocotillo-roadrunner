---
title: A small Scheme procedure
date: 2026-12-30
tags: [scheme]
---

A procedure can take another procedure as an argument. Here we apply
`square` to each number in a list.

```scheme
(define (square n) (* n n))

(map square '(1 2 3 4))
;; ⇒ (1 4 9 16)
```

Try replacing **square** with `number->string`.
