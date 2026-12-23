from __future__ import annotations

from typing import Any, Callable, Iterable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def build_session(total_retries: int = 3, backoff_factor: float = 1.5) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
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

    Bir hedefin hatası yalnızca o hedefi düşürür; eksiği kapsam gösterir. İstisna:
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
