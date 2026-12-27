"""B8 yayınının alarmları: üretim, karar, yayın ya da gönderim düşerse alarm açar.

otopilot'un `yayin_alarmi` işi, yayın verisinin üretilmeye çalışıldığı her
koşudan sonra çağırır. Alarmlar ops_report'unkilerle aynı yere gider:
`system_alerts` tablosu (Fullet Durum'da görünür) ve Discord. Discord'a yalnızca
alarm YENİ açıldığında mesaj gider (telemetry.create_system_alert); aynı hata
her koşuda tekrarlarsa kanal dolmaz. Adım düzelince alarm kapanır.

Her adımın kendi alarmı var; bir adımın sonucu yalnızca kendi alarmını açar ya
da kapatır:
- "Yayın verisi üretilemedi" (hata): yayin_verisi.py ya da artifact yüklemesi
  düştü. Site önceki veriyle kaldı, bildirim kararı yayınlanmadı.
- "Bildirim kararı verilemedi" (uyarı): veri bildirimsiz yayına gönderildi;
  yayın başarılıysa sonraki koşu ilk kurulum gibi karar verir.
- "Uygulama verisi yayınlanamadı" (hata): Pages iş akışının deploy işi düştü
  (yayın ya da önbellek kaydı).
- "İl sayfaları üretilemedi" (uyarı): il_sayfalari.py düştü; site bir önceki
  yayının il sayfalarıyla yayınlandı.
- "Bildirim gönderimi başarısız" (hata): gonder işi düştü ya da süresi doldu.

Sonucu "skipped" ya da boş olan adıma dokunulmaz: o koşu hakkında bir şey
söylemez, açık alarm bir sonraki gerçek sonuca kadar açık kalır. "cancelled"
yalnızca gönderimde hatadır: gonder'in sırası yok, iptali ancak zaman aşımıdır.
deploy'un iptali bilinçlidir (sırada bekleyen yayın daha yenisiyle değişir,
kararı sonraki koşu yeniden verir); deploy'un zaman aşımı da iptal görünür ve
alarm açmaz, onu Fullet Durum'daki tazelik yakalar. Bu iş, iptal edilen koşuda
hiç koşmaz.

Gönderim denendiyse Google'ın kaç mesajı kabul ettiği bot_runs'a yazılır
(`bildirim.py`, targets_ok/targets_total); Fullet Durum oradan okur. Kabul,
telefona ulaştığı anlamına gelmez.

Kullanım (yalnızca otomasyonda; yerelde çalıştırmayın, canlıya alarm yazar):
  python yayin_alarmi.py --uretim success --yukleme success --karar success \\
      --pages success --yayin success --il-sayfalari success --gonderim skipped \\
      --bildirim-adedi 0 --bildirim-kabul "" \\
      --kosu <koşu adresi>
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from bildirim import YENIDEN

# system_alerts'te alarmın kimliği (source, title): açık alarm bunlarla bulunup
# kapatılır. Değişirse canlıdaki açık alarm hiç kapanmaz; eskisini elle kapatın.
KAYNAK = "yayin"
URETIM_BASLIGI = "Yayın verisi üretilemedi"
KARAR_BASLIGI = "Bildirim kararı verilemedi"
YAYIN_BASLIGI = "Uygulama verisi yayınlanamadı"
IL_SAYFALARI_BASLIGI = "İl sayfaları üretilemedi"
GONDERIM_BASLIGI = "Bildirim gönderimi başarısız"

SONUCLAR = ("success", "failure", "cancelled", "skipped")


@dataclass(frozen=True)
class Kural:
    baslik: str
    seviye: str
    mesaj: str
    acilir: bool
    kapanir: bool


def kurallar(uretim: str, yukleme: str, karar: str, pages: str, yayin: str, il_sayfalari: str,
             gonderim: str) -> list[Kural]:
    """Adım sonuçlarından her alarmın açılıp açılmayacağı ya da kapanıp kapanmayacağı."""
    # Pages iş akışı hiç başlayamadıysa (ör. geçersiz dosya) iş sonuçları boş
    # gelir; o zaman çağıran işin sonucu yayının sonucudur.
    if pages == "failure" and not yayin and not gonderim:
        yayin = "failure"
    return [
        Kural(URETIM_BASLIGI, "error",
              "Uygulama verisi (/veri/v1) üretilemedi ya da artifact'ı yüklenemedi. Site önceki "
              "veriyle kaldı; bildirim kararı yayınlanmadı.",
              acilir="failure" in (uretim, yukleme), kapanir=uretim == yukleme == "success"),
        Kural(KARAR_BASLIGI, "warning",
              "Bildirim kararı düştü (ör. önceki akış ya da yayın dosyaları okunamadı). Veri "
              "bildirimsiz yayına gönderildi; yayın başarılıysa sonraki koşu ilk kurulum gibi karar verir.",
              acilir=karar == "failure", kapanir=karar == "success"),
        Kural(YAYIN_BASLIGI, "error",
              "Pages iş akışının deploy işi düştü. Kırmızı adım yayınsa site önceki veriyle kaldı; "
              "kayıt doğrulamasıysa site yeni veriyle yayında ama sonraki yayın eskisini geri "
              "koyabilir (runbook B8).",
              acilir=yayin == "failure", kapanir=yayin == "success"),
        Kural(IL_SAYFALARI_BASLIGI, "warning",
              "İl sayfaları (/fiyat) üretilemedi. Fiyat verisi ve bildirimler etkilenmedi; site bir "
              "önceki yayının il sayfalarıyla kaldı ve fiyatları düzelene kadar eskir.",
              acilir=il_sayfalari == "failure", kapanir=il_sayfalari == "success"),
        Kural(GONDERIM_BASLIGI, "error",
              "Bildirim gönderimi düştü ya da süresi doldu. Bildirimlerin bir kısmı gitmiş olabilir; "
              "kalan kaydı yazılabildiyse gitmeyenleri sonraki karar gönderir (runbook B8).",
              acilir=gonderim in ("failure", "cancelled"), kapanir=gonderim == "success"),
    ]


def denetle(kurallar_: list[Kural], kosu: str, alarm_ac: Callable[..., None],
            alarm_kapat: Callable[..., None]) -> list[str]:
    """Alarmları açar ya da kapatır; günlük satırlarını döner.

    Önce açmalar: Supabase askıda kalıp iş süresi dolarsa en azından alarm (ya
    da telemetry'nin Discord yedeği) gitmiş olsun.
    """
    satirlar = []
    for kural in (k for k in kurallar_ if k.acilir):
        alarm_ac(severity=kural.seviye, source=KAYNAK, title=kural.baslik,
                 message=f"{kural.mesaj} {kosu}", metadata={"kosu": kosu})
        satirlar.append(f"açık: {kural.baslik}")
    for kural in (k for k in kurallar_ if k.kapanir):
        alarm_kapat(source=KAYNAK, title=kural.baslik)
        satirlar.append(f"kapalı (açıksa kapatıldı): {kural.baslik}")
    return satirlar


def gonderimi_kaydet(gonderim: str, adet: str, kabul: str, kosu: str, kaydet: Callable[..., None]) -> None:
    """Denenen gönderimin sonucunu bot_runs'a yazar; `kabul` boşsa iş yarıda düşmüştür, sayı bilinmez."""
    if gonderim not in ("success", "failure", "cancelled") or kabul == YENIDEN:
        return
    simdi = datetime.now(timezone.utc)
    kaydet(bot_name="bildirim.py", mode="gonder", status="success" if gonderim == "success" else "failed",
           started_at=simdi, finished_at=simdi, summary=f"Google {kabul or '?'}/{adet} mesajı kabul etti. {kosu}",
           targets_ok=int(kabul) if kabul else None, targets_total=int(adet),
           escalate_failures=False)  # kendi alarmı var: GONDERIM_BASLIGI


def main(argv: list[str] | None = None, alarm_ac: Callable[..., None] | None = None,
         alarm_kapat: Callable[..., None] | None = None, kaydet: Callable[..., None] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for ad, bos_olabilir, yardim in (
        ("uretim", False, "Build published data adımının sonucu"),
        ("yukleme", False, "Upload published data adımının sonucu"),
        ("karar", False, "Decide notifications adımının sonucu"),
        ("pages", False, "pages işinin (çağrılan iş akışının tamamı) sonucu"),
        # pages atlandıysa çıktıları boştur.
        ("yayin", True, "Pages iş akışının deploy işinin sonucu"),
        ("il-sayfalari", True, "Pages iş akışının Build province pages adımının sonucu"),
        ("gonderim", True, "Pages iş akışının gonder işinin sonucu"),
    ):
        # Adım sonucu boş gelemez (atlanan adım "skipped" döner); boşsa adım id'si
        # değişmiştir ve iş, alarmı sessizce bırakmak yerine kırmızı biter.
        secenekler = (*SONUCLAR, "") if bos_olabilir else SONUCLAR
        ap.add_argument(f"--{ad}", choices=secenekler, required=True, help=yardim)
    ap.add_argument("--bildirim-adedi", required=True, help="gönderilecek mesaj sayısı (pages atlandıysa boş)")
    ap.add_argument("--bildirim-kabul", required=True, help="Google'ın kabul ettiği mesaj sayısı ya da boş")
    ap.add_argument("--kosu", required=True, help="koşunun Actions adresi")
    args = ap.parse_args(argv)
    if alarm_ac is None or alarm_kapat is None or kaydet is None:
        # telemetry içe aktarılınca config .env'i yükleyip canlı Supabase
        # istemcisini kurar: yalnızca burada; testler kendi fonksiyonlarını verir.
        from telemetry import create_system_alert, record_bot_run, resolve_system_alerts
        alarm_ac, alarm_kapat, kaydet = create_system_alert, resolve_system_alerts, record_bot_run

    if args.pages == "failure" and not args.yayin and not args.gonderim:
        print("::warning::Pages iş akışı düştü ama işlerinin sonucu gelmedi; yalnızca yayın alarmı açılır. "
              "Düşen iş gonder ise bildirim gönderimi başarısızdır (runbook B8).")
    secilen = kurallar(uretim=args.uretim, yukleme=args.yukleme, karar=args.karar,
                       pages=args.pages, yayin=args.yayin, il_sayfalari=args.il_sayfalari,
                       gonderim=args.gonderim)
    for satir in denetle(secilen, args.kosu, alarm_ac, alarm_kapat):
        print(f"[OK] {satir}")
    gonderimi_kaydet(args.gonderim, args.bildirim_adedi, args.bildirim_kabul, args.kosu, kaydet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
