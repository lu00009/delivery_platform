import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../alarm/order_alarm.dart';
import '../earnings/earnings_screen.dart';
import '../providers.dart';
import '../store/store_providers.dart';

/// Device settings for the store: keep the screen on (counter tablets),
/// full-screen alerts, language, appearance, the web portal and sign out.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  Future<void> _signOut(BuildContext context, WidgetRef ref) async {
    final l = context.l10n;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l.profileSignOutTitle),
        content: Text(l.storeSignOutBody),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l.commonCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(l.commonSignOut),
          ),
        ],
      ),
    );
    if (confirmed ?? false) {
      await ref.read(sessionProvider.notifier).signOut();
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final store = ref.watch(currentStoreProvider);
    final alarm = ref.watch(orderAlarmPlayerProvider);
    final hasPortal = ref.watch(appConfigProvider).webPortalUrl.isNotEmpty;
    final chosen = ref.watch(selectedStoreIdProvider) != null;
    return Scaffold(
      appBar: AppBar(title: Text(l.storeNavSettings)),
      body: ListView(
        children: [
          if (store != null)
            ListTile(
              leading: const Icon(AgIcons.storefront),
              title: Text(store.name, style: AdamaGoText.title),
              trailing: chosen
                  ? TextButton(
                      onPressed: () => unawaited(
                        ref.read(storeGateProvider.notifier).forgetChoice(),
                      ),
                      child: Text(l.storeSwitch),
                    )
                  : null,
            ),
          if (store != null && store.isOwner)
            ListTile(
              leading: const Icon(AgIcons.wallet),
              title: Text(l.payoutsTitle),
              subtitle: Text(l.payoutsOpen),
              trailing: const Icon(AgIcons.caretRight),
              onTap: () => unawaited(context.push<void>(earningsPath)),
            ),
          SwitchListTile(
            secondary: const Icon(AgIcons.deviceMobile),
            title: Text(l.storeKeepAwake),
            subtitle: Text(l.storeKeepAwakeHint),
            value: ref.watch(keepAwakeProvider),
            onChanged: (on) =>
                unawaited(ref.read(keepAwakeProvider.notifier).set(on: on)),
          ),
          if (alarm != null)
            ListTile(
              leading: const Icon(AgIcons.bell),
              title: Text(l.storeAlarmChannelName),
              subtitle: Text(l.storeFullScreenOff),
              trailing: TextButton(
                onPressed: () => unawaited(alarm.requestFullScreen()),
                child: Text(l.storeAllow),
              ),
            ),
          if (hasPortal)
            ListTile(
              leading: const Icon(AgIcons.squaresFour),
              title: Text(l.storeWebPortal),
              subtitle: Text(l.storeWebPortalHint),
              trailing: const Icon(AgIcons.caretRight),
              onTap: () => openWebPortal(context, ref),
            ),
          const Divider(),
          Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Heading(l.settingsLanguage),
                const LanguageSwitcher(),
                const SizedBox(height: AdamaGoSpace.s16),
                _Heading(l.settingsTheme),
                const ThemeModeSwitcher(),
              ],
            ),
          ),
          const Divider(),
          ListTile(
            leading: const Icon(AgIcons.signOut),
            title: Text(l.commonSignOut),
            onTap: () => _signOut(context, ref),
          ),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Semantics(
    header: true,
    child: Text(text, style: Theme.of(context).textTheme.titleMedium),
  );
}
