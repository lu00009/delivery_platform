import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import '../models/enums.dart';
import 'gen/core_localizations.dart';

/// Locales the apps support, in the language picker's order.
const List<Locale> supportedLocales = [
  Locale('en'),
  Locale('am'),
  Locale('om'),
];

Locale localeOf(AppLanguage language) => Locale(language.name);

/// Delegates for `MaterialApp.localizationsDelegates`.
///
/// Flutter ships Material/Cupertino strings for English and Amharic but not
/// for Afaan Oromo, so `om` uses the English framework strings (date picker,
/// "Back" tooltips). Every app string comes from [CoreLocalizations].
const List<LocalizationsDelegate<Object>> localizationsDelegates = [
  CoreLocalizations.delegate,
  GlobalMaterialLocalizations.delegate,
  GlobalCupertinoLocalizations.delegate,
  GlobalWidgetsLocalizations.delegate,
  _OromoFallback<MaterialLocalizations>(GlobalMaterialLocalizations.delegate),
  _OromoFallback<CupertinoLocalizations>(GlobalCupertinoLocalizations.delegate),
  _OromoFallback<WidgetsLocalizations>(GlobalWidgetsLocalizations.delegate),
];

class _OromoFallback<T> extends LocalizationsDelegate<T> {
  const _OromoFallback(this._english);

  final LocalizationsDelegate<T> _english;

  @override
  bool isSupported(Locale locale) => locale.languageCode == 'om';

  @override
  Future<T> load(Locale locale) => _english.load(const Locale('en'));

  @override
  bool shouldReload(covariant LocalizationsDelegate<T> old) => false;
}

/// `context.l10n.authSignInTitle`.
extension CoreL10nContext on BuildContext {
  CoreLocalizations get l10n => CoreLocalizations.of(this);
}
