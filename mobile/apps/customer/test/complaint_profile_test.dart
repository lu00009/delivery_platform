import 'package:core/core.dart';
import 'package:customer/src/profile/profile_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/harness.dart';
import 'support/order_harness.dart';

Finder _dialogButton(String label) =>
    find.descendant(of: find.byType(AlertDialog), matching: find.text(label));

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
    testWidgets('shows the name, phone, language and saved addresses', (
      tester,
    ) async {
      await pumpOrderApp(
        tester,
        OrderFakes(),
        location: '/profile',
        signedIn: true,
      );
      expect(find.text('Hana Tesfaye'), findsOneWidget);
      expect(find.text('+251911223344'), findsOneWidget);
      expect(find.text('English'), findsOneWidget);
      expect(find.text('አማርኛ'), findsOneWidget);
      expect(find.text('Afaan Oromoo'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Kebele 04'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
    });

    testWidgets('signed out: no profile shown', (tester) async {
      await pumpOrderApp(tester, OrderFakes(), location: '/profile');
      expect(find.text('Hana Tesfaye'), findsNothing);
    });

    testWidgets('saves the name; an empty name is refused', (tester) async {
      final fakes = OrderFakes();
      await pumpOrderApp(tester, fakes, location: '/profile', signedIn: true);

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
      await pumpOrderApp(tester, fakes, location: '/profile', signedIn: true);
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
