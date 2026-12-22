"""B8 yayınının alarmları: karar, yayın, kayıt ya da gönderim düşerse alarm açar.

otopilot'un `yayin_alarmi` işi her veri yayınından sonra çağırır (yayın verisi
üretilmediyse çağrılmaz). Alarmlar ops_report'unkilerle aynı yere gider:
`system_alerts` tablosu (Fullet Durum'da görünür) ve Discord. Discord'a yalnızca
alarm YENİ açıldığında mesaj gider (telemetry.create_system_alert); aynı hata
her koşuda tekrarlarsa kanal dolmaz. Adım düzelince alarm kapanır.

İki alarm, iki ayrı karar:
- "Bildirim kararı verilemedi" (uyarı): önceki akış okunamadı ya da bozuk.
  Fiyat verisi bildirimsiz yayınlandı; sonraki koşu ilk kurulum gibi davranır.
- "Yayın ya da bildirim gönderimi düştü" (hata): Pages iş akışının bir işi
  (yayın, önbellek kaydı, gönderim) kırmızı. Site önceki veriyle kalmış ya da
  bildirimler gitmemiş olabilir; ayrıntı koşunun günlüğünde.

Sonucu "skipped" ya da "cancelled" olan adıma dokunulmaz: o koşu hakkında bir
şey söylemez, açık alarm bir sonraki gerçek sonuca kadar açık kalır.

Kullanım (yalnızca otomasyonda; yerelde çalıştırmayın, canlıya alarm yazar):
  python yayin_alarmi.py --karar success --yayin failure --kosu <koşu adresi>
"""
from __future__ import annotations

import argparse
import sys
from typing import Callable

KAYNAK = "yayin"
KARAR_BASLIGI = "Bildirim kararı verilemedi"
YAYIN_BASLIGI = "Yayın ya da bildirim gönderimi düştü"
SONUCLAR = ("success", "failure", "cancelled", "skipped")


def denetle(karar: str, yayin: str, kosu: str, alarm_ac: Callable[..., None],
            alarm_kapat: Callable[..., None]) -> list[str]:
    """Sonuçlara göre alarm açar ya da kapatır; yapılanları döner."""
    yapilan = []
    if karar == "failure":
        alarm_ac(severity="warning", source=KAYNAK, title=KARAR_BASLIGI,
                 message=f"Önceki bildirim akışı okunamadı; fiyat verisi bildirimsiz yayınlandı, "
                         f"bu koşunun bildirimleri gitmedi. Sonraki koşu ilk kurulum gibi karar verir. {kosu}",
                 metadata={"kosu": kosu})
        yapilan.append(f"açıldı: {KARAR_BASLIGI}")
    elif karar == "success":
        alarm_kapat(source=KAYNAK, title=KARAR_BASLIGI)
        yapilan.append(f"kapatıldı: {KARAR_BASLIGI}")
    if yayin == "failure":
        alarm_ac(severity="error", source=KAYNAK, title=YAYIN_BASLIGI,
                 message=f"Pages yayını, önbellek kaydı ya da bildirim gönderimi düştü. Site önceki veriyle "
                         f"kalmış ya da bildirimler gitmemiş olabilir (runbook B8). {kosu}",
                 metadata={"kosu": kosu})
        yapilan.append(f"açıldı: {YAYIN_BASLIGI}")
    elif yayin == "success":
        alarm_kapat(source=KAYNAK, title=YAYIN_BASLIGI)
        yapilan.append(f"kapatıldı: {YAYIN_BASLIGI}")
    return yapilan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # Boş değer: karar adımı hiç koşmadıysa (ör. yayın verisi üretilmediyse) çıktı boştur.
    ap.add_argument("--karar", choices=(*SONUCLAR, ""), required=True)
    ap.add_argument("--yayin", choices=SONUCLAR, required=True)
    ap.add_argument("--kosu", required=True, help="koşunun Actions adresi")
    args = ap.parse_args(argv)
    from telemetry import create_system_alert, resolve_system_alerts

    for satir in denetle(args.karar, args.yayin, args.kosu, create_system_alert, resolve_system_alerts):
        print(f"[OK] {satir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
