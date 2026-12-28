"""Yayın dosyalarının (/veri/v1) uygulamayla sözleşmesi.

Üreticinin saf fonksiyonları küçük, sabit bir girdiyle çalıştırılır; çıktısı
uygulamanın testlerinin de okuduğu örnek dosyalarla
(fullet_flutter/test/data/yayin/sozlesme/) birebir aynı olmalıdır. Alan adı,
türü ya da değer kümesi değişirse bu test düşer; dosyalar yenilenince Dart
tarafındaki sozlesme_test.dart uygulamanın yeni biçimi okuyabildiğini denetler.

Örnekleri yenilemek (bilinçli bir biçim değişikliğinden sonra):
  python test_yayin_sozlesmesi.py --yaz
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bildirim
import yayin_verisi
from il_adlari import IL_ADLARI
from zam_tespiti import PiyasaOlayi, ozet_olustur, piyasa_olayi_json

ORNEKLER = Path(__file__).resolve().parents[1] / "fullet_flutter" / "test" / "data" / "yayin" / "sozlesme"
SIMDI = datetime(2026, 12, 22, 3, 30, tzinfo=timezone.utc)
ZAM_ANI = SIMDI - timedelta(hours=6)


def _an(saat_once: float) -> str:
    return (SIMDI - timedelta(hours=saat_once)).isoformat()


def ornekleri_uret() -> dict[str, dict]:
    """{dosya adı: içerik}: özet, bir il, bildirim akışı ve bildirim konularının adları."""
    istasyonlar, fiyatlar, gecmis = [], [], []
    for il in sorted(IL_ADLARI):
        for marka, eski, yeni in (("Opet", 85.71, 87.81), ("Petrol Ofisi", 85.80, 87.90)):
            kimlik = f"{marka}-{il}"
            istasyonlar.append({"id": kimlik, "marka": marka, "il": il, "aktif": True,
                                "visibility_status": "visible"})
            fiyatlar.append({"istasyon_id": kimlik, "yakit_tipi": "Motorin", "fiyat": yeni,
                             "price_status": "fresh", "son_dogrulama": _an(1)})
            gecmis.append({"istasyon_id": kimlik, "yakit_tipi": "Motorin", "eski_fiyat": eski,
                           "yeni_fiyat": yeni, "degisim_tarihi": ZAM_ANI.isoformat()})
    # İstanbul: il içinde fark, bayat ve doğrulama anı bilinmeyen fiyat, tek kaynaklı LPG.
    istasyonlar += [
        {"id": "opet-anadolu", "marka": "Opet", "il": "ISTANBUL", "aktif": True, "visibility_status": "visible"},
        {"id": "aytemiz", "marka": "Aytemiz", "il": "ISTANBUL", "aktif": True, "visibility_status": "visible"},
    ]
    fiyatlar += [
        {"istasyon_id": "opet-anadolu", "yakit_tipi": "Motorin", "fiyat": 87.95, "price_status": "fresh",
         "son_dogrulama": _an(1)},
        {"istasyon_id": "aytemiz", "yakit_tipi": "Motorin", "fiyat": 87, "price_status": "stale",
         "son_dogrulama": None},
        {"istasyon_id": "Petrol Ofisi-ISTANBUL", "yakit_tipi": "LPG", "fiyat": 46.8, "price_status": "fresh",
         "son_dogrulama": _an(20)},
    ]
    haberler = [
        {"baslik": f"Benzine 1 Ocak'ta 1,50 TL zam bekleniyor | {kaynak}", "kaynak": kaynak, "tarih": _an(saat),
         "link": f"https://ornek.test/{saat}"}
        for kaynak, saat in (("NTV", 5), ("Sözcü", 4), ("Hürriyet", 3))
    ] + [
        {"baslik": f"LPG'ye indirim bekleniyor | {kaynak}", "kaynak": kaynak, "tarih": _an(saat)}
        for kaynak, saat in (("NTV", 9), ("Habertürk", 8))
    ]
    ozet = ozet_olustur(gecmis, fiyatlar, istasyonlar, SIMDI, haberler)
    supheli = PiyasaOlayi("LPG", "indirim", -4.0, SIMDI - timedelta(days=3), {"Petrol Ofisi": -4.0},
                          {"Petrol Ofisi": SIMDI - timedelta(days=3)}, "duzeltme")
    ozet["zam_akisi"].append(piyasa_olayi_json(supheli))

    dosyalar = yayin_verisi.dosyalara_bol(ozet)
    onceki = {"surum": bildirim.SURUM, "guncelleme": _an(6), "bildirimler": []}
    akis, _ = bildirim.karar_ver(ozet, ozet["iller"], onceki, SIMDI, gonder=True)
    return {"ozet.json": dosyalar["ozet.json"], "istanbul.json": dosyalar["il/istanbul.json"],
            "bildirimler.json": akis, "konular.json": {
                "kanal": bildirim.KANAL,
                "il": {yakit: bildirim.il_konusu("ISTANBUL", yakit) for yakit in bildirim.YAKITLAR},
                "beklenti": {yakit: bildirim.beklenti_konusu(yakit) for yakit in bildirim.YAKITLAR},
            }}


def _metin(icerik: dict) -> str:
    return json.dumps(icerik, ensure_ascii=False, indent=1) + "\n"


class SozlesmeTest(unittest.TestCase):
    maxDiff = None

    def test_ornek_dosyalar_ureticinin_ciktisiyla_ayni(self):
        for ad, icerik in ornekleri_uret().items():
            with self.subTest(ad=ad):
                self.assertEqual((ORNEKLER / ad).read_text(encoding="utf-8"), _metin(icerik))

    def test_ornekler_ayirt_edici_durumlari_tasir(self):
        # Örnek yoksullaşırsa Dart tarafındaki denetim de sessizce zayıflar.
        uretilen = ornekleri_uret()
        ozet, il, akis = uretilen["ozet.json"], uretilen["istanbul.json"], uretilen["bildirimler.json"]
        self.assertEqual({o["supheli"] for o in ozet["zam_akisi"]}, {True, False})
        self.assertEqual({b["tutar"] is None for b in ozet["beklentiler"]}, {True, False})
        self.assertEqual({k["durum"] for k in il["yakitlar"]["Motorin"]}, {"fresh", "stale"})
        self.assertEqual({k["son_dogrulama"] is None for k in il["yakitlar"]["Motorin"]}, {True, False})
        self.assertTrue(any("en_dusuk" in k for k in il["yakitlar"]["Motorin"]))
        self.assertEqual({k["tur"] for k in akis["bildirimler"]}, {"gerceklesti", "beklenen"})

    def test_butun_dosyalar_ayni_surumde(self):
        # Hepsi v1 klasöründe ve uygulama her birinde aynı sürümü bekler; yalnızca
        # birini artırmak o dosyayı sahadaki bütün uygulamalarda okunmaz yapar.
        self.assertEqual(bildirim.SURUM, yayin_verisi.SURUM)


if __name__ == "__main__":
    if "--yaz" in sys.argv:
        ORNEKLER.mkdir(parents=True, exist_ok=True)
        for ad, icerik in ornekleri_uret().items():
            (ORNEKLER / ad).write_text(_metin(icerik), encoding="utf-8", newline="\n")
            print(f"[OK] {ORNEKLER / ad}")
    else:
        unittest.main()
