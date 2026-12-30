import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../location/place_providers.dart';
import '../device_services.dart';
import '../parcel_paths.dart';
import 'send_controller.dart';
import 'send_widgets.dart';

/// Step 2: the drop-off pin, address and landmark, and the recipient (typed
/// or picked from the phone's contacts).
class DropoffStep extends ConsumerStatefulWidget {
  const DropoffStep({super.key});

  @override
  ConsumerState<DropoffStep> createState() => _DropoffStepState();
}

class _DropoffStepState extends ConsumerState<DropoffStep> {
  late final SendState _initial = ref.read(sendControllerProvider);
  late final _address = TextEditingController(text: _initial.dropoffAddress);
  late final _landmark = TextEditingController(text: _initial.dropoffLandmark);
  late final _instructions = TextEditingController(
    text: _initial.dropoffInstructions,
  );
  late final _name = TextEditingController(text: _initial.recipientName);
  late final _phone = TextEditingController(text: _initial.recipientPhone);

  bool _picking = false;

  SendController get _send => ref.read(sendControllerProvider.notifier);

  @override
  void dispose() {
    for (final c in [_address, _landmark, _instructions, _name, _phone]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pickPin() async {
    final s = ref.read(sendControllerProvider);
    final SendMapRequest request = (
      initial: s.dropoffPoint ?? s.pickupPoint?.point,
      title: context.l10n.parcelDropoffPin,
    );
    final picked = await context.push<PickedPoint>(sendMapPath, extra: request);
    if (picked != null && mounted) {
      _send.setDropoffPoint(picked.point);
      final name = picked.name;
      if (name != null && _address.text.trim().isEmpty) {
        syncText(_address, name);
        _send.setDropoff(address: name);
      }
    }
  }

  Future<void> _pickContact() async {
    if (_picking) {
      return;
    }
    setState(() => _picking = true);
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final picker = ref.read(contactPickerProvider);
    try {
      switch (await picker.pick()) {
        case ContactPicked(:final contact):
          final phone = contact.phones
              .map(EthiopianPhone.normalize)
              .whereType<String>()
              .firstOrNull;
          if (contact.name.isNotEmpty) {
            syncText(_name, contact.name);
            _send.setDropoff(name: contact.name);
          }
          if (phone == null) {
            messenger.showSnackBar(
              SnackBar(content: Text(l.parcelContactsNoPhone)),
            );
          } else {
            final shown = EthiopianPhone.format(phone);
            syncText(_phone, shown);
            _send.setDropoff(phone: shown);
          }
        case ContactPickDenied():
          messenger.showSnackBar(
            SnackBar(
              content: Text(l.parcelContactsDenied),
              action: SnackBarAction(
                label: l.parcelOpenSettings,
                onPressed: () => unawaited(picker.openSettings()),
              ),
            ),
          );
        case ContactPickCancelled():
          break;
      }
    } finally {
      if (mounted) {
        setState(() => _picking = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final s = ref.watch(sendControllerProvider);
    final show = s.attempted.contains(SendStep.dropoff);
    final errors = show
        ? dropoffErrors(s, senderPhone: _send.senderPhone)
        : const <String, FieldError>{};
    final pin = s.dropoffPoint;

    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        SendSection(
          title: l.parcelDropoffPin,
          children: [
            ChoiceCard(
              key: const ValueKey('dropoff-pin'),
              selected: pin != null,
              icon: AgIcons.mapPin,
              title: pin == null
                  ? l.parcelDropoffSetPin
                  : pinLabel(l, ref.watch(pinNameProvider(pin))),
              subtitle: pin == null ? null : l.parcelDropoffChangePin,
              onTap: () => unawaited(_pickPin()),
            ),
            if (errors.containsKey('point'))
              GroupError(l.parcelDropoffPinRequired),
            AgTextField(
              key: const ValueKey('dropoff-address'),
              label: l.parcelAddressText,
              hint: l.parcelAddressHint,
              controller: _address,
              maxLength: ParcelLimits.addressText,
              textInputAction: TextInputAction.next,
              error: errors.containsKey('address')
                  ? l.parcelAddressRequired
                  : null,
              onChanged: (v) => _send.setDropoff(address: v),
            ),
            AgTextField(
              key: const ValueKey('dropoff-landmark'),
              label: l.parcelLandmark,
              hint: l.parcelLandmarkHint,
              controller: _landmark,
              maxLength: ParcelLimits.landmark,
              textInputAction: TextInputAction.next,
              error: errors.containsKey('landmark')
                  ? l.parcelLandmarkRequired
                  : null,
              onChanged: (v) => _send.setDropoff(landmark: v),
            ),
            AgTextField(
              key: const ValueKey('dropoff-instructions'),
              label: l.parcelInstructions,
              controller: _instructions,
              maxLength: ParcelLimits.instructions,
              maxLines: 3,
              onChanged: (v) => _send.setDropoff(instructions: v),
            ),
          ],
        ),
        SendSection(
          title: l.parcelRecipient,
          children: [
            AgButton(
              key: const ValueKey('pick-contact'),
              label: l.parcelPickContact,
              icon: AgIcons.addressBook,
              variant: AgButtonVariant.secondary,
              loading: _picking,
              expand: true,
              onPressed: () => unawaited(_pickContact()),
            ),
            AgTextField(
              key: const ValueKey('recipient-name'),
              label: l.parcelRecipientName,
              controller: _name,
              maxLength: ParcelLimits.name,
              textInputAction: TextInputAction.next,
              error: errors.containsKey('name')
                  ? l.parcelContactNameRequired
                  : null,
              onChanged: (v) => _send.setDropoff(name: v),
            ),
            SendPhoneField(
              key: const ValueKey('recipient-phone'),
              label: l.parcelRecipientPhone,
              controller: _phone,
              helper: l.parcelRecipientPhoneHelper,
              error: phoneErrorText(l, errors['phone']),
              onChanged: (v) => _send.setDropoff(phone: v),
            ),
          ],
        ),
      ],
    );
  }
}
