"""Caché TTL sencilla y thread-safe para datos leídos de GCS.

Evita releer las particiones Delta en cada petición. La granularidad de la
clave la decide quien la usa (típicamente la tupla de ISINs solicitados).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from threading import Lock
from typing import Any


class TTLCache:
    def __init__(self, ttl_seconds: float) -> None:
        self._ttl = ttl_seconds
        self._store: dict[Hashable, tuple[float, Any]] = {}
        self._lock = Lock()

    def get_or_set(self, key: Hashable, factory: Callable[[], Any]) -> Any:
        """Devuelve el valor cacheado para ``key`` o lo calcula con ``factory``.

        ``factory`` se ejecuta fuera del lock para no serializar lecturas lentas.
        """
        now = time.monotonic()
        with self._lock:
            hit = self._store.get(key)
            if hit is not None and now - hit[0] < self._ttl:
                return hit[1]

        value = factory()

        with self._lock:
            self._store[key] = (time.monotonic(), value)
        return value

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
