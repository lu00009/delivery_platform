import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../errors/app_failure.dart';
import '../../errors/failure_messages.dart';
import '../../l10n/localization.dart';
import '../../providers.dart';
import '../../theme/adamago_tokens.dart';
import '../../ui/banners.dart';
import '../../ui/buttons.dart';
import '../../ui/inputs.dart';
import '../phone.dart';
import '../session.dart';
import '../token_store.dart';
import 'phone_entry_screen.dart';

/// Arguments of the code screen (passed as go_router `extra`).
@immutable
class OtpArgs {
  const OtpArgs({
    required this.phoneE164,
    required this.flow,
    required this.resendAfter,
    this.testCode,
  });

  final String phoneE164;
  final PhoneFlow flow;

  /// Seconds before "Resend code" is enabled (`resend_after`).
  final int resendAfter;

  /// The code, shown on screen, when a testing server sends it (`test_code`).
  final String? testCode;
}

/// 6-digit code entry with a resend countdown (Design Brief C04b).
class OtpCodeScreen extends ConsumerStatefulWidget {
  const OtpCodeScreen({super.key, required this.args});

  final OtpArgs args;

  @override
  ConsumerState<OtpCodeScreen> createState() => _OtpCodeScreenState();
}

class _OtpCodeScreenState extends ConsumerState<OtpCodeScreen> {
  static const _length = 6;
  final _code = TextEditingController();
  Timer? _timer;
  late int _secondsLeft = widget.args.resendAfter;
  late String? _testCode = widget.args.testCode;
  String? _error;
  bool _verifying = false;
  bool _resending = false;

  @override
  void initState() {
    super.initState();
    _startCountdown(widget.args.resendAfter);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    super.dispose();
  }

  void _startCountdown(int seconds) {
    _timer?.cancel();
    setState(() => _secondsLeft = seconds);
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (_secondsLeft <= 1) {
        t.cancel();
      }
      setState(() => _secondsLeft = (_secondsLeft - 1).clamp(0, seconds));
    });
  }

  Future<void> _verify() async {
    // Filling in the last digit and the "Use code" button can both start it.
    if (_verifying) {
      return;
    }
    final l = context.l10n;
    final code = _code.text;
    if (code.length != _length) {
      setState(() => _error = l.authCodeIncomplete);
      return;
    }
    setState(() {
      _error = null;
      _verifying = true;
    });
    final api = ref.read(authApiProvider);
    final session = ref.read(sessionProvider.notifier);
    try {
      if (widget.args.flow == PhoneFlow.signIn) {
        final result = await api.verifyLoginOtp(
          phoneE164: widget.args.phoneE164,
          code: code,
          roleHint: ref.read(appConfigProvider).roleHint,
          deviceId: await installationId(ref.read(secureStorageProvider)),
        );
        await session.completeSignIn(result); // the router moves on
      } else {
        final user = await api.verifyAddPhoneOtp(
          phoneE164: widget.args.phoneE164,
          code: code,
        );
        await session.updateUser(user);
        if (mounted) {
          context.go('/');
        }
      }
    } on AppFailure catch (f) {
      if (mounted) {
        _code.clear();
        setState(() => _error = f.message(l));
      }
    } finally {
      if (mounted) {
        setState(() => _verifying = false);
      }
    }
  }

  Future<void> _resend() async {
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    setState(() {
      _resending = true;
      _error = null;
    });
    try {
      final api = ref.read(authApiProvider);
      final result = widget.args.flow == PhoneFlow.signIn
          ? await api.requestLoginOtp(widget.args.phoneE164)
          : await api.requestAddPhoneOtp(widget.args.phoneE164);
      _code.clear();
      setState(() => _testCode = result.testCode);
      _startCountdown(result.resendAfter);
      messenger.showSnackBar(SnackBar(content: Text(l.authCodeResent)));
    } on AppFailure catch (f) {
      if (mounted) {
        setState(() => _error = f.message(l));
        final wait = f is ServerFailure ? f.retryAfterSeconds : null;
        if (wait != null) {
          _startCountdown(wait);
        }
      }
    } finally {
      if (mounted) {
        setState(() => _resending = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(),
      body: ConnectivityBanner(
        child: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              Text(l.authCodeTitle, style: text.headlineMedium),
              const SizedBox(height: AdamaGoSpace.s8),
              Text(
                l.authCodeSentTo(EthiopianPhone.format(widget.args.phoneE164)),
                style: text.bodyMedium!.copyWith(color: c.textSecondary),
              ),
              if (_testCode case final testCode?) ...[
                const SizedBox(height: AdamaGoSpace.s16),
                AgBanner(
                  message: l.authTestCode(testCode),
                  actionLabel: l.authUseTestCode,
                  onAction: _verifying
                      ? null
                      : () {
                          _code.text = testCode;
                          _verify();
                        },
                ),
              ],
              const SizedBox(height: AdamaGoSpace.s24),
              AgOtpInput(
                controller: _code,
                length: _length,
                error: _error,
                enabled: !_verifying,
                onCompleted: (_) => _verify(),
              ),
              const SizedBox(height: AdamaGoSpace.s24),
              AgButton(
                label: l.authVerify,
                onPressed: _verify,
                loading: _verifying,
                expand: true,
              ),
              const SizedBox(height: AdamaGoSpace.s8),
              Center(
                child: _secondsLeft > 0
                    ? Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: AdamaGoSpace.s12,
                        ),
                        child: Semantics(
                          liveRegion: _secondsLeft % 15 == 0,
                          child: Text(
                            l.authResendIn(_secondsLeft),
                            style: AdamaGoText.tabular(text.bodyMedium!)
                                .copyWith(color: c.textSecondary),
                          ),
                        ),
                      )
                    : AgButton(
                        label: l.authResend,
                        onPressed: _resend,
                        loading: _resending,
                        variant: AgButtonVariant.tertiary,
                      ),
              ),
              Center(
                child: AgButton(
                  label: l.authChangeNumber,
                  onPressed: () => context.pop(),
                  variant: AgButtonVariant.tertiary,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
