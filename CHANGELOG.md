# Changelog

## 0.3.2 — 2026-12-14

- Retry backoff is now capped at the normal 10-minute poll interval (2, 4, 8, then 10
  minutes). Polls double as the session keep-alive, so longer gaps could let a transient
  connection outage expire the server-side SESSION and force a manual WeChat re-login.
  This matches the 2026-12-12 incident: two connection failures plus the old 20-minute
  backoff left a 40-minute polling gap, after which the service rejected the session.
- Documented that only a fresh WeChat OAuth page load can mint or renew a SESSION; there is
  no refresh or keep-alive endpoint on the service.

## 0.3.1 — 2026-12-04

- Transient connection, rate-limit, and business 5xx failures now retry indefinitely with capped
  exponential backoff (10 minutes doubling up to 6 hours) instead of stopping after three failures.
- Response anomalies are retried up to six consecutive times before pausing; data-integrity
  failures still stop immediately.
- A 4xx response carrying a replacement anonymous SESSION is now recognized as
  `session_rejected`, stops polling, and triggers Home Assistant reauthentication. The
  config flow reports a clear session-expired message instead of the ambiguous response error.
- Polling failure counters are persisted alongside the stop latch and exposed in diagnostics.
- Documented the observed idle timeout: rapid capture-to-submit (within about 10 minutes) is
  required, while continuous 10-minute polling keeps a session alive for weeks.

## 0.3.0 — 2026-11-08

First public release.

- Native Home Assistant setup, account deduplication, reconfiguration and reauthentication.
- Balance and amount due, plus NB meter reading, consumption, charge and reading date sensors.
- Shared asynchronous polling: ten-minute balance updates and six-hour meter/history updates.
- Persistent stop state for authentication rejection, unexpected responses and repeated connection failures.
- Up to 48 validated billing-period records for dashboards, excluded from repeated Recorder storage.
- Privacy-preserving diagnostics and isolated Cookie handling, without automatic SESSION replacement.
- Explicit device parent IDs for current Home Assistant device registry APIs.
- Offline HAR extraction with successful-response validation, multi-account selection and safe output files.
- HACS custom-repository metadata, original local icon, installation/authentication guides, CI and MIT license.

Earlier local prototypes were not publicly distributed through this repository.
