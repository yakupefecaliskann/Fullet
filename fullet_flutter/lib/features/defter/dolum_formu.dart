import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../../data/defter/dolum.dart';
import '../../providers/user_preferences_provider.dart';
import '../../services/analytics_service.dart';
import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import '../fiyatlar/il_fiyat_listesi.dart' show tazeSuresi;
import '../fiyatlar/yakit_secici.dart';
import 'defter_denetleyicisi.dart';
import 'defter_ozeti.dart';
import 'fiyat_onerisi.dart';

/// Tam ekran dolum formu; [duzenlenen] verilirse onu değiştirir. Kullanıcı
/// dolumu sildiyse geri alınabilsin diye sileni döner.
Future<Dolum?> dolumFormunuAc(BuildContext context,
        {Dolum? duzenlenen, DateTime Function() saat = DateTime.now}) =>
    Navigator.of(context).push(MaterialPageRoute<Dolum>(
      fullscreenDialog: true,
      builder: (_) => DolumFormu(duzenlenen: duzenlenen, saat: saat),
    ));

class DolumFormu extends StatefulWidget {
  const DolumFormu({super.key, this.duzenlenen, this.saat = DateTime.now});

  final Dolum? duzenlenen;
  final DateTime Function() saat;

  @override
  State<DolumFormu> createState() => _DolumFormuState();
}

class _DolumFormuState extends State<DolumFormu> {
  late final _Alan _litre;
  late final _Alan _tutar;
  late final _Alan _km;
  late String _yakit;
  late String? _marka;
  late DateTime _tarih;

  /// Değeri kullanıcının değil bizim yazdığımız alan. Kullanıcı ona dokununca
  /// kullanıcının olur ve bir daha değiştirilmez.
  _Alan? _onerilen;
  FiyatOnerisi? _oneri;

  final _tarihYeri = GlobalKey();

  /// Form açıldığındaki girdiler.
  late final Object _ilkGirdi;
  bool _hatalariGoster = false;
  bool _kaydedilemedi = false;
  bool _suruyor = false;

  @override
  void initState() {
    super.initState();
    final d = widget.duzenlenen;
    _litre = _Alan(d == null ? '' : tlMetni(d.litre));
    _tutar = _Alan(d == null ? '' : tutarMetni(d.tutar));
    _km = _Alan('${d?.km ?? ''}');
    _yakit = d?.yakit ?? context.read<UserPreferencesProvider>().selectedFuel;
    _marka = d?.marka;
    _tarih = d?.tarih ?? turkiyeGunu(widget.saat());
    _ilkGirdi = _girdi;
    for (final alan in [_litre, _tutar]) {
      alan.odak.addListener(_oner);
    }
  }

  Object get _girdi =>
      (_litre.metin, _tutar.metin, _km.metin, _yakit, _marka, _tarih);

