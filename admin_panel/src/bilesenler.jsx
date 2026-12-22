// Durum ekranının küçük yapı taşları. Durum rengi hiçbir yerde tek başına
// anlam taşımaz: her zaman biçimi farklı bir ikon ve bir yazıyla gelir (sarı,
// açık zeminde 1,8:1 kontrastla tek başına okunmaz).
import { Check, ChevronDown, TriangleAlert, X } from 'lucide-react';

import { sayiMetni } from './bicim.js';
import { onceMetni } from './zaman.js';

export { sayiMetni };

const TON_IKONU = { iyi: Check, uyari: TriangleAlert, kotu: X };
const TON_ADI = { iyi: 'Yolunda', uyari: 'Uyarı', kotu: 'Sorun' };

export function DurumIsareti({ ton, boyut = 'orta', etiket }) {
  const Ikon = TON_IKONU[ton] || TriangleAlert;
  return (
    <span className={`isaret isaret-${ton} isaret-${boyut}`} role="img" aria-label={etiket || TON_ADI[ton]}>
      <Ikon aria-hidden="true" strokeWidth={3} />
    </span>
  );
}

export function Bolum({ id, baslik, ek, children }) {
  return (
    <section className="bolum" aria-labelledby={`${id}-baslik`}>
      <div className="bolum-ust">
        <h2 id={`${id}-baslik`}>{baslik}</h2>
        {ek ? <span className="bolum-ek">{ek}</span> : null}
      </div>
      {children}
    </section>
  );
}

export function BosDurum({ children }) {
  return <p className="bos">{children}</p>;
}

// eski: gösterilen önceki verinin okunduğu an (yoksa bölüm boş).
export function OkunamadiNotu({ bolum, eski, simdi }) {
  return (
    <p className="okunamadi" role="alert">
      <DurumIsareti ton="uyari" boyut="kucuk" />
      {eski
        ? `${bolum} okunamadı; ${onceMetni(eski, simdi)} okunan veri gösteriliyor.`
        : `${bolum} okunamadı. Yenilemeyi dene.`}
    </p>
  );
}

// Kapsam çubuğu: dolgu durumu taşır, iz aynı rengin açık tonudur. Oran yazıyla
// da verilir; çubuk yalnızca bir bakışta okunması içindir.
export function KapsamCubugu({ oran, ton, etiket }) {
  const yuzde = Math.max(0, Math.min(1, oran)) * 100;
  return (
    <span
      className={`cubuk cubuk-${ton}`}
      role="meter"
      aria-label={etiket}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(yuzde)}
    >
      <span className="cubuk-dolgu" style={{ width: `${yuzde}%` }} />
    </span>
  );
}

export function SayiKutusu({ etiket, deger, alt }) {
  return (
    <div className="sayi-kutusu">
      <span className="sayi-etiket">{etiket}</span>
      <span className="sayi-deger">{deger}</span>
      {alt ? <span className="sayi-alt">{alt}</span> : null}
    </div>
  );
}

export function Acilir({ ozet, children }) {
  return (
    <details className="acilir">
      <summary>
        {ozet}
        <ChevronDown className="acilir-ok" aria-hidden="true" />
      </summary>
      <div className="acilir-ic">{children}</div>
    </details>
  );
}
