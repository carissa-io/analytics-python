"""Cookie-less analytics for Carissa from your server.

    from carissa_analytics import Client

    analytics = Client(os.environ["CARISSA_CLIENT_ID"], os.environ["CARISSA_CLIENT_SECRET"])
    analytics.track("signup", {"plan": "pro"}, user_id="u_1842")
"""

from .client import AnalyticsError, Client, DEFAULT_HOST

__all__ = ["Client", "AnalyticsError", "DEFAULT_HOST"]
__version__ = "0.1.0"
