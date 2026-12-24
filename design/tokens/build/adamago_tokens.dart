// GENERATED FILE. DO NOT EDIT.
// Source: design/tokens/adamago.json
// Regenerate: python3 design/tokens/scripts/build_tokens.py (or: make tokens)
// AdamaGo tokens 2.2.0.

import 'package:flutter/material.dart';

/// AdamaGo color tokens for one theme. Registered as a [ThemeExtension] by
/// [AdamaGoTheme]; read with `AdamaGoColors.of(context)`.
@immutable
class AdamaGoColors extends ThemeExtension<AdamaGoColors> {
  const AdamaGoColors({
    required this.primary,
    required this.action,
    required this.onAction,
    required this.actionPressed,
    required this.primarySoft,
    required this.onPrimarySoft,
    required this.accent,
    required this.onAccent,
    required this.accentText,
    required this.bg,
    required this.surface,
    required this.surface2,
    required this.border,
    required this.text,
    required this.textSecondary,
    required this.success,
    required this.warning,
    required this.error,
    required this.info,
    required this.iconLine,
    required this.iconAccent,
    required this.iconAccentMuted,
    required this.iconBg,
    required this.iconSelectedBg,
    required this.iconSelectedLine,
  });

  /// Active tab icon, live tracking line, progress, map route, app icon; as text only at 24 px and larger. Never small white text on it.
  final Color primary;

  /// Primary button fill; links, focus ring and the selected state of controls.
  final Color action;

  /// Label and icon on an action or error fill.
  final Color onAction;

  /// Pressed and hovered primary button.
  final Color actionPressed;

  /// Selected chips and rows. Background only.
  final Color primarySoft;

  /// Label and check icon on primary-soft.
  final Color onPrimarySoft;

  /// Fill of deal and urgent badges, hot-food icon accents. Never for buttons or other decoration.
  final Color accent;

  /// Text and icons on an accent fill, in both themes. Never white.
  final Color onAccent;

  /// Tangerine text at any size, e.g. a deal price.
  final Color accentText;

  /// App and page background (the gray canvas).
  final Color bg;

  /// Cards, sheets, inputs.
  final Color surface;

  /// Grouped sections, raised sections, skeletons.
  final Color surface2;

  /// Dividers and input outlines. Decorative only, never the only sign of focus or state.
  final Color border;

  /// Headings, body text, prices and everyday icons.
  final Color text;

  /// Captions, meta, placeholders, inactive tab labels. On bg and surface only.
  final Color textSecondary;

  /// Delivered, paid, open now. Always with a check icon and text.
  final Color success;

  /// Pending, closing soon, price changed. Always with an icon and text.
  final Color warning;

  /// Failed, rejected, validation errors, destructive button fill. Always with an icon and text.
  final Color error;

  /// Neutral notices. Always with an icon and text.
  final Color info;

  /// Item icons: the strokes that carry the shape, on icon-bg.
  final Color iconLine;

  /// Item icons of hot food: decorative fill only, never the only thing that shows the shape.
  final Color iconAccent;

  /// Item icons of everything else: the same decorative fill in a softer green.
  final Color iconAccentMuted;

  /// The circle behind an item icon: the green of the active tab. Never a whole cover or card: those stay surface-2.
  final Color iconBg;

  /// The circle of a selected item icon, darker than the others, with a bold label. On bg only.
  final Color iconSelectedBg;

  /// Item icons: the strokes on icon-selected-bg.
  final Color iconSelectedLine;

