"""Server-Sent Events (SSE) EventBroker for real-time task progress streaming."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import uuid
from typing import Any, AsyncIterator, Iterator


class EventChannel:
    """Thread-safe queue channel for a single streaming HTTP response."""

    def __init__(self, channel_id: str) -> None:
        self.channel_id = channel_id
        self.queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def put(self, event_type: str, data: dict[str, Any]) -> None:
        self.queue.put({"event": event_type, "data": data})

    def close(self) -> None:
        self.queue.put(None)


class EventBroker:
    """Pub/sub broker bridging background asyncio runs and FastAPI SSE generators."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._channels: dict[str, EventChannel] = {}

    def subscribe(self, channel_id: str | None = None) -> EventChannel:
        cid = channel_id or uuid.uuid4().hex[:12]
        channel = EventChannel(cid)
        with self._lock:
            self._channels[cid] = channel
        return channel

    def unsubscribe(self, channel_id: str) -> None:
        with self._lock:
            self._channels.pop(channel_id, None)

    def publish(self, channel_id: str, event_type: str, data: dict[str, Any]) -> None:
        with self._lock:
            channel = self._channels.get(channel_id)
        if channel is not None:
            channel.put(event_type, data)

    def close(self, channel_id: str) -> None:
        with self._lock:
            channel = self._channels.pop(channel_id, None)
        if channel is not None:
            channel.close()


broker = EventBroker()


def stream_events(channel: EventChannel) -> Iterator[str]:
    """Yield SSE-formatted lines synchronously until a `done` or close sentinel."""
    try:
        while True:
            try:
                item = channel.queue.get(timeout=15.0)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue

            if item is None:
                break
            ev_type = item.get("event", "message")
            payload = json.dumps(item.get("data", {}), default=str)
            yield f"event: {ev_type}\ndata: {payload}\n\n"
            if ev_type == "done":
                break
    finally:
        broker.unsubscribe(channel.channel_id)


async def async_stream_events(channel: EventChannel) -> AsyncIterator[str]:
    """Yield SSE-formatted lines asynchronously without blocking the FastAPI event loop."""
    try:
        while True:
            try:
                item = await asyncio.to_thread(channel.queue.get, True, 15.0)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue

            if item is None:
                break
            ev_type = item.get("event", "message")
            payload = json.dumps(item.get("data", {}), default=str)
            yield f"event: {ev_type}\ndata: {payload}\n\n"
            if ev_type == "done":
                break
    finally:
        broker.unsubscribe(channel.channel_id)
