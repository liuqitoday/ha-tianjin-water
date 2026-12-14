"""Coordinate account polling and persist a stop latch across restarts."""

import logging
from datetime import timedelta
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    AuthenticationError,
    ConnectionError,
    ProtocolError,
    SessionRejectedError,
    Snapshot,
    WaterClient,
)
from .const import (
    AUTH_STOP_REASONS,
    CONF_CONNECTION_FAILURES,
    CONF_PROTOCOL_FAILURES,
    CONF_STOPPED,
    DOMAIN,
    HISTORY_SECONDS,
    MAX_PROTOCOL_FAILURES,
    MIN_REQUEST_INTERVAL,
    POLL_SECONDS,
    RETRY_BASE_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

# Response-level anomalies are retried with backoff. Data-integrity failures
# (account mismatch, malformed meters/readings) still stop immediately.
RETRYABLE_PROTOCOL_REASONS = frozenset(
    {
        "unexpected_http_status",
        "unexpected_redirect",
        "unexpected_response",
        "response_too_large",
        "business_rejected",
    }
)


def retry_delay(failures: int) -> int:
    """Return exponential backoff capped at the normal poll interval.

    Requests double as the session keep-alive. Backing off beyond a normal
    poll risks letting the server expire an idle SESSION during an outage,
    which would require a fresh WeChat login instead of a transient retry.
    """
    return min(RETRY_BASE_SECONDS * 2 ** max(failures - 1, 0), POLL_SECONDS)


class WaterCoordinator(DataUpdateCoordinator[Snapshot]):
    """One scheduler per account; no polling inside individual entities."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: WaterClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=POLL_SECONDS),
            # Publish successful poll times even when the balance is unchanged.
            # HA still suppresses unchanged data-entity state writes.
            always_update=True,
        )
        self.client = client
        self.entry = entry
        self.stop_reason: str | None = entry.data.get(CONF_STOPPED)
        self.last_success = None
        self.history_updated = None
        self.consecutive_errors = entry.data.get(CONF_CONNECTION_FAILURES, 0)
        self.consecutive_protocol_errors = entry.data.get(CONF_PROTOCOL_FAILURES, 0)
        self._history_at = float("-inf")
        self._attempt_at = float("-inf")
        self._last_error: Exception | None = None

    def _persist_failures(self) -> None:
        self.hass.config_entries.async_update_entry(
            self.entry,
            data={
                **self.entry.data,
                CONF_CONNECTION_FAILURES: self.consecutive_errors,
                CONF_PROTOCOL_FAILURES: self.consecutive_protocol_errors,
            },
        )

    def _halt(self, reason: str) -> None:
        self.stop_reason = reason
        self.update_interval = None
        self.hass.config_entries.async_update_entry(
            self.entry, data={**self.entry.data, CONF_STOPPED: reason}
        )
        if reason not in AUTH_STOP_REASONS:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="polling_stopped",
                translation_placeholders={"reason": reason},
            )
        # The base coordinator suppresses notifications after repeated failures.
        # Publish a transition from "retrying" to "stopped" as well.
        self.hass.loop.call_soon(self.async_update_listeners)

    def _raise_if_stopped(self) -> None:
        if self.stop_reason in AUTH_STOP_REASONS:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key=self.stop_reason)
        if self.stop_reason:
            raise ConfigEntryError(translation_domain=DOMAIN, translation_key="polling_stopped")

    async def _async_update_data(self) -> Snapshot:
        self._raise_if_stopped()
        if monotonic() - self._attempt_at < MIN_REQUEST_INTERVAL:
            if self._last_error:
                raise self._last_error
            return self.data
        self._attempt_at = monotonic()
        try:
            balance = await self.client.balance()
            history_due = self.data is None or monotonic() - self._history_at >= HISTORY_SECONDS
            if history_due:
                meters = await self.client.meters()
                self._history_at = monotonic()
                self.history_updated = dt_util.utcnow()
            else:
                meters = self.data.meters
        except SessionRejectedError:
            self._halt("session_rejected")
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="session_rejected"
            ) from None
        except AuthenticationError:
            self._halt("invalid_auth")
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from None
        except ProtocolError as err:
            reason = str(err)
            if reason not in RETRYABLE_PROTOCOL_REASONS:
                self._halt(reason)
                raise ConfigEntryError(
                    translation_domain=DOMAIN, translation_key="polling_stopped"
                ) from None
            self.consecutive_protocol_errors += 1
            self._persist_failures()
            if self.consecutive_protocol_errors >= MAX_PROTOCOL_FAILURES:
                self._halt(reason)
                raise ConfigEntryError(
                    translation_domain=DOMAIN, translation_key="polling_stopped"
                ) from None
            self._last_error = UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="unexpected_response",
                retry_after=retry_delay(self.consecutive_protocol_errors),
            )
            raise self._last_error from None
        except ConnectionError:
            self.consecutive_errors += 1
            self._persist_failures()
            self._last_error = UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                retry_after=retry_delay(self.consecutive_errors),
            )
            raise self._last_error from None
        if self.consecutive_errors or self.consecutive_protocol_errors:
            self.consecutive_errors = 0
            self.consecutive_protocol_errors = 0
            self._persist_failures()
        self._last_error = None
        self.last_success = dt_util.utcnow()
        return Snapshot(balance, meters)
