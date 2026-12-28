// Sekmeler ve seçili ekran. Sekme adres parçasında durur (#sistem): telefonun
// geri tuşu önceki sekmeye döner. Supabase'in giriş parçası (#access_token=…)
// sekme adı değildir, Özet'e düşer.
import { Bell, House, ServerCog, Users } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import { DurumIsareti } from './bilesenler.jsx';
import Bildirimler from './ekranlar/Bildirimler.jsx';
import Kullanicilar from './ekranlar/Kullanicilar.jsx';
import Ozet from './ekranlar/Ozet.jsx';
import Sistem from './ekranlar/Sistem.jsx';
import { durumuHesapla } from './hesap.js';
import {
  isaretiKaldir, isaretle, isaretleriOku, isaretleriYaz, kapananlariIsle, onarilanlar,
} from './takip.js';

const SEKMELER = [
  ['ozet', 'Özet', House, Ozet],
  ['kullanicilar', 'Kullanıcılar', Users, Kullanicilar],
  ['bildirimler', 'Bildirimler', Bell, Bildirimler],
  ['sistem', 'Sistem', ServerCog, Sistem],
];

function adrestekiSekme() {
  const ad = window.location.hash.slice(1);
  return SEKMELER.some(([id]) => id === ad) ? ad : 'ozet';
}

function useSekme() {
  const [sekme, setSekme] = useState(adrestekiSekme);
  useEffect(() => {
    const degisti = () => {
      setSekme(adrestekiSekme());
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', degisti);
    return () => window.removeEventListener('hashchange', degisti);
  }, []);
  return sekme;
}

// Yöneticinin işaretleri (takip.js) ve onlardan çıkan Onarıldı listesi.
function useTakip(durum, yenile, simdi) {
  const [isaretler, setIsaretler] = useState(isaretleriOku);
  const acik = useMemo(() => new Set(
    [...(durum.uyarilar?.acil ?? []), ...(durum.uyarilar?.takip ?? [])].map((u) => u.anahtar).filter(Boolean),
  ), [durum]);
  const tamOkundu = !durum.baglantiYok && !durum.okunamayan.length;
  useEffect(() => {
    if (tamOkundu) setIsaretler((onceki) => kapananlariIsle(onceki, acik, simdi));
  }, [tamOkundu, acik, simdi]);
  useEffect(() => isaretleriYaz(isaretler), [isaretler]);
  return {
    isaretler,
    kosular: durum.kosular ?? [],
    onarilanlar: durum.baglantiYok ? [] : onarilanlar(durum.kapananlar, isaretler, acik, simdi),
    kaldir: (uyari) => setIsaretler((onceki) => isaretiKaldir(onceki, uyari)),
    isaretle: (uyari, tur) => {
      setIsaretler((onceki) => isaretle(onceki, uyari, tur, Date.now()));
      // Sorun bu arada kapandıysa hemen görünsün.
      if (tur === 'halledildi') yenile();
    },
  };
}

// Hiçbir bölüm okunamadı ve elde önceki veri yok (ör. telefon çevrimdışı).
function BaglantiYok({ hata }) {
  return (
    <section className="genel genel-uyari" aria-live="polite">
      <DurumIsareti ton="uyari" boyut="buyuk" />
      <div>
        <h1>Veriler okunamadı</h1>
        <p>Bağlantını kontrol edip yenile. Bu, sistemin durumu hakkında bir şey söylemez.</p>
        {hata ? <p className="genel-not">Hata: {hata}</p> : null}
      </div>
    </section>
  );
}

function Sekmeler({ secili, acil }) {
  return (
    <nav className="sekmeler" aria-label="Bölümler">
      {SEKMELER.map(([id, ad, Ikon]) => (
        <a key={id} href={`#${id}`} aria-current={id === secili ? 'page' : undefined}>
          <span className="sekme-ikon">
            <Ikon aria-hidden="true" />
            {id === 'ozet' && acil ? <span className="rozet" aria-label={`${acil} acil`}>{acil}</span> : null}
          </span>
          {ad}
        </a>
      ))}
    </nav>
  );
}

export default function Panel({ yuk, ilOku, yenile, simdi, cikis }) {
  const durum = useMemo(() => durumuHesapla(yuk, simdi), [yuk, simdi]);
  const sekme = useSekme();
  const takip = useTakip(durum, yenile, simdi);
  const acil = durum.uyarilar?.acil.length ?? 0;
  useEffect(() => {
    document.title = acil ? `(${acil}) Fullet Durum` : 'Fullet Durum';
  }, [acil]);
  if (durum.baglantiYok) return <main className="icerik"><BaglantiYok hata={durum.hata} />{cikis}</main>;
  const bolumDurumu = (ad) => ({ okunamadi: durum.okunamayan.includes(ad), eski: durum.eskiVeri[ad], simdi });
  const Ekran = SEKMELER.find(([id]) => id === sekme)[3];
  return (
    <>
      <Sekmeler secili={sekme} acil={acil} />
      <main className="icerik">
        <Ekran durum={durum} bolumDurumu={bolumDurumu} ilOku={ilOku} takip={takip} simdi={simdi} />
        {sekme === 'sistem' ? cikis : null}
      </main>
    </>
  );
}
