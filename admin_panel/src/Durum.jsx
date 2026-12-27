// Tek ekran: önce genel karar, sonra onu açıklayan bölümler. Telefonda yukarıdan
// aşağı okunur; ilk ekran "bakmam gereken bir şey var mı?" sorusunu yanıtlar.
// Açık alarmlar koşulardan önce gelir: bir şey bozulduysa ilk görülen odur.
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
  AKIS_GUN,
  FIYAT_KOSU_DAKIKASI,
  FIYAT_KOSU_SAATLERI_UTC,
  GOSTERILEN_ISTASYON_SAYISI,
  GOSTERILEN_SURUM_SAYISI,
  KULLANIM_PENCERELERI,
  YAKIT_ADLARI,
  alarmTonu,
  durumuHesapla,
} from './ozet.js';
import { gunluSaat, onceMetni, sonrakiZamanlama, sureMetni, tsiSaat } from './zaman.js';

// Google hesabıyla açılır; proje adı uygulamanın içinde de yazan herkese açık bir addır.
const COKME_ADRESI = 'https://console.firebase.google.com/project/fullet-d59c7/crashlytics/app/android:com.fullet.app/issues';

function GenelKart({ genel }) {
  return (
    <section className={`genel genel-${genel.ton}`} aria-live="polite">
      <div className="genel-ust">
        <DurumIsareti ton={genel.ton} boyut="buyuk" />
        <h1>{genel.baslik}</h1>
      </div>
      {genel.nedenler.length ? (
        <ul className="nedenler">
          {genel.nedenler.map((neden) => (
            <li key={neden.metin}>
              <DurumIsareti ton={neden.ton} boyut="kucuk" />
              <span>{neden.metin}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="genel-alt">Alarmlar, fiyat koşuları, uygulama verisi, markalar, haber ve istasyon koşuları temiz.</p>
      )}
      {genel.hata ? <p className="genel-hata">İlk hata: {genel.hata}</p> : null}
    </section>
  );
}

// Hiçbir bölüm okunamadı ve elde önceki veri yok (ör. telefon çevrimdışı).
function BaglantiYok({ hata }) {
  return (
    <section className="genel genel-uyari" aria-live="polite">
      <div className="genel-ust">
        <DurumIsareti ton="uyari" boyut="buyuk" />
        <h1>Veriler okunamadı</h1>
      </div>
      <p className="genel-alt">Bağlantını kontrol edip yenile. Bu, sistemin durumu hakkında bir şey söylemez.</p>
      {hata ? <p className="genel-hata">Hata: {hata}</p> : null}
    </section>
  );
}

function KosuGecmisi({ gecmis, simdi }) {
  if (!gecmis?.length) return null;
  return (
    <span className="gecmis" role="list" aria-label={`Son ${gecmis.length} koşu, eskiden yeniye`}>
      {gecmis.map((kosu) => (
        <span key={kosu.id} role="listitem">
          <DurumIsareti ton={kosu.ton} boyut="mini" etiket={`${gunluSaat(kosu.baslangic, simdi)} ${kosu.durumAdi}`} />
        </span>
      ))}
    </span>
  );
}

function FiyatKosusu({ ozet, okunamadi, eski, simdi }) {
  const sonraki = `sonraki planlı ${tsiSaat(sonrakiZamanlama(FIYAT_KOSU_SAATLERI_UTC, FIYAT_KOSU_DAKIKASI, simdi))}`;
  const ek = ozet.sonBaslangic ? `${onceMetni(ozet.sonBaslangic, simdi)} · ${sonraki}` : sonraki;
  return (
    <Bolum id="kosu" baslik="Fiyat koşusu" ek={ek}>
      {okunamadi ? <OkunamadiNotu bolum="Koşular" eski={eski} simdi={simdi} /> : null}
      {!okunamadi && !ozet.botlar.length ? <BosDurum>Fiyat koşusu kaydı yok.</BosDurum> : null}
      <ul className="liste">
        {ozet.botlar.map((bot) => (
          <li key={bot.bot} className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={bot.ton} />
              <span className="satir-ad">{bot.ad}</span>
              <span className="satir-deger">{bot.gecikti ? onceMetni(bot.baslangic, simdi) : bot.durumAdi}</span>
            </div>
            <div className="satir-alt">
              <KosuGecmisi gecmis={bot.gecmis} simdi={simdi} />
              <span className="satir-not">
                {[
                  bot.gecikti ? bot.durumAdi : null,
                  bot.kapsam ? `${bot.kapsam} hedef` : null,
                  bot.yazilan !== null && bot.yazilan !== undefined ? `${sayiMetni(bot.yazilan)} kayıt` : null,
                  sureMetni(bot.sure),
                ].filter(Boolean).join(' · ')}
              </span>
            </div>
            {/* Koşu özeti çoğu durumda yalnızca "<bot> <durum> in <sn>s"; bilgi taşıdığı
                tek durum atlanan koşudur (kaynağın neden kapalı sayıldığını yazar). */}
            {bot.durum === 'skipped' && bot.ozet ? <p className="satir-ozet">{bot.ozet}</p> : null}
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

function MarkaKarti({ marka, simdi }) {
  const gosterilen = marka.yakitlar.filter((yakit) => yakit.bekleniyor || yakit.sayi > 0);
  return (
    <li className="marka">
      <div className="satir-ana">
        <DurumIsareti ton={marka.ton} />
        <span className="satir-ad">{marka.marka}</span>
        {marka.konum ? <span className="etiket">Yalnızca konum</span> : null}
        <span className="satir-deger">{sayiMetni(marka.istasyon)} istasyon</span>
      </div>
      {gosterilen.length ? (
        <dl className="yakitlar">
          {gosterilen.map((yakit) => (
            <div key={yakit.yakit} className="yakit">
              <dt>{YAKIT_ADLARI[yakit.yakit]}</dt>
              <dd>
                <KapsamCubugu
                  oran={yakit.oran}
                  ton={yakit.bekleniyor ? yakit.ton : 'notr'}
                  etiket={`${marka.marka} ${YAKIT_ADLARI[yakit.yakit]} kapsamı`}
                />
                <span className="yakit-oran">%{Math.floor(yakit.oran * 100)}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      <p className="satir-not">
        {marka.konum
          ? 'Fiyat gösterilmiyor'
          : `Fiyat ${marka.sonDogrulama ? `${onceMetni(marka.sonDogrulama, simdi)} doğrulandı` : 'doğrulanmadı'}`}
      </p>
      {marka.uyarilar.length ? (
        <ul className="marka-uyarilar">
          {marka.uyarilar.map((u) => (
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

function Markalar({ markalar, okunamadi, eski, simdi }) {
  return (
    <Bolum id="marka" baslik="Markalar" ek="kullanıcının gördüğü istasyonlarda fiyat oranı">
      {okunamadi ? <OkunamadiNotu bolum="Markalar" eski={eski} simdi={simdi} /> : null}
      <ul className="liste">
        {markalar.map((marka) => <MarkaKarti key={marka.marka} marka={marka} simdi={simdi} />)}
      </ul>
    </Bolum>
  );
}

function Alarmlar({ alarmlar, okunamadi, eski, simdi }) {
  const veriYok = okunamadi && !eski;
  return (
    <Bolum id="alarm" baslik="Açık alarmlar" ek={veriYok ? null : String(alarmlar.length)}>
      {okunamadi ? <OkunamadiNotu bolum="Alarmlar" eski={eski} simdi={simdi} /> : null}
      {!veriYok && !alarmlar.length ? <BosDurum>Açık alarm yok.</BosDurum> : null}
      <ul className="liste">
        {alarmlar.map((alarm) => (
          <li key={alarm.id} className="alarm">
            <Acilir
              ozet={(
                <span className="satir-ana">
                  <DurumIsareti ton={alarmTonu(alarm)} />
                  <span className="alarm-baslik">
                    <span className="satir-ad">{alarm.title}</span>
                    <span className="satir-not">{alarm.source} · {onceMetni(alarm.created_at, simdi)}</span>
                  </span>
                </span>
              )}
            >
              <p className="alarm-mesaj">{alarm.message || 'Ayrıntı yok.'}</p>
            </Acilir>
          </li>
        ))}
      </ul>
    </Bolum>
  );
}

function IstasyonListesi({ baslik, satirlar, zamanAdi, simdi }) {
  if (!satirlar.length) return null;
  return (
    <li className="satir">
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
          <IstasyonListesi baslik="Haritadan gizlendi" satirlar={istasyonlar.kapanan} zamanAdi="kapanma_tarihi" simdi={simdi} />
          <IstasyonListesi baslik="Listede yok, bir hafta daha izleniyor" satirlar={istasyonlar.izlenen} zamanAdi="listede_yok_ilk" simdi={simdi} />
        </ul>
      ) : null}
    </Bolum>
  );
}

function Kullanim({ kullanim, okunamadi, eski, simdi }) {
  const pencere = KULLANIM_PENCERELERI;
  return (
    <Bolum id="kullanim" baslik="Kullanım" ek="tekil cihaz">
      {okunamadi ? <OkunamadiNotu bolum="Kullanım" eski={eski} simdi={simdi} /> : null}
      {kullanim ? (
        <>
          <div className="sayilar">
            <SayiKutusu etiket="Şu an" deger={sayiMetni(kullanim.simdi)} alt={pencere.simdi.etiket} />
            <SayiKutusu etiket="Gün" deger={sayiMetni(kullanim.gun)} alt={pencere.gun.etiket} />
            <SayiKutusu
              etiket="Hafta"
              deger={sayiMetni(kullanim.hafta)}
              alt={`${pencere.hafta.etiket} · ${sayiMetni(kullanim.yeniHafta)} yeni`}
            />
            <SayiKutusu etiket="Ay" deger={sayiMetni(kullanim.ay)} alt={pencere.ay.etiket} />
          </div>
          {kullanim.surumler.length ? (
            <div className="surumler">
              <h3>Sürüm ({pencere.ay.etiket})</h3>
              <ul>
                {kullanim.surumler.slice(0, GOSTERILEN_SURUM_SAYISI).map((surum) => (
                  <li key={surum.surum}>
                    <span className="surum-ad">{surum.surum}</span>
                    <KapsamCubugu oran={kullanim.ay ? surum.sayi / kullanim.ay : 0} ton="notr" etiket={`${surum.surum} payı`} />
                    <span className="surum-sayi">{sayiMetni(surum.sayi)}</span>
                  </li>
                ))}
              </ul>
              {kullanim.kesildi ? (
                <p className="satir-not">Dağılım yalnızca ilk {sayiMetni(kullanim.surumler.length)} cihazdan.</p>
              ) : null}
            </div>
          ) : null}
        </>
      ) : null}
      <p className="satir-not dis-baglanti">
        <a href={COKME_ADRESI} target="_blank" rel="noreferrer">Çökme raporlarını Firebase&apos;de aç</a>
      </p>
    </Bolum>
  );
}

function akisMetni(akis) {
  if (!akis) return 'Bildirim akışı yok';
  if (!akis.toplam) return `${AKIS_GUN} günde bildirim yok`;
  let gonderim = `${sayiMetni(akis.gonderilen)} tanesi gönderime verildi`;
  if (!akis.gonderilen) gonderim = 'hiçbiri gönderilmedi';
  else if (akis.gonderilen === akis.toplam) gonderim = 'hepsi gönderime verildi';
  return `${AKIS_GUN} günde ${sayiMetni(akis.toplam)} bildirim, ${gonderim}`;
}

function gonderimMetni(gonderim) {
  const { kabul, adet, gonderimSayisi, hataliSayisi } = gonderim;
  let sonuc = `Google ${sayiMetni(adet)} mesajın ${kabul === adet ? 'hepsini' : `${sayiMetni(kabul)} tanesini`} kabul etti`;
  if (kabul === null) sonuc = `${sayiMetni(adet)} mesajlık son gönderimin sonucu bilinmiyor`;
  else if (kabul === 0) sonuc = `${sayiMetni(adet)} mesajın hiçbiri gönderilemedi`;
  return hataliSayisi ? `${sonuc}. Son ${gonderimSayisi} gönderimin ${hataliSayisi} tanesi sorunlu.` : `${sonuc}.`;
}

function BildirimGonderimi({ gonderim, simdi }) {
  return (
    <li className="satir">
      <div className="satir-ana">
        <DurumIsareti ton={gonderim?.ton ?? 'iyi'} />
        <span className="satir-ad">Son bildirim gönderimi</span>
        <span className="satir-deger">{gonderim ? onceMetni(gonderim.zaman, simdi) : 'yok'}</span>
      </div>
      <div className="satir-alt">
        <span className="satir-not">
          {gonderim ? `${gonderimMetni(gonderim)} Telefona ulaşması ölçülemiyor.` : 'Henüz gönderim kaydı yok.'}
        </span>
      </div>
    </li>
  );
}

function UygulamaVerisi({ yayin, gonderim, kosularOkundu, okunamadi, eski, simdi }) {
  const zamani = yayin && !yayin.yok
    ? (yayin.yas === null ? 'üretim zamanı yok' : `${onceMetni(yayin.olusturma, simdi)} üretildi`)
    : null;
  return (
    <Bolum id="yayin" baslik="Uygulama verisi" ek={zamani}>
      {okunamadi ? <OkunamadiNotu bolum="Uygulama verisi" eski={eski} simdi={simdi} /> : null}
      {yayin ? (
        <ul className="liste">
          <li className="satir">
            <div className="satir-ana">
              <DurumIsareti ton={yayin.ton} />
              <span className="satir-ad">{yayin.yok ? 'Yayında yok' : `${sayiMetni(yayin.ilSayisi)} il yayında`}</span>
            </div>
            {yayin.yok ? null : <div className="satir-alt"><span className="satir-not">{akisMetni(yayin.akis)}</span></div>}
          </li>
          {kosularOkundu ? <BildirimGonderimi gonderim={gonderim} simdi={simdi} /> : null}
        </ul>
      ) : null}
    </Bolum>
  );
}

function Diger({ diger, haber, okunamadi, eskiVeri, simdi }) {
  return (
    <Bolum id="diger" baslik="Haber ve istasyon koşuları">
      {okunamadi('haber') ? <OkunamadiNotu bolum="Haberler" eski={eskiVeri.haber} simdi={simdi} /> : null}
      {haber ? (
        <p className="satir-not haber-ozet">
          {haber.sonHaber ? `Son haber ${onceMetni(haber.sonHaber, simdi)}` : 'Henüz haber yok'}
          {` · ${KULLANIM_PENCERELERI.gun.etiket}: ${sayiMetni(haber.gunluk)} haber`}
        </p>
      ) : null}
      {okunamadi('kosular') ? <OkunamadiNotu bolum="Koşular" eski={eskiVeri.kosular} simdi={simdi} /> : null}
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

export default function Durum({ yuk, simdi }) {
  const durum = useMemo(() => durumuHesapla(yuk, simdi), [yuk, simdi]);
  if (durum.baglantiYok) return <BaglantiYok hata={durum.hata} />;
  const okunamadi = (ad) => durum.okunamayan.includes(ad);
  const bolumDurumu = (ad) => ({ okunamadi: okunamadi(ad), eski: durum.eskiVeri[ad], simdi });
  return (
    <>
      <GenelKart genel={durum.genel} />
      <Alarmlar alarmlar={durum.alarmlar} {...bolumDurumu('alarmlar')} />
      <FiyatKosusu ozet={durum.fiyatKosusu} {...bolumDurumu('kosular')} />
      <UygulamaVerisi yayin={durum.yayin} gonderim={durum.gonderim} kosularOkundu={!okunamadi('kosular')} {...bolumDurumu('yayin')} />
      <Markalar markalar={durum.markalar} {...bolumDurumu('markalar')} />
      <IstasyonDegisimleri istasyonlar={durum.istasyonlar} {...bolumDurumu('istasyonlar')} />
      <Kullanim kullanim={durum.kullanim} {...bolumDurumu('kullanim')} />
      <Diger
        diger={durum.diger}
        haber={durum.haber}
        okunamadi={okunamadi}
        eskiVeri={durum.eskiVeri}
        simdi={simdi}
      />
    </>
  );
}
