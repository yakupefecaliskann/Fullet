from __future__ import annotations

from typing import Any, Callable, Iterable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# Sitenin "sana yanıt vermiyorum" kodları. 418, EPDK'nın GitHub sunucularına verdiği yanıttır (2 Ocak 2027).
RED_KODLARI = frozenset({401, 403, 418, 429})


class ErisimReddi(Exception):
    """Kaynak ayakta ama isteği reddetti: aynı koşuda yeniden sorulmaz, ret dolanılmaz."""


def yaniti_denetle(yanit: requests.Response) -> None:
    """Ret kodunda ErisimReddi, öbür hata kodlarında HTTPError verir."""
    if yanit.status_code in RED_KODLARI:
        raise ErisimReddi(f"{yanit.url}: HTTP {yanit.status_code}")
    yanit.raise_for_status()


def build_session(total_retries: int = 3, backoff_factor: float = 1.5) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(500, 502, 503, 504),
        # Kapalıyken 429 rettir, beklenip yeniden sorulmaz; açıkken site bekleme süresini
        # istediği kadar uzatıp botu asabilirdi.
        respect_retry_after_header=False,
        allowed_methods=frozenset({"GET", "POST"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": "Mozilla/5.0 (Fullet fuel price monitor)"})
    return session


HTTP = build_session()


MAX_CONSECUTIVE_TARGET_ERRORS = 2


def scrape_targets(
    brand: str,
    targets: Iterable[Any],
    scrape: Callable[[Any], list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Hedefleri (il, sayfa) tek tek okur, satırları birleştirir.

    Bir hedefin hatası yalnızca o hedefi düşürür; eksiği kapsam gösterir. İki istisna:
    kaynak isteği reddederse (ErisimReddi) kalanlar hiç sorulmaz;
    MAX_CONSECUTIVE_TARGET_ERRORS hedef üst üste düşerse kaynak yanıt vermiyor
    demektir ve kalanlar denenmez. Asılı bir hedef yeniden denemelerle ~129 sn
    sürer; hepsi beklense bot süresi dolup öldürülür ve o ana kadar okunan
    fiyatlar da yazılamazdı.
    """
    rows: list[dict[str, Any]] = []
    consecutive_errors = 0
    for target in targets:
        try:
            target_rows = scrape(target)
        except ErisimReddi as exc:
            print(f"[WARN] {brand}: kaynak isteği reddetti, kalan hedefler sorulmadı: {exc}")
            break
        except Exception as exc:
            print(f"[WARN] {brand} {target} okunamadı: {exc}")
            consecutive_errors += 1
            if consecutive_errors == MAX_CONSECUTIVE_TARGET_ERRORS:
                print(f"[WARN] {brand}: {consecutive_errors} hedef üst üste okunamadı, kalanlar denenmedi.")
                break
            continue
        consecutive_errors = 0
        rows.extend(target_rows)
    return rows
