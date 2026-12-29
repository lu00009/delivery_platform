import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../config/app_config.dart';
import '../../errors/app_failure.dart';
import '../../errors/failure_messages.dart';
import '../../l10n/localization.dart';
import '../../providers.dart';
import '../../theme/adamago_item_icons.dart';
import '../../theme/adamago_tokens.dart';
import '../../ui/banners.dart';
import '../../ui/buttons.dart';
import '../../ui/chips_and_pills.dart';
import '../../ui/icons.dart';
import '../../ui/inputs.dart';
import '../phone.dart';
import '../session.dart';
import '../token_store.dart';
import 'otp_code_screen.dart';

enum PhoneFlow {
  /// Sign in or sign up with a phone OTP (`/auth/otp/*`), or with Google.
  signIn,

  /// Add a phone to the signed-in account (`/me/phone/otp/*`): Google
  /// sign-ups, or after the API answered `PHONE_REQUIRED`.
  addPhone,
}

/// Phone entry (Design Brief C03–C04). Shared by the three apps.
class PhoneEntryScreen extends ConsumerStatefulWidget {
  const PhoneEntryScreen({super.key, required this.flow});

  final PhoneFlow flow;

  @override
  ConsumerState<PhoneEntryScreen> createState() => _PhoneEntryScreenState();
}

class _PhoneEntryScreenState extends ConsumerState<PhoneEntryScreen> {
  final _phone = TextEditingController();
  String? _error;
  AppFailure? _bannerFailure;
  bool _sending = false;
  bool _googleBusy = false;

  @override
  void dispose() {
    _phone.dispose();
    super.dispose();
  }

  Future<void> _sendCode() async {
    final l = context.l10n;
    final invalid = validatePhone(_phone.text);
    if (invalid != null) {
      setState(
        () => _error = invalid == PhoneError.empty
            ? l.authPhoneRequired
            : l.errorInvalidPhone,
      );
      return;
    }
    final e164 = EthiopianPhone.normalize(_phone.text)!;
    setState(() {
      _error = null;
      _bannerFailure = null;
      _sending = true;
    });
    try {
      final api = ref.read(authApiProvider);
      final result = widget.flow == PhoneFlow.signIn
          ? await api.requestLoginOtp(e164)
          : await api.requestAddPhoneOtp(e164);
      if (!mounted) {
        return;
      }
      final base = widget.flow == PhoneFlow.signIn ? '/sign-in' : '/add-phone';
      await context.push(
        '$base/code',
        extra: OtpArgs(
          phoneE164: e164,
          flow: widget.flow,
          resendAfter: result.resendAfter,
          testCode: result.testCode,
        ),
      );
    } on AppFailure catch (f) {
      if (mounted) {
        setState(() => _error = f.message(l));
      }
    } finally {
      if (mounted) {
        setState(() => _sending = false);
      }
    }
  }

  Future<void> _google() async {
    setState(() {
      _googleBusy = true;
      _bannerFailure = null;
    });
    try {
      final idToken = await ref.read(googleAuthProvider).signIn();
      if (idToken == null) {
        return; // dialog closed: not an error
      }
      final result = await ref
          .read(authApiProvider)
          .googleSignIn(
            idToken: idToken,
            roleHint: ref.read(appConfigProvider).roleHint,
            deviceId: await installationId(ref.read(secureStorageProvider)),
          );
      // The router sends a user without a phone to /add-phone.
      await ref.read(sessionProvider.notifier).completeSignIn(result);
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _bannerFailure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _googleBusy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final signIn = widget.flow == PhoneFlow.signIn;
    final customer =
        signIn && ref.watch(appConfigProvider).roleHint == RoleHint.customer;
    final session = ref.watch(sessionProvider);
    final expired = session is SignedOut ? session.reason : null;
    final banner = _bannerFailure ?? expired;
    final googleEnabled =
        signIn && ref.watch(appConfigProvider).googleSignInEnabled;

    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: !signIn,
        actions: [
          if (!signIn)
            TextButton(
              onPressed: () => context.go('/'),
              child: Text(l.commonLater),
            ),
        ],
      ),
      body: ConnectivityBanner(
        child: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              if (customer) ...[
                const _ItemRow(),
                const SizedBox(height: AdamaGoSpace.s24),
              ] else if (signIn) ...[
                const _AppHeader(),
                const SizedBox(height: AdamaGoSpace.s32),
              ],
              Text(
                signIn ? l.authSignInTitle : l.authAddPhoneTitle,
                style: text.headlineMedium,
              ),
              const SizedBox(height: AdamaGoSpace.s8),
              Text(
                signIn ? l.authSignInSubtitle : l.authAddPhoneBody,
                style: text.bodyMedium!.copyWith(color: c.textSecondary),
              ),
              if (banner != null) ...[
                const SizedBox(height: AdamaGoSpace.s16),
                AgBanner(
                  message: banner.message(l),
                  tone: banner is SessionExpiredFailure
                      ? StatusTone.info
                      : StatusTone.error,
                ),
              ],
              const SizedBox(height: AdamaGoSpace.s24),
              AutofillGroup(
                child: AgPhoneField(
                  controller: _phone,
                  error: _error,
                  autofocus: true,
                  onSubmitted: (_) => _sendCode(),
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s24),
              AgButton(
                label: l.authSendCode,
                onPressed: _sendCode,
                loading: _sending,
                expand: true,
              ),
              if (googleEnabled) ...[
                const SizedBox(height: AdamaGoSpace.s16),
                Row(
                  children: [
                    const Expanded(child: Divider()),
                    Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AdamaGoSpace.s12,
                      ),
                      child: Text(
                        l.commonOr,
                        style: text.bodySmall!.copyWith(color: c.textSecondary),
                      ),
                    ),
                    const Expanded(child: Divider()),
                  ],
                ),
                const SizedBox(height: AdamaGoSpace.s16),
                AgButton(
                  label: l.authContinueWithGoogle,
                  icon: AgIcons.googleLogo,
                  onPressed: _google,
                  loading: _googleBusy,
                  variant: AgButtonVariant.secondary,
                  expand: true,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Which app this is, above the sign-in form of the courier and merchant apps:
/// both look the same below it.
class _AppHeader extends ConsumerWidget {
  const _AppHeader();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = AdamaGoColors.of(context);
    final config = ref.watch(appConfigProvider);
    return Row(
      children: [
        Container(
          width: 56,
          height: 56,
          decoration: BoxDecoration(
            color: c.action,
            borderRadius: AdamaGoRadius.cardAll,
          ),
          child: Icon(
            config.roleHint == RoleHint.courier
                ? AgIcons.motorcycle
                : AgIcons.storefront,
            size: 32,
            color: c.onAction,
          ),
        ),
        const SizedBox(width: AdamaGoSpace.s12),
        Expanded(
          child: Text(
            config.appName,
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ),
      ],
    );
  }
}

/// What the customer app delivers, above its sign-in form.
class _ItemRow extends StatelessWidget {
  const _ItemRow();

  @override
  Widget build(BuildContext context) => const Row(
    mainAxisAlignment: MainAxisAlignment.center,
    children: [
      ItemIcon(ItemIconKey.injeraCombo, size: 72),
      SizedBox(width: AdamaGoSpace.s12),
      ItemIcon(ItemIconKey.groceryDefault, size: 96),
      SizedBox(width: AdamaGoSpace.s12),
      ItemIcon(ItemIconKey.boxMedium, size: 72),
    ],
  );
}
