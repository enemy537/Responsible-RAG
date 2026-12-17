"""ULID and UUID generation for item keys (no extra dependency)."""

import os
import time
from uuid import uuid4

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def new_ulid() -> str:
    """Return a 26-character ULID: 48-bit millisecond timestamp + 80 random bits.

    ULIDs sort lexicographically by creation time, which the conversation and
    feedback tables rely on for newest-first listing.
    """
    value = (int(time.time() * 1000) << 80) | int.from_bytes(os.urandom(10), "big")
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def new_uuid() -> str:
    return str(uuid4())
