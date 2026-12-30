# Flight styling

Run `uv run --extra reactive roadrunner dev examples/issues/app.scm`.
Create an issue, set its status to Active and click the progress bar to
switch between active and closed counts.

- [flight.sld](flight.sld) defines global rules and the shared row style.
- [app.scm](app.scm) includes the global rules with `(styles flight)`.
  The status chip and progress bar use local styles directly in `class`.
  Switch metrics to see the conditional class and the `--share` and
  `--tone` custom properties change.
- [Styling](../../docs/styling.md) explains the APIs and caching.
