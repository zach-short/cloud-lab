import heapq
import itertools
import math
import threading
from fractions import Fraction


class Limiter:
    def __init__(self, rate, burst, clock):
        if not (0 < rate < math.inf and 0 < burst < math.inf):
            raise ValueError("rate and burst must be finite and above zero")
        self._rate = Fraction(rate)
        self._burst = Fraction(burst)
        self._clock = clock
        self._buckets = {}
        self._expiry = []
        self._order = itertools.count()
        self._lock = threading.Lock()

    def allow(self, key, cost=1):
        if not cost > 0:
            raise ValueError("cost must be above zero")
        with self._lock:
            reading = self._clock()
            now = Fraction(reading)
            self._evict(now)
            if cost > self._burst:
                return False, None
            cost = Fraction(cost)
            bucket = self._buckets.get(key)
            tokens, stamp = bucket or (self._burst, now)
            if now > stamp:
                tokens = min(self._burst, tokens + (now - stamp) * self._rate)
                stamp = now
            if tokens < cost:
                self._buckets[key] = (tokens, stamp)
                ready = stamp + (cost - tokens) / self._rate
                return False, self._wait(reading, ready)
            tokens -= cost
            self._buckets[key] = (tokens, stamp)
            if bucket is None:
                self._schedule(key, self._full_at(tokens, stamp))
            return True, 0

    def __len__(self):
        with self._lock:
            self._evict(Fraction(self._clock()))
            return len(self._buckets)

    def _full_at(self, tokens, stamp):
        return stamp + (self._burst - tokens) / self._rate

    def _schedule(self, key, when):
        heapq.heappush(self._expiry, (when, next(self._order), key))

    def _evict(self, now):
        while self._expiry and self._expiry[0][0] <= now:
            key = heapq.heappop(self._expiry)[2]
            full_at = self._full_at(*self._buckets[key])
            if full_at <= now:
                del self._buckets[key]
            else:
                self._schedule(key, full_at)

    @staticmethod
    def _wait(reading, ready):
        target = float(ready)
        if target < ready:
            target = math.nextafter(target, math.inf)
        wait = float(target - reading)
        while reading + wait < ready:
            wait = math.nextafter(wait, math.inf)
        return wait
