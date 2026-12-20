from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SaveSummary:
    stations_touched: int = 0
    prices_touched: int = 0
    skipped_items: int = 0
    brands: tuple[str, ...] = ()
