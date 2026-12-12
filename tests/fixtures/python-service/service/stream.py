"""One synthetic run per app. Retain its small event log only for the test lifetime."""
from contextlib import aclosing
import json

from fastapi import Header, HTTPException
from fastapi.responses import StreamingResponse


class RetryableProviderError(Exception):
    """A synthetic provider failure eligible for the pre-output fallback."""


class _ProviderFailure(Exception):
    """An exception originating from the provider, rather than response handling."""


def add_stream(app, provider):
    history = []
    attempts = []
    app.state.results = []
    state = "idle"

    def record(event, data):
        frame = f"id: {len(history) + 1}\nevent: {event}\ndata: {json.dumps(data)}\n\n"
        history.append(frame)
        return frame

    def finish(outcome):
        nonlocal state
        state = outcome
        known = sum(count for count in attempts if count is not None)
        return record(outcome, {"attempt_tokens": attempts, "known_tokens": known,
                                "total_tokens": None if None in attempts else known})

    async def provider_items(attempt):
        try:
            async with aclosing(provider(attempt)) as source:
                async for item in source:
                    yield item
        except Exception as error:
            raise _ProviderFailure() from error

    async def generate():
        parts = []
        for attempt in (0, 1):
            attempts.append(None)
            failed = False
            try:
                async with aclosing(provider_items(attempt)) as source:
                    async for item in source:
                        # The synthetic provider emits text or an attempt's token count.
                        if isinstance(item, int):
                            attempts[attempt] = item
                        else:
                            if len(parts) == 8 or len(item) > 256:
                                failed = True
                                break  # Close the provider before recording a terminal event.
                            parts.append(item)
                            yield record("delta", item)
            except _ProviderFailure as error:
                if not failed and attempt == 0 and not parts and isinstance(error.__cause__, RetryableProviderError):
                    continue
                failed = True
            if failed:
                yield finish("failed")
                return
            app.state.results.append("".join(parts))
            yield finish("completed")
            return

    class LiveResponse(StreamingResponse):
        async def __call__(self, scope, receive, send):
            outcome = "cancelled"
            try:
                await super().__call__(scope, receive, send)
            except Exception:
                outcome = "failed"
                raise
            finally:
                # A disconnect can prevent the body generator from ever starting.
                if state == "active":
                    finish(outcome)

        async def stream_response(self, send):
            # A disconnect can interrupt send while the provider is suspended at yield.
            async with aclosing(self.body_iterator):
                await super().stream_response(send)

    @app.get("/stream")
    async def stream(last_event_id: int = Header(0)):
        nonlocal state
        if state == "active" or not 0 <= last_event_id <= len(history):
            raise HTTPException(409, "cursor_or_run_unavailable")
        if state == "idle":
            state = "active"
            return LiveResponse(generate(), media_type="text/event-stream")
        return StreamingResponse(iter(history[last_event_id:]), media_type="text/event-stream")
