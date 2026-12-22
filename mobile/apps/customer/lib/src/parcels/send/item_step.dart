import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../device_services.dart';
import '../parcel_providers.dart';
import 'send_controller.dart';
import 'send_widgets.dart';

/// Step 3: the size (with examples and weight limits), what is inside,
/// optional photos, the declared value and the prohibited items, which the
/// sender must confirm to continue.
class ItemStep extends ConsumerStatefulWidget {
  const ItemStep({super.key});

  @override
  ConsumerState<ItemStep> createState() => _ItemStepState();
}

class _ItemStepState extends ConsumerState<ItemStep> {
  late final SendState _initial = ref.read(sendControllerProvider);
  late final _description = TextEditingController(text: _initial.description);
  late final _value = TextEditingController(text: _initial.declaredValue);

  SendController get _send => ref.read(sendControllerProvider.notifier);

  @override
  void dispose() {
    _description.dispose();
    _value.dispose();
    super.dispose();
  }

  Future<void> _addPhoto() async {
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final source = await showAgBottomSheet<PhotoSource>(
      context: context,
      title: l.parcelAddPhoto,
      body: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ListTile(
            leading: const Icon(AgIcons.camera),
            title: Text(l.parcelTakePhoto),
            onTap: () => Navigator.of(context).pop(PhotoSource.camera),
          ),
          ListTile(
            leading: const Icon(AgIcons.image),
            title: Text(l.parcelChoosePhoto),
            onTap: () => Navigator.of(context).pop(PhotoSource.gallery),
          ),
          const SizedBox(height: AdamaGoSpace.s16),
        ],
      ),
    );
    if (source == null) {
      return;
    }
    final bytes = await ref.read(photoPickerProvider).pick(source);
    if (bytes == null) {
      return;
    }
    try {
      await _send.addPhoto(bytes);
    } on PhotoUnusable {
      messenger.showSnackBar(SnackBar(content: Text(l.parcelPhotoUnreadable)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final s = ref.watch(sendControllerProvider);
    final config = ref.watch(parcelConfigProvider).value;
    final max = ref.watch(parcelConfigMaxDeclaredProvider);
    final show = s.attempted.contains(SendStep.item);
    final errors = show
        ? itemErrors(s, maxDeclared: max)
        : const <String, FieldError>{};

    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        SendSection(
          title: l.parcelSizeTitle,
          children: [
            for (final size in ParcelSize.choices)
              _SizeCard(
                size: size,
                selected: s.size == size,
                from: config?.baseFee(size),
                onTap: () => _send.setSize(size),
              ),
            if (errors.containsKey('size')) GroupError(l.parcelSizeRequired),
          ],
        ),
        SendSection(
          title: l.parcelDescription,
          children: [
            AgTextField(
              key: const ValueKey('item-description'),
              label: l.parcelDescription,
              hint: l.parcelDescriptionHint,
              controller: _description,
              maxLength: ParcelLimits.description,
              maxLines: 3,
              error: errors.containsKey('description')
                  ? l.parcelDescriptionRequired
                  : null,
              onChanged: (v) => _send.setItem(description: v),
            ),
          ],
        ),
        SendSection(
          title: l.parcelPhotos,
          children: [
            Text(
              l.parcelPhotosHelper(ParcelLimits.photos),
              style: Theme.of(context).textTheme.bodySmall!
                  .copyWith(color: AdamaGoColors.of(context).textSecondary),
            ),
            _PhotoRow(
              photos: s.photos,
              onAdd: s.photos.length < ParcelLimits.photos
                  ? () => unawaited(_addPhoto())
                  : null,
              onRetry: (id) => unawaited(_send.retryPhoto(id)),
              onRemove: _send.removePhoto,
            ),
            if (errors.containsKey('photos'))
              GroupError(l.parcelPhotosUploading),
          ],
        ),
        SendSection(
          title: l.parcelDeclaredValue,
          children: [
            AgTextField(
              key: const ValueKey('item-value'),
              label: l.parcelDeclaredValue,
              controller: _value,
              hint: '0',
              prefixText: 'ETB  ',
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              inputFormatters: [
                FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
              ],
              helper: max == null
                  ? l.parcelDeclaredValueHelperNoMax
                  : l.parcelDeclaredValueHelper(formatMoney(context, max)),
              error: switch (errors['value']) {
                FieldError.tooHigh => l.parcelDeclaredValueTooHigh(
                  formatMoney(context, max!),
                ),
                null => null,
                _ => l.parcelDeclaredValueRequired,
              },
              onChanged: (v) => _send.setItem(declaredValue: v),
            ),
          ],
        ),
        _ProhibitedItems(
          confirmed: s.prohibitedConfirmed,
          showError: errors.containsKey('prohibited'),
          onChanged: (v) => _send.setItem(prohibitedConfirmed: v),
        ),
      ],
    );
  }
}

class _SizeCard extends StatelessWidget {
  const _SizeCard({
    required this.size,
    required this.selected,
    required this.onTap,
    this.from,
  });

