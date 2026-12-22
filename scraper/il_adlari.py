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


def il_adi(il: str) -> str:
    """Bilinmeyen bir ad olduğu gibi döner; yayın bilinmeyen il için durmamalı."""
    return IL_ADLARI.get(il, il)
