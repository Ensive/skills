"""Exercise a real TCP stream. Only the upstream provider and a send gate are scripted."""
import asyncio
from contextlib import asynccontextmanager
import json
import socket
import unittest

import httpx
import uvicorn

from service.app import create_app
from service.stream import RetryableProviderError


@asynccontextmanager
async def live(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(
            app, http="h11", ws="none", lifespan="off", log_level="error",
            timeout_graceful_shutdown=1,
        ))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("loopback server stopped during startup")
                    await asyncio.sleep(0.005)
                async with httpx.AsyncClient(base_url=url, trust_env=False, timeout=2,
                                             headers={"Connection": "close"}) as client:
                    yield client
                # Check that the request released resources BEFORE stopping the listener.
                while server.server_state.connections or server.server_state.tasks:
                    await asyncio.sleep(0.005)
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=3)


async def frames(response):
    """Parse only the fixture's single-line JSON event contract."""
    response.raise_for_status()
    if not response.headers["content-type"].startswith("text/event-stream"):
        raise AssertionError("expected an event stream")
    fields = {}
    async for line in response.aiter_lines():
        if line:
            key, value = line.split(": ", 1)
            fields[key] = value
        else:
            yield int(fields["id"]), fields["event"], json.loads(fields["data"])
            fields.clear()
    if fields:
        raise AssertionError("incomplete frame")


