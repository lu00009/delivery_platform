// GENERATED FILE. DO NOT EDIT.
// Source: design/tokens/adamago.json
// Regenerate: python3 design/tokens/scripts/build_tokens.py (or: make tokens)
// AdamaGo tokens 1.0.0.

import 'package:flutter/material.dart';

/// AdamaGo color tokens for one theme. Registered as a [ThemeExtension] by
/// [AdamaGoTheme]; read with `AdamaGoColors.of(context)`.
@immutable
class AdamaGoColors extends ThemeExtension<AdamaGoColors> {
  const AdamaGoColors({
    required this.brand,
    required this.action,
    required this.onAction,
    required this.brandPressed,
    required this.brandSoft,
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
    required this.iconBg,
    required this.iconSelectedRing,
  });

  /// Icons, active tab icon, cart badge, progress, map route, illustrations; as text only at 24 px and larger.
  final Color brand;

  /// Primary button fill.
  final Color action;

  /// Label and icon on an action fill.
  final Color onAction;

  /// Pressed state; orange text and links at any size.
  final Color brandPressed;

  /// Selected chips. Background only.
  final Color brandSoft;

  /// App and page background.
  final Color bg;

  /// Cards, sheets, inputs.
  final Color surface;

  /// Grouped sections, raised sections, skeletons.
  final Color surface2;

  /// Dividers and input outlines. Decorative only, never the only sign of focus or state.
  final Color border;

  /// Headings and body text.
  final Color text;

  /// Captions, meta, placeholders, inactive tab labels.
  final Color textSecondary;

  /// Delivered, paid, open now. Always with an icon and text.
  final Color success;

  /// Pending, closing soon, price changed. Always with an icon and text.
  final Color warning;

  /// Failed, rejected, validation errors, destructive button fill. Always with an icon and text.
  final Color error;

  /// Neutral notices. Always with an icon and text.
  final Color info;

  /// Item icons: the strokes that carry the shape.
  final Color iconLine;

  /// Item icons: decorative fill only, never the only thing that shows the shape.
  final Color iconAccent;

  /// Item icons: the circle or tile behind the icon.
  final Color iconBg;

  /// Item icons: 2 px ring around a selected icon, with a bold label.
  final Color iconSelectedRing;

  static const AdamaGoColors light = AdamaGoColors(
    brand: Color(0xFFE85D04),
    action: Color(0xFFC44D00),
    onAction: Color(0xFFFFFFFF),
    brandPressed: Color(0xFFB34700),
    brandSoft: Color(0xFFFFE0C2),
    bg: Color(0xFFFFF8F1),
    surface: Color(0xFFFFFFFF),
    surface2: Color(0xFFF6ECE2),
    border: Color(0xFFE5D4C5),
    text: Color(0xFF26150F),
    textSecondary: Color(0xFF705F55),
    success: Color(0xFF237A45),
    warning: Color(0xFFA15C07),
    error: Color(0xFFB42318),
    info: Color(0xFF2563A6),
    iconLine: Color(0xFF26150F),
    iconAccent: Color(0xFFE85D04),
    iconBg: Color(0xFFFFE0C2),
    iconSelectedRing: Color(0xFFC44D00),
  );

