// Uyarı grupları: kırmızı acil, sarı takip, gri bilinen. Rengin yanında her
// zaman ikon ve grup adı vardır. Aciller adımlarıyla açık gelir.
import { Copy, SearchCheck } from 'lucide-react';
import { useState } from 'react';

import { Acilir, DurumIsareti } from './bilesenler.jsx';
import { ONARILAN_GUN } from './ozet.js';
import { bildirimMetni, isaretDurumu } from './takip.js';
import { SEVIYE_TONU, sonrakiKontrol } from './uyarilar.js';
import { gunluSaat, onceMetni } from './zaman.js';

function isaretMetni(durum, uyari, simdi) {
  switch (durum?.tur) {
    case 'bildirildi':
      return ['Claude’a bildirdin', `Metni ${onceMetni(durum.an, simdi)} kopyaladın. Claude düzelttiğini söyleyince “Hallettim, kontrol et” düğmesine bas.`];
    case 'bekliyor':
      return ['Kontrol bekleniyor', `Sistem ${sonrakiKontrol(uyari.bot, simdi)} bakacak. Düzeldiyse bu uyarı kendiliğinden kapanır ve “Onarıldı” listesine geçer.`];
    case 'kontrolde':
      return ['Kontrol ediliyor', 'Sistem şu an bakıyor. Sonuç bir saat içinde burada yazar.'];
    case 'suruyor':
      return ['Kontrol edildi: henüz düzelmemiş', `Sistem yeniden baktı (${gunluSaat(durum.an, simdi)}), sorun sürüyor. Claude’a yeniden bildir.`];
    default:
      return null;
  }
}

function Eylemler({ uyari, durum, takip, simdi }) {
  const [kopyaHatasi, setKopyaHatasi] = useState(false);
  const bildir = async () => {
    try {
      await navigator.clipboard.writeText(bildirimMetni(uyari, simdi));
      setKopyaHatasi(false);
      takip.isaretle(uyari, 'bildirildi');
    } catch {
      setKopyaHatasi(true);
    }
  };
  const bildirildi = durum && durum.tur !== 'suruyor';
  return (
    <>
      <div className="eylemler">
        <button type="button" className={bildirildi ? 'dugme dugme-ikincil' : 'dugme'} onClick={bildir}>
          <Copy aria-hidden="true" />{bildirildi ? 'Metni yeniden kopyala' : 'Claude’a bildir'}
        </button>
        {durum?.tur === 'bekliyor' || durum?.tur === 'kontrolde' ? null : (
          <button type="button" className={durum?.tur === 'bildirildi' ? 'dugme' : 'dugme dugme-ikincil'} onClick={() => takip.isaretle(uyari, 'halledildi')}>
            <SearchCheck aria-hidden="true" />Hallettim, kontrol et
          </button>
        )}
        {durum ? <button type="button" className="dugme dugme-yazi" onClick={() => takip.kaldir(uyari)}>İşareti kaldır</button> : null}
      </div>
      {kopyaHatasi ? <p role="alert">Metin kopyalanamadı. Aşağıdaki teknik ayrıntıyı elle kopyala.</p> : null}
    </>
  );
}

function Uyari({ uyari, takip, simdi }) {
  const durum = takip && uyari.anahtar ? isaretDurumu(uyari, takip.isaretler, takip.kosular, simdi) : null;
  const isaret = isaretMetni(durum, uyari, simdi);
  return (
    <li className="uyari-satiri">
      <Acilir
        acik={uyari.seviye === 'acil'}
        ozet={(
          <span className="uyari-ozet">
            <DurumIsareti ton={SEVIYE_TONU[uyari.seviye]} />
            <span className="uyari-metin">
              <span className="satir-ad">{uyari.baslik}</span>
              <span className="uyari-etki">{uyari.etki}</span>
              {isaret ? <span className={`isaret-etiketi etiket-${durum.tur}`}>{isaret[0]}</span> : null}
            </span>
          </span>
        )}
      >
        <div className="uyari-ayrinti">
          {isaret ? <p className="isaret-notu" aria-live="polite">{isaret[1]}</p> : (
            <>
              <p><strong>Ne yapmalı?</strong></p>
              <ol className="adimlar">{uyari.adimlar.map((adim) => <li key={adim}>{adim}</li>)}</ol>
            </>
          )}
          {takip && uyari.anahtar ? <Eylemler uyari={uyari} durum={durum} takip={takip} simdi={simdi} /> : null}
          {uyari.teknik ? (
            <details className="teknik">
              <summary>Teknik ayrıntı{uyari.zaman ? ` · ${onceMetni(uyari.zaman, simdi)}` : ''}</summary>
              <pre>{uyari.teknik}</pre>
            </details>
          ) : null}
        </div>
      </Acilir>
    </li>
  );
}

const GRUPLAR = [
  ['acil', 'Acil', 'aşağıdaki adımları izle'],
  ['takip', 'Takipte', 'acil değil'],
];

export default function Uyarilar({ uyarilar, takip, simdi }) {
  return GRUPLAR.filter(([seviye]) => uyarilar[seviye].length).map(([seviye, ad, not]) => (
    <section key={seviye} className={`uyari-grubu grup-${seviye}`} aria-labelledby={`grup-${seviye}`}>
      <h2 id={`grup-${seviye}`}>
        <span className="grup-etiket">{ad}</span>
        <span className="grup-not">{uyarilar[seviye].length} · {not}</span>
      </h2>
      <ul className="liste">
        {uyarilar[seviye].map((u) => <Uyari key={u.id} uyari={u} takip={takip} simdi={simdi} />)}
      </ul>
    </section>
  ));
}

function KapaliGrup({ tur, ad, not, children }) {
  return (
    <section className={`uyari-grubu grup-${tur}`} aria-label={ad}>
      <Acilir ozet={<span className="uyari-ozet"><span className="grup-etiket">{ad}</span><span className="grup-not">{not}</span></span>}>
        <ul className="liste">{children}</ul>
      </Acilir>
    </section>
  );
}

export function Onarilanlar({ liste, simdi }) {
  if (!liste.length) return null;
  return (
    <KapaliGrup tur="onarildi" ad="Onarıldı" not={`son ${ONARILAN_GUN} günde ${liste.length} sorun kapandı`}>
      {liste.map((o) => (
        <li key={o.anahtar} className="onarilan">
          <DurumIsareti ton="iyi" etiket="Onarıldı" />
          <div>
            <p className="satir-ad">{o.baslik}</p>
            <p className="satir-not">
              {o.isaretli ? 'Hallettim dedin, sistem kontrol etti: düzelmiş' : 'Sistem kontrol etti: düzelmiş'}
              {` · ${gunluSaat(o.kapanis, simdi)}`}
            </p>
          </div>
        </li>
      ))}
    </KapaliGrup>
  );
}

export function Bilinenler({ liste, simdi }) {
  if (!liste.length) return null;
  return (
    <KapaliGrup tur="bilinen" ad="Biliniyor" not={`${liste.length} konu · hata sayılmaz, işlem gerekmiyor`}>
      {liste.map((u) => <Uyari key={u.id} uyari={u} simdi={simdi} />)}
    </KapaliGrup>
  );
}
