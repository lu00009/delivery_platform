import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../location/delivery_location.dart';
import '../../providers.dart';
import '../parcel_paths.dart';
import 'send_controller.dart';
import 'send_widgets.dart';

/// Step 1: where the courier picks the parcel up (the current location, a
/// saved address or a map pin) and who hands it over (the sender by
/// default).
class PickupStep extends ConsumerStatefulWidget {
  const PickupStep({super.key});

  @override
  ConsumerState<PickupStep> createState() => _PickupStepState();
}

class _PickupStepState extends ConsumerState<PickupStep> {
  late final SendState _initial = ref.read(sendControllerProvider);
  late final _address = TextEditingController(text: _initial.pickupAddress);
  late final _landmark = TextEditingController(text: _initial.pickupLandmark);
  late final _instructions = TextEditingController(
    text: _initial.pickupInstructions,
  );
  late final _name = TextEditingController(text: _initial.pickupName);
  late final _phone = TextEditingController(text: _initial.pickupPhone);

  SendController get _send => ref.read(sendControllerProvider.notifier);

  @override
  void dispose() {
    for (final c in [_address, _landmark, _instructions, _name, _phone]) {
      c.dispose();
    }
    super.dispose();
  }

  void _choose(PickupPoint point) {
    _send.choosePickup(point);
    final s = ref.read(sendControllerProvider);
    syncText(_address, s.pickupAddress);
    syncText(_landmark, s.pickupLandmark);
    syncText(_instructions, s.pickupInstructions);
  }

  Future<void> _pickOnMap() async {
    final from = ref.read(sendControllerProvider).pickupPoint?.point;
    final SendMapRequest request = (
      initial: from,
      title: context.l10n.parcelPickupFrom,
    );
    final point = await context.push<GeoPoint>(sendMapPath, extra: request);
    if (point != null && mounted) {
      _choose(MapPickup(point));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    // Values set from outside (the restored session) reach the fields.
    ref
      ..listen(
        sendControllerProvider.select((s) => s.pickupName),
        (_, v) => syncText(_name, v),
      )
      ..listen(
        sendControllerProvider.select((s) => s.pickupPhone),
        (_, v) => syncText(_phone, v),
      );
    final s = ref.watch(sendControllerProvider);
    final location = ref.watch(deliveryLocationProvider);
    final saved = ref.watch(savedAddressesProvider).value ?? const [];
    final show = s.attempted.contains(SendStep.pickup);
    final errors = show ? pickupErrors(s) : const <String, FieldError>{};
    final chosen = s.pickupPoint;

    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        SendSection(
          title: l.parcelPickupFrom,
          children: [
            if (location != null && location.source != LocationSource.saved)
              ChoiceCard(
                key: const ValueKey('pickup-current'),
                selected: chosen is CurrentPickup,
                icon: AgIcons.crosshair,
                title: l.parcelPickupCurrent,
                subtitle: location.addressText,
                onTap: () => _choose(CurrentPickup(location.point)),
              ),
            for (final a in saved)
              ChoiceCard(
                key: ValueKey('pickup-saved-${a.id}'),
                selected: _isSaved(chosen, a, location),
                icon: AgIcons.house,
                title: addressLabel(l, a.label),
                subtitle: a.addressText,
                onTap: () => _choose(SavedPickup(a)),
              ),
            ChoiceCard(
              key: const ValueKey('pickup-map'),
              selected: chosen is MapPickup,
              icon: AgIcons.mapTrifold,
              title: l.parcelPickupOnMap,
              subtitle: chosen is MapPickup ? l.parcelDropoffPinSet : null,
              onTap: () => unawaited(_pickOnMap()),
            ),
            if (errors.containsKey('point'))
              GroupError(l.parcelPickupChooseAddress),
            AgTextField(
              key: const ValueKey('pickup-address'),
              label: l.parcelAddressText,
              hint: l.parcelAddressHint,
              controller: _address,
              maxLength: ParcelLimits.addressText,
              textInputAction: TextInputAction.next,
              error: errors.containsKey('address')
                  ? l.parcelAddressRequired
                  : null,
              onChanged: (v) => _send.setPickup(address: v),
            ),
            AgTextField(
              key: const ValueKey('pickup-landmark'),
              label: l.parcelLandmark,
              hint: l.parcelLandmarkHint,
              controller: _landmark,
              maxLength: ParcelLimits.landmark,
              textInputAction: TextInputAction.next,
              onChanged: (v) => _send.setPickup(landmark: v),
            ),
            AgTextField(
              key: const ValueKey('pickup-instructions'),
              label: l.parcelInstructions,
              controller: _instructions,
              maxLength: ParcelLimits.instructions,
              maxLines: 3,
              onChanged: (v) => _send.setPickup(instructions: v),
            ),
          ],
        ),
        SendSection(
          title: l.parcelPickupContact,
          children: [
            AgTextField(
              key: const ValueKey('pickup-name'),
              label: l.parcelContactName,
              controller: _name,
              maxLength: ParcelLimits.name,
              textInputAction: TextInputAction.next,
              autofillHints: const [AutofillHints.name],
              error: errors.containsKey('name')
                  ? l.parcelContactNameRequired
                  : null,
              onChanged: (v) => _send.setPickup(name: v),
            ),
            SendPhoneField(
              key: const ValueKey('pickup-phone'),
              label: l.parcelContactPhone,
              controller: _phone,
              error: phoneErrorText(l, errors['phone']),
              onChanged: (v) => _send.setPickup(phone: v),
            ),
          ],
        ),
      ],
    );
  }

  /// A saved address is selected when chosen, or when it is the delivery
  /// location the flow started from.
  static bool _isSaved(
    PickupPoint? chosen,
    Address a,
    DeliveryLocation? location,
  ) => switch (chosen) {
    SavedPickup(:final address) => address.id == a.id,
    CurrentPickup() =>
      location?.source == LocationSource.saved && location?.addressId == a.id,
    _ => false,
  };
}
