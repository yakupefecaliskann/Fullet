import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

// GitHub Pages yanıt başlığı eklemeye izin vermez; CSP bu yüzden meta etiketi.
// Yalnızca derlemede: geliştirme sunucusu satır içi betik ve WebSocket kullanır.
// Panel herkese açık alan adında yönetici oturumu taşır: sayfaya sızan bir betik
// çalışamasın, veri de Supabase projemizden başka yere gidemesin.
function icerikGuvenligi(supabaseUrl) {
  const baglanti = ["'self'", supabaseUrl && new URL(supabaseUrl).origin].filter(Boolean).join(' ');
  return {
    name: 'icerik-guvenligi',
    apply: 'build',
    transformIndexHtml: () => [{
      tag: 'meta',
      attrs: {
        'http-equiv': 'Content-Security-Policy',
        content: `default-src 'self'; connect-src ${baglanti}; object-src 'none'; base-uri 'none'; form-action 'self'`,
      },
      injectTo: 'head-prepend',
    }],
  };
}

export default defineConfig(({ mode }) => ({
  base: process.env.VITE_BASE_PATH || '/',
  plugins: [react(), icerikGuvenligi(loadEnv(mode, process.cwd()).VITE_SUPABASE_URL)],
}));
