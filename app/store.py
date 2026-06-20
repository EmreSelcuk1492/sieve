"""In-memory mapping store.

Per the PRD non-goals: no database. Mappings live in process memory, keyed by a
random id, with a soft cap so the demo can't grow unbounded. Restart = forget
everything, which is a fine privacy property for a demo.
"""

from __future__ import annotations

import uuid
from collections import OrderedDict


class MappingStore:
    def __init__(self, max_entries: int = 1000) -> None:
        self._data: "OrderedDict[str, dict[str, str]]" = OrderedDict()
        self._max = max_entries

    def put(self, mapping: dict[str, str]) -> str:
        mapping_id = uuid.uuid4().hex
        self._data[mapping_id] = mapping
        while len(self._data) > self._max:
            self._data.popitem(last=False)  # evict oldest
        return mapping_id

    def get(self, mapping_id: str) -> dict[str, str] | None:
        return self._data.get(mapping_id)


store = MappingStore()
