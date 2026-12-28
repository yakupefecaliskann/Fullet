// Fullet Durum: telefondan ve bilgisayardan takip edilen, ana ekrana eklenebilir panel.
// Giriş Supabase e-posta bağlantısıyla; yalnızca admin_emails'teki adres görür
// (RLS: bot_runs, system_alerts ve app_heartbeats yalnızca admin'e açık).
import { LogOut, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';

import { girisHatasiMetni } from './giris.js';
import Panel from './Panel.jsx';
import { hasSupabaseConfig, supabase } from './supabaseClient.js';
import {
  adminMi, birlestir, durumuYukle, ilOku, okumaHatasiMetni,
} from './veri.js';
import { onceMetni } from './zaman.js';

// Ekran açıkken bu aralıkla, arka plandan dönünce de bu kadar eskiyse yenilenir.
const YENILEME_MS = 5 * 60e3;
const SAAT_TIK_MS = 30e3;

const KOK_URL = new URL(import.meta.env.BASE_URL, window.location.origin).toString();

// Süresi dolmuş ya da kullanılmış giriş bağlantısı Supabase'den adreste hatayla
// döner (#error=...&error_code=otp_expired). Bir kez okunur, adres temizlenir.
function girisAdresiHatasi() {
  const parca = new URLSearchParams(window.location.hash.slice(1));
  if (!parca.has('error')) return '';
  window.history.replaceState({}, document.title, KOK_URL);
  return parca.get('error_code') === 'otp_expired'
    ? 'Giriş bağlantısının süresi dolmuş ya da bağlantı zaten kullanılmış. Yenisini iste.'
    : 'Giriş bağlantısı geçersiz. Yenisini iste.';
}
const ACILISTAKI_GIRIS_HATASI = girisAdresiHatasi();

// Geliştirmede `?ornek` oturum açmadan örnek veriyle açar (ekran görüntüsü ve
// tasarım için). Üretim derlemesinde bu dal ve örnek dosya hiç yer almaz.
const ORNEK = import.meta.env.DEV && new URLSearchParams(window.location.search).has('ornek');

function Logo() {
  return <img className="logo" src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" width="28" height="28" />;
}

// panelli: içeriği Panel verir (sekmeler ve kendi <main>'i).
function Kabuk({ children, sag, panelli = false }) {
  return (
    <div className={panelli ? 'kabuk kabuk-panel' : 'kabuk'}>
      <header className="ust">
        <div className="ust-sol">
          <Logo />
          <span className="ust-ad">Fullet Durum</span>
        </div>
        {sag}
      </header>
      {panelli ? children : <main className="icerik">{children}</main>}
      <footer className="alt">
        <a href={`${import.meta.env.BASE_URL}privacy.html`}>Gizlilik</a>
        <a href={`${import.meta.env.BASE_URL}terms.html`}>Koşullar</a>
      </footer>
    </div>
  );
}

function Giris() {
  const [eposta, setEposta] = useState('');
  const [durum, setDurum] = useState(ACILISTAKI_GIRIS_HATASI
    ? { tur: 'hata', metin: ACILISTAKI_GIRIS_HATASI }
    : { tur: 'bos', metin: '' });

  async function gonder(olay) {
    olay.preventDefault();
    setDurum({ tur: 'gonderiliyor', metin: '' });
    const { error } = await supabase.auth.signInWithOtp({
      email: eposta.trim(),
      options: { emailRedirectTo: KOK_URL, shouldCreateUser: false },
    });
    setDurum(error
      ? { tur: 'hata', metin: girisHatasiMetni(error.message) }
      : { tur: 'tamam', metin: 'Giriş bağlantısı gönderildi. E-postadaki bağlantıyı bu telefonda aç.' });
  }

  return (
    <form className="giris" onSubmit={gonder}>
      <h1>Giriş</h1>
      <p className="satir-not">Yönetici e-postana tek kullanımlık bir giriş bağlantısı gönderilir.</p>
      <label htmlFor="eposta">E-posta</label>
      <input
        id="eposta"
        type="email"
        autoComplete="email"
        inputMode="email"
        required
        value={eposta}
        onChange={(e) => setEposta(e.target.value)}
      />
      <button type="submit" className="dugme" disabled={durum.tur === 'gonderiliyor'}>
        {durum.tur === 'gonderiliyor' ? 'Gönderiliyor…' : 'Bağlantı gönder'}
      </button>
      {durum.metin ? (
        <p className={durum.tur === 'hata' ? 'mesaj mesaj-hata' : 'mesaj'} role="status">{durum.metin}</p>
      ) : null}
    </form>
  );
}

function YenileDugmesi({ yukleniyor, yenile }) {
  return (
    <button
      type="button"
      className="ikon-dugme"
      onClick={yenile}
      disabled={yukleniyor}
      aria-label="Yenile"
      title="Yenile"
    >
      <RefreshCw className={yukleniyor ? 'donuyor' : ''} aria-hidden="true" />
    </button>
  );
}

function useDurumVerisi(yukleyici) {
  const [yuk, setYuk] = useState(null);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [hata, setHata] = useState('');
  const [simdi, setSimdi] = useState(Date.now());
  const sonOkuma = useRef(0);
  const suruyor = useRef(false);

  const yenile = useCallback(async () => {
    if (suruyor.current) return;
    suruyor.current = true;
    setYukleniyor(true);
    setHata('');
    try {
      const sonuc = await yukleyici(Date.now());
      // Okunamayan bölümün önceki verisi korunur; hiçbir şey okunamadıysa
      // sonOkuma ilerlemez ve sonraki saat tikinde yeniden denenir.
      setYuk((onceki) => birlestir(onceki, sonuc));
      setSimdi(Date.now());
    } catch (e) {
      setHata(okumaHatasiMetni(e.message || String(e)));
    } finally {
      suruyor.current = false;
      setYukleniyor(false);
    }
  }, [yukleyici]);

  useEffect(() => {
    sonOkuma.current = yuk?.okunma ?? 0;
  }, [yuk]);

  useEffect(() => {
    yenile();
    const zamanlayici = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      if (Date.now() - sonOkuma.current >= YENILEME_MS) yenile();
      setSimdi(Date.now());
    }, SAAT_TIK_MS);
    const gorunur = () => {
      if (document.visibilityState !== 'visible') return;
      setSimdi(Date.now());
      if (Date.now() - sonOkuma.current >= YENILEME_MS) yenile();
    };
    document.addEventListener('visibilitychange', gorunur);
    // Bağlantı geri gelince beklemeden okunur.
    window.addEventListener('online', yenile);
    return () => {
      window.clearInterval(zamanlayici);
      document.removeEventListener('visibilitychange', gorunur);
      window.removeEventListener('online', yenile);
    };
  }, [yenile]);

  return { yuk, yukleniyor, hata, simdi, yenile };
}

