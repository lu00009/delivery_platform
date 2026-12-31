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

/// The text fields of the request that have a place for an error in the form.
const _fields = {'full_name', 'national_id_number', 'plate_number'};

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
  late VehicleType? _vehicle = widget.profile?.vehicleType;

  bool _showErrors = false;
  bool _saving = false;
  AppFailure? _failure;

  /// Fields the server refused; one is cleared when the courier changes it.
  Set<String> _refused = const {};

  @override
  void dispose() {
    _name.dispose();
    _nationalId.dispose();
    _plate.dispose();
    super.dispose();
  }

  String? get _nameError =>
      _name.text.trim().isEmpty || _refused.contains('full_name')
      ? context.l10n.courierFullNameRequired
      : null;

  String? get _vehicleError =>
      _vehicle == null ? context.l10n.courierVehicleRequired : null;

  String? get _nationalIdError {
    final v = _nationalId.text.trim();
    if (v.isEmpty) {
      return context.l10n.courierNationalIdRequired;
    }
    return !nationalIdPattern.hasMatch(v) ||
            _refused.contains('national_id_number')
        ? context.l10n.courierNationalIdInvalid
        : null;
  }

  String? get _plateError {
    final v = _plate.text.trim();
    if (_vehicle?.isMotor != true) {
      return null;
    }
    if (v.isEmpty) {
      return context.l10n.courierPlateRequired;
    }
    return !platePattern.hasMatch(v) || _refused.contains('plate_number')
        ? context.l10n.courierPlateInvalid
        : null;
  }

  bool get _valid =>
      _nameError == null &&
      _nationalIdError == null &&
      _plateError == null &&
      _vehicleError == null;

  void _changed(String field) => setState(() {
    _refused = _refused.difference({field});
    _failure = null;
  });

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
            )
          : await api.update(
              fullName: _name.text.trim(),
              vehicleType: vehicle,
              nationalIdNumber: opt(_nationalId),
              plateNumber: vehicle.isMotor ? opt(_plate) : null,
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
        setState(() {
          _failure = f;
          if (f is ServerFailure && !f.isAppOutdated) {
            _refused = f.invalidFields.intersection(_fields);
          }
        });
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
    // What is wrong with each field is said below it.
    final problem = _showErrors && !_valid
        ? l.courierCheckFields
        : failure?.message(l);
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
              onChanged: (_) => _changed('full_name'),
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
                    onSelected: (_) {
                      _vehicle = v;
                      _changed('vehicle_type');
                    },
                  ),
              ],
            ),
            if (_showErrors && _vehicleError != null) ...[
              const SizedBox(height: AdamaGoSpace.s8),
              Text(
                _vehicleError!,
                style: AdamaGoText.caption.copyWith(
                  color: Theme.of(context).colorScheme.error,
                ),
              ),
            ],
            const SizedBox(height: AdamaGoSpace.s16),
            AgTextField(
              label: l.courierNationalId,
              controller: _nationalId,
              error: _showErrors ? _nationalIdError : null,
              textInputAction: TextInputAction.next,
              maxLength: 50,
              onChanged: (_) => _changed('national_id_number'),
            ),
            if (vehicle?.isMotor ?? false) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgTextField(
                label: l.courierPlate,
                controller: _plate,
                error: _showErrors ? _plateError : null,
                maxLength: 20,
                onChanged: (_) => _changed('plate_number'),
              ),
            ],
            if (problem != null) ...[
              const SizedBox(height: AdamaGoSpace.s16),
              AgBanner(message: problem, tone: StatusTone.error),
            ],
            const SizedBox(height: AdamaGoSpace.s24),
            AgButton(
              label: widget.profile == null ? l.commonContinue : l.commonSave,
              loading: _saving,
              size: AgButtonSize.large,
              onPressed: _saving ? null : _save,
            ),
          ],
        ),
      ),
    );
  }
}
