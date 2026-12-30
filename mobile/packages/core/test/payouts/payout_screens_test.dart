import 'package:core/core.dart';
import 'package:core/testing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _SignedOut extends SessionController {
  @override
  SessionState build() => const SignedOut();
}

void main() {
  late FakePayoutApi api;

  setUp(() => api = FakePayoutApi());

  Future<void> pump(
    WidgetTester tester, {
    String location = '/',
    AppLanguage language = AppLanguage.en,
    double textScale = 1,
  }) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    tester.view
      ..physicalSize = const Size(360, 1200)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    tester.platformDispatcher.textScaleFactorTestValue = textScale;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final router = GoRouter(
      initialLocation: location,
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => Scaffold(
            body: AgPagedList<Payout>(
              provider: payoutHistoryProvider(null),
              emptyTitle: 'No payouts yet',
              emptyIcon: AgIcons.wallet,
              onRefresh: () async {},
              header: const Column(
                children: [
                  PayoutBalances(merchantId: null),
                  PayoutOptions(merchantId: null),
                ],
              ),
              item: (p) => PayoutRow(payout: p),
            ),
          ),
        ),
        GoRoute(
          path: payoutAccountPath,
          builder: (_, _) => const PayoutAccountScreen(
            merchantId: null,
            payeeName: 'Abebe Kebede',
          ),
        ),
      ],
    );
    addTearDown(router.dispose);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          sharedPreferencesProvider.overrideWithValue(prefs),
          sessionProvider.overrideWith(_SignedOut.new),
          connectivityProvider.overrideWith((ref) => Stream.value(true)),
          payoutApiProvider.overrideWith((ref, _) => api),
        ],
        child: MaterialApp.router(
          theme: adamaGoThemes(language).light,
          locale: localeOf(language),
          supportedLocales: supportedLocales,
          localizationsDelegates: localizationsDelegates,
          routerConfig: router,
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Finder field(String label) => find.descendant(
    of: find.widgetWithText(AgTextField, label),
    matching: find.byType(TextField),
  );
  final open = find.byKey(const ValueKey('payout-withdraw'));
  final send = find.byKey(const ValueKey('payout-withdraw-send'));

  group('balances', () {
    testWidgets('show available, pending and the next weekly payout', (
      tester,
    ) async {
      api.history = [
        payoutOf(reference: 'FT123', feeSantim: 500),
        payoutOf(id: 'p2', status: PayoutStatus.failed, amountSantim: 7000),
      ];
      await pump(tester);

      expect(find.text('ETB 1,500.00'), findsOneWidget);
      expect(find.text('ETB 200.00'), findsOneWidget);
      expect(
        find.textContaining('Next payout: Mon, Dec 21, 9:00'),
        findsOneWidget,
      );
      expect(find.text('Paid'), findsOneWidget);
      expect(find.textContaining('Reference: FT123'), findsOneWidget);
      expect(find.textContaining('Fee: ETB 5.00'), findsOneWidget);
      expect(find.text('Failed, money returned'), findsOneWidget);
    });

    testWidgets('no account: the button is off and a link adds one', (
      tester,
    ) async {
      api.current = payoutSummaryOf(blocked: WithdrawalBlock.noAccount)
          .copyWith(payoutAccount: null);
      await pump(tester);

      expect(tester.widget<AgButton>(open).onPressed, isNull);
      expect(find.text('Add a payout account to withdraw.'), findsOneWidget);
      await tester.tap(find.text('Add account'));
      await tester.pumpAndSettle();
      expect(find.byType(PayoutAccountScreen), findsOneWidget);
    });

    testWidgets('a changed account says until when withdrawals are paused', (
      tester,
    ) async {
      api.current = payoutSummaryOf(blocked: WithdrawalBlock.accountChanged)
          .copyWith(
            payoutAccount: payoutAccountOf(
              blockedUntil: DateTime.utc(2026, 12, 16, 11),
            ),
          );
      await pump(tester);

      expect(
        find.textContaining('paused until Wed, Dec 16, 2:00'),
        findsOneWidget,
      );
      expect(tester.widget<AgButton>(open).onPressed, isNull);
    });

    testWidgets('an error can be retried', (tester) async {
      api.summaryFailure = const NoConnectionFailure();
      await pump(tester);
      expect(open, findsNothing);

      api.summaryFailure = null;
      await tester.tap(find.text('Try again').first);
      await tester.pumpAndSettle();
      expect(open, findsOneWidget);
    });

    testWidgets('the weekly payout is switched off', (tester) async {
      await pump(tester);
      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();

      expect(api.calls, ['weekly:false']);
      expect(
        find.textContaining('Off. Withdraw whenever you like.'),
        findsOneWidget,
      );
    });

    testWidgets('a refused switch stays on and says why', (tester) async {
      await pump(tester);
      api.failNext = const NoConnectionFailure();
      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();

      expect(tester.widget<Switch>(find.byType(Switch)).value, isTrue);
      expect(find.byType(SnackBar), findsOneWidget);
    });

    for (final language in AppLanguage.values) {
      testWidgets('lay out with 200 % text in ${language.name}', (
        tester,
      ) async {
        api.history = [payoutOf(status: PayoutStatus.failed)];
        await pump(tester, language: language, textScale: 2);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('withdraw', () {
    testWidgets('sends the amount once and shows it on the way', (
      tester,
    ) async {
      api.current = payoutSummaryOf(withdrawalFeeSantim: 500);
      await pump(tester);
      await tester.tap(open);
      await tester.pumpAndSettle();

      // All of it is filled in; the fee is taken out.
      expect(find.text('1500.00'), findsOneWidget);
      expect(find.text('ETB 1,495.00'), findsOneWidget);
      expect(find.text('From ETB 100.00 to ETB 1,500.00.'), findsOneWidget);

      await tester.enterText(field('Amount (ETB)'), '600');
      await tester.pump();
      expect(find.text('ETB 595.00'), findsOneWidget);
      await tester.tap(send);
      await tester.tap(send, warnIfMissed: false);
      await tester.pumpAndSettle();

      expect(api.calls, ['withdraw:60000']);
      expect(send, findsNothing);
      expect(find.text('ETB 900.00'), findsOneWidget);
      expect(find.byKey(const ValueKey('payout-new')), findsOneWidget);
    });

    testWidgets('refuses too little, too much and nonsense', (tester) async {
      await pump(tester);
      await tester.tap(open);
      await tester.pumpAndSettle();
      for (final (typed, error) in [
        ('99.99', 'At least ETB 100.00.'),
        ('1500.01', 'At most ETB 1,500.00.'),
        ('15,50', 'Enter an amount, e.g. 1500.00.'),
      ]) {
        await tester.enterText(field('Amount (ETB)'), typed);
        await tester.tap(send);
        await tester.pump();
        expect(find.text(error), findsOneWidget, reason: typed);
      }
      expect(api.calls, isEmpty);
    });

    testWidgets('a retry keeps its key, another amount gets a new one', (
      tester,
    ) async {
      await pump(tester);
      await tester.tap(open);
      await tester.pumpAndSettle();
      api.failNext = const TimeoutFailure();
      await tester.tap(send);
      await tester.pumpAndSettle();
      expect(find.byType(AgBanner), findsOneWidget);

      api.failNext = const ServerFailure(
        statusCode: 409,
        code: 'AVAILABLE_BALANCE_TOO_LOW',
      );
      await tester.tap(send);
      await tester.pumpAndSettle();
      expect(
        find.text('The amount is larger than your available balance.'),
        findsOneWidget,
      );
      await tester.enterText(field('Amount (ETB)'), '500');
      await tester.tap(send);
      await tester.pumpAndSettle();

      expect(api.withdrawKeys, hasLength(3));
      expect(api.withdrawKeys[1], api.withdrawKeys[0]);
      expect(api.withdrawKeys[2], isNot(api.withdrawKeys[0]));
    });
  });

  group('payout account', () {
    testWidgets('a change is confirmed with the code sent by SMS', (
      tester,
    ) async {
      api.current = payoutSummaryOf(needsOtp: true);
      await pump(tester);
      await tester.tap(find.byKey(const ValueKey('payout-account')));
      await tester.pumpAndSettle();
      await tester.enterText(field('Telebirr phone number'), '0911000099');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Confirm the change'), findsOneWidget);
      expect(api.calls, ['code']);

      api.failNext = const ServerFailure(
        statusCode: 422,
        code: 'OTP_INVALID',
        details: {'attempts_remaining': 4},
      );
      final code = find.descendant(
        of: find.byType(AgOtpInput),
        matching: find.byType(EditableText),
      );
      await tester.enterText(code, '000000');
      await tester.pumpAndSettle();
      expect(find.textContaining('4'), findsWidgets);
      expect(find.text('Confirm the change'), findsOneWidget);

      await tester.enterText(code, '123456');
      await tester.pumpAndSettle();
      expect(
        api.calls.last,
        'account:telebirr:Abebe Kebede:null:null:0911000099:123456',
      );
      expect(find.byType(PayoutAccountScreen), findsNothing);
      expect(find.textContaining('0911000099'), findsOneWidget);
    });

    testWidgets('closing the code sheet changes nothing', (tester) async {
      api.current = payoutSummaryOf(needsOtp: true);
      await pump(tester, location: payoutAccountPath);
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      await tester.tapAt(const Offset(180, 10));
      await tester.pumpAndSettle();

      expect(find.text('Confirm the change'), findsNothing);
      expect(api.calls, ['code']);
      expect(find.text('Save'), findsOneWidget);
    });

    testWidgets('the server can ask for a code the screen did not expect', (
      tester,
    ) async {
      await pump(tester, location: payoutAccountPath);
      api.failNext = const ServerFailure(
        statusCode: 409,
        code: 'PAYOUT_OTP_REQUIRED',
      );
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Confirm the change'), findsOneWidget);
      expect(api.calls.last, 'code');
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('a bank is chosen from the list when there is one', (
      tester,
    ) async {
      api
        ..offered = const PayoutChoices(
          telebirr: false,
          banks: ['Awash Bank', 'Zemen Bank'],
        )
        // Typed before there was a list.
        ..current = payoutSummaryOf().copyWith(
          payoutAccount: payoutAccountOf(
            method: PayoutMethod.bankTransfer,
            bankName: 'CBE',
            accountNumber: '1000123456789',
          ),
        );
      await pump(tester, location: payoutAccountPath);
      expect(find.text('Telebirr'), findsNothing);
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Choose your bank.'), findsNWidgets(2));
      expect(api.calls, isEmpty);

      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Zemen Bank').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(
        api.calls.single,
        'account:bankTransfer:Abebe Kebede:Zemen Bank:1000123456789:null:null',
      );
    });

    testWidgets('an account in another name says what happens', (tester) async {
      api.current = payoutSummaryOf(blocked: WithdrawalBlock.accountUnverified)
          .copyWith(payoutAccount: payoutAccountOf(verified: false));
      await pump(tester, location: payoutAccountPath);
      expect(
        find.textContaining('This account is not in the name Abebe Kebede.'),
        findsOneWidget,
      );
    });
  });
}
