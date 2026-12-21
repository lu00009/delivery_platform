import 'package:flutter/widgets.dart';

import '../l10n/gen/core_localizations.dart';
import '../models/parcel.dart';
import 'chips_and_pills.dart';
import 'icons.dart';

// AdamaGo Send labels shared by the customer and courier apps. The size
// limits are the platform's published rules (the API prices by size only).

/// "Envelope", "Small", "Medium", "Large".
String parcelSizeLabel(CoreLocalizations l, ParcelSize size) => switch (size) {
  ParcelSize.envelope => l.parcelSizeEnvelope,
  ParcelSize.small => l.parcelSizeSmall,
  ParcelSize.medium => l.parcelSizeMedium,
  ParcelSize.large => l.parcelSizeLarge,
  ParcelSize.unknown => l.parcelSizeUnknown,
};

/// What fits, e.g. "Documents, cards, keys".
String parcelSizeExamples(CoreLocalizations l, ParcelSize size) =>
    switch (size) {
      ParcelSize.envelope => l.parcelSizeEnvelopeExamples,
      ParcelSize.small => l.parcelSizeSmallExamples,
      ParcelSize.medium => l.parcelSizeMediumExamples,
      ParcelSize.large => l.parcelSizeLargeExamples,
      ParcelSize.unknown => '',
    };

/// Weight and dimensions, e.g. "Up to 5 kg · 35 × 25 × 15 cm".
String parcelSizeLimits(CoreLocalizations l, ParcelSize size) =>
    switch (size) {
      ParcelSize.envelope => l.parcelSizeEnvelopeLimits,
      ParcelSize.small => l.parcelSizeSmallLimits,
      ParcelSize.medium => l.parcelSizeMediumLimits,
      ParcelSize.large => l.parcelSizeLargeLimits,
      ParcelSize.unknown => '',
    };

IconData parcelSizeIcon(ParcelSize size) => switch (size) {
  ParcelSize.envelope => AgIcons.envelopeSimple,
  ParcelSize.small || ParcelSize.unknown => AgIcons.package,
  ParcelSize.medium => AgIcons.backpack,
  ParcelSize.large => AgIcons.suitcaseRolling,
};

/// Why the courier refused the parcel at pickup.
String refusalReasonLabel(CoreLocalizations l, RefusalReason reason) =>
    switch (reason) {
      RefusalReason.prohibited => l.parcelRefusalProhibited,
      RefusalReason.tooLarge => l.parcelRefusalTooLarge,
      RefusalReason.notAsDescribed => l.parcelRefusalNotAsDescribed,
      RefusalReason.senderAbsent => l.parcelRefusalSenderAbsent,
      RefusalReason.unknown => l.parcelRefusalUnknown,
    };

/// Label, icon and tone of a parcel status (like `orderStatusStyle`).
(String, IconData, StatusTone) parcelStatusStyle(
  CoreLocalizations l,
  ParcelStatus status,
) => switch (status) {
  ParcelStatus.pendingPayment => (
    l.parcelStatusPendingPayment,
    AgIcons.hourglass,
    StatusTone.warning,
  ),
  ParcelStatus.searchingCourier => (
    l.parcelStatusSearchingCourier,
    AgIcons.magnifyingGlass,
    StatusTone.info,
  ),
  ParcelStatus.courierAssigned => (
    l.parcelStatusCourierAssigned,
    AgIcons.motorcycle,
    StatusTone.info,
  ),
  ParcelStatus.courierAtPickup => (
    l.parcelStatusCourierAtPickup,
    AgIcons.mapPin,
    StatusTone.info,
  ),
  ParcelStatus.pickedUp => (
    l.parcelStatusPickedUp,
    AgIcons.package,
    StatusTone.info,
  ),
  ParcelStatus.onTheWay => (
    l.parcelStatusOnTheWay,
    AgIcons.motorcycle,
    StatusTone.info,
  ),
  ParcelStatus.atDropoff => (
    l.parcelStatusAtDropoff,
    AgIcons.mapPin,
    StatusTone.info,
  ),
  ParcelStatus.delivered => (
    l.parcelStatusDelivered,
    AgIcons.checkCircle,
    StatusTone.success,
  ),
  ParcelStatus.returning => (
    l.parcelStatusReturning,
    AgIcons.arrowUUpLeft,
    StatusTone.warning,
  ),
  ParcelStatus.returned => (
    l.parcelStatusReturned,
    AgIcons.arrowUUpLeft,
    StatusTone.neutral,
  ),
  ParcelStatus.refusedAtPickup => (
    l.parcelStatusRefusedAtPickup,
    AgIcons.prohibit,
    StatusTone.error,
  ),
  ParcelStatus.cancelled => (
    l.parcelStatusCancelled,
    AgIcons.xCircle,
    StatusTone.error,
  ),
  ParcelStatus.failed => (
    l.parcelStatusFailed,
    AgIcons.warningCircle,
    StatusTone.error,
  ),
  ParcelStatus.unknown => (
    l.parcelStatusUnknown,
    AgIcons.arrowClockwise,
    StatusTone.neutral,
  ),
};
