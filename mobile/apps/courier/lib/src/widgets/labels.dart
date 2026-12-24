import 'package:core/core.dart';
import 'package:flutter/widgets.dart';

import '../location/location_tracker.dart';
import '../shift/shift_controller.dart';

String vehicleLabel(CoreLocalizations l, VehicleType v) => switch (v) {
  VehicleType.bicycle => l.courierVehicleBicycle,
  VehicleType.motorbike => l.courierVehicleMotorbike,
  VehicleType.car => l.courierVehicleCar,
  VehicleType.bajaj => l.courierVehicleBajaj,
  VehicleType.onFoot || VehicleType.unknown => l.courierVehicleOnFoot,
};

IconData vehicleIcon(VehicleType v) => switch (v) {
  VehicleType.bicycle => AgIcons.bicycle,
  // Phosphor has no auto rickshaw: a bajaj gets the motorcycle.
  VehicleType.motorbike || VehicleType.bajaj => AgIcons.motorcycle,
  VehicleType.car => AgIcons.car,
  VehicleType.onFoot || VehicleType.unknown => AgIcons.personSimpleWalk,
};

String documentLabel(CoreLocalizations l, CourierDocumentType t) => switch (t) {
  CourierDocumentType.idCard => l.courierDocIdCard,
  CourierDocumentType.drivingLicense => l.courierDocDrivingLicense,
  CourierDocumentType.vehicleRegistration => l.courierDocVehicleRegistration,
  CourierDocumentType.insurance => l.courierDocInsurance,
  CourierDocumentType.vehiclePhoto => l.courierDocVehiclePhoto,
  CourierDocumentType.photo || CourierDocumentType.unknown => l.courierDocPhoto,
};

IconData documentIcon(CourierDocumentType t) => switch (t) {
  CourierDocumentType.photo => AgIcons.userCircle,
  CourierDocumentType.vehiclePhoto => AgIcons.camera,
  _ => AgIcons.identificationCard,
};

String forcedOfflineMessage(CoreLocalizations l, ForcedOfflineReason r) =>
    switch (r) {
      ForcedOfflineReason.suspended => l.courierForcedSuspended,
      ForcedOfflineReason.notApproved => l.courierForcedNotApproved,
      ForcedOfflineReason.server => l.courierForcedServer,
    };

/// Why no orders arrive while online and the location is stale.
String staleMessage(CoreLocalizations l, TrackingProblem? p) => switch (p) {
  TrackingProblem.noConnection => l.courierStaleNoConnection,
  TrackingProblem.serviceDisabled => l.courierStaleServiceOff,
  TrackingProblem.permissionDenied => l.courierStalePermission,
  TrackingProblem.noFix => l.courierStaleNoFix,
  TrackingProblem.serverError || null => l.courierStaleGeneric,
};
