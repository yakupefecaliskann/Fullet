// Açılış ekranı: önce uyarılar, sonra fiyatlar, zam beklentisi, kullanıcılar ve
// sistemin tek bakışlık hâli. Ayrıntılar kendi sekmelerinde.
import { ChevronRight } from 'lucide-react';

import { Bolum, DurumIsareti, OkunamadiNotu, SayiKutusu, sayiMetni } from '../bilesenler.jsx';
import { tlMetni } from '../bicim.js';
import { FIYAT_KOSU_DAKIKASI, FIYAT_KOSU_SAATLERI_UTC, YAKIT_ADLARI, enKotuTon } from '../ozet.js';
import Uyarilar, { Onarilanlar } from '../Uyarilar.jsx';
import { gunluSaat, onceMetni, sonrakiZamanlama, takvimGunuMetni, tsiSaat } from '../zaman.js';
import Fiyatlar from './Fiyatlar.jsx';

const GOSTERILEN_ZAM = 4;

function GenelKart({ genel, fiyatKosusu, simdi }) {
  const sonraki = tsiSaat(sonrakiZamanlama(FIYAT_KOSU_SAATLERI_UTC, FIYAT_KOSU_DAKIKASI, simdi));
  return (
    <section className={`genel genel-${genel.ton}`} aria-live="polite">
      <DurumIsareti ton={genel.ton} boyut="buyuk" />
      <div>
        <h1>{genel.baslik}</h1>
        <p>{genel.alt}</p>
        <p className="genel-not">
          {fiyatKosusu.sonBaslangic ? `Fiyatlar ${onceMetni(fiyatKosusu.sonBaslangic, simdi)} kontrol edildi, ` : ''}
          {`sonraki kontrol ${sonraki}`}
        </p>
      </div>
    </section>
  );
}

function DevamBagi({ sekme, children }) {
  return <a className="devam" href={`#${sekme}`}>{children}<ChevronRight aria-hidden="true" /></a>;
}

function Zamlar({ zamlar, beklenenler, simdi }) {
  return (
    <Bolum id="zam" baslik="Zam ve indirim">
      <ul className="liste">
        {beklenenler.length ? beklenenler.map((b) => (
          <li key={`${b.yakit}-${b.yon}`} className="satir">
            <div className="satir-ana">
              <span className="satir-ad">{YAKIT_ADLARI[b.yakit] ?? b.yakit}: {b.yon} bekleniyor</span>
              <span className="satir-deger">{b.tutar ? `${tlMetni(b.tutar)} TL` : 'tutar belli değil'}</span>
            </div>
            <p className="satir-not">
              {b.beklenen_gun ? `${takvimGunuMetni(b.beklenen_gun)} için ` : ''}{b.kaynak_sayisi} haber kaynağı yazıyor
              {b.karsi_kaynak_sayisi ? `, ${b.karsi_kaynak_sayisi} kaynak tersini söylüyor` : ''}.
            </p>
          </li>
        )) : <li className="satir satir-not">Şu an beklenen bir değişim yok.</li>}
        {zamlar.slice(0, GOSTERILEN_ZAM).map((z) => (
          <li key={`${z.yakit}-${z.zaman}`} className="satir">
            <div className="satir-ana">
              <span className="satir-ad">{YAKIT_ADLARI[z.yakit] ?? z.yakit}</span>
              <span className={`satir-deger ${z.yon === 'zam' ? 'zam' : 'indirim'}`}>
                {z.yon === 'zam' ? '▲ ' : '▼ '}{tlMetni(Math.abs(z.fark))} TL {z.yon}
              </span>
            </div>
            <p className="satir-not">
              {gunluSaat(z.zaman, simdi)} · {Object.keys(z.markalar ?? {}).length} marka{z.supheli ? ' · şüpheli, doğrulanmadı' : ''}
            </p>
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

function KullaniciOzeti({ kullanim, okunamadi, eski, simdi }) {
  const yeni = kullanim?.enYeniSurum;
  return (
    <Bolum id="kullanici-ozet" baslik="Kullanıcılar" ek="cihaz sayısı">
      {okunamadi ? <OkunamadiNotu bolum="Kullanım" eski={eski} simdi={simdi} /> : null}
      {kullanim ? (
        <>
          <div className="sayilar">
            <SayiKutusu etiket="Bugün" deger={sayiMetni(kullanim.gun)} alt="son 24 saat" />
            <SayiKutusu etiket="Bu hafta" deger={sayiMetni(kullanim.hafta)} alt="son 7 gün" />
            <SayiKutusu etiket="Geri dönen" deger={sayiMetni(kullanim.donenHafta)} alt="son 7 gün" />
          </div>
          {yeni ? (
            <p className="satir-not ust-bosluk">
              En yeni sürüm {yeni.surum}: {sayiMetni(yeni.sayi)} cihaz, başka bir gün yeniden açan {sayiMetni(yeni.donen)}.
            </p>
          ) : null}
        </>
      ) : null}
      <DevamBagi sekme="kullanicilar">Kullanıcılara git</DevamBagi>
    </Bolum>
  );
}

function SistemOzeti({ durum, simdi }) {
  const okundu = (ad) => !durum.okunamayan.includes(ad) || ad in durum.eskiVeri;
  const satirlar = [
    okundu('kosular') && ['Fiyat koşusu', durum.fiyatKosusu.ton, durum.fiyatKosusu.sonBaslangic ? onceMetni(durum.fiyatKosusu.sonBaslangic, simdi) : 'kayıt yok'],
    durum.markalar.length > 0 && ['Marka fiyatları', enKotuTon(durum.markalar.map((m) => m.ton)),
      `${sayiMetni(durum.markalar.reduce((t, m) => t + m.istasyon, 0))} istasyon`],
    durum.yayin && ['Uygulama verisi', durum.yayin.ton, durum.yayin.yok ? 'yayında yok' : `${durum.yayin.ilSayisi} il`],
    okundu('kosular') && ['Haber ve istasyon listeleri',
      enKotuTon(durum.diger.map((k) => k.ton).filter((ton) => ton !== 'bilinen')),
      durum.haber?.sonHaber ? `son haber ${onceMetni(durum.haber.sonHaber, simdi)}` : ''],
  ].filter(Boolean);
  return (
    <Bolum id="sistem-ozet" baslik="Sistem">
      <ul className="liste sik">
        {satirlar.map(([ad, ton, deger]) => (
          <li key={ad} className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={ton} boyut="kucuk" />
              <span className="satir-ad">{ad}</span>
              <span className="satir-deger">{deger}</span>
            </div>
          </li>
        ))}
      </ul>
      <DevamBagi sekme="sistem">Ayrıntılara git</DevamBagi>
    </Bolum>
  );
}

export default function Ozet({ durum, bolumDurumu, ilOku, takip, simdi }) {
  return (
    <>
      <GenelKart genel={durum.genel} fiyatKosusu={durum.fiyatKosusu} simdi={simdi} />
      <Uyarilar uyarilar={durum.uyarilar} takip={takip} simdi={simdi} />
      <Onarilanlar liste={takip.onarilanlar} simdi={simdi} />
      <div className="izgara">
        <Fiyatlar durum={durum} ilOku={ilOku} simdi={simdi} />
        <Zamlar zamlar={durum.zamlar} beklenenler={durum.beklenenler} simdi={simdi} />
        <KullaniciOzeti kullanim={durum.kullanim} {...bolumDurumu('kullanim')} />
        <SistemOzeti durum={durum} simdi={simdi} />
      </div>
    </>
  );
}
