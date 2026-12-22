import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../part2_api.dart';
import '../providers.dart';

const payoutAccountPath = '/payout-account';

/// Same rules as the API (`payouts/schemas.py`, `core/phone.py`), so most
/// mistakes are caught before sending.
final RegExp accountNumberPattern = RegExp(r'^[0-9]{6,30}$');
final RegExp telebirrPhonePattern = RegExp(r'^(?:\+?251|0)[79][0-9]{8}$');

/// Where finance sends the courier's payouts: null until entered.
final payoutAccountProvider =
    AsyncNotifierProvider<PayoutAccountController, PayoutAccount?>(
      PayoutAccountController.new,
      retry: noRetry,
    );

class PayoutAccountController extends AsyncNotifier<PayoutAccount?> {
  @override
  Future<PayoutAccount?> build() {
    // A new sign-in loads its own account.
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    return ref.read(deliveryApiProvider).payoutAccount();
  }

  void set(PayoutAccount account) => state = AsyncData(account);
}

/// "Telebirr · +2519…" or "Bank · account number", for summaries.
String payoutAccountSummary(CourierLocalizations s, PayoutAccount a) =>
    switch (a.method) {
      PayoutMethod.telebirr => '${s.payoutMethodTelebirr} · ${a.telebirrPhone}',
      _ => '${a.bankName} · ${a.accountNumber}',
    };

/// Enter or change the payout account (`PUT /couriers/me/payout-account`).
/// Pushed at [payoutAccountPath] from the application and earnings screens;
/// pops after saving.
class PayoutAccountScreen extends ConsumerWidget {
  const PayoutAccountScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final account = ref.watch(payoutAccountProvider);
    return Scaffold(
      appBar: AppBar(title: Text(s.payoutAccountTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView<PayoutAccount?>(
          value: account,
          onRetry: () => ref.invalidate(payoutAccountProvider),
          data: (a) => _PayoutAccountForm(initial: a),
        ),
      ),
    );
  }
}

class _PayoutAccountForm extends ConsumerStatefulWidget {
  const _PayoutAccountForm({required this.initial});

  final PayoutAccount? initial;

  @override
  ConsumerState<_PayoutAccountForm> createState() => _PayoutAccountFormState();
}

class _PayoutAccountFormState extends ConsumerState<_PayoutAccountForm> {
  late PayoutMethod _method = switch (widget.initial?.method) {
    PayoutMethod.bankTransfer => PayoutMethod.bankTransfer,
    _ => PayoutMethod.telebirr,
  };
  late final _holder = TextEditingController(
    text:
        widget.initial?.accountHolderName ??
        ref.read(courierProfileProvider).value?.fullName,
  );
  late final _bank = TextEditingController(text: widget.initial?.bankName);
  late final _number = TextEditingController(
    text: widget.initial?.accountNumber,
  );
  late final _phone = TextEditingController(
    text: widget.initial?.telebirrPhone,
  );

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

  String? _holderError(CourierLocalizations s) =>
      _holder.text.trim().length < 2 ? s.payoutHolderNameInvalid : null;

  String? _bankError(CourierLocalizations s) =>
      !_telebirr && _bank.text.trim().length < 2
      ? s.payoutBankNameInvalid
      : null;

  String? _numberError(CourierLocalizations s) =>
      !_telebirr && !accountNumberPattern.hasMatch(_digits)
      ? s.payoutAccountNumberInvalid
      : null;

  String? _phoneError(CourierLocalizations s) =>
      _telebirr && !telebirrPhonePattern.hasMatch(_phone.text.trim())
      ? s.payoutTelebirrPhoneInvalid
      : null;

  bool _valid(CourierLocalizations s) =>
      _holderError(s) == null &&
      _bankError(s) == null &&
      _numberError(s) == null &&
      _phoneError(s) == null;

  Future<void> _save(CourierLocalizations s) async {
    setState(() => _showErrors = true);
    if (!_valid(s) || _saving) {
      return;
    }
    setState(() {
      _saving = true;
      _failure = null;
    });
    try {
      final saved = await ref
          .read(deliveryApiProvider)
          .putPayoutAccount(
            method: _method,
            accountHolderName: _holder.text.trim(),
            bankName: _telebirr ? null : _bank.text.trim(),
            accountNumber: _telebirr ? null : _digits,
            telebirrPhone: _telebirr ? _phone.text.trim() : null,
          );
      ref.read(payoutAccountProvider.notifier).set(saved);
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(s.payoutAccountSaved)));
      if (context.canPop()) {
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
    final s = ref.watch(courierStringsProvider);
    final failure = _failure;
    String? shown(String? error) => _showErrors ? error : null;
    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        Text(s.payoutAccountIntro),
        const SizedBox(height: AdamaGoSpace.s16),
        Wrap(
          spacing: AdamaGoSpace.s8,
          runSpacing: AdamaGoSpace.s8,
          children: [
            for (final (method, label, icon) in [
              (PayoutMethod.telebirr, s.payoutMethodTelebirr, AgIcons.phone),
              (PayoutMethod.bankTransfer, s.payoutMethodBank, AgIcons.wallet),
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
          label: s.payoutHolderName,
          controller: _holder,
          error: shown(_holderError(s)),
          textInputAction: TextInputAction.next,
          autofillHints: const [AutofillHints.name],
          maxLength: 200,
          onChanged: (_) => setState(() {}),
        ),
        const SizedBox(height: AdamaGoSpace.s16),
        if (_telebirr)
          AgTextField(
            label: s.payoutTelebirrPhone,
            controller: _phone,
            hint: '0911234567',
            error: shown(_phoneError(s)),
            keyboardType: TextInputType.phone,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9+]')),
            ],
            maxLength: 13,
            onChanged: (_) => setState(() {}),
          )
        else ...[
          AgTextField(
            label: s.payoutBankName,
            controller: _bank,
            hint: s.payoutBankNameHint,
            error: shown(_bankError(s)),
            textInputAction: TextInputAction.next,
            maxLength: 100,
            onChanged: (_) => setState(() {}),
          ),
          const SizedBox(height: AdamaGoSpace.s16),
          AgTextField(
            label: s.payoutAccountNumber,
            controller: _number,
            error: shown(_numberError(s)),
            keyboardType: TextInputType.number,
            inputFormatters: [
              FilteringTextInputFormatter.allow(RegExp(r'[0-9 -]')),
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
          onPressed: _saving || (_showErrors && !_valid(s))
              ? null
              : () => _save(s),
        ),
      ],
    );
  }
}
