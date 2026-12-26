"""81 ilin veritabanındaki adı (ASCII büyük harf, normalization.PROVINCES) → Türkçe yazılışı."""

IL_ADLARI: dict[str, str] = {
    "ADANA": "Adana", "ADIYAMAN": "Adıyaman", "AFYONKARAHISAR": "Afyonkarahisar",
    "AGRI": "Ağrı", "AKSARAY": "Aksaray", "AMASYA": "Amasya", "ANKARA": "Ankara",
    "ANTALYA": "Antalya", "ARDAHAN": "Ardahan", "ARTVIN": "Artvin", "AYDIN": "Aydın",
    "BALIKESIR": "Balıkesir", "BARTIN": "Bartın", "BATMAN": "Batman", "BAYBURT": "Bayburt",
    "BILECIK": "Bilecik", "BINGOL": "Bingöl", "BITLIS": "Bitlis", "BOLU": "Bolu",
    "BURDUR": "Burdur", "BURSA": "Bursa", "CANAKKALE": "Çanakkale", "CANKIRI": "Çankırı",
    "CORUM": "Çorum", "DENIZLI": "Denizli", "DIYARBAKIR": "Diyarbakır", "DUZCE": "Düzce",
    "EDIRNE": "Edirne", "ELAZIG": "Elazığ", "ERZINCAN": "Erzincan", "ERZURUM": "Erzurum",
    "ESKISEHIR": "Eskişehir", "GAZIANTEP": "Gaziantep", "GIRESUN": "Giresun",
    "GUMUSHANE": "Gümüşhane", "HAKKARI": "Hakkari", "HATAY": "Hatay", "IGDIR": "Iğdır",
    "ISPARTA": "Isparta", "ISTANBUL": "İstanbul", "IZMIR": "İzmir",
    "KAHRAMANMARAS": "Kahramanmaraş", "KARABUK": "Karabük", "KARAMAN": "Karaman",
    "KARS": "Kars", "KASTAMONU": "Kastamonu", "KAYSERI": "Kayseri", "KILIS": "Kilis",
    "KIRIKKALE": "Kırıkkale", "KIRKLARELI": "Kırklareli", "KIRSEHIR": "Kırşehir",
    "KOCAELI": "Kocaeli", "KONYA": "Konya", "KUTAHYA": "Kütahya", "MALATYA": "Malatya",
    "MANISA": "Manisa", "MARDIN": "Mardin", "MERSIN": "Mersin", "MUGLA": "Muğla",
    "MUS": "Muş", "NEVSEHIR": "Nevşehir", "NIGDE": "Niğde", "ORDU": "Ordu",
    "OSMANIYE": "Osmaniye", "RIZE": "Rize", "SAKARYA": "Sakarya", "SAMSUN": "Samsun",
    "SANLIURFA": "Şanlıurfa", "SIIRT": "Siirt", "SINOP": "Sinop", "SIRNAK": "Şırnak",
    "SIVAS": "Sivas", "TEKIRDAG": "Tekirdağ", "TOKAT": "Tokat", "TRABZON": "Trabzon",
    "TUNCELI": "Tunceli", "USAK": "Uşak", "VAN": "Van", "YALOVA": "Yalova",
    "YOZGAT": "Yozgat", "ZONGULDAK": "Zonguldak",
}

# Trafik kodu sırasıyla iller (01 Adana … 81 Düzce); EPDK servisleri ili kodla sorar.
_KOD_SIRASI = (
    "ADANA ADIYAMAN AFYONKARAHISAR AGRI AMASYA ANKARA ANTALYA ARTVIN AYDIN BALIKESIR "
    "BILECIK BINGOL BITLIS BOLU BURDUR BURSA CANAKKALE CANKIRI CORUM DENIZLI "
    "DIYARBAKIR EDIRNE ELAZIG ERZINCAN ERZURUM ESKISEHIR GAZIANTEP GIRESUN GUMUSHANE HAKKARI "
    "HATAY ISPARTA MERSIN ISTANBUL IZMIR KARS KASTAMONU KAYSERI KIRKLARELI KIRSEHIR "
    "KOCAELI KONYA KUTAHYA MALATYA MANISA KAHRAMANMARAS MARDIN MUGLA MUS NEVSEHIR "
    "NIGDE ORDU RIZE SAKARYA SAMSUN SIIRT SINOP SIVAS TEKIRDAG TOKAT "
    "TRABZON TUNCELI SANLIURFA USAK VAN YOZGAT ZONGULDAK AKSARAY BAYBURT KARAMAN "
    "KIRIKKALE BATMAN SIRNAK BARTIN ARDAHAN IGDIR YALOVA KARABUK KILIS OSMANIYE DUZCE"
).split()
IL_KODLARI: dict[str, str] = {il: f"{kod:02d}" for kod, il in enumerate(_KOD_SIRASI, 1)}


def il_adi(il: str) -> str:
    """Bilinmeyen bir ad olduğu gibi döner; yayın bilinmeyen il için durmamalı."""
    return IL_ADLARI.get(il, il)
