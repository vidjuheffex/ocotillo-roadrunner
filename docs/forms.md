# Submit a form

Use a service as the form action. A browser with JavaScript disabled can submit the same form.

Run `uv run roadrunner dev examples/forms.scm` and open
[the newsletter demo](http://127.0.0.1:8000/). Try submitting a name
without an @ sign. Correct the address, then submit twice. Try the same
steps with JavaScript disabled.

```scheme
(define-app app
  (define-service (subscribe email)
    (if (and (string? email) (memv #\@ (string->list email)))
        (string-append "Thanks, " email "!")
        (invalid 'email "Include an @ sign.")))

  (define-page (index)
    `(html
       (body
         ;; The input name matches the service argument.
         (form (@ (action ,subscribe))
           (label "Email " (input (@ (name "email") (required "required"))))
           (button "Subscribe"))))))
```

In SXML, `@` groups HTML attributes. The surrounding backquote lets
`,subscribe` insert the service value into the HTML `action` attribute.
Roadrunner adds the POST method and a status output. The service receives
the field named `email` as a string. With multiple arguments the names
determine the order. A string result becomes the confirmation message.
Other results display “Submitted.” Return `(invalid 'email message)` to
mark the field and show a public error. Unexpected exceptions stay private.

The page accepts a URL-encoded POST at its own URL. With JavaScript off,
the server renders the page again, including feedback and submitted text
fields. Passwords are never restored automatically. This is a POST response,
so a manual refresh can prompt for resubmission. With JavaScript on, the
browser sends the same POST in the background. It disables submit buttons,
announces progress and ignores stale feedback if the user types during a
request. A failed connection never triggers an automatic retry.

Style the form using `[aria-busy=true]`, its fields using `[aria-invalid=true]`
and its status using `form[data-rr-state=invalid] output`. The states are
`idle`, `pending`, `invalid`, `success` and `error`. No Reactive dependency
or separate client code is required.

Use a direct service reference in a literal page form. Leave `method`,
`enctype` and `onsubmit` to Roadrunner. Each parameter requires exactly
one submitted string. Blank strings are valid. Missing, extra or repeated
fields are rejected. File uploads and multi-select values are unsupported.
The hidden field `__rr_action` is reserved. Conventional forms with URL
strings keep their ordinary behavior.

The server requires a matching Origin header for form submissions and only
accepts actions declared on that page. The service also has its normal
public JSON endpoint. Apply application authorization inside the service.

## Redirects and field feedback

A service can return `(invalid 'title "Please enter a title.")`. Place
`,(feedback 'title)` next to the input to show the message there. Other
messages use the default form output. Native validation responses restore
text fields and single selects whose options have explicit values.

After inserting a row, return `(redirect (url-for issue id))` with the
new ID as a string. A native POST gets a 303 followed by a GET. An enhanced
submission visits the same destination without repeating the write. A direct
JSON service call receives the URL as a string. Destinations must be
root-relative local URLs, such as `/issues/12`.