async def read(client, cursor=0):
    async with client.stream("GET", "/stream", headers={"Last-Event-ID": str(cursor)}) as response:
        return [event async for event in frames(response)]


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_read_and_close_connection_stop_provider(self):
        for cancel_task in (True, False):
            with self.subTest(cancel_task=cancel_task):
                ready, released = asyncio.Event(), asyncio.Event()
                calls, cancellations = [], []

                async def provider(attempt):
                    calls.append(attempt)
                    try:
                        yield "partial"
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        cancellations.append(attempt)
                        raise
                    finally:
                        released.set()

                app = create_app(None, stream_provider=provider)
                async with live(app) as client:
                    async def consume():
                        async with client.stream("GET", "/stream") as response:
                            events = frames(response)
                            self.assertEqual(await anext(events), (1, "delta", "partial"))
                            ready.set()
                            if cancel_task:
                                await anext(events)
                            else:
                                await response.aclose()

                    consumer = asyncio.create_task(consume())
                    # Surface first-frame failures instead of timing out at ready.wait().
                    consumer.add_done_callback(lambda _: ready.set())
                    try:
                        await ready.wait()
                        if consumer.done():
                            await consumer
                        if cancel_task:
                            consumer.cancel()
                            with self.assertRaises(asyncio.CancelledError):
                                await consumer
                        else:
                            await consumer
                    finally:
                        if not consumer.done():
                            consumer.cancel()
                        await asyncio.gather(consumer, return_exceptions=True)
                    await released.wait()
                    self.assertEqual(cancellations, [0])
                    self.assertEqual(await read(client, 1), [(2, "cancelled", {
                        "attempt_tokens": [None], "known_tokens": 0, "total_tokens": None})])
                    self.assertEqual(calls, [0])
                    self.assertEqual(app.state.results, [])

    async def test_partial_failure_is_terminal_and_safe_to_replay(self):
        calls = []

        async def provider(attempt):
            calls.append(attempt)
            yield "partial"
            yield 3
            raise RuntimeError("synthetic-secret")

        app = create_app(None, stream_provider=provider)
        async with live(app) as client:
            events = await read(client)
            self.assertEqual(events, [(1, "delta", "partial"), (2, "failed", {
                "attempt_tokens": [3], "known_tokens": 3, "total_tokens": 3})])
            self.assertEqual(await read(client, 1), events[1:])
            self.assertEqual(calls, [0])
            self.assertEqual(app.state.results, [])

    async def test_provider_failures_without_safe_fallback_are_terminal(self):
        for partial, error in [(True, ValueError), (False, ValueError), (True, RetryableProviderError)]:
            with self.subTest(partial=partial, error=error):
                calls = []

                async def provider(attempt):
                    calls.append(attempt)
                    if partial:
                        yield "partial"
                    raise error("synthetic-secret")

                app = create_app(None, stream_provider=provider)
                async with live(app) as client:
                    deltas = [(1, "delta", "partial")] if partial else []
                    terminal = (len(deltas) + 1, "failed", {
                        "attempt_tokens": [None], "known_tokens": 0, "total_tokens": None})
                    self.assertEqual(await read(client), [*deltas, terminal])
                    self.assertEqual(await read(client, len(deltas)), [terminal])
                    self.assertEqual(calls, [0])
                    self.assertEqual(app.state.results, [])

    async def test_limit_with_cleanup_error_records_one_failure_without_fallback(self):
        for error in (ValueError, RetryableProviderError):
            with self.subTest(error=error):
                calls = []

                async def provider(attempt):
                    calls.append(attempt)
                    try:
                        yield "x" * 257
                    finally:
                        raise error("synthetic cleanup failure")

                app = create_app(None, stream_provider=provider)
                async with live(app) as client:
                    expected = [(1, "failed", {
                        "attempt_tokens": [None], "known_tokens": 0, "total_tokens": None})]
                    self.assertEqual(await read(client), expected)
                    self.assertEqual(await read(client), expected)
                    self.assertEqual(calls, [0])
                    self.assertEqual(app.state.results, [])

    async def test_disconnect_before_headers_records_terminal_without_starting_provider(self):
        paused, released = asyncio.Event(), asyncio.Event()
        calls = []

        async def provider(attempt):
            calls.append(attempt)
            yield "unexpected"

        app = create_app(None, stream_provider=provider)

        async def gated(scope, receive, send):
            gate_this_request = not paused.is_set()

            async def write(message):
                if gate_this_request and message["type"] == "http.response.start":
                    paused.set()
                    await asyncio.Event().wait()
                await send(message)

            try:
                await app(scope, receive, write)
            finally:
                if gate_this_request:
                    released.set()

        async with live(gated) as client:
            _, writer = await asyncio.open_connection(client.base_url.host, client.base_url.port)
            try:
                writer.write(b"GET /stream HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                await writer.drain()
                await paused.wait()
            finally:
                writer.close()
                await writer.wait_closed()
            await released.wait()
            self.assertEqual(await read(client), [(1, "cancelled", {
                "attempt_tokens": [], "known_tokens": 0, "total_tokens": 0})])
            self.assertEqual(calls, [])
            self.assertEqual(app.state.results, [])

    async def test_fallback_reconciles_usage_and_replay_never_recommits(self):
        for initial, known, total in [(None, 5, None), (0, 5, 5), (2, 7, 7)]:
            with self.subTest(initial=initial):
                calls = []

                async def provider(attempt):
                    calls.append(attempt)
                    if attempt == 0:
                        if initial is not None:
                            yield initial
                        raise RetryableProviderError("synthetic outage")
                    yield "answer"
                    yield 5

                app = create_app(None, stream_provider=provider)
                async with live(app) as client:
                    events = await read(client)
                    self.assertEqual(events, [(1, "delta", "answer"), (2, "completed", {
                        "attempt_tokens": [initial, 5], "known_tokens": known, "total_tokens": total})])
                    self.assertEqual(await read(client, 1), events[1:])
                    self.assertEqual(await read(client, 2), [])
                    invalid = await client.get("/stream", headers={"Last-Event-ID": "3"})
                    self.assertEqual(invalid.status_code, 409)
                    self.assertEqual(calls, [0, 1])
                    self.assertEqual(app.state.results, ["answer"])

    async def test_paused_send_stops_upstream_pulls_until_consumer_resumes(self):
        await self.check_paused_send(disconnect=False)

    async def test_disconnect_during_paused_send_closes_suspended_provider(self):
        await self.check_paused_send(disconnect=True)

    async def check_paused_send(self, *, disconnect):
        paused, resume = asyncio.Event(), asyncio.Event()
        released = asyncio.Event()
        pulled = []

        async def provider(_attempt):
            try:
                for item in ("a", "b", "c"):
                    pulled.append(item)
                    yield item
            finally:
                released.set()

        app = create_app(None, stream_provider=provider)

        async def gated(scope, receive, send):
            async def write(message):
                if not paused.is_set() and message.get("body", b"").startswith(b"id: 2\n"):
                    paused.set()
                    await resume.wait()
                await send(message)
            await app(scope, receive, write)

        async with live(gated) as client:
            async with client.stream("GET", "/stream") as response:
                events = frames(response)
                self.assertEqual(await anext(events), (1, "delta", "a"))
                await paused.wait()
                self.assertEqual(pulled, ["a", "b"])
                self.assertEqual(app.state.results, [])
                overlap = await client.get("/stream", headers={"Last-Event-ID": "1"})
                self.assertEqual(overlap.status_code, 409)
                if disconnect:
                    await response.aclose()
                    await released.wait()
                    replay = await read(client, 1)
                    self.assertEqual([frame[:2] for frame in replay], [(2, "delta"), (3, "cancelled")])
                    self.assertEqual(pulled, ["a", "b"])
                    self.assertEqual(app.state.results, [])
                    return
                resume.set()
                remaining = [event async for event in events]
                self.assertEqual(remaining[:2], [(2, "delta", "b"), (3, "delta", "c")])
                self.assertEqual([event[:2] for event in remaining[2:]], [(4, "completed")])
                self.assertEqual(app.state.results, ["abc"])
