"""Bounded recovery for stateless local-model calls; bank mutations are never retried."""

import time
from http.client import RemoteDisconnected
from urllib.error import HTTPError, URLError


class ProviderUnavailable(RuntimeError):
    pass


def model_json(send, url, body, audit, *, delays=(1, 2, 4, 8, 16, 30)):
    from dataset.records import digest

    failures = audit.setdefault("transport_failures", [])
    for attempt in range(len(delays) + 1):
        try:
            return send(url, body)
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504}:
                raise
            reason = f"HTTP {error.code}"
        except (URLError, RemoteDisconnected, ConnectionError, TimeoutError, OSError) as error:
            reason = str(error)
        failures.append(
            {
                "endpoint": url,
                "request_hash": digest(body),
                "attempt": attempt + 1,
                "error": reason,
                "at_ms": int(time.time() * 1000),
            }
        )
        print(
            f"Local model transport failure {attempt + 1}/{len(delays) + 1}: {reason}",
            flush=True,
        )
        if attempt == len(delays):
            raise ProviderUnavailable(
                "Local model is unavailable after bounded recovery; collection stopped without consuming later cases"
            )
        time.sleep(delays[attempt])
    raise AssertionError("Unreachable")
