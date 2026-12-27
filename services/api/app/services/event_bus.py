import asyncio
import json
from typing import Any, Dict, Set


class EventBus:
    """Simple async fan-out bus for Server-Sent Events (SSE) console updates."""

    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue[str]] = set()

    def subscribe(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[str]) -> None:
        self._subscribers.discard(q)

    def publish_nowait(self, event_type: str, payload: Dict[str, Any]) -> None:
        msg = json.dumps({"event": event_type, "data": payload}, default=str)
        dead = []
        for q in list(self._subscribers):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)


event_bus = EventBus()
