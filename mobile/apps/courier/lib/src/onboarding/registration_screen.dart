import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';
import '../widgets/labels.dart';

/// Same rules as the API (`couriers/schemas.py`), so most mistakes are
/// caught before sending.
final RegExp nationalIdPattern = RegExp(r'^[A-Za-z0-9/ -]{4,50}$');
final RegExp platePattern = RegExp(r'^[A-Za-z0-9 -]{2,20}$');
final RegExp insurancePolicyPattern = RegExp(r'^[A-Za-z0-9/ .-]{2,50}$');

/// The courier's details: creates the profile (`POST /couriers/me`) or
/// changes it (`PATCH /couriers/me`, while draft or rejected).
///
/// Shown by the gate before the profile exists; pushed at `/register` with
/// the profile to edit it. After saving, a pushed screen closes; the gate
/// moves on by itself.
class RegistrationScreen extends ConsumerStatefulWidget {
  const RegistrationScreen({super.key, this.profile});

  final CourierProfile? profile;

  @override
  ConsumerState<RegistrationScreen> createState() => _RegistrationScreenState();
}

class _RegistrationScreenState extends ConsumerState<RegistrationScreen> {
  late final _name = TextEditingController(text: widget.profile?.fullName);
  late final _nationalId = TextEditingController(
    text: widget.profile?.nationalIdNumber,
  );
  late final _plate = TextEditingController(text: widget.profile?.plateNumber);
  late final _policy = TextEditingController(
    text: widget.profile?.insurancePolicyNumber,
  );
  late DateTime? _insuranceExpiresOn = widget.profile?.insuranceExpiresOn;
  late VehicleType? _vehicle = widget.profile?.vehicleType;

