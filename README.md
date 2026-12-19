# carissa-io-analytics (Python)

Send [Carissa](https://carissa.io) cookie-less analytics events from your Python server. Standard library only, Python 3.9+.

For a web page use the JavaScript package `@carissa-io/analytics` instead: it needs no secret. This one is for your **server** and uses your analytics **credentials**.

```bash
pip install carissa-io-analytics
```

Get the credentials in the Carissa dashboard (your organization → Analytics → a property → Credentials). The secret is shown once. **Never put it in a page, an app or a repository**; keep it in the environment:

```python
import os
from carissa_analytics import Client

analytics = Client(os.environ["CARISSA_CLIENT_ID"], os.environ["CARISSA_CLIENT_SECRET"])
# or set CARISSA_ANALYTICS_CLIENT_ID / CARISSA_ANALYTICS_CLIENT_SECRET and call: Client()

analytics.track("signup", {"plan": "pro"}, user_id="u_1842")   # user_id: your own id of the person (optional)
analytics.track("invoice_paid", {"amount": 49.0, "currency": "USD"})

analytics.track_many([                                         # up to 100, all or nothing
    {"key": "export", "user_id": "u_1", "fields": {"rows": 120}},
    {"key": "login", "method": "password"},
])
```

Fields: up to 50, names `A-Za-z0-9_.-`, values str / number / bool / None (strings up to 255 characters), nothing nested. Each event spends one event of your balance (the free monthly events go first).

## Errors

An analytics call should never break your request, so by default a failure returns `False` and `analytics.last_error` says why (`Carissa answered 402 (analytics_no_credits).`). To get exceptions instead:

```python
analytics = Client(client_id, client_secret, raise_errors=True)   # carissa_analytics.AnalyticsError: .status, .code
```

`analytics.check()` verifies the credentials and returns the balance (`organization_id`, `events_left`, free events left) or `None`.

Options: `host` (default `https://api.carissa.io`), `timeout` in seconds (default 3), `raise_errors`.

The call is synchronous (up to `timeout` seconds). In a web request, send events after the response (a background task or thread) if that matters.

## Develop

```bash
python -m unittest discover -s tests          # with PYTHONPATH=src
python -m build                                # needs: pip install build
```

MIT.
