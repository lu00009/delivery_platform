import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// A location to open once the user can see it (e.g. from a tapped push
/// notification). [AdamaGoApp] pushes it as soon as the user is signed in
/// and past the onboarding screens, then clears it.
final deepLinkProvider = NotifierProvider<DeepLinkController, String?>(
  DeepLinkController.new,
);

class DeepLinkController extends Notifier<String?> {
  @override
  String? build() => null;

  void open(String location) => state = location;

  /// Returns the pending location and clears it.
  String? take() {
    final location = state;
    state = null;
    return location;
  }
}

/// The app's root [ScaffoldMessenger], for messages that do not belong to one
/// screen (e.g. a notification received while the app is open).
final rootScaffoldMessengerKey = GlobalKey<ScaffoldMessengerState>();

/// Where a deep link may open by default: anywhere but the splash and
/// sign-in screens.
bool defaultCanOpenDeepLink(String location) =>
    location != '/splash' &&
    !location.startsWith('/sign-in') &&
    !location.startsWith('/add-phone');
