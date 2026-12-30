import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../errors/app_failure.dart';
import '../errors/failure_messages.dart';
import '../l10n/gen/core_localizations.dart';
import '../l10n/localization.dart';
import '../models/user.dart';
import '../theme/adamago_tokens.dart';
import '../ui/addis_time.dart';
import '../ui/banners.dart';
import '../ui/buttons.dart';
import '../ui/chips_and_pills.dart';
import '../ui/icons.dart';
import '../ui/inputs.dart';
import '../ui/sheets.dart';
import '../ui/states.dart';
import 'payout_models.dart';
import 'payout_providers.dart';

/// Where both the courier and the merchant app show [PayoutAccountScreen].
const payoutAccountPath = '/payout-account';

/// Same rules as the API (`payouts/schemas.py`, `core/phone.py`), so most
/// mistakes are caught before sending.
final RegExp _accountNumber = RegExp(r'^[0-9]{6,30}$');
final RegExp _telebirrPhone = RegExp(r'^(?:\+?251|0)[79][0-9]{8}$');

/// "Telebirr · +2519…" or "Bank · account number", for summaries.
String payoutAccountSummary(CoreLocalizations l, PayoutAccount a) =>
    switch (a.method) {
      PayoutMethod.telebirr => '${l.payoutMethodTelebirr} · ${a.telebirrPhone}',
      _ => '${a.bankName} · ${a.accountNumber}',
    };

/// Enter or change where payouts are sent. Changing it needs a code sent to
/// the payee's phone and pauses withdrawals for 24 hours. Pops after saving.
class PayoutAccountScreen extends ConsumerWidget {
  const PayoutAccountScreen({
    super.key,
    required this.merchantId,
    required this.payeeName,
  });

  final PayeeId merchantId;

  /// The courier's or the store's name: the account must be in it.
  final String payeeName;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = payoutSummaryProvider(merchantId);
    final choices = payoutChoicesProvider(merchantId);
    return Scaffold(
      appBar: AppBar(title: Text(context.l10n.payoutAccountTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView<PayoutSummary>(
          value: ref.watch(provider),
          onRetry: () => ref.invalidate(provider),
          data: (s) => AsyncValueView<PayoutChoices>(
            value: ref.watch(choices),
            onRetry: () => ref.invalidate(choices),
            data: (c) => _AccountForm(
              merchantId: merchantId,
              payeeName: s.payoutAccount?.expectedName ?? payeeName,
              summary: s,
              choices: c,
            ),
          ),
        ),
      ),
    );
  }
}

class _AccountForm extends ConsumerStatefulWidget {
  const _AccountForm({
    required this.merchantId,
    required this.payeeName,
    required this.summary,
    required this.choices,
  });

  final PayeeId merchantId;
  final String payeeName;
  final PayoutSummary summary;
  final PayoutChoices choices;

  @override
  ConsumerState<_AccountForm> createState() => _AccountFormState();
}

class _AccountFormState extends ConsumerState<_AccountForm> {
  late final PayoutAccount? _initial = widget.summary.payoutAccount;
  late PayoutMethod _method =
      !widget.choices.telebirr || _initial?.method == PayoutMethod.bankTransfer
      ? PayoutMethod.bankTransfer
      : PayoutMethod.telebirr;
  late final _holder = TextEditingController(
    text: _initial?.accountHolderName ?? widget.payeeName,
  );
  late final List<String>? _banks = widget.choices.banks;

  /// A bank typed before there was a list must be chosen from it now.
  late final _bank = TextEditingController(
    text: _banks?.contains(_initial?.bankName) ?? true
        ? _initial?.bankName
        : null,
  );
  late final _number = TextEditingController(text: _initial?.accountNumber);
  late final _phone = TextEditingController(text: _initial?.telebirrPhone);

