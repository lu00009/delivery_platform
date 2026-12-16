import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// The current time; tests override it.
final clockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// No automatic provider retry: the API client already retries reads on
/// network errors, and screens show the error with a Retry button.
Duration? noRetry(int retryCount, Object error) => null;

/// Today's date in Addis Ababa (UTC+3 all year), at midnight UTC.
DateTime addisToday(DateTime now) {
  final local = now.toUtc().add(addisAbabaOffset);
  return DateTime.utc(local.year, local.month, local.day);
}

/// The courier profile from `GET /couriers/me`; null before registration.
/// The source of truth for the status and whether the courier is online.
final courierProfileProvider =
    AsyncNotifierProvider<CourierProfileController, CourierProfile?>(
      CourierProfileController.new,
      retry: noRetry,
    );

class CourierProfileController extends AsyncNotifier<CourierProfile?> {
  @override
  Future<CourierProfile?> build() {
    // A new sign-in loads its own profile.
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    return ref.read(courierApiProvider).me();
  }

  /// Reloads from the server; keeps showing the old profile meanwhile. An
  /// error is kept only when there was nothing to show.
  Future<void> refresh() async {
    final next = await AsyncValue.guard(ref.read(courierApiProvider).me);
    if (next.hasError && state.hasValue) {
      return;
    }
    state = next;
  }

  /// After a call that returned the profile (create, update, submit).
  void set(CourierProfile profile) => state = AsyncData(profile);

  /// After `POST /courier/online|offline`, which return the shift only.
  void setOnline({required bool online, CourierStatus? status}) {
    final p = state.value;
    if (p != null) {
      state = AsyncData(
        p.copyWith(isOnline: online, status: status ?? p.status),
      );
    }
  }
}

/// Today's earnings (Addis Ababa day).
final todayEarningsProvider = FutureProvider.autoDispose<CourierEarnings>((
  ref,
) {
  final today = addisToday(ref.watch(clockProvider)());
  return ref.watch(courierApiProvider).earningsForDay(today);
}, retry: noRetry);

/// Strings for code that runs outside the widget tree (the tracking
/// notification), in the app's language.
CoreLocalizations appStrings(Ref ref) =>
    lookupCoreLocalizations(localeOf(ref.read(effectiveLanguageProvider)));
