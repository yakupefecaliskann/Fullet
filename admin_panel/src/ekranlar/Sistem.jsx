// Botlar, marka kapsamı ve listeler: "neden?" diye bakılan ekran.
import { Acilir, BosDurum, Bolum, DurumIsareti, OkunamadiNotu, sayiMetni } from '../bilesenler.jsx';
import {
  FIYAT_KOSU_DAKIKASI, FIYAT_KOSU_SAATLERI_UTC, GOSTERILEN_ISTASYON_SAYISI, YAKITLAR, YAKIT_ADLARI,
} from '../ozet.js';
import { Bilinenler } from '../Uyarilar.jsx';
import { gunluSaat, onceMetni, sonrakiZamanlama, sureMetni, tsiSaat } from '../zaman.js';

function KosuGecmisi({ gecmis, simdi }) {
  return (
    <span className="gecmis" role="list" aria-label={`Son ${gecmis.length} koşu, eskiden yeniye`}>
      {gecmis.map((kosu) => (
        <span key={kosu.id} role="listitem" title={`${gunluSaat(kosu.baslangic, simdi)} ${kosu.durumAdi}`}>
          <DurumIsareti ton={kosu.ton} boyut="mini" etiket={`${gunluSaat(kosu.baslangic, simdi)} ${kosu.durumAdi}`} />
        </span>
      ))}
    </span>
  );
}

function FiyatKosusu({ ozet, okunamadi, eski, simdi }) {
  const sonraki = `sonraki ${tsiSaat(sonrakiZamanlama(FIYAT_KOSU_SAATLERI_UTC, FIYAT_KOSU_DAKIKASI, simdi))}`;
  return (
    <Bolum id="kosu" baslik="Fiyat koşusu" ek={ozet.sonBaslangic ? `${onceMetni(ozet.sonBaslangic, simdi)} · ${sonraki}` : sonraki}>
      {okunamadi ? <OkunamadiNotu bolum="Koşular" eski={eski} simdi={simdi} /> : null}
      {!okunamadi && !ozet.botlar.length ? <BosDurum>Fiyat koşusu kaydı yok.</BosDurum> : null}
      <ul className="liste">
        {ozet.botlar.map((bot) => (
          <li key={bot.bot} className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={bot.ton} />
              <span className="satir-ad">{bot.ad}</span>
              <KosuGecmisi gecmis={bot.gecmis} simdi={simdi} />
            </div>
            <p className="satir-not girintili">
              {[
                bot.gecikti ? `${bot.durumAdi} · ${onceMetni(bot.baslangic, simdi)}` : bot.durumAdi,
                bot.kapsam ? `okunan ${bot.kapsam}` : null,
                sureMetni(bot.sure),
              ].filter(Boolean).join(' · ')}
            </p>
          </li>
        ))}
      </ul>
      <p className="satir-not">Küçük işaretler son koşulardır; en sağdaki en yenisi.</p>
    </Bolum>
  );
}

