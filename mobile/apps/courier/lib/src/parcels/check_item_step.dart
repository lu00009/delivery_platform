import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/part2_common.dart';
import '../widgets/photo_field.dart';
import 'parcel_controller.dart';
import 'parcel_models.dart';

/// "Check item", at the pickup: the size the sender chose (with its limits)
/// and their description, a photo of the parcel (required), then either
/// "Looks right" (the pickup code comes next) or "Refuse" with a reason.
class CheckItemStep extends ConsumerStatefulWidget {
  const CheckItemStep({super.key, required this.parcel, required this.busy});

  final CourierParcel parcel;

  /// A step call is in flight: nothing can be pressed.
  final bool busy;

  @override
  ConsumerState<CheckItemStep> createState() => _CheckItemStepState();
}

class _CheckItemStepState extends ConsumerState<CheckItemStep> {
  PhotoValue _photo = const NoPhoto();

  String? get _photoKey => switch (_photo) {
    PhotoUploaded(:final objectKey) => objectKey,
    _ => null,
  };

  Future<void> _refuse() async {
    final s = ref.read(courierStringsProvider);
    final l = context.l10n;
    final reason = await showAgBottomSheet<RefusalReason>(
      context: context,
      title: s.parcelRefuseTitle,
      body: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16),
            child: Text(s.parcelRefuseBody),
          ),
          for (final r in refusalReasons)
            Builder(
              builder: (context) => ListTile(
                key: ValueKey('refuse-${r.name}'),
                title: Text(refusalReasonLabel(l, r)),
                onTap: () => Navigator.of(context).pop(r),
              ),
            ),
        ],
      ),
    );
    if (reason != null && mounted) {
      await ref
          .read(parcelControllerProvider.notifier)
          .refuse(reason, photoKey: _photoKey);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final theme = Theme.of(context).textTheme;
    final parcel = widget.parcel;
    final key = _photoKey;
    final busy = widget.busy;
    return Column(
      key: const ValueKey('check-item'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(s.parcelCheckTitle, style: theme.titleMedium),
        Text(s.parcelCheckHint, style: theme.bodySmall),
        const SizedBox(height: AdamaGoSpace.s12),
        AgCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Icon(parcelSizeIcon(parcel.size), color: c.brand),
                  const SizedBox(width: AdamaGoSpace.s8),
                  Expanded(
                    child: Text(
                      parcelSizeLabel(l, parcel.size),
                      key: const ValueKey('check-size'),
                      style: theme.titleSmall,
                    ),
                  ),
                ],
              ),
              Text(
                parcelSizeLimits(l, parcel.size),
                key: const ValueKey('check-limits'),
                style: theme.bodySmall,
              ),
              const SizedBox(height: AdamaGoSpace.s8),
              Text(s.parcelDescriptionLabel, style: theme.bodySmall),
              Text(
                parcel.description,
                key: const ValueKey('check-description'),
                style: theme.bodyLarge,
              ),
              if (parcel.declaredValueSantim > 0) ...[
                const SizedBox(height: AdamaGoSpace.s8),
                Text(s.parcelDeclaredValueLabel, style: theme.bodySmall),
                MoneyText(
                  Money(parcel.declaredValueSantim),
                  key: const ValueKey('check-declared-value'),
                  style: theme.bodyLarge,
                ),
              ],
              if (parcel.photoUrls.isNotEmpty) ...[
                const SizedBox(height: AdamaGoSpace.s8),
                Text(s.parcelSenderPhotosLabel, style: theme.bodySmall),
                const SizedBox(height: AdamaGoSpace.s4),
                SizedBox(
                  height: 96,
                  child: ListView.separated(
                    key: const ValueKey('check-sender-photos'),
                    scrollDirection: Axis.horizontal,
                    itemCount: parcel.photoUrls.length,
                    separatorBuilder: (_, _) =>
                        const SizedBox(width: AdamaGoSpace.s8),
                    itemBuilder: (context, i) => Semantics(
                      button: true,
                      label: s.parcelSenderPhotosLabel,
                      child: InkWell(
                        key: ValueKey('check-sender-photo-$i'),
                        borderRadius: AdamaGoRadius.cardAll,
                        onTap: () => unawaited(
                          showAgPhoto(context, parcel.photoUrls[i]),
                        ),
                        child: AgImage(
                          url: parcel.photoUrls[i],
                          placeholderIcon: AgIcons.package,
                          size: 96,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        PhotoField(
          keyPrefix: 'check-photo',
          purpose: UploadPurpose.parcelCourierPhoto,
          prompt: s.parcelCheckPhotoPrompt,
          enabled: !busy,
          onChanged: (v) => setState(() => _photo = v),
        ),
        if (key == null)
          Padding(
            padding: const EdgeInsets.only(top: AdamaGoSpace.s4),
            child: Text(
              s.parcelCheckPhotoRequired,
              key: const ValueKey('check-photo-required'),
              style: theme.bodySmall,
            ),
          ),
        const SizedBox(height: AdamaGoSpace.s12),
        AgButton(
          key: const ValueKey('check-ok'),
          label: s.parcelCheckOk,
          size: AgButtonSize.large,
          onPressed: key == null || busy
              ? null
              : () => ref
                    .read(parcelControllerProvider.notifier)
                    .itemChecked(key),
        ),
        const SizedBox(height: AdamaGoSpace.s8),
        AgButton(
          key: const ValueKey('check-refuse'),
          label: s.parcelRefuse,
          variant: AgButtonVariant.destructive,
          loading:
              ref.watch(parcelControllerProvider.select((p) => p.inFlight)) ==
              ParcelAction.refuse,
          // A refusal may go without a photo (the sender may be absent),
          // but not while one is still uploading.
          onPressed: busy || _photo is PhotoUploading
              ? null
              : () => unawaited(_refuse()),
        ),
      ],
    );
  }
}