  final ParcelSize size;
  final bool selected;
  final VoidCallback onTap;
  final Money? from;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final price = from;
    return Semantics(
      selected: selected,
      button: true,
      child: AgCard(
        key: ValueKey('size-${size.name}'),
        highlighted: selected,
        onTap: onTap,
        padding: const EdgeInsets.all(AdamaGoSpace.s12),
        child: Row(
          children: [
            Icon(
              parcelSizeIcon(size),
              size: 36,
              color: selected ? c.action : c.brand,
            ),
            const SizedBox(width: AdamaGoSpace.s12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(parcelSizeLabel(l, size), style: text.titleSmall),
                  Text(parcelSizeExamples(l, size), style: text.bodySmall),
                  Text(
                    parcelSizeLimits(l, size),
                    style: text.bodySmall!.copyWith(color: c.textSecondary),
                  ),
                  if (price != null)
                    Text(
                      l.parcelSizeFrom(formatMoney(context, price)),
                      style: AdamaGoText.tabular(text.labelSmall!),
                    ),
                ],
              ),
            ),
            Icon(selected ? AgIcons.checkCircle : null, color: c.action),
          ],
        ),
      ),
    );
  }
}

class _PhotoRow extends StatelessWidget {
  const _PhotoRow({
    required this.photos,
    required this.onAdd,
    required this.onRetry,
    required this.onRemove,
  });

  final List<PhotoSlot> photos;
  final VoidCallback? onAdd;
  final ValueChanged<int> onRetry;
  final ValueChanged<int> onRemove;

  static const _size = 88.0;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final add = onAdd;
    return Wrap(
      spacing: AdamaGoSpace.s8,
      runSpacing: AdamaGoSpace.s8,
      children: [
        for (final (i, p) in photos.indexed)
          SizedBox(
            key: ValueKey('photo-${p.id}'),
            width: _size,
            height: _size,
            child: Stack(
              fit: StackFit.expand,
              children: [
                Semantics(
                  label: l.parcelPhotoSemantics(i + 1),
                  image: true,
                  child: ClipRRect(
                    borderRadius: AdamaGoRadius.chipAll,
                    child: Image.memory(p.bytes, fit: BoxFit.cover),
                  ),
                ),
                if (p.uploading)
                  ColoredBox(
                    color: c.surface.withValues(alpha: 0.6),
                    child: Center(
                      child: Semantics(
                        label: l.parcelPhotoUploading,
                        child: const CircularProgressIndicator(),
                      ),
                    ),
                  ),
                if (p.failed)
                  Material(
                    color: c.surface.withValues(alpha: 0.8),
                    child: InkWell(
                      onTap: () => onRetry(p.id),
                      child: Tooltip(
                        message: l.parcelPhotoFailed,
                        child: Icon(AgIcons.arrowClockwise, color: c.error),
                      ),
                    ),
                  ),
                Positioned(
                  top: 0,
                  right: 0,
                  child: IconButton(
                    tooltip: l.parcelRemovePhoto,
                    visualDensity: VisualDensity.compact,
                    style: IconButton.styleFrom(backgroundColor: c.surface),
                    onPressed: () => onRemove(p.id),
                    icon: const Icon(AgIcons.x, size: 16),
                  ),
                ),
              ],
            ),
          ),
        if (add != null)
          SizedBox(
            // Grows with the text size so the label still fits.
            width: MediaQuery.textScalerOf(context).scale(_size),
            height: MediaQuery.textScalerOf(context).scale(_size),
            child: OutlinedButton(
              key: const ValueKey('add-photo'),
              onPressed: add,
              style: OutlinedButton.styleFrom(
                padding: EdgeInsets.zero,
                shape: const RoundedRectangleBorder(
                  borderRadius: AdamaGoRadius.chipAll,
                ),
              ),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Icon(AgIcons.camera),
                  Text(
                    l.parcelAddPhoto,
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.labelSmall,
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

/// What may not be sent, and the box the sender must tick.
class _ProhibitedItems extends StatelessWidget {
  const _ProhibitedItems({
    required this.confirmed,
    required this.showError,
    required this.onChanged,
  });

  final bool confirmed;
  final bool showError;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final items = [
      l.parcelProhibitedMoney,
      l.parcelProhibitedWeapons,
      l.parcelProhibitedDrugs,
      l.parcelProhibitedDangerous,
      l.parcelProhibitedLive,
      l.parcelProhibitedIllegal,
    ];
    return AgCard(
      highlighted: showError,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(AgIcons.prohibit, color: c.error),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: Semantics(
                  header: true,
                  child: Text(l.parcelProhibitedTitle, style: text.titleMedium),
                ),
              ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          for (final item in items)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(AgIcons.xCircle, size: 18, color: c.textSecondary),
                  const SizedBox(width: AdamaGoSpace.s8),
                  Expanded(child: Text(item, style: text.bodyMedium)),
                ],
              ),
            ),
          const SizedBox(height: AdamaGoSpace.s8),
          Text(
            l.parcelProhibitedWarning,
            style: text.bodySmall!.copyWith(color: c.textSecondary),
          ),
          const Divider(height: AdamaGoSpace.s24),
          CheckboxListTile(
            key: const ValueKey('prohibited-confirm'),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: confirmed,
            onChanged: (v) => onChanged(v ?? false),
            title: Text(l.parcelProhibitedConfirm, style: text.titleSmall),
            isError: showError,
          ),
          if (showError) GroupError(l.parcelProhibitedRequired),
        ],
      ),
    );
  }
}