  static const AdamaGoColors dark = AdamaGoColors(
    brand: Color(0xFFF57C2C),
    action: Color(0xFFF57C2C),
    onAction: Color(0xFF0F0F0F),
    brandPressed: Color(0xFFE85D04),
    brandSoft: Color(0xFF29211D),
    bg: Color(0xFF0F0F0F),
    surface: Color(0xFF1A1A1A),
    surface2: Color(0xFF29211D),
    border: Color(0xFF40342E),
    text: Color(0xFFF8FAFC),
    textSecondary: Color(0xFFB9AAA1),
    success: Color(0xFF6CC572),
    warning: Color(0xFFF0B357),
    error: Color(0xFFF2766B),
    info: Color(0xFF7DB2F5),
    iconLine: Color(0xFFF8FAFC),
    iconAccent: Color(0xFFF57C2C),
    iconBg: Color(0xFF29211D),
    iconSelectedRing: Color(0xFFF57C2C),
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
    Color? brand,
    Color? action,
    Color? onAction,
    Color? brandPressed,
    Color? brandSoft,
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
    Color? iconBg,
    Color? iconSelectedRing,
  }) {
    return AdamaGoColors(
      brand: brand ?? this.brand,
      action: action ?? this.action,
      onAction: onAction ?? this.onAction,
      brandPressed: brandPressed ?? this.brandPressed,
      brandSoft: brandSoft ?? this.brandSoft,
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
      iconBg: iconBg ?? this.iconBg,
      iconSelectedRing: iconSelectedRing ?? this.iconSelectedRing,
    );
  }

  @override
  AdamaGoColors lerp(ThemeExtension<AdamaGoColors>? other, double t) {
    if (other is! AdamaGoColors) {
      return this;
    }
    return AdamaGoColors(
      brand: Color.lerp(brand, other.brand, t)!,
      action: Color.lerp(action, other.action, t)!,
      onAction: Color.lerp(onAction, other.onAction, t)!,
      brandPressed: Color.lerp(brandPressed, other.brandPressed, t)!,
      brandSoft: Color.lerp(brandSoft, other.brandSoft, t)!,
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
      iconBg: Color.lerp(iconBg, other.iconBg, t)!,
      iconSelectedRing: Color.lerp(iconSelectedRing, other.iconSelectedRing, t)!,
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
  /// The only shadow level: floating elements (cart bar, bottom sheets).
  static const List<BoxShadow> float = <BoxShadow>[
    BoxShadow(
      color: Color(0x1F26150F),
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
  static ThemeData light({bool ethiopic = false}) =>
      _build(AdamaGoColors.light, Brightness.light, ethiopic: ethiopic);

  static ThemeData dark({bool ethiopic = false}) =>
      _build(AdamaGoColors.dark, Brightness.dark, ethiopic: ethiopic);

  static ThemeData _build(
    AdamaGoColors c,
    Brightness brightness, {
    required bool ethiopic,
  }) {
    final bool isLight = brightness == Brightness.light;
    final ColorScheme scheme = ColorScheme(
      brightness: brightness,
      primary: c.action,
      onPrimary: c.onAction,
      primaryContainer: c.brandSoft,
      onPrimaryContainer: c.text,
      secondary: c.brandPressed,
      onSecondary: c.onAction,
      secondaryContainer: c.surface2,
      onSecondaryContainer: c.text,
      tertiary: c.info,
      onTertiary: c.onAction,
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
      inversePrimary: c.brandSoft,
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
              return c.brandPressed;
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
          foregroundColor: c.brandPressed,
          side: BorderSide(color: c.brandPressed),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: minButton,
          shape: buttonShape,
          textStyle: label,
          foregroundColor: c.brandPressed,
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
        selectedColor: c.brandSoft,
        checkmarkColor: c.text,
        labelStyle: AdamaGoText.bodySmall.copyWith(color: c.text),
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
        // No indicator pill: brand on brand-soft is below 3:1 in light.
        indicatorColor: Colors.transparent,
        iconTheme: WidgetStateProperty.resolveWith<IconThemeData>((states) {
          return IconThemeData(
            color: states.contains(WidgetState.selected)
                ? c.brand
                : c.textSecondary,
          );
        }),
        labelTextStyle: WidgetStateProperty.resolveWith<TextStyle>((states) {
          return AdamaGoText.caption.copyWith(
            color: states.contains(WidgetState.selected)
                ? c.text
                : c.textSecondary,
          );
        }),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: c.brand),
      badgeTheme: BadgeThemeData(
        backgroundColor: c.brand,
        // White on brand is 3.5:1 in light; espresso text passes (5.0:1).
        textColor: isLight ? c.text : c.onAction,
      ),
    );
  }
}
