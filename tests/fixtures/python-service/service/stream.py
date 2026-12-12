"""One synthetic run per app. Retain its small event log only for the test lifetime."""
import asyncio
from contextlib import aclosing
import json

from fastapi import Header, HTTPException
from fastapi.responses import StreamingResponse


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

    async def generate():
        parts = []
        try:
            for attempt in (0, 1):
                attempts.append(None)
                try:
                    async with aclosing(provider(attempt)) as source:
                        async for item in source:
                            # The synthetic provider emits text or an attempt's token count.
                            if isinstance(item, int):
                                attempts[attempt] = item
                            else:
                                if len(parts) == 8 or len(item) > 256:
                                    yield finish("failed")
                                    return
                                parts.append(item)
                                yield record("delta", item)
                except RuntimeError:
                    if attempt == 0 and not parts:
                        continue  # Only the pre-output failure permits one fallback.
                    yield finish("failed")
                    return
                app.state.results.append("".join(parts))
                yield finish("completed")
                return
        except (asyncio.CancelledError, GeneratorExit):
            if state == "active":
                finish("cancelled")  # Retain this for replay after the socket has gone.
            raise

    class LiveResponse(StreamingResponse):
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