  static const AdamaGoColors light = AdamaGoColors(
    primary: Color(0xFF059669),
    action: Color(0xFF047857),
    onAction: Color(0xFFFFFFFF),
    actionPressed: Color(0xFF065F46),
    primarySoft: Color(0xFFECFDF5),
    onPrimarySoft: Color(0xFF065F46),
    accent: Color(0xFFF97316),
    onAccent: Color(0xFF0F172A),
    accentText: Color(0xFFC2410C),
    bg: Color(0xFFF8FAFC),
    surface: Color(0xFFFFFFFF),
    surface2: Color(0xFFF1F5F9),
    border: Color(0xFFE2E8F0),
    text: Color(0xFF0F172A),
    textSecondary: Color(0xFF475569),
    success: Color(0xFF047857),
    warning: Color(0xFFB45309),
    error: Color(0xFFB91C1C),
    info: Color(0xFF1D4ED8),
    iconLine: Color(0xFFFFFFFF),
    iconAccent: Color(0xFFF97316),
    iconAccentMuted: Color(0xFF44B08F),
    iconBg: Color(0xFF059669),
    iconSelectedBg: Color(0xFF065F46),
    iconSelectedLine: Color(0xFFFFFFFF),
  );

  static const AdamaGoColors dark = AdamaGoColors(
    primary: Color(0xFF10B981),
    action: Color(0xFF10B981),
    onAction: Color(0xFF0F172A),
    actionPressed: Color(0xFF34D399),
    primarySoft: Color(0xFF064E3B),
    onPrimarySoft: Color(0xFFF1F5F9),
    accent: Color(0xFFFB923C),
    onAccent: Color(0xFF0F172A),
    accentText: Color(0xFFFB923C),
    bg: Color(0xFF0F172A),
    surface: Color(0xFF1E293B),
    surface2: Color(0xFF334155),
    border: Color(0xFF334155),
    text: Color(0xFFF1F5F9),
    textSecondary: Color(0xFF94A3B8),
    success: Color(0xFF34D399),
    warning: Color(0xFFFBBF24),
    error: Color(0xFFF87171),
    info: Color(0xFF60A5FA),
    iconLine: Color(0xFF0F172A),
    iconAccent: Color(0xFFFB923C),
    iconAccentMuted: Color(0xFF0E9067),
    iconBg: Color(0xFF10B981),
    iconSelectedBg: Color(0xFF047857),
    iconSelectedLine: Color(0xFFFFFFFF),
  );

  /// The tokens of the current theme, falling back to [light] or [dark]
  /// by brightness if the theme was not built by [AdamaGoTheme].
  static AdamaGoColors of(BuildContext context) {
    final ThemeData theme = Theme.of(context);
    return theme.extension<AdamaGoColors>() ??
        (theme.brightness == Brightness.dark ? dark : light);
  }

  @override
  AdamaGoColors copyWith({
    Color? primary,
    Color? action,
    Color? onAction,
    Color? actionPressed,
    Color? primarySoft,
    Color? onPrimarySoft,
    Color? accent,
    Color? onAccent,
    Color? accentText,
    Color? bg,
    Color? surface,
    Color? surface2,
    Color? border,
    Color? text,
    Color? textSecondary,
    Color? success,
    Color? warning,
    Color? error,
    Color? info,
    Color? iconLine,
    Color? iconAccent,
    Color? iconAccentMuted,
    Color? iconBg,
    Color? iconSelectedBg,
    Color? iconSelectedLine,
  }) {
    return AdamaGoColors(
      primary: primary ?? this.primary,
      action: action ?? this.action,
      onAction: onAction ?? this.onAction,
      actionPressed: actionPressed ?? this.actionPressed,
      primarySoft: primarySoft ?? this.primarySoft,
      onPrimarySoft: onPrimarySoft ?? this.onPrimarySoft,
      accent: accent ?? this.accent,
      onAccent: onAccent ?? this.onAccent,
      accentText: accentText ?? this.accentText,
      bg: bg ?? this.bg,
      surface: surface ?? this.surface,
      surface2: surface2 ?? this.surface2,
      border: border ?? this.border,
      text: text ?? this.text,
      textSecondary: textSecondary ?? this.textSecondary,
      success: success ?? this.success,
      warning: warning ?? this.warning,
      error: error ?? this.error,
      info: info ?? this.info,
      iconLine: iconLine ?? this.iconLine,
      iconAccent: iconAccent ?? this.iconAccent,
      iconAccentMuted: iconAccentMuted ?? this.iconAccentMuted,
      iconBg: iconBg ?? this.iconBg,
      iconSelectedBg: iconSelectedBg ?? this.iconSelectedBg,
      iconSelectedLine: iconSelectedLine ?? this.iconSelectedLine,
    );
  }

