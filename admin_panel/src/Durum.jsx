// Tek ekran: önce genel karar, sonra onu açıklayan bölümler. Telefonda yukarıdan
// aşağı okunur; ilk ekran "bakmam gereken bir şey var mı?" sorusunu yanıtlar.
import { useMemo } from 'react';

import {
  Acilir,
  Bolum,
  BosDurum,
  DurumIsareti,
  KapsamCubugu,
  OkunamadiNotu,
  SayiKutusu,
  sayiMetni,
} from './bilesenler.jsx';
import {
  FIYAT_KOSU_DAKIKASI,
  FIYAT_KOSU_SAATLERI_UTC,
  YAKIT_ADLARI,
  alarmTonu,
  durumuHesapla,
} from './ozet.js';
import { onceMetni, sonrakiZamanlama, sureMetni, tsiSaat } from './zaman.js';

function GenelKart({ genel }) {
  return (
    <section className={`genel genel-${genel.ton}`} aria-live="polite">
      <div className="genel-ust">
        <DurumIsareti ton={genel.ton} boyut="buyuk" />
        <h1>{genel.baslik}</h1>
      </div>
      {genel.nedenler.length ? (
        <ul className="nedenler">
          {genel.nedenler.map((n) => (
            <li key={n.metin}>
              <DurumIsareti ton={n.ton} boyut="kucuk" />
              <span>{n.metin}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="genel-alt">Fiyat koşuları, markalar, alarmlar ve haberler temiz.</p>
      )}
    </section>
  );
}

function KosuGecmisi({ gecmis }) {
  if (!gecmis?.length) return null;
  return (
    <span className="gecmis" role="list" aria-label={`Son ${gecmis.length} koşu, eskiden yeniye`}>
      {gecmis.map((k) => (
        <span key={k.id} role="listitem" title={`${tsiSaat(k.baslangic)} · ${k.durumAdi}`}>
          <DurumIsareti ton={k.ton} boyut="mini" etiket={`${tsiSaat(k.baslangic)} ${k.durumAdi}`} />
        </span>
      ))}
    </span>
  );
}

function FiyatKosusu({ ozet, okunamadi, simdi }) {
  const sonraki = sonrakiZamanlama(FIYAT_KOSU_SAATLERI_UTC, FIYAT_KOSU_DAKIKASI, simdi);
  const ek = ozet.sonBaslangic
    ? `${onceMetni(ozet.sonBaslangic, simdi)} · sonraki ${tsiSaat(sonraki)}`
    : `sonraki ${tsiSaat(sonraki)}`;
  return (
    <Bolum id="kosu" baslik="Fiyat koşusu" ek={ek}>
      {okunamadi ? <OkunamadiNotu bolum="Koşular" /> : null}
      {!okunamadi && !ozet.botlar.length ? <BosDurum>Fiyat koşusu kaydı yok.</BosDurum> : null}
      <ul className="liste">
        {ozet.botlar.map((b) => (
          <li key={b.bot} className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={b.ton} />
              <span className="satir-ad">{b.ad}</span>
              <span className="satir-deger">
                {b.gecikti ? `${onceMetni(b.baslangic, simdi)}` : b.durumAdi}
              </span>
            </div>
            <div className="satir-alt">
              <KosuGecmisi gecmis={b.gecmis} />
              <span className="satir-not">
                {[
                  b.gecikti ? b.durumAdi : null,
                  b.kapsam ? `${b.kapsam} hedef` : null,
                  b.yazilan !== null && b.yazilan !== undefined ? `${sayiMetni(b.yazilan)} kayıt` : null,
                  sureMetni(b.sure),
                ].filter(Boolean).join(' · ')}
              </span>
            </div>
            {b.ozet && b.ton !== 'iyi' ? <p className="satir-ozet">{b.ozet}</p> : null}
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

function MarkaKarti({ m, simdi }) {
  const gosterilen = m.yakitlar.filter((y) => y.bekleniyor || y.sayi > 0);
  return (
    <li className="marka">
      <div className="satir-ana">
        <DurumIsareti ton={m.ton} />
        <span className="satir-ad">{m.marka}</span>
        {m.konum ? <span className="etiket">Yalnızca konum</span> : null}
        <span className="satir-deger">{sayiMetni(m.aktif)} istasyon</span>
      </div>
      {gosterilen.length ? (
        <dl className="yakitlar">
          {gosterilen.map((y) => (
            <div key={y.yakit} className="yakit">
              <dt>{YAKIT_ADLARI[y.yakit]}</dt>
              <dd>
                <KapsamCubugu
                  oran={y.oran}
                  ton={y.bekleniyor ? y.ton : 'notr'}
                  etiket={`${m.marka} ${YAKIT_ADLARI[y.yakit]} kapsamı`}
                />
                <span className="yakit-oran">%{Math.floor(y.oran * 100)}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      <p className="satir-not">
        {m.konum
          ? `${sayiMetni(m.gorunur)} görünür · fiyat gösterilmiyor`
          : `${sayiMetni(m.gorunur)} görünür · fiyat ${m.sonDogrulama ? `${onceMetni(m.sonDogrulama, simdi)} doğrulandı` : 'doğrulanmadı'}`}
      </p>
      {m.uyarilar.length ? (
        <ul className="marka-uyarilar">
          {m.uyarilar.map((u) => (
            <li key={u.metin}>
              <DurumIsareti ton={u.ton} boyut="kucuk" />
              {u.metin}
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

function Markalar({ markalar, okunamadi, simdi }) {
  return (
    <Bolum id="marka" baslik="Markalar" ek="gösterilen fiyatlı istasyon oranı">
      {okunamadi ? <OkunamadiNotu bolum="Markalar" /> : null}
      <ul className="liste">
        {markalar.map((m) => <MarkaKarti key={m.marka} m={m} simdi={simdi} />)}
      </ul>
    </Bolum>
  );
}

function Alarmlar({ alarmlar, okunamadi, simdi }) {
  return (
    <Bolum id="alarm" baslik="Açık alarmlar" ek={okunamadi ? null : String(alarmlar.length)}>
      {okunamadi ? <OkunamadiNotu bolum="Alarmlar" /> : null}
      {!okunamadi && !alarmlar.length ? <BosDurum>Açık alarm yok.</BosDurum> : null}
      <ul className="liste">
        {alarmlar.map((a) => (
          <li key={a.id} className="alarm">
            <Acilir
              ozet={(
                <span className="satir-ana">
                  <DurumIsareti ton={alarmTonu(a)} />
                  <span className="alarm-baslik">
                    <span className="satir-ad">{a.title}</span>
                    <span className="satir-not">{a.source} · {onceMetni(a.created_at, simdi)}</span>
                  </span>
                </span>
              )}
            >
              <p className="alarm-mesaj">{a.message || 'Ayrıntı yok.'}</p>
            </Acilir>
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

function Kullanim({ kullanim, okunamadi }) {
  return (
    <Bolum id="kullanim" baslik="Kullanım" ek="tekil cihaz">
      {okunamadi || !kullanim ? <OkunamadiNotu bolum="Kullanım" /> : (
        <>
          <div className="sayilar">
            <SayiKutusu etiket="Şu an" deger={sayiMetni(kullanim.simdi)} alt="15 dk" />
            <SayiKutusu etiket="Gün" deger={sayiMetni(kullanim.gun)} alt="24 saat" />
            <SayiKutusu etiket="Hafta" deger={sayiMetni(kullanim.hafta)} alt={`${sayiMetni(kullanim.yeniHafta)} yeni`} />
            <SayiKutusu etiket="Ay" deger={sayiMetni(kullanim.ay)} alt="30 gün" />
          </div>
          {kullanim.surumler.length ? (
            <div className="surumler">
              <h3>Sürüm (son 30 gün)</h3>
              <ul>
                {kullanim.surumler.slice(0, 5).map((s) => (
                  <li key={s.surum}>
                    <span className="surum-ad">{s.surum}</span>
                    <KapsamCubugu oran={kullanim.ay ? s.sayi / kullanim.ay : 0} ton="notr" etiket={`${s.surum} payı`} />
                    <span className="surum-sayi">{sayiMetni(s.sayi)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      )}
    </Bolum>
  );
}

function Diger({ diger, haber, okunamayan, simdi }) {
  return (
    <Bolum id="diger" baslik="Haber ve istasyon koşuları">
      {okunamayan.includes('haber') ? <OkunamadiNotu bolum="Haberler" /> : null}
      {haber ? (
        <p className="satir-not haber-ozet">
          Son haber {onceMetni(haber.sonHaber, simdi)} · son 24 saatte {sayiMetni(haber.gunluk)} haber
        </p>
      ) : null}
      {okunamayan.includes('kosular') ? null : (
        <ul className="liste sik">
          {diger.map((k) => (
            <li key={k.bot} className="satir">
              <div className="satir-ana">
                <DurumIsareti ton={k.ton} boyut="kucuk" />
                <span className="satir-ad">{k.ad}</span>
                <span className="satir-deger">{k.durumAdi} · {onceMetni(k.baslangic, simdi)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Bolum>
  );
}

export default function Durum({ yuk, simdi }) {
  const d = useMemo(() => durumuHesapla(yuk, simdi), [yuk, simdi]);
  const okunamadi = (ad) => d.okunamayan.includes(ad);
  return (
    <>
      <GenelKart genel={d.genel} />
      <FiyatKosusu ozet={d.fiyatKosusu} okunamadi={okunamadi('kosular')} simdi={simdi} />
      <Alarmlar alarmlar={d.alarmlar} okunamadi={okunamadi('alarmlar')} simdi={simdi} />
      <Markalar markalar={d.markalar} okunamadi={okunamadi('markalar')} simdi={simdi} />
      <Kullanim kullanim={d.kullanim} okunamadi={okunamadi('kullanim')} />
      <Diger diger={d.diger} haber={d.haber} okunamayan={d.okunamayan} simdi={simdi} />
    </>
  );
}