  bool _showErrors = false;
  bool _saving = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _name.dispose();
    _nationalId.dispose();
    _plate.dispose();
    _policy.dispose();
    super.dispose();
  }

  String? get _nameError =>
      _name.text.trim().isEmpty ? context.l10n.courierFullNameRequired : null;

  String? get _nationalIdError {
    final v = _nationalId.text.trim();
    return v.isNotEmpty && !nationalIdPattern.hasMatch(v)
        ? context.l10n.courierNationalIdInvalid
        : null;
  }

  String? get _plateError {
    final v = _plate.text.trim();
    return _vehicle?.isMotor == true &&
            v.isNotEmpty &&
            !platePattern.hasMatch(v)
        ? context.l10n.courierPlateInvalid
        : null;
  }

  String? get _policyError {
    final v = _policy.text.trim();
    return _vehicle?.isMotor == true &&
            v.isNotEmpty &&
            !insurancePolicyPattern.hasMatch(v)
        ? context.l10n.courierInsurancePolicyInvalid
        : null;
  }

  /// Today in Adama as a local calendar date, like the picker's dates.
  DateTime get _today {
    final t = addisToday(ref.read(clockProvider)());
    return DateTime(t.year, t.month, t.day);
  }

  /// Saving an expired date is allowed (submitting is not): warn early.
  String? get _expiryError {
    final d = _insuranceExpiresOn;
    return _vehicle?.isMotor == true && d != null && d.isBefore(_today)
        ? context.l10n.courierInsuranceExpired
        : null;
  }

  bool get _valid =>
      _nameError == null &&
      _nationalIdError == null &&
      _plateError == null &&
      _policyError == null &&
      _expiryError == null &&
      _vehicle != null;

  Future<void> _pickExpiry() async {
    final today = _today;
    final current = _insuranceExpiresOn;
    final picked = await showDatePicker(
      context: context,
      initialDate: current != null && !current.isBefore(today)
          ? current
          : today,
      firstDate: today,
      lastDate: DateTime(today.year + 10, 12, 31),
    );
    if (picked != null && mounted) {
      setState(() => _insuranceExpiresOn = picked);
    }
  }

  Future<void> _save() async {
    setState(() => _showErrors = true);
    final vehicle = _vehicle;
    if (!_valid || vehicle == null || _saving) {
      return;
    }
    setState(() {
      _saving = true;
      _failure = null;
    });
    String? opt(TextEditingController c) =>
        c.text.trim().isEmpty ? null : c.text.trim();
    final api = ref.read(courierApiProvider);
    try {
      final saved = widget.profile == null
          ? await api.create(
              fullName: _name.text.trim(),
              vehicleType: vehicle,
              nationalIdNumber: opt(_nationalId),
              plateNumber: vehicle.isMotor ? opt(_plate) : null,
              insurancePolicyNumber: vehicle.isMotor ? opt(_policy) : null,
              insuranceExpiresOn: vehicle.isMotor ? _insuranceExpiresOn : null,
            )
          : await api.update(
              fullName: _name.text.trim(),
              vehicleType: vehicle,
              nationalIdNumber: opt(_nationalId),
              plateNumber: vehicle.isMotor ? opt(_plate) : null,
              insurancePolicyNumber: vehicle.isMotor ? opt(_policy) : null,
              insuranceExpiresOn: vehicle.isMotor ? _insuranceExpiresOn : null,
            );
      ref.read(courierProfileProvider.notifier).set(saved);
      if (mounted && context.canPop()) {
        context.pop();
      }
    } on AppFailure catch (f) {
      if (f is ServerFailure && f.code == 'COURIER_ALREADY_EXISTS') {
        // Created on an earlier try whose answer was lost: load it.
        await ref.read(courierProfileProvider.notifier).refresh();
      } else if (mounted) {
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
    final vehicle = _vehicle;
    return Scaffold(
      appBar: AppBar(
        title: Text(
          widget.profile == null ? l.courierRegisterTitle : l.courierDetails,
        ),
        actions: [
          if (widget.profile == null)
            IconButton(
              tooltip: l.commonSignOut,
              icon: const Icon(AgIcons.signOut),
              onPressed: () => ref.read(sessionProvider.notifier).signOut(),
            ),
        ],
      ),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            if (widget.profile == null) ...[
              Text(l.courierRegisterIntro),
              const SizedBox(height: AdamaGoSpace.s24),
            ],
            AgTextField(
              label: l.courierFullName,
              controller: _name,
              error: _showErrors ? _nameError : null,
              textInputAction: TextInputAction.next,
              autofillHints: const [AutofillHints.name],
              maxLength: 200,
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: AdamaGoSpace.s16),
            Text(l.courierVehicle, style: AdamaGoText.title),
            const SizedBox(height: AdamaGoSpace.s8),
            Wrap(
              spacing: AdamaGoSpace.s8,
              runSpacing: AdamaGoSpace.s8,
              children: [
                for (final v in [
                  VehicleType.bicycle,
                  VehicleType.motorbike,
                  VehicleType.car,
                  // No longer offered, but kept for a courier who has one.
                  if (widget.profile?.vehicleType == VehicleType.bajaj)
                    VehicleType.bajaj,
                ])
                  AgChip(
                    label: vehicleLabel(l, v),
                    icon: vehicleIcon(v),
                    selected: vehicle == v,
                    onSelected: (_) => setState(() => _vehicle = v),
                  ),
              ],
            ),
            const SizedBox(height: AdamaGoSpace.s16),
            AgTextField(
              label: l.courierNationalId,
              controller: _nationalId,
              error: _showErrors ? _nationalIdError : null,
              textInputAction: TextInputAction.next,
              maxLength: 50,
              onChanged: (_) => setState(() {}),
            ),
            if (vehicle?.isMotor ?? false) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgTextField(
                label: l.courierPlate,
                controller: _plate,
                error: _showErrors ? _plateError : null,
                maxLength: 20,
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              AgTextField(
                label: l.courierInsurancePolicy,
                controller: _policy,
                error: _showErrors ? _policyError : null,
                maxLength: 50,
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: AdamaGoSpace.s8),
              Text(l.courierInsuranceExpiry, style: AdamaGoText.bodySmall),
              const SizedBox(height: AdamaGoSpace.s8),
              AgButton(
                label: switch (_insuranceExpiresOn) {
                  final d? => MaterialLocalizations.of(
                    context,
                  ).formatMediumDate(d),
                  null => l.courierInsuranceExpiryPick,
                },
                variant: AgButtonVariant.secondary,
                onPressed: _saving ? null : _pickExpiry,
              ),
              if (_expiryError case final error?) ...[
                const SizedBox(height: AdamaGoSpace.s4),
                Text(
                  error,
                  style: TextStyle(color: AdamaGoColors.of(context).error),
                ),
              ],
            ],
            if (failure != null) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgBanner(message: failure.message(l), tone: StatusTone.error),
            ],
            const SizedBox(height: AdamaGoSpace.s24),
            AgButton(
              label: widget.profile == null ? l.commonContinue : l.commonSave,
              loading: _saving,
              size: AgButtonSize.large,
              onPressed: _saving || (_showErrors && !_valid) ? null : _save,
            ),
          ],
        ),
      ),
    );
  }
}
