import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../errors/app_failure.dart';
import '../errors/failure_messages.dart';
import '../l10n/localization.dart';
import '../theme/adamago_item_icons.dart';
import '../theme/adamago_tokens.dart';
import 'buttons.dart';
import 'icons.dart';

/// Shared layout of the empty, error and offline states: icon, title, one
/// line, one action.
class _StateLayout extends StatelessWidget {
  const _StateLayout({
    required this.icon,
    required this.title,
    this.body,
    this.actionLabel,
    this.onAction,
    this.footnote,
    this.itemIcon,
  });

  final IconData icon;
  final ItemIconKey? itemIcon;
  final String title;
  final String? body;
  final String? actionLabel;
  final VoidCallback? onAction;
  final String? footnote;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final b = body;
    final label = actionLabel;
    final note = footnote;
    final item = itemIcon;
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(AdamaGoSpace.s24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (item != null)
              ItemIcon(item, size: 128)
            else
              Container(
                width: 96,
                height: 96,
                decoration: BoxDecoration(
                  color: c.brandSoft,
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, size: 44, color: c.iconLine),
              ),
            const SizedBox(height: AdamaGoSpace.s24),
            Text(title, style: text.titleLarge, textAlign: TextAlign.center),
            if (b != null) ...[
              const SizedBox(height: AdamaGoSpace.s8),
              Text(
                b,
                style: text.bodyMedium!.copyWith(color: c.textSecondary),
                textAlign: TextAlign.center,
              ),
            ],
            if (label != null) ...[
              const SizedBox(height: AdamaGoSpace.s24),
              AgButton(label: label, onPressed: onAction),
            ],
            if (note != null) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              SelectableText(
                note,
                style: AdamaGoText.tabular(text.bodySmall!)
                    .copyWith(color: c.textSecondary),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Centered spinner for a first load with nothing to show yet. Prefer
/// skeletons for lists and cards.
class AgLoadingState extends StatelessWidget {
  const AgLoadingState({super.key});

  @override
  Widget build(BuildContext context) => Center(
    child: Semantics(
      label: context.l10n.commonLoading,
      child: const CircularProgressIndicator(),
    ),
  );
}

/// "Nothing here yet", with an optional action.
class AgEmptyState extends StatelessWidget {
  const AgEmptyState({
    super.key,
    this.title,
    this.message,
    this.icon = AgIcons.package,
    this.itemIcon,
    this.actionLabel,
    this.onAction,
  });

  final String? title;
  final String? message;
  final IconData icon;

  /// Drawn large instead of [icon].
  final ItemIconKey? itemIcon;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => _StateLayout(
    icon: icon,
    itemIcon: itemIcon,
    title: title ?? context.l10n.stateEmptyTitle,
    body: message,
    actionLabel: actionLabel,
    onAction: onAction,
  );
}

/// A load failed: the localized message for [failure] and Retry. Offline
/// failures show [AgOfflineState] instead. Never technical text; the request
/// reference is shown small, for support.
class AgErrorState extends StatelessWidget {
  const AgErrorState({super.key, required this.failure, this.onRetry});

  final AppFailure failure;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    if (failure is NoConnectionFailure) {
      return AgOfflineState(onRetry: onRetry);
    }
    return _StateLayout(
      icon: AgIcons.warningCircle,
      title: l.stateErrorTitle,
      body: failure.message(l),
      actionLabel: onRetry == null ? null : l.commonRetry,
      onAction: onRetry,
      footnote: failure.reference(l),
    );
  }
}

/// Offline and nothing saved to show.
class AgOfflineState extends StatelessWidget {
  const AgOfflineState({super.key, this.onRetry});

  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return _StateLayout(
      icon: AgIcons.wifiSlash,
      title: l.stateOfflineTitle,
      body: l.stateOfflineBody,
      actionLabel: onRetry == null ? null : l.commonRetry,
      onAction: onRetry,
    );
  }
}

/// Renders an [AsyncValue] with the standard states: loading (skeleton or
/// spinner), error ([AgErrorState] / [AgOfflineState]), empty, data. While
/// refreshing, the last data stays visible.
class AsyncValueView<T> extends StatelessWidget {
  const AsyncValueView({
    super.key,
    required this.value,
    required this.data,
    this.isEmpty,
    this.empty,
    this.loading,
    this.onRetry,
  });

  final AsyncValue<T> value;
  final Widget Function(T data) data;
  final bool Function(T data)? isEmpty;
  final Widget? empty;
  final Widget? loading;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final v = value;
    if (v.hasValue) {
      final d = v.requireValue;
      if (isEmpty?.call(d) ?? false) {
        return empty ?? const AgEmptyState();
      }
      return data(d);
    }
    if (v.hasError) {
      return AgErrorState(failure: AppFailure.from(v.error!), onRetry: onRetry);
    }
    return loading ?? const AgLoadingState();
  }
}
