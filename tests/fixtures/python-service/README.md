# Synthetic streaming fixture

Run from `tests/fixtures/python-service` with an isolated Python 3.12 environment active and permission to bind a local socket.

```bash
python3 -m pip install -r requirements-test.txt
python3 -m unittest discover -s tests -v
```

For just the socket suite, run `python3 -m unittest discover -s tests -p test_stream.py -v`. The repository's Python fixture check discovers both suites. The existing POST tests exercise ASGI in process. The stream tests bind Uvicorn to an ephemeral IPv4 loopback port and send HTTPX requests over TCP with environment proxies disabled. No external provider, credentials or persistent data are involved.

Each app owns one synthetic run. The first request to `/stream` starts it. Event IDs start at 1. The server records each event before writing it and retains up to eight 256-character deltas and one terminal event in memory. An active second request or a cursor outside the retained range returns HTTP 409. Once terminal, a reconnect with `Last-Event-ID` replays only higher IDs without calling the provider or committing a second result. Cancellation records a terminal event available through replay. This policy has no cross-process persistence or exactly-once delivery guarantee.

Only an explicitly retryable provider failure before the first delta permits a second attempt. An unexpected provider error or any provider failure after a delta ends the stream as failed. Each attempt reports a token count or leaves it unknown. The terminal event includes the known subtotal and a total only when every count is known, including reported zeros.

The client cancels a read, closes the response, or disconnects before the server sends headers. The tests check provider release, the absence of an extra commit, and Uvicorn's connection and task sets before server shutdown. A deterministic gate pauses the second ASGI write while the client withholds reads. This verifies bounded application pulls and cleanup during an interrupted send. Kernel buffer saturation, proxy behavior, browser reconnection and live provider reliability remain untested.

Each server session has a five-second deadline, two-second HTTP phase timeouts and a separate three-second shutdown bound. Socket permission failures require a loopback-capable test environment. Keep real-provider tests separately authorized and opt-in.