  bool _showErrors = false;
  bool _saving = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _holder.dispose();
    _bank.dispose();
    _number.dispose();
    _phone.dispose();
    super.dispose();
  }

  bool get _telebirr => _method == PayoutMethod.telebirr;

  /// The account number without the spaces people type to group digits.
  String get _digits => _number.text.replaceAll(RegExp(r'[\s-]'), '');

  String? _holderError(CoreLocalizations l) =>
      _holder.text.trim().length < 2 ? l.payoutHolderNameInvalid : null;

  String? _bankError(CoreLocalizations l) =>
      !_telebirr && _bank.text.trim().length < 2
      ? (_banks == null ? l.payoutBankNameInvalid : l.payoutBankChoose)
      : null;

  String? _numberError(CoreLocalizations l) =>
      !_telebirr && !_accountNumber.hasMatch(_digits)
      ? l.payoutAccountNumberInvalid
      : null;

  String? _phoneError(CoreLocalizations l) =>
      _telebirr && !_telebirrPhone.hasMatch(_phone.text.trim())
      ? l.payoutTelebirrPhoneInvalid
      : null;

  bool _valid(CoreLocalizations l) =>
      _holderError(l) == null &&
      _bankError(l) == null &&
      _numberError(l) == null &&
      _phoneError(l) == null;

  Future<PayoutAccount> _send({String? otpCode}) => ref
      .read(payoutApiProvider(widget.merchantId))
      .saveAccount(
        method: _method,
        accountHolderName: _holder.text.trim(),
        bankName: _telebirr ? null : _bank.text.trim(),
        accountNumber: _telebirr ? null : _digits,
        telebirrPhone: _telebirr ? _phone.text.trim() : null,
        otpCode: otpCode,
      );

  /// Texts a code and asks for it; null when the payee closed the sheet.
  Future<PayoutAccount?> _sendWithCode() async {
    final api = ref.read(payoutApiProvider(widget.merchantId));
    final request = await api.requestAccountCode();
    if (!mounted) {
      return null;
    }
    // The sheet covers the form and shows its own progress.
    setState(() => _saving = false);
    return showAgBottomSheet<PayoutAccount>(
      context: context,
      title: context.l10n.payoutCodeTitle,
      body: _CodeForm(
        first: request,
        request: api.requestAccountCode,
        submit: (code) => _send(otpCode: code),
      ),
    );
  }

  Future<void> _save() async {
    final l = context.l10n;
    setState(() => _showErrors = true);
    if (!_valid(l) || _saving) {
      return;
    }
    setState(() {
      _saving = true;
      _failure = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final summary = ref.read(payoutSummaryProvider(widget.merchantId).notifier);
    try {
      PayoutAccount? saved;
      if (widget.summary.accountChangeNeedsOtp) {
        saved = await _sendWithCode();
      } else {
        try {
          saved = await _send();
        } on ServerFailure catch (f) {
          // Approved, or paid for the first time, since the screen opened.
          if (f.code != 'PAYOUT_OTP_REQUIRED') {
            rethrow;
          }
          saved = await _sendWithCode();
        }
      }
      if (saved == null) {
        return;
      }
      unawaited(summary.accountSaved(saved));
      messenger.showSnackBar(SnackBar(content: Text(l.payoutAccountSaved)));
      if (mounted && context.canPop()) {
        context.pop();
      }
    } on AppFailure catch (f) {
      if (mounted) {
        setState(() => _failure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final failure = _failure;
    final account = widget.summary.payoutAccount;
    final until = account?.withdrawalsBlockedUntil;
    String? shown(String? error) => _showErrors ? error : null;
    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        Text(l.payoutAccountIntro(widget.payeeName)),
        const SizedBox(height: AdamaGoSpace.s16),
        if (account != null && !account.verified) ...[
          AgBanner(
            message: l.payoutNameMismatch(account.expectedName),
            tone: StatusTone.warning,
          ),
          const SizedBox(height: AdamaGoSpace.s16),
        ],
        if (until != null) ...[
          AgBanner(
            message: l.payoutBlockedChanged(
              formatAddisDateTime(context, until),
            ),
            tone: StatusTone.warning,
          ),
          const SizedBox(height: AdamaGoSpace.s16),
        ],
        Wrap(
          spacing: AdamaGoSpace.s8,
          runSpacing: AdamaGoSpace.s8,
          children: [
            for (final (method, label, icon) in [
              if (widget.choices.telebirr)
                (PayoutMethod.telebirr, l.payoutMethodTelebirr, AgIcons.phone),
              (PayoutMethod.bankTransfer, l.payoutMethodBank, AgIcons.bank),
            ])
              AgChip(
                label: label,
                icon: icon,
                selected: _method == method,
                onSelected: (_) => setState(() => _method = method),
              ),
          ],
        ),
        const SizedBox(height: AdamaGoSpace.s16),
        AgTextField(
          label: l.payoutHolderName,
          controller: _holder,
          error: shown(_holderError(l)),
          textInputAction: TextInputAction.next,
          autofillHints: const [AutofillHints.name],
          maxLength: 200,
          onChanged: (_) => setState(() {}),
        ),
        const SizedBox(height: AdamaGoSpace.s16),
        if (_telebirr)
          AgTextField(
            label: l.payoutTelebirrPhone,
            controller: _phone,
            hint: '0911234567',
            error: shown(_phoneError(l)),
            keyboardType: TextInputType.phone,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp('[0-9+]')),
            ],
            maxLength: 13,
            onChanged: (_) => setState(() {}),
          )
        else ...[
          if (_banks case final banks?)
            AgSelectField(
              label: l.payoutBankName,
              hint: l.payoutBankChoose,
              options: banks,
              value: _bank.text.isEmpty ? null : _bank.text,
              error: shown(_bankError(l)),
              onChanged: (bank) => setState(() => _bank.text = bank),
            )
          else
            AgTextField(
              label: l.payoutBankName,
              controller: _bank,
              hint: l.payoutBankNameHint,
              error: shown(_bankError(l)),
              textInputAction: TextInputAction.next,
              maxLength: 100,
              onChanged: (_) => setState(() {}),
            ),
          const SizedBox(height: AdamaGoSpace.s16),
          AgTextField(
            label: l.payoutAccountNumber,
            controller: _number,
            error: shown(_numberError(l)),
            keyboardType: TextInputType.number,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp('[0-9 -]')),
            ],
            maxLength: 40,
            onChanged: (_) => setState(() {}),
          ),
        ],
        if (failure != null) ...[
          const SizedBox(height: AdamaGoSpace.s16),
          AgBanner(message: failure.message(l), tone: StatusTone.error),
        ],
        const SizedBox(height: AdamaGoSpace.s24),
        AgButton(
          label: l.commonSave,
          loading: _saving,
          size: AgButtonSize.large,
          onPressed: _saving || (_showErrors && !_valid(l))
              ? null
              : () => unawaited(_save()),
        ),
      ],
    );
  }
}

