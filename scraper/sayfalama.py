from __future__ import annotations

from typing import Any, Callable

SAYFA_BOYUTU = 1000


def tum_satirlar(sorgu: Callable[[], Any]) -> list[dict[str, Any]]:
    """Sorgunun bütün satırlarını okur; PostgREST tek yanıtta en çok 1000 satır döner.

    `sorgu` her sayfa için yeni bir sorgu kurmalıdır. `order("id")` şart: sırasız
    sayfalar aynı satırı iki kez verip bir başkasını hiç vermeyebilir.
    """
    satirlar: list[dict[str, Any]] = []
    while True:
        basla = len(satirlar)
        sayfa = sorgu().order("id").range(basla, basla + SAYFA_BOYUTU - 1).execute().data or []
        satirlar.extend(sayfa)
        if len(sayfa) < SAYFA_BOYUTU:
            return satirlar
