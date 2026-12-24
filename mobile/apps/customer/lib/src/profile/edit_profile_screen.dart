import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

/// Edit the name, saved with `PATCH /me`. The phone is the sign-in identity
/// and only shown.
class EditProfileScreen extends ConsumerWidget {
  const EditProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(sessionProvider);
    if (session is! SignedIn) {
      return const Scaffold(body: AgLoadingState());
    }
    return _EditForm(user: session.user);
  }
}

class _EditForm extends ConsumerStatefulWidget {
  const _EditForm({required this.user});

  final AuthUser user;

  @override
  ConsumerState<_EditForm> createState() => _EditFormState();
}

class _EditFormState extends ConsumerState<_EditForm> {
  /// Same limit as the API (`FullName`).
  static const _maxLength = 200;

  late final _name = TextEditingController(text: widget.user.fullName ?? '');
  bool _busy = false;
  bool _empty = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_busy) {
      return;
    }
    final l = context.l10n;
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _empty = true);
      return;
    }
    FocusScope.of(context).unfocus();
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      await ref.read(authApiProvider).setFullName(name);
      await ref.read(sessionProvider.notifier).refreshUser();
      messenger.showSnackBar(SnackBar(content: Text(l.profileNameSaved)));
      if (mounted && context.canPop()) {
        context.pop();
      }
    } on AppFailure catch (f) {
      messenger.showSnackBar(SnackBar(content: Text(f.message(l))));
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final phone = widget.user.phone;
    return Scaffold(
      appBar: AppBar(title: Text(l.profileEdit)),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            AgTextField(
              controller: _name,
              label: l.profileName,
              enabled: !_busy,
              error: _empty ? l.profileNameRequired : null,
              autofillHints: const [AutofillHints.name],
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => unawaited(_save()),
              onChanged: (_) {
                if (_empty) {
                  setState(() => _empty = false);
                }
              },
              maxLength: _maxLength,
            ),
            if (phone != null) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(AgIcons.phone),
                title: Text(l.profilePhone),
                subtitle: Text(
                  phone,
                  style: AdamaGoText.tabular(
                    Theme.of(context).textTheme.bodyMedium!,
                  ),
                ),
              ),
            ],
            const SizedBox(height: AdamaGoSpace.s24),
            AgButton(
              label: l.commonSave,
              expand: true,
              loading: _busy,
              onPressed: () => unawaited(_save()),
            ),
          ],
        ),
      ),
    );
  }
}
