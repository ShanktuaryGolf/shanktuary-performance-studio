"""Read-only playback clock for a saved Swing Lab trace."""

from bisect import bisect_right
from math import isfinite


class PressureReplay:
    SPEEDS = (1.0, 0.5, 0.25)

    def __init__(self, frames):
        self.frames = tuple(frames)
        self.times = self._timing(self.frames)
        self.position = 0.0
        self.speed = 1.0
        self._last_tick = None

    @staticmethod
    def _timing(frames):
        # Older files may have monotonic timestamps but no relative time.
        # Use one consistent source for the full trace, never mix clocks.
        for key in ("rel_time_s", "timestamp"):
            try:
                values = [float(frame[key]) for frame in frames]
                if (len(values) >= 2 and all(map(isfinite, values))
                        and all(a <= b for a, b in zip(values, values[1:]))
                        and 0 < values[-1] - values[0] < float("inf")):
                    return tuple(t - values[0] for t in values)
            except (KeyError, TypeError, ValueError, OverflowError):
                pass
        # Without usable timing, do not present an invented slow-motion clock.
        return ()

    @property
    def duration(self):
        return self.times[-1] if self.times else 0.0

    @property
    def playing(self):
        return self._last_tick is not None

    @property
    def index(self):
        return max(0, bisect_right(self.times, self.position) - 1)

    def toggle(self, now):
        if not self.times:
            return
        if self.playing:
            self.tick(now)
            self._last_tick = None
        else:
            if self.position >= self.duration:
                self.position = 0.0
            self._last_tick = now

    def tick(self, now):
        if not self.playing:
            return
        self.position = min(self.duration, self.position + max(0.0, now - self._last_tick) * self.speed)
        self._last_tick = None if self.position >= self.duration else now

    def seek(self, position):
        self._last_tick = None
        self.position = min(self.duration, max(0.0, position))

    def change_speed(self, speed, now):
        if speed not in self.SPEEDS:
            raise ValueError("Unsupported replay speed")
        self.tick(now)
        self.speed = speed
