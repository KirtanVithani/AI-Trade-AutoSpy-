from __future__ import annotations

import asyncio
import time
from collections import deque


class SlidingWindowLimiter:
    """Honours several windows at once. Upstox standard APIs allow 50/s, 500/min and
    2,000/30 min; we stay below that because the same account may be used elsewhere."""

    def __init__(self, windows=((40, 1.0), (400, 60.0), (1600, 1800.0)), clock=time.monotonic):
        self.windows, self.clock = windows, clock
        self.stamps: deque[float] = deque()
        self.blocked_until = 0.0
        self.lock = asyncio.Lock()

    def _delay(self, t: float) -> float:
        wait = max(0.0, self.blocked_until - t)
        for limit, span in self.windows:
            if len(self.stamps) >= limit:
                wait = max(wait, self.stamps[-limit] + span - t)
        return wait

    async def acquire(self) -> None:
        async with self.lock:  # FIFO: a burst of tasks is released in order
            longest = max(s for _, s in self.windows)
            while True:
                t = self.clock()
                while self.stamps and self.stamps[0] <= t - longest:
                    self.stamps.popleft()
                if (d := self._delay(t)) <= 0:
                    self.stamps.append(t)
                    return
                await asyncio.sleep(d)

    def penalise(self, seconds: float) -> None:
        self.blocked_until = max(self.blocked_until, self.clock() + seconds)
