import { ExternalLink } from 'lucide-react';

import { BosDurum, Bolum, OkunamadiNotu, PayCubugu, SayiKutusu, sayiMetni } from '../bilesenler.jsx';
import GunlukGrafik from '../Grafik.jsx';
import { GOSTERILEN_SURUM_SAYISI, GRAFIK_GUN } from '../ozet.js';

// Google hesabıyla açılır; proje adı uygulamanın içinde de yazan herkese açık bir addır.
const BAGLANTILAR = [
  ['Çökme raporları', 'Firebase', 'https://console.firebase.google.com/project/fullet-d59c7/crashlytics/app/android:com.fullet.app/issues'],
  ['Yayın, yorumlar ve kurulumlar', 'Play Console', 'https://play.google.com/console'],
  ['Mağaza sayfası', 'Google Play', 'https://play.google.com/store/apps/details?id=com.fullet.app'],
];

function Surumler({ kullanim }) {
  return (
    <Bolum id="surum" baslik="Sürümler" ek="son 30 gün">
      <table className="tablo surum-tablosu">
        <thead><tr><th scope="col">Sürüm</th><th scope="col" aria-label="Pay" /><th scope="col">Cihaz</th><th scope="col">Geri dönen</th></tr></thead>
        <tbody>
          {kullanim.surumler.slice(0, GOSTERILEN_SURUM_SAYISI).map((s) => (
            <tr key={s.surum}>
              <th scope="row">{s.surum}</th>
              <td className="pay"><PayCubugu oran={s.sayi / kullanim.dagilimdaki} etiket={`${s.surum} payı`} /></td>
              <td>{sayiMetni(s.sayi)}</td>
              <td>{sayiMetni(s.donen)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {kullanim.kesildi ? <p className="satir-not">Dağılım en son görülen {sayiMetni(kullanim.dagilimdaki)} cihazdan.</p> : null}
      <p className="satir-not ust-bosluk">
        Geri dönen: ilk gününden sonra başka bir gün yeniden açan cihaz. Google’ın inceleme cihazları da
        cihaz sayısına girer ama genelde geri dönmez; gerçek kullanımı bu sütun gösterir.
      </p>
    </Bolum>
  );
}

export default function Kullanicilar({ durum, bolumDurumu, simdi }) {
  const { kullanim } = durum;
  const { okunamadi, eski } = bolumDurumu('kullanim');
  return (
    <>
      <h1 className="sayfa-basligi">Kullanıcılar</h1>
      {okunamadi ? <OkunamadiNotu bolum="Kullanım" eski={eski} simdi={simdi} /> : null}
      {kullanim ? (
        <>
          <div className="sayilar sayilar-genis">
            <SayiKutusu etiket="Şu an" deger={sayiMetni(kullanim.simdi)} alt="son 15 dk" />
            <SayiKutusu etiket="Bugün" deger={sayiMetni(kullanim.gun)} alt="son 24 saat" />
            <SayiKutusu etiket="Bu hafta" deger={sayiMetni(kullanim.hafta)} alt={`${sayiMetni(kullanim.donenHafta)} geri dönen`} />
            <SayiKutusu etiket="Bu ay" deger={sayiMetni(kullanim.ay)} alt="son 30 gün" />
            <SayiKutusu etiket="Yeni" deger={sayiMetni(kullanim.yeniHafta)} alt={`son 7 gün · ${sayiMetni(kullanim.tekAcanHafta)} tek açılış`} />
          </div>
          <div className="izgara">
            <Bolum id="etkin" baslik="Günlük etkin cihaz" ek={`son ${GRAFIK_GUN} gün`}>
              {kullanim.etkinGunluk
                ? <GunlukGrafik veri={kullanim.etkinGunluk} birim="etkin cihaz" />
                : <BosDurum>Kayıt henüz başlamadı. Günlük tablo açıldığı günden itibaren burada birikecek.</BosDurum>}
            </Bolum>
            <Bolum id="yeni" baslik="Yeni cihaz" ek={`son ${GRAFIK_GUN} gün`}>
              <GunlukGrafik veri={kullanim.yeniGunluk} birim="yeni cihaz" />
            </Bolum>
            <Surumler kullanim={kullanim} />
            <Baglantilar />
          </div>
        </>
      ) : <Baglantilar />}
    </>
  );
}

function Baglantilar() {
  return (
    <Bolum id="baglanti" baslik="Dışarıda bakılacaklar">
      <ul className="liste">
        {BAGLANTILAR.map(([ad, yer, adres]) => (
          <li key={ad}>
            <a className="dis-bag" href={adres} target="_blank" rel="noreferrer">
              <span><span className="satir-ad">{ad}</span><span className="satir-not">{yer}</span></span>
              <ExternalLink aria-hidden="true" />
            </a>
          </li>
        ))}
      </ul>
    </Bolum>
  );
}
