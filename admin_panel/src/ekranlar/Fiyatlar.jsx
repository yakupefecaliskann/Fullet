// Seçilen ilin bugünkü fiyatları; uygulamanın okuduğu dosyadan.
import { useEffect, useState } from 'react';

import { Acilir, BosDurum, Bolum, OkunamadiNotu } from '../bilesenler.jsx';
import { tlMetni } from '../bicim.js';
import { MARKALAR, ilFiyatlari } from '../ozet.js';
import { gunMetni, onceMetni, tsiGunu, zamanMs } from '../zaman.js';

const IL_ANAHTARI = 'fullet-durum-il';
const VARSAYILAN = 'il/istanbul.json';

function kayitliIl() {
  try {
    return window.localStorage.getItem(IL_ANAHTARI) || VARSAYILAN;
  } catch {
    return VARSAYILAN;
  }
}

function useIlFiyatlari(iller, ilOku, olusturma) {
  const [istenen, setIstenen] = useState(kayitliIl);
  const [sonuc, setSonuc] = useState({ dosya: null, il: null, hata: false });
  // Adres yalnız özetteki listeden seçilir; kayıtlı değer listede yoksa ilk il.
  const dosya = (iller.find((il) => il.dosya === istenen) ?? iller[0])?.dosya;
  useEffect(() => {
    if (!dosya) return undefined;
    let iptal = false;
    ilOku(dosya)
      .then((il) => { if (!iptal) setSonuc({ dosya, il, hata: !il }); })
      .catch(() => { if (!iptal) setSonuc((o) => ({ dosya, il: o.dosya === dosya ? o.il : null, hata: true })); });
    return () => { iptal = true; };
  }, [dosya, ilOku, olusturma]);
  const sec = (yeni) => {
    setIstenen(yeni);
    try {
      window.localStorage.setItem(IL_ANAHTARI, yeni);
    } catch {
      // Depolama kapalıysa seçim yalnız bu açılışta geçerli.
    }
  };
  return { dosya, sec, il: sonuc.dosya === dosya ? sonuc.il : null, hata: sonuc.dosya === dosya && sonuc.hata };
}

function SonZam({ zam }) {
  if (!zam) return <span className="fiyat-zam">Kayıtlı değişim yok</span>;
  return (
    <span className="fiyat-zam">
      <span className={zam.yon === 'zam' ? 'zam' : 'indirim'}>
        {zam.yon === 'zam' ? '▲ ' : '▼ '}{tlMetni(Math.abs(zam.fark))} TL {zam.yon}
      </span>
      {` · ${gunMetni(tsiGunu(zamanMs(zam.zaman)))}`}
    </span>
  );
}

export default function Fiyatlar({ durum, ilOku, simdi }) {
  const { iller, zamlar, yayin } = durum;
  const { dosya, sec, il, hata } = useIlFiyatlari(iller, ilOku, yayin?.olusturma);
  const yakitlar = ilFiyatlari(il);
  const fiyat = (yakit, marka) => yakit.markalar.find((m) => m.marka === marka)?.fiyat;
  return (
    <Bolum id="fiyat" baslik="Bugünkü fiyatlar" ek={yayin?.olusturma ? `${onceMetni(yayin.olusturma, simdi)} güncellendi` : null}>
      {iller.length ? (
        <label className="il-secimi">
          <span>İl</span>
          <select value={dosya} onChange={(e) => sec(e.target.value)}>
            {iller.map((i) => <option key={i.dosya} value={i.dosya}>{i.ad}</option>)}
          </select>
        </label>
      ) : null}
      {hata ? <OkunamadiNotu bolum="Fiyatlar" eski={il ? zamanMs(il.olusturma) : null} simdi={simdi} /> : null}
      {!iller.length ? <BosDurum>Fiyat dosyası okunamadı.</BosDurum> : null}
      {yakitlar.length ? (
        <>
          <ul className="fiyatlar">
            {yakitlar.map((y) => (
              <li key={y.yakit}>
                <span className="fiyat-ad">{y.ad}</span>
                <span className="fiyat-deger">
                  {tlMetni(y.dusuk)}
                  {y.yuksek > y.dusuk ? <small> – {tlMetni(y.yuksek)}</small> : null}
                  <span className="fiyat-birim"> TL</span>
                </span>
                {y.yakit === 'LPG'
                  ? <span className="fiyat-zam">{y.markalar.length} markada</span>
                  : <SonZam zam={zamlar.find((z) => z.yakit === y.yakit)} />}
              </li>
            ))}
          </ul>
          <Acilir ozet={<span className="satir-ad">Markalara göre</span>}>
            <table className="tablo">
              <thead><tr><th scope="col">Marka</th>{yakitlar.map((y) => <th key={y.yakit} scope="col">{y.ad}</th>)}</tr></thead>
              <tbody>
                {MARKALAR.filter((m) => yakitlar.some((y) => fiyat(y, m) !== undefined)).map((marka) => (
                  <tr key={marka}>
                    <th scope="row">{marka}</th>
                    {yakitlar.map((y) => (
                      <td key={y.yakit} className={fiyat(y, marka) === y.dusuk ? 'en-ucuz' : undefined}>{tlMetni(fiyat(y, marka))}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="satir-not">Kalın yazılan, o yakıtın bu ildeki en ucuzu.</p>
          </Acilir>
        </>
      ) : null}
    </Bolum>
  );
}
