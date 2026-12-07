"""Buffer acotado con desbordamiento explicito (F09).

No existe descarte silencioso: cada bloque expulsado o rechazado se devuelve
al llamador para que lo registre como hueco y ajuste las metricas.
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Deque, Optional, Tuple

from app.edge.contracts import BlockEnvelope


class OverflowPolicy(str, Enum):
    DROP_OLDEST = "drop_oldest"
    REJECT_NEW = "reject_new"


@dataclass(frozen=True)
class BufferPush:
    accepted: bool
    dropped: Tuple[BlockEnvelope, ...]
    depth: int


class BoundedBlockBuffer:
    """Cola FIFO acotada y segura para productor/consumidor."""

    def __init__(self, capacity: int, policy: OverflowPolicy = OverflowPolicy.DROP_OLDEST):
        if int(capacity) < 1:
            raise ValueError("capacity debe ser >= 1")
        self.capacity = int(capacity)
        self.policy = OverflowPolicy(policy)
        self._items: Deque[BlockEnvelope] = deque()
        self._condition = threading.Condition()
        self.pushed = 0
        self.dropped = 0
        self.popped = 0
        self.high_watermark = 0

    def push(self, block: BlockEnvelope) -> BufferPush:
        if not isinstance(block, BlockEnvelope):
            raise TypeError("se esperaba BlockEnvelope")
        dropped = []
        with self._condition:
            self.pushed += 1
            if len(self._items) >= self.capacity:
                if self.policy is OverflowPolicy.DROP_OLDEST:
                    while len(self._items) >= self.capacity:
                        dropped.append(self._items.popleft())
                else:
                    dropped.append(block)
                    self.dropped += len(dropped)
                    return BufferPush(False, tuple(dropped), len(self._items))
            self._items.append(block)
            self.high_watermark = max(self.high_watermark, len(self._items))
            self.dropped += len(dropped)
            self._condition.notify()
            return BufferPush(True, tuple(dropped), len(self._items))

    def pop(self, block: bool = True, timeout: Optional[float] = None) -> Optional[BlockEnvelope]:
        with self._condition:
            if not self._items:
                if not block:
                    return None
                self._condition.wait(timeout)
                if not self._items:
                    return None
            item = self._items.popleft()
            self.popped += 1
            return item

    def pop_nowait(self) -> Optional[BlockEnvelope]:
        return self.pop(block=False)

    def drain(self) -> Tuple[BlockEnvelope, ...]:
        with self._condition:
            items = tuple(self._items)
            self._items.clear()
            self.popped += len(items)
            return items

    @property
    def depth(self) -> int:
        with self._condition:
            return len(self._items)

    def status(self) -> dict:
        with self._condition:
            return {
                "capacity": self.capacity,
                "policy": self.policy.value,
                "depth": len(self._items),
                "high_watermark": self.high_watermark,
                "pushed": self.pushed,
                "popped": self.popped,
                "dropped": self.dropped,
            }
