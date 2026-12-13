"""UUIDv7 primary keys (RFC 9562), generated in Python.

Python 3.12 has no ``uuid.uuid7``, so this module provides one. Layout:

    48 bits  Unix time in milliseconds
     4 bits  version (7)
    12 bits  counter (rand_a), so ids from this process are strictly increasing
     2 bits  variant (0b10)
    62 bits  random (rand_b)

Time-ordered ids keep B-tree inserts at the right edge of the index, unlike
random UUIDv4s. The counter (RFC 9562 section 6.2, method 1) starts at a random
value below 2048 each millisecond, so there is room to increment it. If it
overflows, or the clock goes backwards, the timestamp is advanced by one
millisecond instead, so ids never go backwards within a process.
"""

import secrets
import threading
import time
import uuid

_TIMESTAMP_MASK = (1 << 48) - 1
_COUNTER_MAX = (1 << 12) - 1
_COUNTER_SEED_BITS = 11  # top counter bit starts at 0, leaving room to increment

_lock = threading.Lock()
_last_ms = 0
_counter = 0


def uuid7() -> uuid.UUID:
    global _last_ms, _counter
    with _lock:
        now_ms = time.time_ns() // 1_000_000
        if now_ms > _last_ms:
            _last_ms = now_ms
            _counter = secrets.randbits(_COUNTER_SEED_BITS)
        else:
            _counter += 1
            if _counter > _COUNTER_MAX:
                _last_ms += 1
                _counter = secrets.randbits(_COUNTER_SEED_BITS)
        timestamp_ms, counter = _last_ms, _counter

    value = (
        (timestamp_ms & _TIMESTAMP_MASK) << 80
        | 0x7 << 76
        | counter << 64
        | 0b10 << 62
        | secrets.randbits(62)
    )
    return uuid.UUID(int=value)
