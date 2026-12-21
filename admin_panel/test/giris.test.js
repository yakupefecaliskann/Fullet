import { describe, expect, it } from 'vitest';

import { girisHatasiMetni } from '../src/giris.js';

describe('girisHatasiMetni', () => {
  it('bilinen Supabase Auth hataları Türkçe, bilinmeyen olduğu gibi', () => {
    expect(girisHatasiMetni('Signups not allowed for otp')).toBe('Bu e-posta yönetici listesinde değil.');
    expect(girisHatasiMetni('For security purposes, you can only request this after 42 seconds.'))
      .toBe('Az önce bağlantı istendi; 42 saniye sonra yeniden dene.');
    expect(girisHatasiMetni('Email rate limit exceeded')).toBe('Çok fazla deneme yapıldı; bir süre sonra yeniden dene.');
    expect(girisHatasiMetni('Failed to fetch')).toBe('Bağlantı yok; internetini kontrol et.');
    expect(girisHatasiMetni('Something else')).toBe('Something else');
  });
});
