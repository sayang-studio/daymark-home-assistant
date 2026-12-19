"""Names and defaults the Daymark integration shares."""

from datetime import timedelta

DOMAIN = "daymark"

CONF_INTERVAL = "interval"
DEFAULT_INTERVAL = 15
MIN_INTERVAL = 5
MAX_INTERVAL = 24 * 60

REQUEST_TIMEOUT = timedelta(seconds=20)
