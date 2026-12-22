import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/tema_tercihi.dart';
import '../../theme/ful_theme.dart';

/// Haritanın sağındaki yuvarlak düğme (tema, konumum, sürüş). Etkinken
/// [activeColor] zemine geçer; [loading] iken ikon yerine gösterge döner.
class HaritaDugmesi extends StatelessWidget {
  final IconData? icon;
  final bool loading;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;
  final bool active;
  final Color activeColor;
  final bool isDark;

  const HaritaDugmesi({
    super.key,
    this.icon,
    this.loading = false,
    required this.onTap,
    this.onLongPress,
    this.active = false,
    this.activeColor = FulColors.primary,
    required this.isDark,
  });

  @override
  Widget build(BuildContext context) {
    final bg =
        active ? activeColor : (isDark ? FulColors.darkSurface : Colors.white);
    final iconColor = active
        ? Colors.white
        : (isDark ? FulColors.darkText : FulColors.lightText);

    return GestureDetector(
      onTap: onTap,
      onLongPress: onLongPress,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 200),
        width: 46,
        height: 46,
        decoration: BoxDecoration(
          color: bg,
          shape: BoxShape.circle,
          border: Border.all(
            color: active
                ? activeColor
                : (isDark ? FulColors.darkBorder : const Color(0xFFE2E8F0)),
            width: 1.4,
          ),
          boxShadow: [
            BoxShadow(
              color: active
                  ? activeColor.withValues(alpha: 0.4)
                  : Colors.black.withValues(alpha: 0.15),
              offset: const Offset(0, 4),
              blurRadius: 12,
            ),
          ],
        ),
        child: Center(
          child: loading
              ? SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(
                    strokeWidth: 2.5,
                    color: active ? Colors.white : FulColors.primary,
                  ),
                )
              : Icon(icon, color: iconColor, size: 22),
        ),
      ),
    );
  }
}

/// Ay/güneş düğmesi: dokununca açık ile koyu arasında geçer, uzun basınca
/// telefonun temasına döner. Seçim bütün uygulamanın temasıdır (TemaTercihi).
class TemaDugmesi extends StatelessWidget {
  const TemaDugmesi({super.key});

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return HaritaDugmesi(
      isDark: isDark,
      icon: isDark ? Icons.light_mode_rounded : Icons.dark_mode_rounded,
      onTap: () {
        unawaited(context
            .read<TemaTercihi>()
            .ayarla(isDark ? ThemeMode.light : ThemeMode.dark));
      },
      onLongPress: () {
        // M4: Telefonun temasına geri dönüş yolu.
        unawaited(context.read<TemaTercihi>().ayarla(ThemeMode.system));
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Tema telefonun ayarını takip ediyor'),
            duration: Duration(seconds: 2),
          ),
        );
      },
      active: isDark,
    );
  }
}

/// Haritanın sol altındaki renk açıklaması: işaretçi renklerinin ne anlattığı.
class IsaretciLejanti extends StatelessWidget {
  final bool isDark;

  const IsaretciLejanti({super.key, required this.isDark});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: isDark
            ? FulColors.darkSurface.withValues(alpha: 0.92)
            : Colors.white.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: isDark ? FulColors.darkBorder : FulColors.lightBorder,
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.12),
            blurRadius: 8,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      child: const Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _LejantSatiri(color: FulColors.logical, label: 'En mantıklı'),
          SizedBox(height: 4),
          _LejantSatiri(color: FulColors.cheapest, label: 'En ucuz'),
          SizedBox(height: 4),
          _LejantSatiri(color: FulColors.primary, label: 'Diğer'),
        ],
      ),
    );
  }
}

class _LejantSatiri extends StatelessWidget {
  final Color color;
  final String label;

  const _LejantSatiri({
    required this.color,
    required this.label,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 6),
        Text(
          label,
          style: TextStyle(
            fontFamily: 'Outfit',
            fontSize: 10,
            fontWeight: FontWeight.w800,
            color: color,
          ),
        ),
      ],
    );
  }
}
