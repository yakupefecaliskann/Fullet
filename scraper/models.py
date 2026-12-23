from __future__ import annotations

from dataclasses import dataclass

# Kullanıcının gördüğü istasyon durumları: harita RPC'lerinin (test_ops_report
# denetler) ve canlıdaki "public read istasyonlar" RLS politikasının listesi.
#
# Liste bilinçli olarak `!= 'hidden'` değil: yeni bir durum eklenirse veritabanı
# onu kullanıcıdan saklar; bu liste unutulursa sapma raporda görünür olur.
USER_VISIBLE_STATUSES = frozenset({"visible", "low_priority"})

# Uygulamanın fiyat olarak gösterdiği durumlar. `unknown` gösterilmez; kullanıcı
# "Fiyat teyit aşamasında" görür (fullet_flutter: FuelPrice.isUnknown).
SHOWN_PRICE_STATUSES = frozenset({"fresh", "stale"})


def is_shown_price(price_row: dict) -> bool:
    """Durumu boş satırı uygulama `fresh` sayar (FuelPrice.fromJson)."""
    return (price_row.get("price_status") or "fresh") in SHOWN_PRICE_STATUSES


@dataclass(frozen=True)
class SaveSummary:
    stations_touched: int = 0
    prices_touched: int = 0
    skipped_items: int = 0
    brands: tuple[str, ...] = ()
    # Düşen veritabanı yazmaları; sıfırdan büyükse koşu başarısızdır (finish_bot_run).
    write_errors: int = 0
    # Doluysa yazma hiç denenmedi; koşu bu nedenle başarısızdır.
    not_written_reason: str = ""
