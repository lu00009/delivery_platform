import 'package:core/core.dart';
import 'package:core/testing.dart';
import 'package:courier/src/courier_gate.dart';
import 'package:courier/src/location/location_tracker.dart';
import 'package:courier/src/location/permission_screen.dart';
import 'package:courier/src/location/permissions.dart';
import 'package:courier/src/shift/shift_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'support/part1_fakes.dart';
import 'support/part2_fakes.dart' show FakeDeliveryApi, deliveryOf;

final now = DateTime.utc(2026, 12, 15, 9);

/// The text field of the [AgTextField] labelled [label].
Finder field(String label) => find.descendant(
  of: find.widgetWithText(AgTextField, label),
  matching: find.byType(TextField),
);

void main() {
  group('gate', () {
    testWidgets('a customer account is told to use another number', (
      tester,
    ) async {
      final overrides = await courierOverrides(
        api: FakeCourierApi(),
        session: SignedIn(courierUser.copyWith(role: UserRole.customer)),
      );
      await pumpCourier(tester, const CourierGate(), overrides);
      expect(find.text("This isn't a courier account"), findsOneWidget);
    });

    testWidgets('no profile shows the registration form', (tester) async {
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: FakeCourierApi()),
      );
      expect(find.text('Become a courier'), findsOneWidget);
    });

    testWidgets('a draft shows its documents and blocks submit until all are '
        'uploaded', (tester) async {
      final api = FakeCourierApi(
        courierProfile(
          status: CourierStatus.draft,
          uploaded: [CourierDocumentType.idCard],
        ),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      expect(find.text('National ID card'), findsOneWidget);
      await tester.scrollUntilVisible(find.text('Driving licence'), 200);
      expect(find.text('Driving licence'), findsOneWidget);
      expect(find.text('Uploaded'), findsOneWidget);
      final submit = find.widgetWithText(FilledButton, 'Submit for approval');
      await tester.scrollUntilVisible(submit, 200);
      expect(find.text('Upload every document to submit.'), findsOneWidget);
      expect(tester.widget<FilledButton>(submit).enabled, isFalse);
    });

    testWidgets('a complete draft can be submitted, then shows pending', (
      tester,
    ) async {
      final api = FakeCourierApi(
        courierProfile(
          status: CourierStatus.draft,
          uploaded: [
            CourierDocumentType.idCard,
            CourierDocumentType.photo,
            CourierDocumentType.drivingLicense,
          ],
        ),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      final submit = find.text('Submit for approval');
      await tester.scrollUntilVisible(submit, 200);
      await tester.ensureVisible(submit);
      await tester.pumpAndSettle();
      await tester.tap(submit);
      await tester.pumpAndSettle();
      expect(api.calls, contains('submit'));
      expect(find.text('Application under review'), findsOneWidget);
    });

    testWidgets('a draft without a payout account adds one, then submits', (
      tester,
    ) async {
      final api = FakeCourierApi(
        courierProfile(
          status: CourierStatus.draft,
          uploaded: [
            CourierDocumentType.idCard,
            CourierDocumentType.photo,
            CourierDocumentType.drivingLicense,
          ],
        ),
      );
      final payouts = FakePayoutApi(
        summary: payoutSummaryOf(blocked: WithdrawalBlock.notActive)
            .copyWith(payoutAccount: null),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, payouts: payouts),
      );
      expect(
        find.text('Not added yet. You need it to submit.'),
        findsOneWidget,
      );
      final submit = find.widgetWithText(FilledButton, 'Submit for approval');
      await tester.scrollUntilVisible(submit, 200);
      expect(tester.widget<FilledButton>(submit).enabled, isFalse);

      await tester.scrollUntilVisible(find.text('Add'), -200);
      await tester.tap(find.text('Add'));
      await tester.pumpAndSettle();
      expect(find.text('Payout account'), findsWidgets);
      // The courier's name is filled in; Telebirr is the default.
      expect(find.text('Abebe Kebede'), findsOneWidget);
      await tester.enterText(field('Telebirr phone number'), '0912');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(
        find.text('Enter an Ethiopian mobile number, e.g. 0911234567.'),
        findsOneWidget,
      );

      await tester.tap(find.text('Bank account'));
      await tester.pumpAndSettle();
      await tester.enterText(field('Bank'), 'Awash Bank');
      await tester.enterText(field('Account number'), '0132 4567 8901');
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(
        payouts.calls,
        contains(
          'account:bankTransfer:Abebe Kebede'
          ':Awash Bank:013245678901:null:null',
        ),
      );

      // Back on the application, which can now be submitted.
      expect(find.text('Awash Bank · 013245678901'), findsOneWidget);
      await tester.scrollUntilVisible(submit, 200);
      expect(tester.widget<FilledButton>(submit).enabled, isTrue);
    });

    testWidgets('rejected shows the reason', (tester) async {
      final api = FakeCourierApi(
        courierProfile(
          status: CourierStatus.rejected,
          rejectionReason: 'The ID photo is blurred.',
        ),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      expect(find.text('Application not approved'), findsOneWidget);
      expect(find.text('Reason: The ID photo is blurred.'), findsOneWidget);
      expect(find.text('Update and resubmit'), findsOneWidget);
    });

    testWidgets('sent back to draft: shows the reason, offers three vehicles '
        'and can resubmit', (tester) async {
      final api = FakeCourierApi(
        courierProfile(
          status: CourierStatus.draft,
          vehicle: VehicleType.bicycle,
          rejectionReason: 'Please choose a vehicle type and resubmit',
          uploaded: [CourierDocumentType.idCard, CourierDocumentType.photo],
        ),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      expect(
        find.text('Reason: Please choose a vehicle type and resubmit'),
        findsOneWidget,
      );

      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();
      expect(
        tester.widgetList<AgChip>(find.byType(AgChip)).map((c) => c.label),
        ['Bicycle', 'Motorbike', 'Car'],
      );
      await tester.tap(find.text('Car'));
      await tester.pumpAndSettle();
      await tester.enterText(field('Plate number'), 'AA 3 12345');
      await tester.pumpAndSettle();
      final save = find.text('Save');
      await tester.scrollUntilVisible(
        save,
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(api.profile!.vehicleType, VehicleType.car);

      final submit = find.text('Submit for approval');
      await tester.scrollUntilVisible(submit, 200);
      await tester.tap(submit);
      await tester.pumpAndSettle();
      expect(api.calls, contains('submit'));
      expect(find.text('Application under review'), findsOneWidget);
    });

    testWidgets('suspended cannot go online', (tester) async {
      final api = FakeCourierApi(
        courierProfile(status: CourierStatus.suspended),
      );
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      expect(find.text('Account suspended'), findsOneWidget);
      expect(find.text('Go online'), findsNothing);
    });

    testWidgets('no connection on first load shows the offline state', (
      tester,
    ) async {
      final api = FakeCourierApi()..failNext = const NoConnectionFailure();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api),
      );
      expect(find.byType(AgOfflineState), findsOneWidget);
    });
  });

  group('registration', () {
    testWidgets('validates like the server and asks for a plate only for '
        'motor vehicles', (tester) async {
      final api = FakeCourierApi();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      // The form's list, not the text fields' own scrollables.
      final list = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(
        find.text('Continue'),
        200,
        scrollable: list,
      );
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.text('Enter your full name.'),
        -200,
        scrollable: list,
      );
      expect(find.text('Enter your full name.'), findsOneWidget);
      expect(api.calls.where((c) => c.startsWith('create')), isEmpty);

      await tester.enterText(field('Full name'), 'Chaltu Abdi');
      await tester.tap(find.text('Bicycle'));
      await tester.pumpAndSettle();
      expect(field('Plate number'), findsNothing);

      await tester.tap(find.text('Motorbike'));
      await tester.pumpAndSettle();
      await tester.enterText(field('Plate number'), 'AA 3 12345');
      await tester.enterText(field('National ID number'), 'x');
      await tester.pumpAndSettle();
      expect(
        find.text('Use 4 to 50 letters, digits, spaces, / or -.'),
        findsOneWidget,
      );
      await tester.enterText(field('National ID number'), 'AA123456');
      await tester.pumpAndSettle();
      final go = find.text('Continue');
      await tester.scrollUntilVisible(go, 200, scrollable: list);
      await tester.tap(go);
      await tester.pumpAndSettle();
      expect(api.calls, contains('create:Chaltu Abdi:motorbike:AA 3 12345'));
      // The gate moves on to the documents.
      expect(find.text('Your application'), findsOneWidget);
    });

    /// Sends a complete form that the server refuses with [errors].
    Future<void> sendRefused(
      WidgetTester tester,
      List<Map<String, Object?>> errors,
    ) async {
      final api = FakeCourierApi();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      await tester.enterText(field('Full name'), 'Chaltu Abdi');
      await tester.tap(find.text('Motorbike'));
      await tester.pumpAndSettle();
      await tester.enterText(field('National ID number'), 'AA123456');
      await tester.enterText(field('Plate number'), 'AA 3 12345');
      await tester.pumpAndSettle();
      api.failNext = ServerFailure(
        statusCode: 422,
        code: 'VALIDATION_ERROR',
        details: {'errors': errors},
      );
      final list = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(
        find.text('Continue'),
        200,
        scrollable: list,
      );
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
    }

    testWidgets('says what is missing in each field', (tester) async {
      final api = FakeCourierApi();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      await tester.enterText(field('Full name'), 'Chaltu Abdi');
      final list = find.byType(Scrollable).first;
      final go = find.text('Continue');
      await tester.scrollUntilVisible(go, 200, scrollable: list);
      await tester.tap(go);
      await tester.pumpAndSettle();
      expect(find.text('Choose how you deliver.'), findsOneWidget);
      expect(find.text('Enter your national ID number.'), findsOneWidget);
      expect(
        find.text('Please check the fields marked in red.'),
        findsOneWidget,
      );

      await tester.tap(find.text('Motorbike'));
      await tester.pumpAndSettle();
      expect(find.text('Choose how you deliver.'), findsNothing);
      expect(
        find.text('Enter the plate number of your vehicle.'),
        findsOneWidget,
      );
      expect(api.calls.where((c) => c.startsWith('create')), isEmpty);
    });

    testWidgets('marks the field the server refused until it is changed', (
      tester,
    ) async {
      await sendRefused(tester, [
        {
          'loc': ['body', 'plate_number'],
          'type': 'string_pattern_mismatch',
        },
      ]);
      const plateError = 'Use 2 to 20 letters, digits, spaces or -.';
      expect(find.text(plateError), findsOneWidget);
      expect(
        find.text('Please check the fields marked in red.'),
        findsOneWidget,
      );

      await tester.enterText(field('Plate number'), 'AA 3 54321');
      await tester.pumpAndSettle();
      expect(find.text(plateError), findsNothing);
      expect(find.text('Please check the fields marked in red.'), findsNothing);
    });

    testWidgets('an app older than the server asks for an update', (
      tester,
    ) async {
      await sendRefused(tester, [
        {
          'loc': ['body', 'insurance_policy_number'],
          'type': 'extra_forbidden',
        },
      ]);
      expect(
        find.text('This app is out of date. Please update it, then try again.'),
        findsOneWidget,
      );
      expect(find.text('Please check the fields marked in red.'), findsNothing);
    });
  });

  group('home', () {
    testWidgets('shows the server state and today\'s earnings', (tester) async {
      final api = FakeCourierApi(courierProfile());
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      expect(find.text('Offline'), findsOneWidget);
      expect(find.text('ETB 450.00'), findsOneWidget);
      expect(find.text('3 deliveries'), findsOneWidget);
      expect(find.text('Not paid out yet: ETB 1,200.00'), findsOneWidget);
      expect(api.calls, contains('earnings:2026-12-15'));
    });

    testWidgets('an active delivery shows a way back to it', (tester) async {
      final api = FakeCourierApi(courierProfile());
      final deliveries = FakeDeliveryApi()..current = (() => deliveryOf());
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, deliveries: deliveries, now: now),
      );
      expect(find.text('Delivery AD-7K3Q9 in progress'), findsOneWidget);

      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      expect(find.text('Delivery AD-7K3Q9'), findsOneWidget);
    });

    testWidgets('no active delivery: no banner; earnings opens', (
      tester,
    ) async {
      final api = FakeCourierApi(courierProfile());
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      expect(find.byKey(const ValueKey('active-delivery')), findsNothing);

      await tester.ensureVisible(find.byKey(const ValueKey('see-earnings')));
      await tester.tap(find.byKey(const ValueKey('see-earnings')));
      await tester.pumpAndSettle();
      expect(find.text('Earnings'), findsWidgets);
    });

    testWidgets('going online calls the API and starts tracking', (
      tester,
    ) async {
      final api = FakeCourierApi(courierProfile());
      final fixes = FakeFixSource();
      final overrides = await courierOverrides(
        api: api,
        fixes: fixes,
        now: now,
      );
      await pumpCourier(tester, const CourierGate(), overrides);
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      expect(api.calls, contains('online'));
      expect(find.text('Online'), findsOneWidget);
      expect(fixes.watched, [TrackingMode.idle]);

      await tester.tap(find.text('Go offline'));
      await tester.pumpAndSettle();
      expect(api.calls, contains('offline'));
      expect(find.text('Offline'), findsOneWidget);
    });

    testWidgets('a refused going online keeps showing offline with the '
        'reason', (tester) async {
      final api = FakeCourierApi(courierProfile());
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, now: now),
      );
      api.failNext = const NoConnectionFailure();
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      expect(find.text('Offline'), findsOneWidget);
      expect(find.byType(AgBanner), findsOneWidget);
    });

    testWidgets('during a delivery tracking uses high accuracy', (
      tester,
    ) async {
      final api = FakeCourierApi(courierProfile())..activeOrderId = 'o1';
      final fixes = FakeFixSource();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, fixes: fixes, now: now),
      );
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      expect(fixes.watched.last, TrackingMode.delivering);
      expect(
        find.text('On a delivery: precise location is on.'),
        findsOneWidget,
      );
    });

    testWidgets('a suspension found on refresh stops tracking and says why', (
      tester,
    ) async {
      final api = FakeCourierApi(courierProfile());
      final fixes = FakeFixSource();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, fixes: fixes, now: now),
      );
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      final container = ProviderScope.containerOf(
        tester.element(find.byType(CourierGate)),
      );
      expect(container.read(shiftProvider).tracker.running, isTrue);

      // An admin suspends the courier; the server sets them offline.
      api.profile = api.profile!.copyWith(
        status: CourierStatus.suspended,
        isOnline: false,
      );
      await container.read(shiftProvider.notifier).refresh();
      await tester.pumpAndSettle();
      expect(container.read(shiftProvider).tracker.running, isFalse);
      expect(
        container.read(shiftProvider).forcedOffline,
        ForcedOfflineReason.suspended,
      );
      expect(find.text('Account suspended'), findsOneWidget);
    });

    testWidgets('a location answered 409 suspended takes the courier '
        'offline', (tester) async {
      final api = FakeCourierApi(courierProfile());
      final fixes = FakeFixSource();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, fixes: fixes, now: now),
      );
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      api
        ..profile = api.profile!.copyWith(
          status: CourierStatus.suspended,
          isOnline: false,
        )
        ..failNext = const ServerFailure(
          statusCode: 409,
          code: 'INVALID_COURIER_STATUS',
          details: {'status': 'suspended'},
        );
      fixes.emit(
        Fix(latitude: 8.54, longitude: 39.27, accuracyM: 8, recordedAt: now),
      );
      await tester.pumpAndSettle();
      final container = ProviderScope.containerOf(
        tester.element(find.byType(CourierGate)),
      );
      expect(container.read(shiftProvider).tracker.running, isFalse);
      expect(
        container.read(shiftProvider).forcedOffline,
        ForcedOfflineReason.suspended,
      );
    });

    testWidgets('online without a fresh location says why no orders come', (
      tester,
    ) async {
      var clock = now;
      final api = FakeCourierApi(courierProfile());
      final fixes = FakeFixSource();
      await pumpCourier(
        tester,
        const CourierGate(),
        await courierOverrides(api: api, fixes: fixes, clock: () => clock),
      );
      await tester.tap(find.text('Go online'));
      await tester.pumpAndSettle();
      expect(find.textContaining("You're not receiving orders"), findsNothing);

      // Three minutes later only an old fix arrives: it is dropped.
      clock = now.add(const Duration(minutes: 3));
      fixes.emit(
        Fix(latitude: 8.54, longitude: 39.27, accuracyM: 8, recordedAt: now),
      );
      await tester.pumpAndSettle();
      expect(api.locations, isEmpty);
      expect(
        find.text(
          "You're not receiving orders: your phone can't find your "
          'location. Move to an open area.',
        ),
        findsOneWidget,
      );
    });
  });

  group('permissions', () {
    testWidgets('asks location, then background, then notifications, each '
        'with an explanation', (tester) async {
      final gateway = FakePermissionGateway({
        PermissionStep.location: PermissionAnswer.denied,
        PermissionStep.background: PermissionAnswer.denied,
        PermissionStep.notification: PermissionAnswer.denied,
      });
      final api = FakeCourierApi(courierProfile());
      bool? result;
      final router = GoRouter(
        routes: [
          GoRoute(
            path: '/',
            builder: (context, _) => Scaffold(
              body: TextButton(
                onPressed: () async =>
                    result = await context.push<bool>('/permissions'),
                child: const Text('open'),
              ),
            ),
          ),
          GoRoute(
            path: '/permissions',
            builder: (_, _) => const PermissionScreen(),
          ),
        ],
      );
      final overrides = await courierOverrides(api: api, permissions: gateway);
      tester.view
        ..physicalSize = const Size(360, 800)
        ..devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(
        ProviderScope(
          overrides: overrides,
          child: MaterialApp.router(
            routerConfig: router,
            locale: const Locale('en'),
            supportedLocales: supportedLocales,
            localizationsDelegates: localizationsDelegates,
          ),
        ),
      );
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();

      expect(find.text('Step 1 of 3'), findsOneWidget);
      expect(find.text('Your location'), findsOneWidget);
      expect(
        find.text('Not now'),
        findsNothing,
        reason: 'location is required',
      );
      await tester.tap(find.text('Allow'));
      await tester.pumpAndSettle();

      expect(find.text('Step 2 of 3'), findsOneWidget);
      expect(find.text('Location in the background'), findsOneWidget);
      await tester.tap(find.text('Not now'));
      await tester.pumpAndSettle();

      expect(find.text('Step 3 of 3'), findsOneWidget);
      expect(find.text('Notifications'), findsOneWidget);
      await tester.tap(find.text('Allow'));
      await tester.pumpAndSettle();

      expect(result, isTrue);
      expect(gateway.requested, [
        PermissionStep.location,
        PermissionStep.notification,
      ]);
    });

    testWidgets('a permanently refused location points to the settings', (
      tester,
    ) async {
      final gateway = FakePermissionGateway({
        PermissionStep.location: PermissionAnswer.permanentlyDenied,
      });
      await pumpCourier(
        tester,
        const PermissionScreen(),
        await courierOverrides(api: FakeCourierApi(), permissions: gateway),
      );
      expect(
        find.text('Permission refused. Open settings to allow it.'),
        findsOneWidget,
      );
      expect(find.text('Open settings'), findsOneWidget);
    });
  });
}
