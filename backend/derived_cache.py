"""Bounded process-local caching for annual response bytes and filing audits."""
from collections import OrderedDict
from threading import Lock


class AnnualResponseCache:
    def __init__(self, max_entries=128, max_response_bytes=65_536):
        self.max_entries = max_entries
        self.max_response_bytes = max_response_bytes
        self._responses = OrderedDict()
        self._guard = Lock()
        self._locks = tuple(Lock() for _ in range(32))

    def get(self, key, render):
        # Same-key misses share one calculation. The LRU guard is held only
        # for byte lookup/insertion, so unrelated renders can run concurrently.
        with self._locks[hash(key) % len(self._locks)]:
            with self._guard:
                hit = self._responses.get(key)
                if hit is not None:
                    self._responses.move_to_end(key)
                    return hit
            body = render()
            if len(body) <= self.max_response_bytes:
                with self._guard:
                    self._responses[key] = body
                    if len(self._responses) > self.max_entries:
                        self._responses.popitem(last=False)
            return body


def file_revision(path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class RevisedFiles:
    """Keep only the latest successfully read version of a fixed file set."""

    def __init__(self, read):
        self._read = read
        self._lock = Lock()
        self._key = None
        self._value = None

    def get(self, *paths):
        with self._lock:
            revision = tuple(file_revision(path) for path in paths)
            key = (paths, revision)
            if self._key == key:
                return self._value
            value = self._read(*paths)
            if revision == tuple(file_revision(path) for path in paths):
                self._key, self._value = key, value
            return value
