import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';

/// Choose where to deliver: a saved address or a new one. A saved address
/// outside the delivery area (zones change) is checked with `/zones/check`
/// and refused with a message. Pops with the chosen [Address].
class AddressPickerScreen extends ConsumerStatefulWidget {
  const AddressPickerScreen({super.key, this.selectedId});

  final String? selectedId;

  @override
  ConsumerState<AddressPickerScreen> createState() =>
      _AddressPickerScreenState();
}

class _AddressPickerScreenState extends ConsumerState<AddressPickerScreen> {
  String? _checking;
  String? _outside;
  AppFailure? _failure;

  Future<void> _choose(Address a) async {
    setState(() {
      _checking = a.id;
      _outside = null;
      _failure = null;
    });
    try {
      final inside = await ref
          .read(zoneApiProvider)
          .isServed(latitude: a.latitude, longitude: a.longitude);
      if (!mounted) {
        return;
      }
      if (inside) {
        context.pop(a);
      } else {
        setState(() => _outside = a.id);
      }
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _failure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _checking = null);
      }
    }
  }

  Future<void> _addNew() async {
    final address = await context.push<Address>('/checkout/address/new');
    if (address != null && mounted) {
      context.pop(address);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final addresses = ref.watch(savedAddressesProvider);
    final failure = _failure;
    return Scaffold(
      appBar: AppBar(title: Text(l.addressPickerTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView(
          value: addresses,
          onRetry: () => ref.invalidate(savedAddressesProvider),
          data: (list) => ListView(
            padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AdamaGoSpace.s16,
                ),
                child: AgButton(
                  label: l.addressAddNew,
                  icon: AgIcons.plus,
                  variant: AgButtonVariant.secondary,
                  expand: true,
                  onPressed: _checking == null ? _addNew : null,
                ),
              ),
              if (_outside != null || failure != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(
                    AdamaGoSpace.s16,
                    AdamaGoSpace.s16,
                    AdamaGoSpace.s16,
                    0,
                  ),
                  child: AgBanner(
                    tone: StatusTone.error,
                    message: failure == null
                        ? l.addressSavedOutsideZone
                        : failure.message(l),
                  ),
                ),
              const SizedBox(height: AdamaGoSpace.s8),
              if (list.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(AdamaGoSpace.s16),
                  child: Text(
                    l.locationNoSavedAddresses,
                    style: Theme.of(context).textTheme.bodyMedium!
                        .copyWith(color: c.textSecondary),
                  ),
                ),
              for (final a in list)
                ListTile(
                  key: ValueKey(a.id),
                  leading: Icon(switch (a.label) {
                    AddressLabel.home => AgIcons.house,
                    AddressLabel.work => AgIcons.briefcase,
                    _ => AgIcons.mapPin,
                  }, color: a.id == _outside ? c.error : c.brand),
                  title: Text(addressLabel(l, a.label)),
                  subtitle: Text(
                    [a.landmark, a.addressText].whereType<String>().join('\n'),
                  ),
                  isThreeLine: a.landmark != null,
                  trailing: a.id == _checking
                      ? const SizedBox.square(
                          dimension: 20,
                          child: CircularProgressIndicator(strokeWidth: 2.5),
                        )
                      : a.id == widget.selectedId
                      ? Icon(AgIcons.checkCircle, color: c.success)
                      : null,
                  onTap: _checking == null ? () => unawaited(_choose(a)) : null,
                ),
            ],
          ),
        ),
      ),
    );
  }
}