function CikisDugmesi({ cikis, cikilamadi }) {
  return (
    <>
      <button type="button" className="dugme dugme-ikincil cikis" onClick={cikis}>
        <LogOut aria-hidden="true" />
        Çıkış yap
      </button>
      {cikilamadi ? (
        <p className="mesaj mesaj-hata" role="alert">Çıkış yapılamadı. Bağlantını kontrol edip yeniden dene.</p>
      ) : null}
    </>
  );
}

function DurumEkrani({ yukleyici, ilYukleyici, cikis }) {
  const { yuk, yukleniyor, hata, simdi, yenile } = useDurumVerisi(yukleyici);
  const sag = (
    <div className="ust-sag">
      {yuk?.okunma ? <span className="okunma">{onceMetni(yuk.okunma, simdi)}</span> : null}
      <YenileDugmesi yukleniyor={yukleniyor} yenile={yenile} />
    </div>
  );
  return (
    <Kabuk sag={sag} panelli={Boolean(yuk)}>
      {hata ? <p className="mesaj mesaj-hata" role="alert">{hata}</p> : null}
      {yuk
        ? <Panel yuk={yuk} ilOku={ilYukleyici} yenile={yenile} simdi={simdi} cikis={cikis} />
        : <p className="yukleniyor">Yükleniyor…</p>}
    </Kabuk>
  );
}

