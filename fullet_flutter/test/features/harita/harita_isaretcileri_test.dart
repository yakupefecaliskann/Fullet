import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_isaretcileri.dart';
import 'package:fullet_flutter/models/map_focus_mode.dart';
import 'package:fullet_flutter/services/smart_station_service.dart';

// En ucuz, en mantıklı ve en yakın istasyon ayrı ayrı; dördüncüsü hiçbiri.
const _enUcuz = 'ucuz';
const _enMantikli = 'mantikli';
const _enYakin = 'yakin';
const _siradan = 'siradan';

final _sonuc = SmartStationResult(
  cheapestStationId: _enUcuz,
  mostLogicalStationId: _enMantikli,
  bestTotalCost: 0,
);

({bool isCheapest, bool isMostLogical}) _rozet(
  String stationId,
  MapFocusMode focusMode, {
  bool hasPrice = true,
  SmartStationResult? smartResult,
  bool sonucYok = false,
}) =>
    isaretciRozetleri(
      stationId: stationId,
      hasPrice: hasPrice,
      focusMode: focusMode,
      smartResult: sonucYok ? null : smartResult ?? _sonuc,
      nearestStationId: _enYakin,
    );

const _tac = (isCheapest: true, isMostLogical: false);
const _mantikliRozeti = (isCheapest: false, isMostLogical: true);
const _rozetsiz = (isCheapest: false, isMostLogical: false);

void main() {
  test('akıllı kip: taç en ucuza, rozet en mantıklıya; en yakın sıradan', () {
    expect(_rozet(_enUcuz, MapFocusMode.smart), _tac);
    expect(_rozet(_enMantikli, MapFocusMode.smart), _mantikliRozeti);
    expect(_rozet(_enYakin, MapFocusMode.smart), _rozetsiz);
    expect(_rozet(_siradan, MapFocusMode.smart), _rozetsiz);
  });

  test('akıllı kipte en ucuz aynı zamanda en mantıklıysa ikisini de alır', () {
    final ayniIstasyon = SmartStationResult(
      cheapestStationId: _enUcuz,
      mostLogicalStationId: _enUcuz,
      bestTotalCost: 0,
    );
    expect(
      _rozet(_enUcuz, MapFocusMode.smart, smartResult: ayniIstasyon),
      (isCheapest: true, isMostLogical: true),
    );
  });

  test('en ucuz kip: yalnızca taç, en mantıklı ve en yakın rozetsiz', () {
    expect(_rozet(_enUcuz, MapFocusMode.cheapest), _tac);
    expect(_rozet(_enMantikli, MapFocusMode.cheapest), _rozetsiz);
    expect(_rozet(_enYakin, MapFocusMode.cheapest), _rozetsiz);
    expect(_rozet(_siradan, MapFocusMode.cheapest), _rozetsiz);
  });

  test('en yakın kip: rozet en yakına, taç kimseye', () {
    expect(_rozet(_enYakin, MapFocusMode.nearest), _mantikliRozeti);
    expect(_rozet(_enUcuz, MapFocusMode.nearest), _rozetsiz);
    expect(_rozet(_enMantikli, MapFocusMode.nearest), _rozetsiz);
    expect(_rozet(_siradan, MapFocusMode.nearest), _rozetsiz);
  });

  test('fiyatı olmayan istasyon hiçbir kipte rozet almaz', () {
    for (final kip in MapFocusMode.values) {
      for (final id in [_enUcuz, _enMantikli, _enYakin]) {
        expect(_rozet(id, kip, hasPrice: false), _rozetsiz, reason: '$kip $id');
      }
    }
  });

  test('akıllı sonuç yokken taç çıkmaz, en yakın rozeti çıkar', () {
    expect(_rozet(_enUcuz, MapFocusMode.cheapest, sonucYok: true), _rozetsiz);
    expect(_rozet(_enMantikli, MapFocusMode.smart, sonucYok: true), _rozetsiz);
    expect(
      _rozet(_enYakin, MapFocusMode.nearest, sonucYok: true),
      _mantikliRozeti,
    );
  });
}
