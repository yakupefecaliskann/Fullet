"""EPDK'nın açık web servisleriyle konuşan ortak parça (genelSorgu, SOAP 1.1)."""
from __future__ import annotations

from xml.etree import ElementTree

from http_utils import yaniti_denetle

BASLIKLAR = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "genelSorgu"}


def istek_govdesi(sorgu_no: int, *parametreler: str | int) -> str:
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:gen="http://genel.service.ws.epvys.g222.tubitak.gov.tr/">'
        "<soapenv:Header/><soapenv:Body><gen:genelSorgu>"
        f"<sorguNo>{sorgu_no}</sorguNo>"
        + "".join(f"<parametreler>{parametre}</parametreler>" for parametre in parametreler)
        + "</gen:genelSorgu></soapenv:Body></soapenv:Envelope>"
    )


def satirlar(soap_metni: str, satir_etiketi: str) -> list[dict[str, str]]:
    """Yanıttaki `satir_etiketi` öğeleri, alan adı → metin.

    Sonuç XML'i `<return>` öğesinin içinde metin olarak gelir (kaçışlı ya da CDATA);
    XML ayrıştırıcısı ikisini de aynı metne çevirir.
    """
    zarf = ElementTree.fromstring(soap_metni)
    donus = next((e for e in zarf.iter() if e.tag.rsplit("}", 1)[-1] == "return"), None)
    if donus is None or not (donus.text or "").strip():
        return []
    return [{c.tag: (c.text or "").strip() for c in satir}
            for satir in ElementTree.fromstring(donus.text.strip()).iter(satir_etiketi)]


def sor(oturum, uc_nokta: str, zaman_asimi: tuple[int, int], sorgu_no: int, *parametreler: str | int) -> str:
    yanit = oturum.post(uc_nokta, data=istek_govdesi(sorgu_no, *parametreler).encode("utf-8"),
                        headers=BASLIKLAR, timeout=zaman_asimi)
    yaniti_denetle(yanit)
    return yanit.text
