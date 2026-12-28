import { BosDurum, Bolum, DurumIsareti, OkunamadiNotu, sayiMetni } from '../bilesenler.jsx';
import { AKIS_GUN, SESSIZ_SAATLER } from '../ozet.js';
import { gunluSaat } from '../zaman.js';

function sonucMetni(b) {
  if (!b.gonderildi) return 'Gönderilmedi, yalnız uygulamadaki listeye eklendi.';
  if (b.adet === null) return 'Gönderildi. Sonucu kaydedilmemiş; kayıt 27 Aralık 2026’da başladı.';
  if (b.kabul === null) return 'Gönderim yarıda kaldı; kaçının gittiği bilinmiyor.';
  return `Google ${sayiMetni(b.adet)} mesajdan ${sayiMetni(b.kabul)} tanesini kabul etti.`;
}

export default function Bildirimler({ durum, bolumDurumu, simdi }) {
  const { okunamadi, eski } = bolumDurumu('yayin');
  const [bas, son] = SESSIZ_SAATLER.map((s) => `${String(s).padStart(2, '0')}:00`);
  return (
    <>
      <h1 className="sayfa-basligi">Bildirimler</h1>
      <Bolum id="bildirim" baslik="Kullanıcılara gidenler" ek={`son ${AKIS_GUN} gün`}>
        {okunamadi ? <OkunamadiNotu bolum="Bildirimler" eski={eski} simdi={simdi} /> : null}
        {!okunamadi && !durum.bildirimler.length ? <BosDurum>Bu sürede bildirim yok.</BosDurum> : null}
        <ul className="liste">
          {durum.bildirimler.map((b) => (
            <li key={b.kimlik} className="bildirim">
              <DurumIsareti ton={b.ton} etiket={{ iyi: 'Gönderildi', kotu: 'Sorunlu', bilinen: b.gonderildi ? 'Sonucu bilinmiyor' : 'Gönderilmedi' }[b.ton]} />
              <div>
                <p className="satir-ad">{b.baslik}</p>
                <p className="bildirim-metin">{b.metin}</p>
                <p className="satir-not">
                  {gunluSaat(b.karar, simdi)} · {b.herkese ? 'bütün illere' : `${sayiMetni(b.ilSayisi)} ile`}
                </p>
                <p className="satir-not">{sonucMetni(b)}</p>
              </div>
            </li>
          ))}
        </ul>
      </Bolum>
      <p className="satir-not dipnot">
        {bas}–{son} arası bildirim gitmez; gece gelen zam sabah bildirilir. Google’ın kabul etmesi, bildirimin
        telefonda göründüğünü kanıtlamaz.
      </p>
    </>
  );
}