function OrnekEkran() {
  const yukleyici = useCallback(async (simdi) => {
    const { ornekYuk } = await import('./ornek.js');
    return ornekYuk(simdi, new URLSearchParams(window.location.search).get('ornek'));
  }, []);
  const ilYukleyici = useCallback(async () => (await import('./ornek.js')).ornekIl(Date.now()), []);
  return <DurumEkrani yukleyici={yukleyici} ilYukleyici={ilYukleyici} cikis={null} />;
}

function CanliUygulama() {
  const [oturum, setOturum] = useState(undefined);
  const [yetki, setYetki] = useState({ durum: 'bekliyor', hata: '' });
  const [yetkiDenemesi, setYetkiDenemesi] = useState(0);
  const [cikilamadi, setCikilamadi] = useState(false);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setOturum(data.session || null));
    const { data } = supabase.auth.onAuthStateChange((_olay, yeni) => setOturum(yeni));
    return () => data.subscription.unsubscribe();
  }, []);

  const eposta = oturum?.user?.email;
  useEffect(() => {
    if (!eposta) {
      setYetki({ durum: 'bekliyor', hata: '' });
      return;
    }
    let iptal = false;
    adminMi(supabase)
      .then((izin) => { if (!iptal) setYetki({ durum: izin ? 'admin' : 'degil', hata: '' }); })
      .catch((e) => { if (!iptal) setYetki({ durum: 'hata', hata: okumaHatasiMetni(e.message || String(e)) }); });
    return () => { iptal = true; };
  }, [eposta, yetkiDenemesi]);

  const yetkiyiYenidenOku = () => {
    setYetki({ durum: 'bekliyor', hata: '' });
    setYetkiDenemesi((n) => n + 1);
  };

  const yukleyici = useCallback((simdi) => durumuYukle(supabase, simdi), []);
  const cikis = useCallback(async () => {
    // Sunucuya ulaşılamazsa oturum silinmez: çıkılmış gibi gösterilseydi sayfa
    // yenilenince geri gelirdi.
    const { error } = await supabase.auth.signOut();
    setCikilamadi(Boolean(error));
    if (error) return;
    setOturum(null);
  }, []);

  if (oturum === undefined || (oturum && yetki.durum === 'bekliyor')) {
    return <Kabuk><p className="yukleniyor">Yükleniyor…</p></Kabuk>;
  }
  if (!oturum) return <Kabuk><Giris /></Kabuk>;
  if (yetki.durum !== 'admin') {
    return (
      <Kabuk>
        <div className="giris">
          <h1>{yetki.durum === 'hata' ? 'Yetki okunamadı' : 'Erişim yok'}</h1>
          <p className="satir-not">
            {yetki.durum === 'hata' ? yetki.hata : `${eposta} yönetici listesinde değil.`}
          </p>
          {yetki.durum === 'hata' ? (
            <button type="button" className="dugme" onClick={yetkiyiYenidenOku}>Yeniden dene</button>
          ) : null}
          <CikisDugmesi cikis={cikis} cikilamadi={cikilamadi} />
        </div>
      </Kabuk>
    );
  }
  return (
    <DurumEkrani
      yukleyici={yukleyici}
      ilYukleyici={ilOku}
      cikis={<CikisDugmesi cikis={cikis} cikilamadi={cikilamadi} />}
    />
  );
}

export default function App() {
  if (ORNEK) return <OrnekEkran />;
  if (!hasSupabaseConfig) {
    return (
      <Kabuk>
        <div className="giris">
          <h1>Yapılandırma eksik</h1>
          <p className="satir-not">VITE_SUPABASE_URL ve VITE_SUPABASE_ANON_KEY tanımlı değil (admin_panel/README.md).</p>
        </div>
      </Kabuk>
    );
  }
  return <CanliUygulama />;
}