  @override
  AdamaGoColors lerp(ThemeExtension<AdamaGoColors>? other, double t) {
    if (other is! AdamaGoColors) {
      return this;
    }
    return AdamaGoColors(
      primary: Color.lerp(primary, other.primary, t)!,
      action: Color.lerp(action, other.action, t)!,
      onAction: Color.lerp(onAction, other.onAction, t)!,
      actionPressed: Color.lerp(actionPressed, other.actionPressed, t)!,
      primarySoft: Color.lerp(primarySoft, other.primarySoft, t)!,
      onPrimarySoft: Color.lerp(onPrimarySoft, other.onPrimarySoft, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      onAccent: Color.lerp(onAccent, other.onAccent, t)!,
      accentText: Color.lerp(accentText, other.accentText, t)!,
      bg: Color.lerp(bg, other.bg, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      surface2: Color.lerp(surface2, other.surface2, t)!,
      border: Color.lerp(border, other.border, t)!,
      text: Color.lerp(text, other.text, t)!,
      textSecondary: Color.lerp(textSecondary, other.textSecondary, t)!,
      success: Color.lerp(success, other.success, t)!,
      warning: Color.lerp(warning, other.warning, t)!,
      error: Color.lerp(error, other.error, t)!,
      info: Color.lerp(info, other.info, t)!,
      iconLine: Color.lerp(iconLine, other.iconLine, t)!,
      iconAccent: Color.lerp(iconAccent, other.iconAccent, t)!,
      iconAccentMuted: Color.lerp(iconAccentMuted, other.iconAccentMuted, t)!,
      iconBg: Color.lerp(iconBg, other.iconBg, t)!,
      iconSelectedBg: Color.lerp(iconSelectedBg, other.iconSelectedBg, t)!,
      iconSelectedLine: Color.lerp(iconSelectedLine, other.iconSelectedLine, t)!,
    );
  }
}

/// Font family names. They must match the `family:` names declared in the
/// app's pubspec.yaml (see design/README.md, "Fonts").
abstract final class AdamaGoFonts {
  /// Plus Jakarta Sans: Display, headings, titles, button labels and numbers (tabular figures).
  static const String display = 'PlusJakartaSans';

  /// Noto Sans: Body text, captions and labels in English and Afaan Oromo.
  static const String body = 'NotoSans';

  /// Noto Sans Ethiopic: Amharic (Ethiopic script) in every role; fallback after the Latin family.
  static const String ethiopic = 'NotoSansEthiopic';

  /// Every style falls back to Ethiopic so Amharic never renders as boxes.
  static const List<String> fallback = <String>[ethiopic];
}

/// AdamaGo text styles, without color (the theme applies `text`).
///
/// The bundled fonts are variable fonts: change weight with [withWeight],
/// not `copyWith(fontWeight: ...)`, so the `wght` axis follows.
abstract final class AdamaGoText {
  /// 32/40, 700. Prices on checkout, OTP and delivery codes.
  static const TextStyle display = TextStyle(
    fontFamily: AdamaGoFonts.display,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 32,
    height: 40 / 32,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w700,
    fontVariations: <FontVariation>[FontVariation('wght', 700)],
    fontFeatures: <FontFeature>[FontFeature.tabularFigures()],
  );

  /// 24/32, 700. Screen titles.
  static const TextStyle heading1 = TextStyle(
    fontFamily: AdamaGoFonts.display,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 24,
    height: 32 / 24,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w700,
    fontVariations: <FontVariation>[FontVariation('wght', 700)],
  );

  /// 20/28, 600. Section titles, app bar titles.
  static const TextStyle heading2 = TextStyle(
    fontFamily: AdamaGoFonts.display,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 20,
    height: 28 / 20,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w600,
    fontVariations: <FontVariation>[FontVariation('wght', 600)],
  );

  /// 16/24, 600. Card and list-item titles, button labels.
  static const TextStyle title = TextStyle(
    fontFamily: AdamaGoFonts.display,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 16,
    height: 24 / 16,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w600,
    fontVariations: <FontVariation>[FontVariation('wght', 600)],
  );

  /// 16/24, 400. Body text.
  static const TextStyle body = TextStyle(
    fontFamily: AdamaGoFonts.body,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 16,
    height: 24 / 16,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w400,
    fontVariations: <FontVariation>[FontVariation('wght', 400)],
  );

  /// [body] with the Ethiopic line height (16/26) for Amharic.
  static const TextStyle bodyEthiopic = TextStyle(
    fontFamily: AdamaGoFonts.body,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 16,
    height: 26 / 16,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w400,
    fontVariations: <FontVariation>[FontVariation('wght', 400)],
  );

  /// 14/20, 400. Secondary body text.
  static const TextStyle bodySmall = TextStyle(
    fontFamily: AdamaGoFonts.body,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 14,
    height: 20 / 14,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w400,
    fontVariations: <FontVariation>[FontVariation('wght', 400)],
  );

  /// [bodySmall] with the Ethiopic line height (14/22) for Amharic.
  static const TextStyle bodySmallEthiopic = TextStyle(
    fontFamily: AdamaGoFonts.body,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 14,
    height: 22 / 14,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w400,
    fontVariations: <FontVariation>[FontVariation('wght', 400)],
  );

  /// 12/16, 500. Captions and labels. 12 px is the minimum size anywhere.
  static const TextStyle caption = TextStyle(
    fontFamily: AdamaGoFonts.body,
    fontFamilyFallback: AdamaGoFonts.fallback,
    fontSize: 12,
    height: 16 / 12,
    leadingDistribution: TextLeadingDistribution.even,
    fontWeight: FontWeight.w500,
    fontVariations: <FontVariation>[FontVariation('wght', 500)],
  );

  /// [style] in Plus Jakarta Sans with tabular figures, for prices and codes.
  static TextStyle tabular(TextStyle style) {
    return style.copyWith(
      fontFamily: AdamaGoFonts.display,
      fontFeatures: const <FontFeature>[FontFeature.tabularFigures()],
    );
  }

  /// [style] at [weight], moving the variable font's `wght` axis too.
  static TextStyle withWeight(TextStyle style, FontWeight weight) {
    return style.copyWith(
      fontWeight: weight,
      fontVariations: <FontVariation>[
        FontVariation('wght', weight.value.toDouble()),
      ],
    );
  }

  /// Material [TextTheme] built from the AdamaGo styles. With [ethiopic],
  /// body styles use the taller Ethiopic line heights (use it for Amharic).
  static TextTheme textTheme(AdamaGoColors colors, {bool ethiopic = false}) {
    return TextTheme(
      displayLarge: display,
      displayMedium: display,
      displaySmall: display,
      headlineLarge: heading1,
      headlineMedium: heading1,
      headlineSmall: heading2,
      titleLarge: heading2,
      titleMedium: title,
      titleSmall: title,
      bodyLarge: ethiopic ? bodyEthiopic : body,
      bodyMedium: ethiopic ? bodyEthiopic : body,
      bodySmall: ethiopic ? bodySmallEthiopic : bodySmall,
      labelLarge: title,
      labelMedium: caption,
      labelSmall: caption,
    ).apply(bodyColor: colors.text, displayColor: colors.text);
  }
}

/// Spacing scale (4 px grid). Use only these values.
abstract final class AdamaGoSpace {
  static const double s4 = 4;
  static const double s8 = 8;
  static const double s12 = 12;
  static const double s16 = 16;
  static const double s20 = 20;
  static const double s24 = 24;
  static const double s32 = 32;
  static const double s40 = 40;
  static const double s48 = 48;
}

/// Corner radii.
abstract final class AdamaGoRadius {
  static const double input = 8;
  static const double button = 12;
  static const double card = 12;
  static const double sheet = 16;
  static const double chip = 999;

  static const BorderRadius inputAll = BorderRadius.all(Radius.circular(input));
  static const BorderRadius buttonAll = BorderRadius.all(
    Radius.circular(button),
  );
  static const BorderRadius cardAll = BorderRadius.all(Radius.circular(card));
  static const BorderRadius sheetAll = BorderRadius.all(Radius.circular(sheet));
  static const BorderRadius chipAll = BorderRadius.all(Radius.circular(chip));

  /// Bottom sheets and modals: rounded top corners only.
  static const BorderRadius sheetTop = BorderRadius.vertical(
    top: Radius.circular(sheet),
  );
}

/// Shadows. Light theme only; in dark mode use a lighter surface instead.
abstract final class AdamaGoShadow {
  /// Cards on the gray canvas.
  static const List<BoxShadow> card = <BoxShadow>[
    BoxShadow(
      color: Color(0x140F172A),
      offset: Offset(0, 2),
      blurRadius: 8,
      spreadRadius: 0,
    ),
  ];
  /// Floating elements (cart bar, bottom sheets).
  static const List<BoxShadow> float = <BoxShadow>[
    BoxShadow(
      color: Color(0x1F0F172A),
      offset: Offset(0, 4),
      blurRadius: 16,
      spreadRadius: 0,
    ),
  ];
}

/// Material 3 [ThemeData] for AdamaGo.
///
/// ```dart
/// MaterialApp(
///   theme: AdamaGoTheme.light(ethiopic: locale.languageCode == 'am'),
///   darkTheme: AdamaGoTheme.dark(ethiopic: locale.languageCode == 'am'),
/// )
/// ```
abstract final class AdamaGoTheme {
  /// Chip label color: on-primary-soft while selected.
  static WidgetStateColor chipLabel(AdamaGoColors c) =>
      WidgetStateColor.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? c.onPrimarySoft
            : c.text,
      );

  static ThemeData light({bool ethiopic = false}) =>
      _build(AdamaGoColors.light, Brightness.light, ethiopic: ethiopic);

  static ThemeData dark({bool ethiopic = false}) =>
      _build(AdamaGoColors.dark, Brightness.dark, ethiopic: ethiopic);

  static ThemeData _build(
    AdamaGoColors c,
    Brightness brightness, {
    required bool ethiopic,
  }) {
    final ColorScheme scheme = ColorScheme(
      brightness: brightness,
      primary: c.action,
      onPrimary: c.onAction,
      primaryContainer: c.primarySoft,
      onPrimaryContainer: c.onPrimarySoft,
      secondary: c.action,
      onSecondary: c.onAction,
      secondaryContainer: c.surface2,
      onSecondaryContainer: c.text,
      tertiary: c.accent,
      onTertiary: c.onAccent,
      error: c.error,
      onError: c.onAction,
      surface: c.surface,
      onSurface: c.text,
      onSurfaceVariant: c.textSecondary,
      surfaceContainerLowest: c.surface,
      surfaceContainerLow: c.surface,
      surfaceContainer: c.surface,
      surfaceContainerHigh: c.surface2,
      surfaceContainerHighest: c.surface2,
      surfaceTint: Colors.transparent,
      outline: c.border,
      outlineVariant: c.border,
      inverseSurface: c.text,
      onInverseSurface: c.surface,
      inversePrimary: c.primarySoft,
      shadow: AdamaGoShadow.float.first.color,
      scrim: const Color(0x99000000),
    );
    final TextTheme text = AdamaGoText.textTheme(c, ethiopic: ethiopic);
    const TextStyle label = AdamaGoText.title;
    const Size minButton = Size(64, 48);
    const RoundedRectangleBorder buttonShape = RoundedRectangleBorder(
      borderRadius: AdamaGoRadius.buttonAll,
    );
    final OutlineInputBorder inputBorder = OutlineInputBorder(
      borderRadius: AdamaGoRadius.inputAll,
      borderSide: BorderSide(color: c.border),
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      extensions: <ThemeExtension<dynamic>>[c],
      scaffoldBackgroundColor: c.bg,
      canvasColor: c.bg,
      dividerColor: c.border,
      fontFamily: AdamaGoFonts.body,
      fontFamilyFallback: AdamaGoFonts.fallback,
      textTheme: text,
      appBarTheme: AppBarTheme(
        backgroundColor: c.bg,
        foregroundColor: c.text,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        titleTextStyle: text.titleLarge,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll<Size>(minButton),
          shape: const WidgetStatePropertyAll<OutlinedBorder>(buttonShape),
          textStyle: const WidgetStatePropertyAll<TextStyle>(label),
          foregroundColor: WidgetStatePropertyAll<Color>(c.onAction),
          backgroundColor: WidgetStateProperty.resolveWith<Color>((states) {
            if (states.contains(WidgetState.disabled)) {
              return c.action.withValues(alpha: 0.4);
            }
            if (states.contains(WidgetState.pressed)) {
              return c.actionPressed;
            }
            return c.action;
          }),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: minButton,
          shape: buttonShape,
          textStyle: label,
          foregroundColor: c.action,
          side: BorderSide(color: c.action),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: minButton,
          shape: buttonShape,
          textStyle: label,
          foregroundColor: c.action,
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: c.surface,
        hintStyle: AdamaGoText.body.copyWith(color: c.textSecondary),
        border: inputBorder,
        enabledBorder: inputBorder,
        focusedBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: c.action, width: 2),
        ),
        errorBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: c.error),
        ),
        focusedErrorBorder: inputBorder.copyWith(
          borderSide: BorderSide(color: c.error, width: 2),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: c.surface,
        selectedColor: c.primarySoft,
        checkmarkColor: c.onPrimarySoft,
        labelStyle: AdamaGoText.bodySmall.copyWith(color: chipLabel(c)),
        side: BorderSide(color: c.border),
        shape: const StadiumBorder(),
      ),
      cardTheme: CardThemeData(
        color: c.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: AdamaGoRadius.cardAll,
          side: BorderSide(color: c.border),
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(
          borderRadius: AdamaGoRadius.sheetTop,
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        shape: const RoundedRectangleBorder(
          borderRadius: AdamaGoRadius.sheetAll,
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: c.surface,
        surfaceTintColor: Colors.transparent,
        // No indicator pill: the emerald icon and label are enough.
        indicatorColor: Colors.transparent,
        iconTheme: WidgetStateProperty.resolveWith<IconThemeData>((states) {
          return IconThemeData(
            color: states.contains(WidgetState.selected)
                ? c.primary
                : c.textSecondary,
          );
        }),
        labelTextStyle: WidgetStateProperty.resolveWith<TextStyle>((states) {
          return AdamaGoText.caption.copyWith(
            // Not primary: it is too light for text this small.
            color: states.contains(WidgetState.selected)
                ? c.action
                : c.textSecondary,
          );
        }),
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: c.surface,
        indicatorColor: Colors.transparent,
        selectedIconTheme: IconThemeData(color: c.primary),
        unselectedIconTheme: IconThemeData(color: c.textSecondary),
        selectedLabelTextStyle: AdamaGoText.caption.copyWith(color: c.action),
        unselectedLabelTextStyle: AdamaGoText.caption.copyWith(
          color: c.textSecondary,
        ),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: c.primary),
      badgeTheme: BadgeThemeData(
        backgroundColor: c.text,
        textColor: c.surface,
      ),
    );
  }
}
