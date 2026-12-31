# Markdown and posts

Use the `content` extra to turn Markdown into SXML and load a directory of
posts. Try the journal from a checkout. Stop the server before exporting.

```sh
uv run --locked --extra content roadrunner dev examples/journal/site.scm
uv run --locked --extra content roadrunner export examples/journal/site.scm -o public
```

The optional `content` extra supplies CommonMark, YAML and syntax highlighting.
Import `(roadrunner content)` independently of the web framework. For a CMS
or a string, use `markdown->sxml` directly.

```scheme
(import (scheme base) (roadrunner content))

;; Splice the paragraphs into the article as siblings of the heading.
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

[Export the journal](static-sites.md) or [build a server bundle](deployment.md).