  /// Geri tuşu ve çarpı yazılanı sormadan silmez.
  Future<void> _cikmayiSor() async {
    final sil = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Kaydetmeden çıkılsın mı?'),
        content: Text(widget.duzenlenen == null
            ? 'Bu dolumda yazdıkların silinir.'
            : 'Yaptığın değişiklikler kaydedilmez.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Yazmaya dön'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Çık'),
          ),
        ],
      ),
    );
    if (sil == true && mounted) Navigator.of(context).pop();
  }

  @override
  void dispose() {
    _litre.dispose();
    _tutar.dispose();
    _km.dispose();
    super.dispose();
  }

  double? get _litreDegeri => Dolum.gecerliLitre(sayiOku(_litre.metin));
  double? get _tutarDegeri => Dolum.gecerliTutar(sayiOku(_tutar.metin));
  int? get _kmDegeri => Dolum.gecerliKm(sayiOku(_km.metin));

  void _yazildi(_Alan alan) {
    if (_onerilen == alan) _onerilen = null;
    _oner();
  }

  /// Biri kullanıcının yazdığı, öteki boş ya da daha önce bizim doldurduğumuz
  /// alansa ötekini il fiyatından doldurur. [secimden]: tarih, yakıt ya da marka
  /// değişti.
  void _oner({bool secimden = false}) {
    if (!mounted) return;
    setState(() {
      final hedef = _onerilen ??
          (_litre.bos && !_tutar.bos
              ? _litre
              : _tutar.bos && !_litre.bos
                  ? _tutar
                  : null);
      if (hedef == null) return;
      // Alanı yeniden yazmak için silen kullanıcının altına değer konmaz.
      if (!secimden && hedef != _onerilen && hedef.odak.hasFocus) return;

      _oneri = _bilinenFiyat;
      final fiyat = _oneri?.fiyat;
      final yazilan = hedef == _tutar ? _litreDegeri : _tutarDegeri;
      final deger = fiyat == null || yazilan == null
          ? null
          : hedef == _tutar
              ? Dolum.gecerliTutar(yazilan * fiyat)
              : Dolum.gecerliLitre(yazilan / fiyat);
      hedef.metin = deger == null ? '' : tutarMetni(deger);
      _onerilen = deger == null ? null : hedef;
      // Öneriye nasıl gelinirse gelinsin (dokunma, klavyenin ileri tuşu)
      // yazılan sonuna eklenmez, yerine geçer.
      if (_onerilen != null && hedef.odak.hasFocus) hedef.hepsiniSec();
    });
  }

  FiyatOnerisi? get _bilinenFiyat => fiyatOnerisi(
        context.read<FiyatlarDenetleyicisi>().fiyatlar,
        yakit: _yakit,
        marka: _marka,
        gun: _tarih,
      );

  Future<void> _tarihSec() async {
    final bugun = turkiyeGunu(widget.saat());
    final secilen = await showDatePicker(
      context: context,
      // Telefonun saati geri alındıysa kayıtlı tarih bugünden sonra kalabilir.
      initialDate: _tarih.isAfter(bugun) ? bugun : _tarih,
      firstDate: enEskiDolumGunu,
      lastDate: bugun,
      initialEntryMode: DatePickerEntryMode.calendarOnly,
      helpText: 'Dolum tarihi',
      cancelText: 'Vazgeç',
      confirmText: 'Tamam',
    );
    if (secilen == null) return;
    _tarih = DateTime.utc(secilen.year, secilen.month, secilen.day);
    _oner(secimden: true);
  }

  bool get _tarihGelecekte => _tarih.isAfter(turkiyeGunu(widget.saat()));
  bool get _kmHatali => _kmDegeri == null && !_km.bos;

  /// Hataları gösterir ve ilkini ekrana getirir: düğme alanlardan aşağıda,
  /// hata görünmezse basış boşa gitmiş gibi durur.
  void _hatayaGit() {
    setState(() => _hatalariGoster = true);
    if (_tarihGelecekte) {
      Scrollable.ensureVisible(_tarihYeri.currentContext!);
      return;
    }
    (_litreDegeri == null
            ? _litre
            : _tutarDegeri == null
                ? _tutar
                : _km)
        .odak
        .requestFocus();
  }

  Future<void> _kaydet() async {
    final (litre, tutar) = (_litreDegeri, _tutarDegeri);
    if (litre == null || tutar == null || _kmHatali || _tarihGelecekte) {
      _hatayaGit();
      return;
    }
    final eski = widget.duzenlenen;
    final dolum = Dolum(
      kimlik: eski?.kimlik ?? Dolum.yeniKimlik(),
      tarih: _tarih,
      yakit: _yakit,
      litre: litre,
      tutar: tutar,
      km: _kmDegeri,
      marka: _marka,
    );
    final defter = context.read<DefterDenetleyicisi>();
    final yazma = eski == null ? defter.ekle(dolum) : defter.duzenle(dolum);
    await _bitir(yazma);
    if (eski == null && await yazma) await AnalyticsService.logRefuelAdded();
  }

  Future<void> _sil(Dolum dolum) =>
      _bitir(context.read<DefterDenetleyicisi>().sil(dolum), silinen: dolum);

  /// Yazılırsa formu kapatır; yazılamazsa form, girilenlerle açık kalır.
  Future<void> _bitir(Future<bool> yazma, {Dolum? silinen}) async {
    setState(() {
      _suruyor = true;
      _kaydedilemedi = false;
    });
    final oldu = await yazma;
    if (!mounted) return;
    if (oldu) {
      Navigator.of(context).pop(silinen);
    } else {
      setState(() {
        _suruyor = false;
        _kaydedilemedi = true;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final duzenlenen = widget.duzenlenen;
    return PopScope(
      canPop: _girdi == _ilkGirdi,
      onPopInvokedWithResult: (cikti, _) {
        if (!cikti && !_suruyor) unawaited(_cikmayiSor());
      },
      child: _form(duzenlenen),
    );
  }

  Widget _form(Dolum? duzenlenen) {
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          onPressed: () => Navigator.of(context).maybePop(),
          icon: const Icon(Icons.close),
          tooltip: 'Kapat',
        ),
        title: Text(duzenlenen == null ? 'Dolum ekle' : 'Dolumu düzenle'),
        actions: [
          if (duzenlenen != null)
            IconButton(
              onPressed: _suruyor ? null : () => _sil(duzenlenen),
              icon: const Icon(Icons.delete_outline),
              tooltip: 'Dolumu sil',
            ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _Etiketli(
                'Yakıt',
                YakitSecici(
                  secili: _yakit,
                  secildi: (yakit) {
                    _yakit = yakit;
                    _oner(secimden: true);
                  },
                ),
              ),
              _Etiketli(
                'Tarih',
                _TarihDugmesi(
                  key: _tarihYeri,
                  tarih: _tarih,
                  bas: _tarihSec,
                  hata: _hatalariGoster && _tarihGelecekte
                      ? 'Gelecekteki bir tarih kaydedilemez.'
                      : null,
                ),
              ),
              _Etiketli('Marka (isteğe bağlı)', _markaSecici()),
              _sayiAlani(_litre, 'Litre', 'L',
                  sonraki: _tutar,
                  hata: _litreDegeri == null ? 'Litreyi yaz, ör. 45,5' : null),
              _sayiAlani(_tutar, 'Tutar', 'TL',
                  sonraki: _km,
                  hata: _tutarDegeri == null ? 'Tutarı yaz, ör. 2.800' : null),
              _litreFiyati(),
              _Etiketli('Kilometre sayacı (isteğe bağlı)', _kmAlani()),
              if (_kaydedilemedi)
                Padding(
                  padding: const EdgeInsets.only(bottom: 14),
                  child: Semantics(
                    liveRegion: true,
                    child: Text(
                      'Telefona yazılamadı; yer kalmamış olabilir. Girdiklerin '
                      'duruyor, yeniden dene.',
                      style: Theme.of(context)
                          .textTheme
                          .bodyMedium
                          ?.copyWith(color: context.pano.hata),
                    ),
                  ),
                ),
              FilledButton(
                onPressed: _suruyor ? null : _kaydet,
                child: const Text('Kaydet'),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _markaSecici() {
    final marka = _marka;
    return DropdownButtonFormField<String?>(
      initialValue: marka,
      isExpanded: true,
      decoration: const InputDecoration(),
      items: [
        const DropdownMenuItem(child: Text('Seçilmedi')),
        for (final m in brandOptions)
          DropdownMenuItem(value: m.label, child: Text(m.label)),
        // Yedekten gelen, listede olmayan marka da korunur.
        if (marka != null && brandOptions.every((m) => m.label != marka))
          DropdownMenuItem(value: marka, child: Text(marka)),
      ],
      onChanged: (secilen) {
        _marka = secilen;
        _oner(secimden: true);
      },
    );
  }

  Widget _sayiAlani(_Alan alan, String etiket, String birim,
      {required _Alan sonraki, required String? hata}) {
    final oneri = _onerilen == alan ? _oneri : null;
    final oteki = alan == _litre ? _tutarDegeri : _litreDegeri;
    final onerilemedi = alan.bos && oteki != null && _bilinenFiyat == null;
    return _Etiketli(
      etiket,
      TextField(
        key: ValueKey(etiket),
        controller: alan.yazi,
        focusNode: alan.odak,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        textInputAction: TextInputAction.next,
        onSubmitted: (_) => sonraki.odak.requestFocus(),
        // Klavye açıkken alttaki alan da görünsün: önerimiz orada çıkar.
        scrollPadding: const EdgeInsets.fromLTRB(20, 20, 20, 200),
        inputFormatters: [_rakamVeAyrac, _ikiOndalik],
        style: PanoYazi.rakam(20,
            // Öneri kullanıcının yazdığından soluk ve ince durur.
            agirlik: oneri == null ? FontWeight.w700 : FontWeight.w500,
            renk: oneri == null ? context.pano.murekkep : context.pano.soluk),
        decoration: InputDecoration(
          suffix: _Birim(birim),
          helperText: oneri != null
              ? _oneriMetni(oneri)
              : onerilemedi
                  ? _onerilemediMetni
                  : null,
          helperMaxLines: 8,
          errorText: _hatalariGoster ? hata : null,
          errorMaxLines: 3,
        ),
        // Dokunuş, odak geldikten sonra imleci koyar; yeniden seçilir.
        onTap: oneri == null ? null : alan.hepsiniSec,
        onChanged: (_) => _yazildi(alan),
      ),
      erisim: '$etiket, $birim',
    );
  }

  String get _onerilemediMetni {
    final fiyatlar = context.watch<FiyatlarDenetleyicisi>();
    if (fiyatlar.il == null) return 'Öneri için Fiyatlar ekranında ilini seç.';
    if (fiyatlar.fiyatlar == null) {
      return 'İlindeki fiyatlar yüklenemedi; fişten yaz.';
    }
    return 'Bu seçim için fiyat bilmiyoruz; fişten yaz.';
  }

  String _oneriMetni(FiyatOnerisi oneri) {
    final dogrulama = oneri.dogrulama;
    final simdi = widget.saat();
    final bayat = dogrulama != null && simdi.difference(dogrulama) > tazeSuresi;
    return 'Öneri: ${oneri.kaynak} ${tlMetni(oneri.fiyat)} TL/L'
        '${bayat ? ' (${onceMetni(dogrulama, simdi)} doğrulandı)' : ''}. '
        'Fişteki farklıysa düzelt.';
  }

  /// Yanlış yazılmış sayı burada göze çarpar (`450` litreye `4,50 TL/L`).
  Widget _litreFiyati() {
    final (litre, tutar) = (_litreDegeri, _tutarDegeri);
    if (litre == null || tutar == null || _onerilen != null) {
      return const SizedBox.shrink();
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Text('Litre fiyatı ${tutarMetni(tutar / litre)} TL',
          style: Theme.of(context).textTheme.bodySmall),
    );
  }

  Widget _kmAlani() {
    final km = _kmDegeri;
    final bozuk = km != null &&
        kmSirayiBozuyor(context.read<DefterDenetleyicisi>().dolumlar,
            kimlik: widget.duzenlenen?.kimlik,
            yakit: _yakit,
            tarih: _tarih,
            km: km);
    return TextField(
      key: const ValueKey('Km'),
      controller: _km.yazi,
      focusNode: _km.odak,
      keyboardType: TextInputType.number,
      inputFormatters: [_rakamVeAyrac],
      style: PanoYazi.rakam(20, renk: context.pano.murekkep),
      decoration: InputDecoration(
        suffix: const _Birim('km'),
        helperText: bozuk
            ? 'Komşu dolumların kilometresiyle çelişiyor. Yine de '
                'kaydedebilirsin; tüketim hesabı bu noktadan yeniden başlar.'
            : 'En az $enAzTuketimDolumu dolumda yazarsan 100 km tüketimini '
                'hesaplarız.',
        helperMaxLines: 8,
        errorText: _hatalariGoster && _kmHatali
            ? 'Kilometreyi tam sayı yaz, ör. 84.250'
            : null,
        errorMaxLines: 3,
      ),
      onChanged: (_) => setState(() {}),
    );
  }

  static final _rakamVeAyrac =
      FilteringTextInputFormatter.allow(RegExp('[0-9.,]'));

  /// Virgülden sonra üçüncü hane yazılmaz: kayıt iki haneye yuvarlanır,
  /// fazlası uyarısız kaybolurdu.
  static final _ikiOndalik = TextInputFormatter.withFunction(
      (eski, yeni) => yeni.text.contains(RegExp(r',\d{3}')) ? eski : yeni);
}

/// Sayı girişi: yazısı ve odağı.
class _Alan {
  _Alan(String ilk) : yazi = TextEditingController(text: ilk);

  final TextEditingController yazi;
  final odak = FocusNode();

  String get metin => yazi.text;
  set metin(String yeni) {
    if (yeni != yazi.text) yazi.text = yeni;
  }

  bool get bos => metin.trim().isEmpty;

  void hepsiniSec() => yazi.selection =
      TextSelection(baseOffset: 0, extentOffset: yazi.text.length);

  void dispose() {
    yazi.dispose();
    odak.dispose();
  }
}

class _Etiketli extends StatelessWidget {
  const _Etiketli(this.etiket, this.alan, {this.erisim});

  final String etiket;
  final Widget alan;

  /// Ekran okuyucunun alanla birlikte okuduğu ad; boşsa [etiket].
  final String? erisim;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ExcludeSemantics(
              child:
                  Text(etiket, style: Theme.of(context).textTheme.labelLarge),
            ),
            const SizedBox(height: 6),
            Semantics(label: erisim ?? etiket, child: alan),
          ],
        ),
      );
}

/// Alanın sonundaki birim. Alanın adında zaten geçer; ekran okuyucuda ayrı
/// bir durak olmasın.
class _Birim extends StatelessWidget {
  const _Birim(this.metin);

  final String metin;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(child: Text(metin));
}

class _TarihDugmesi extends StatelessWidget {
  const _TarihDugmesi(
      {super.key, required this.tarih, required this.bas, required this.hata});

  final DateTime tarih;
  final VoidCallback bas;
  final String? hata;

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        child: InkWell(
          onTap: bas,
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
          child: InputDecorator(
            decoration: InputDecoration(
              suffixIcon: const Icon(Icons.calendar_today_outlined),
              errorText: hata,
              errorMaxLines: 3,
            ),
            child: Text(uzunGunMetni(tarih),
                style: Theme.of(context).textTheme.bodyLarge),
          ),
        ),
      );
}
