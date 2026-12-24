import 'package:core/core.dart';
import 'package:customer/src/profile/profile_screen.dart';
import 'package:customer/src/profile/theme_settings_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/harness.dart';
import 'support/order_harness.dart';

Finder _dialogButton(String label) =>
    find.descendant(of: find.byType(AlertDialog), matching: find.text(label));

class _SignedInSession extends SessionController {
  @override
  SessionState build() => const SignedIn(
    AuthUser(
      id: 'u1',
      phone: '+251911223344',
      phoneVerified: true,
      role: UserRole.customer,
      status: UserStatus.active,
      fullName: 'Hana Tesfaye Gebremariam',
    ),
  );
}

void main() {
  group('complaint', () {
    testWidgets('needs a category and a description, then sends both with '
        'the order', (tester) async {
      final fakes = OrderFakes(
        orders: FakeOrderApi(orders: {'o1': orderDetail()}),
      );
      final (router, _) = await pumpOrderApp(
        tester,
        fakes,
        location: '/orders/o1',
      );
      await tester.scrollUntilVisible(
        find.text('Report a problem'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.text('Report a problem'));
      await tester.pumpAndSettle();
      expect(find.text('About order #AD-7K3Q9'), findsOneWidget);

      await tester.tap(find.text('Send'));
      await pumpABit(tester);
      expect(find.text('Choose what went wrong.'), findsOneWidget);
      expect(find.text('Please describe the problem.'), findsOneWidget);
      expect(fakes.complaints.calls, isEmpty);

      await tester.tap(find.text('Missing or wrong items'));
      await tester.pump();
      await tester.enterText(find.byType(TextField), ' No fries in the bag ');
      await tester.pump();
      await tester.tap(find.text('Send'));
      await tester.pumpAndSettle();

      expect(fakes.complaints.calls, [
        (
          category: ComplaintCategory.missingOrWrongItems,
          description: 'No fries in the bag',
          orderId: 'o1',
        ),
      ]);
      expect(
        find.text('Thanks. Our support team will look into it.'),
        findsOneWidget,
      );
      expect(router.state.matchedLocation, '/orders/o1');
    });

    testWidgets('payouts are not a customer category', (tester) async {
      await pumpOrderApp(
        tester,
        OrderFakes(),
        location: '/orders/o1/complaint',
      );
      expect(find.text('Late delivery'), findsOneWidget);
      expect(find.textContaining('ayout'), findsNothing);
    });
  });

  group('profile', () {
    testWidgets('shows who is signed in and opens each page', (tester) async {
      final (router, _) = await pumpOrderApp(
        tester,
        OrderFakes(),
        location: '/profile',
        signedIn: true,
      );
      expect(find.text('Hi,'), findsOneWidget);
      expect(find.text('Hana Tesfaye'), findsOneWidget);
      expect(find.text('H'), findsOneWidget);
      expect(find.text('+251911223344'), findsOneWidget);
      // The current language, on its row.
      expect(find.text('English'), findsOneWidget);

      for (final (label, path, content) in [
        ('Edit profile', '/profile/edit', 'Save'),
        ('My orders', '/orders', 'No orders yet'),
        ('Saved addresses', '/profile/addresses', 'Kebele 04'),
        ('Language', '/profile/language', 'Afaan Oromoo'),
        ('Appearance', '/profile/theme', 'Dark'),
        ('Report a problem', '/profile/help', 'What went wrong?'),
      ]) {
        await tester.tap(find.text(label));
        await tester.pumpAndSettle();
        expect(router.state.matchedLocation, path);
        expect(find.text(content), findsOneWidget);
        router.pop();
        await tester.pumpAndSettle();
      }
      expect(router.state.matchedLocation, '/profile');
    });

    testWidgets('appearance: picks light or dark and keeps the choice', (
      tester,
    ) async {
      final (router, container) = await pumpOrderApp(
        tester,
        OrderFakes(),
        location: '/profile',
        signedIn: true,
      );
      expect(container.read(themeModeProvider), ThemeMode.system);
      expect(find.text('Use device setting'), findsOneWidget);

      await tester.tap(find.text('Appearance'));
      await tester.pumpAndSettle();
      for (final (label, mode) in [
        ('Light', ThemeMode.light),
        ('Dark', ThemeMode.dark),
      ]) {
        await tester.tap(find.text(label));
        await tester.pumpAndSettle();
        expect(container.read(themeModeProvider), mode);
      }
      router.pop();
      await tester.pumpAndSettle();
      expect(find.text('Dark'), findsOneWidget);

      // Read again from storage, like after a restart.
      container.invalidate(themeModeProvider);
      expect(container.read(themeModeProvider), ThemeMode.dark);
    });

    testWidgets('help sends a complaint without an order', (tester) async {
      final fakes = OrderFakes();
      await pumpOrderApp(
        tester,
        fakes,
        location: '/profile/help',
        signedIn: true,
      );
      await tester.tap(find.text('Problem with the app'));
      await tester.pump();
      await tester.enterText(find.byType(TextField), 'The map is blank');
      await tester.tap(find.text('Send'));
      await tester.pumpAndSettle();
      expect(fakes.complaints.calls, [
        (
          category: ComplaintCategory.appProblem,
          description: 'The map is blank',
          orderId: null,
        ),
      ]);
    });

    for (final language in ['en', 'am', 'om']) {
      for (final scale in [1.0, 2.0]) {
        testWidgets('lays out ($language at $scale)', (tester) async {
          await pumpCustomer(
            tester,
            home: const ProfileScreen(),
            language: language,
            textScale: scale,
            extraOverrides: [
              sessionProvider.overrideWith(_SignedInSession.new),
            ],
          );
          expect(find.text('Hana Tesfaye Gebremariam'), findsOneWidget);
          await tester.drag(find.byType(ListView), const Offset(0, -600));
          await tester.pumpAndSettle();
        });
      }
    }

    for (final language in ['en', 'am', 'om']) {
      testWidgets('appearance lays out ($language at 2.0)', (tester) async {
        await pumpCustomer(
          tester,
          home: const ThemeSettingsScreen(),
          language: language,
          textScale: 2,
        );
        expect(find.byType(RadioListTile<ThemeMode>), findsNWidgets(3));
      });
    }

    testWidgets('signed out: no profile shown', (tester) async {
      await pumpOrderApp(tester, OrderFakes(), location: '/profile');
      expect(find.text('Hana Tesfaye'), findsNothing);
    });

    testWidgets('saves the name; an empty name is refused', (tester) async {
      final fakes = OrderFakes();
      await pumpOrderApp(
        tester,
        fakes,
        location: '/profile/edit',
        signedIn: true,
      );

      await tester.enterText(find.byType(TextField).first, '   ');
      await tester.tap(find.text('Save'));
      await pumpABit(tester);
      expect(find.text('Enter your name.'), findsOneWidget);
      expect(fakes.log, isEmpty);

      await tester.enterText(find.byType(TextField).first, ' Hana T. ');
      await tester.tap(find.text('Save'));
      await pumpABit(tester);
      expect(fakes.log, ['name Hana T.']);
      expect(find.text('Name saved.'), findsOneWidget);
    });

    testWidgets('deletes a saved address after confirming', (tester) async {
      final fakes = OrderFakes(addresses: FakeAddressApi([address('a1')]));
      await pumpOrderApp(
        tester,
        fakes,
        location: '/profile/addresses',
        signedIn: true,
      );
      await tester.scrollUntilVisible(
        find.byTooltip('Delete'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.byTooltip('Delete'));
      await tester.pumpAndSettle();
      await tester.tap(_dialogButton('Delete'));
      await tester.pumpAndSettle();

      expect(fakes.addresses.deleted, ['a1']);
      expect(find.text('You have no saved addresses yet.'), findsOneWidget);
    });

    testWidgets('account deletion: sends a support request after confirming', (
      tester,
    ) async {
      final fakes = OrderFakes();
      await pumpOrderApp(tester, fakes, location: '/profile', signedIn: true);
      await tester.scrollUntilVisible(
        find.text('Delete my account'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.ensureVisible(find.text('Delete my account'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Delete my account'));
      await tester.pumpAndSettle();
      expect(find.text('Delete your account?'), findsOneWidget);

      // Cancel sends nothing.
      await tester.tap(_dialogButton('Cancel'));
      await tester.pumpAndSettle();
      expect(fakes.complaints.calls, isEmpty);

      await tester.tap(find.text('Delete my account'));
      await tester.pumpAndSettle();
      await tester.tap(_dialogButton('Send request'));
      await tester.pumpAndSettle();

      expect(fakes.complaints.calls, [
        (
          category: ComplaintCategory.other,
          description: accountDeletionRequestText,
          orderId: null,
        ),
      ]);
      expect(
        find.text('Request sent. Our support team will contact you.'),
        findsOneWidget,
      );
    });

    testWidgets('sign out after confirming', (tester) async {
      final fakes = OrderFakes();
      final (_, container) = await pumpOrderApp(
        tester,
        fakes,
        location: '/profile',
        signedIn: true,
      );
      await tester.scrollUntilVisible(
        find.text('Sign out'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.text('Sign out'));
      await tester.pumpAndSettle();
      await tester.tap(_dialogButton('Sign out'));
      // Signed out, the screen shows a spinner until the router leaves it
      // (this harness has no redirect), so it never settles.
      await pumpABit(tester);

      expect(fakes.log, ['logout']);
      expect(container.read(sessionProvider), isA<SignedOut>());
    });
  });
}
