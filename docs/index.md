Roadrunner is a multitier, full-stack web framework for [Ocotillo Scheme](https://github.com/vidjuheffex/ocotillo).
You write server procedures, HTML templates, and browser interactions in the
same Scheme program. Roadrunner renders HTML on the server and uses Ocotillo
to compile the browser code to JavaScript.

## Overview

Enter a name and click **Greet**. The browser calls a Scheme procedure on
the server and displays its reply without reloading the page.

<!-- overview -->

Save this as `app.scm` and run it with [uv](https://docs.astral.sh/uv/).

```sh
uv run --with 'ocotillo-roadrunner[reactive]' roadrunner dev app.scm
```

Open [the greeting page](http://127.0.0.1:8000/). To follow the request
from the button to the server, see [Calling a service](rpc.md).