/// The code that confirms the change; pops with the saved account.
class _CodeForm extends StatefulWidget {
  const _CodeForm({
    required this.first,
    required this.request,
    required this.submit,
  });

  final OtpRequestResult first;
  final Future<OtpRequestResult> Function() request;
  final Future<PayoutAccount> Function(String code) submit;

  @override
  State<_CodeForm> createState() => _CodeFormState();
}

class _CodeFormState extends State<_CodeForm> {
  static const _length = 6;
  final _code = TextEditingController();
  late String? _testCode = widget.first.testCode;
  late int _secondsLeft = widget.first.resendAfter;
  Timer? _timer;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _countDown(widget.first.resendAfter);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    super.dispose();
  }

  void _countDown(int seconds) {
    _timer?.cancel();
    _secondsLeft = seconds;
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (_secondsLeft <= 1) {
        t.cancel();
      }
      setState(() => _secondsLeft = (_secondsLeft - 1).clamp(0, seconds));
    });
  }

  Future<void> _run(Future<void> Function() action) async {
    if (_busy) {
      return;
    }
    final l = context.l10n;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } on AppFailure catch (f) {
      if (mounted) {
        _code.clear();
        setState(() => _error = f.message(l));
        if (f is ServerFailure && f.retryAfterSeconds != null) {
          _countDown(f.retryAfterSeconds!);
        }
      }
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _confirm() async {
    if (_code.text.length != _length) {
      setState(() => _error = context.l10n.authCodeIncomplete);
      return;
    }
    await _run(() async {
      final saved = await widget.submit(_code.text);
      if (mounted) {
        Navigator.of(context).pop(saved);
      }
    });
  }

  Future<void> _resend() => _run(() async {
    final result = await widget.request();
    if (mounted) {
      _code.clear();
      setState(() => _testCode = result.testCode);
      _countDown(result.resendAfter);
    }
  });

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Padding(
      padding: EdgeInsets.only(
        bottom: AdamaGoSpace.s16 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l.payoutCodeBody),
          if (_testCode case final testCode?) ...[
            const SizedBox(height: AdamaGoSpace.s16),
            AgBanner(message: l.authTestCode(testCode)),
          ],
          const SizedBox(height: AdamaGoSpace.s16),
          AgOtpInput(
            controller: _code,
            error: _error,
            enabled: !_busy,
            onCompleted: (_) => unawaited(_confirm()),
          ),
          const SizedBox(height: AdamaGoSpace.s16),
          AgButton(
            label: l.authVerify,
            expand: true,
            loading: _busy,
            onPressed: () => unawaited(_confirm()),
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          AgButton(
            label: _secondsLeft > 0
                ? l.authResendIn(_secondsLeft)
                : l.authResend,
            variant: AgButtonVariant.tertiary,
            onPressed: _secondsLeft > 0 || _busy
                ? null
                : () => unawaited(_resend()),
          ),
        ],
      ),
    );
  }
}