function Markalar({ markalar, okunamadi, eski, simdi }) {
  const sorunlu = markalar.filter((m) => m.uyarilar.length);
  return (
    <Bolum id="marka" baslik="Markalar" ek="fiyatı görünen istasyon oranı">
      {okunamadi ? <OkunamadiNotu bolum="Markalar" eski={eski} simdi={simdi} /> : null}
      {markalar.length ? (
        <table className="tablo marka-tablosu">
          <thead>
            <tr>
              <th scope="col">Marka</th>
              {YAKITLAR.map((y) => <th key={y} scope="col">{YAKIT_ADLARI[y]}</th>)}
            </tr>
          </thead>
          <tbody>
            {markalar.map((m) => (
              <tr key={m.marka}>
                <th scope="row">
                  <span className="marka-hucresi">
                    <DurumIsareti ton={m.ton} boyut="kucuk" />
                    <span>{m.marka}<small>{sayiMetni(m.istasyon)} istasyon</small></span>
                  </span>
                </th>
                {m.yakitlar.map((y) => (
                  <td key={y.yakit} className={y.bekleniyor && y.ton !== 'iyi' ? 'dusuk' : undefined}>
                    {y.bekleniyor || y.sayi ? `%${Math.floor(y.oran * 100)}` : '–'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {sorunlu.length ? (
        <ul className="marka-uyarilar">
          {sorunlu.flatMap((m) => m.uyarilar.map((u) => (
            <li key={`${m.marka}-${u.metin}`}><DurumIsareti ton={u.ton} boyut="kucuk" />{m.marka}: {u.metin}</li>
          )))}
        </ul>
      ) : null}
      {markalar.length ? <p className="satir-not ust-bosluk">“–”: o markanın bu yakıtını istasyon istasyon göstermiyoruz.</p> : null}
    </Bolum>
  );
}

function IstasyonListesi({ baslik, satirlar, zamanAdi, simdi }) {
  if (!satirlar.length) return null;
  return (
    <li>
      <Acilir
        ozet={(
          <span className="satir-ana">
            <span className="satir-ad">{baslik}</span>
            <span className="satir-deger">{sayiMetni(satirlar.length)}</span>
          </span>
        )}
      >
        <ul className="liste sik">
          {satirlar.slice(0, GOSTERILEN_ISTASYON_SAYISI).map((s) => (
            <li key={s.id} className="satir-not">
              {s.marka} · {s.isim}, {s.ilce ? `${s.ilce}, ` : ''}{s.il} · {onceMetni(s[zamanAdi], simdi)}
            </li>
          ))}
        </ul>
        {satirlar.length > GOSTERILEN_ISTASYON_SAYISI ? (
          <p className="satir-not">{sayiMetni(satirlar.length)} kaydın {GOSTERILEN_ISTASYON_SAYISI} tanesi gösteriliyor.</p>
        ) : null}
      </Acilir>
    </li>
  );
}

function IstasyonDegisimleri({ istasyonlar, okunamadi, eski, simdi }) {
  const bos = istasyonlar && !istasyonlar.kapanan.length && !istasyonlar.izlenen.length;
  return (
    <Bolum id="istasyon" baslik="İstasyon değişimleri">
      {okunamadi ? <OkunamadiNotu bolum="İstasyon değişimleri" eski={eski} simdi={simdi} /> : null}
      {bos ? <BosDurum>Gizlenen ya da izlenen istasyon yok.</BosDurum> : null}
      {istasyonlar && !bos ? (
        <ul className="liste">
          <IstasyonListesi baslik="Kapandığı için haritadan gizlenen" satirlar={istasyonlar.kapanan} zamanAdi="kapanma_tarihi" simdi={simdi} />
          <IstasyonListesi baslik="Listede yok, bir hafta daha izleniyor" satirlar={istasyonlar.izlenen} zamanAdi="listede_yok_ilk" simdi={simdi} />
        </ul>
      ) : null}
    </Bolum>
  );
}

function Diger({ diger, haber, bolumDurumu, simdi }) {
  const haberDurumu = bolumDurumu('haber');
  const kosuDurumu = bolumDurumu('kosular');
  return (
    <Bolum id="diger" baslik="Haber ve istasyon listeleri">
      {haberDurumu.okunamadi ? <OkunamadiNotu bolum="Haberler" eski={haberDurumu.eski} simdi={simdi} /> : null}
      {haber ? (
        <p className="satir-not">
          {haber.sonHaber ? `Son haber ${onceMetni(haber.sonHaber, simdi)}` : 'Henüz haber yok'}
          {` · son 24 saatte ${sayiMetni(haber.gunluk)} haber`}
        </p>
      ) : null}
      {kosuDurumu.okunamadi ? <OkunamadiNotu bolum="Koşular" eski={kosuDurumu.eski} simdi={simdi} /> : null}
      <ul className="liste sik">
        {diger.map((kosu) => (
          <li key={kosu.bot} className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={kosu.ton} boyut="kucuk" />
              <span className="satir-ad">{kosu.ad}</span>
              <span className="satir-deger">
                {kosu.baslangic ? `${kosu.durumAdi} · ${onceMetni(kosu.baslangic, simdi)}` : kosu.durumAdi}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

export default function Sistem({ durum, bolumDurumu, simdi }) {
  return (
    <>
      <h1 className="sayfa-basligi">Sistem</h1>
      <Bilinenler liste={durum.uyarilar.bilinen} simdi={simdi} />
      <div className="izgara">
        <FiyatKosusu ozet={durum.fiyatKosusu} {...bolumDurumu('kosular')} />
        <Markalar markalar={durum.markalar} {...bolumDurumu('markalar')} />
        <Diger diger={durum.diger} haber={durum.haber} bolumDurumu={bolumDurumu} simdi={simdi} />
        <IstasyonDegisimleri istasyonlar={durum.istasyonlar} {...bolumDurumu('istasyonlar')} />
      </div>
    </>
  );
}
