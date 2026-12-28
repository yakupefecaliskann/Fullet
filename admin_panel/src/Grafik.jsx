// Günlük sayı grafiği: tek seri, tek renk. Üzerine gelinen, dokunulan ya da ok
// tuşlarıyla seçilen günün değeri üstte yazar; aynı veri tablo olarak da açılır.
import { useState } from 'react';

import { sayiMetni } from './bicim.js';
import { gunMetni } from './zaman.js';

// Eksenin üst sınırı: en büyük değeri kapsayan yuvarlak ve çift sayı.
function ustSinir(enBuyuk) {
  const adimlar = [2, 4, 6, 10, 14, 20, 30, 40, 60, 100, 200, 400, 600, 1000, 2000, 4000, 10000];
  return adimlar.find((a) => a >= enBuyuk) ?? enBuyuk;
}

export default function GunlukGrafik({ veri, birim }) {
  const [secili, setSecili] = useState(null);
  const ust = ustSinir(Math.max(...veri.map((g) => g.deger)));
  const gosterilen = veri[secili ?? veri.length - 1];
  const toplam = veri.reduce((t, g) => t + g.deger, 0);
  const tusla = (olay) => {
    const adim = { ArrowLeft: -1, ArrowRight: 1 }[olay.key];
    if (!adim) return;
    olay.preventDefault();
    setSecili((s) => Math.max(0, Math.min(veri.length - 1, (s ?? veri.length - 1) + adim)));
  };
  return (
    <div className="grafik">
      <p className="grafik-deger" aria-live="polite">
        <strong>{sayiMetni(gosterilen.deger)}</strong> {birim}
        <span> · {secili === null ? 'bugün' : gunMetni(gosterilen.gun)}</span>
      </p>
      <div
        className="grafik-alan"
        role="group"
        tabIndex={0}
        aria-label={`Günlük ${birim}, ${gunMetni(veri[0].gun)} ile ${gunMetni(veri.at(-1).gun)} arası toplam ${sayiMetni(toplam)}. Günler arasında ok tuşlarıyla gezilir.`}
        onKeyDown={tusla}
        onPointerLeave={() => setSecili(null)}
        onBlur={() => setSecili(null)}
      >
        <div className="izgara-cizgisi cizgi-ust"><span>{sayiMetni(ust)}</span></div>
        <div className="izgara-cizgisi cizgi-orta"><span>{sayiMetni(ust / 2)}</span></div>
        <div className="sutunlar">
          {veri.map((g, i) => (
            <span
              key={g.gun}
              className={i === secili ? 'sutun secili' : 'sutun'}
              onPointerEnter={() => setSecili(i)}
              onPointerDown={() => setSecili(i)}
            >
              <span style={{ height: `${(g.deger / ust) * 100}%` }} />
            </span>
          ))}
        </div>
      </div>
      <div className="grafik-eksen" aria-hidden="true">
        <span>{gunMetni(veri[0].gun)}</span>
        {veri.length > 2 ? <span>{gunMetni(veri[Math.floor(veri.length / 2)].gun)}</span> : null}
        <span>{gunMetni(veri.at(-1).gun)}</span>
      </div>
      <details className="teknik">
        <summary>Tablo olarak göster</summary>
        <table className="tablo">
          <thead><tr><th scope="col">Gün</th><th scope="col">{birim}</th></tr></thead>
          <tbody>
            {[...veri].reverse().map((g) => <tr key={g.gun}><td>{gunMetni(g.gun)}</td><td>{sayiMetni(g.deger)}</td></tr>)}
          </tbody>
        </table>
      </details>
    </div>
  );
}
