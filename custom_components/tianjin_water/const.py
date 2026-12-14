"""Constants for the Tianjin water integration."""

DOMAIN = "tianjin_water"
BASE_URL = "https://www.twwc.net.cn/water-supply-front"
CONF_CUSTOM_ID = "custom_id"
CONF_SESSION = "session"
CONF_USER_AGENT = "user_agent"
CONF_STOPPED = "stopped"
CONF_CONNECTION_FAILURES = "connection_failures"
CONF_PROTOCOL_FAILURES = "protocol_failures"
DEFAULT_USER_AGENT = "Mozilla/5.0 MicroMessenger/8.0"
POLL_SECONDS = 600
HISTORY_SECONDS = 21600
REQUEST_TIMEOUT = 20
MIN_REQUEST_INTERVAL = 60
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
# Retry soon after a failure, but never slower than a normal poll: the service
# expires an idle SESSION within tens of minutes, so a longer backoff gap can
# turn a transient outage into a manual reauthentication.
RETRY_BASE_SECONDS = 120
MAX_PROTOCOL_FAILURES = 6
AUTH_STOP_REASONS = frozenset({"invalid_auth", "session_rejected"})
