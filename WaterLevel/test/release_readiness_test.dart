import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/cloud/calibration.dart';
import 'package:water_level/app_information.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));
  testWidgets('app information reads version and existing reference only', (
    tester,
  ) async {
    final calls = <String>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      informationChannel,
      (call) async {
        calls.add(call.method);
        if (call.method == 'version') {
          return {'version': '1.0.0', 'build': '3'};
        }
        return null;
      },
    );
    await tester.pumpWidget(const MaterialApp(home: MizulogAboutPage()));
    await tester.pumpAndSettle();
    expect(find.text('1.0.0 (3)'), findsOneWidget);
    expect(find.text('未登録'), findsOneWidget);
    expect(calls, ['version', 'notificationReference']);
    expect((await SharedPreferences.getInstance()).getKeys(), isEmpty);
    await tester.pumpWidget(const SizedBox());
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      informationChannel,
      null,
    );
  });
  test(
    'demo calibration persists locally without contacting an unreachable production URL',
    () async {
      final client = CalibrationClient(
        'https://must-never-be-contacted.invalid',
        demo: true,
      );
      expect(client.signedIn, isTrue);
      await client.request(
        body: {
          'tankId': 'tank-1',
          'points': [
            {'mm': 220, 'percent': 100},
            {'mm': 980, 'percent': 0},
          ],
        },
      );
      final next = await CalibrationClient(
        'https://must-never-be-contacted.invalid',
        demo: true,
      ).request();
      expect(next['tanks'][0]['desired']['points'][1]['mm'], 980);
      expect(CalibrationClient('https://example.invalid').signedIn, isFalse);
      expect((await SharedPreferences.getInstance()).getKeys(), {
        'mizulog.demo.calibration.v1',
      });
    },
  );
  testWidgets(
    'demo editor saves with an explicit demo label and no passcode dialog',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: CalibrationEditor(
            client: CalibrationClient(
              'https://must-never-be-contacted.invalid',
              demo: true,
            ),
            tankId: 'tank-1',
            name: '水槽01',
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('デモ · この端末だけに保存'), findsOneWidget);
      expect(find.text('パスコード'), findsNothing);
      await tester.enterText(find.byType(TextField).first, '950');
      await tester.tap(find.text('保存'));
      await tester.pumpAndSettle();
      expect(find.text('保存しました'), findsOneWidget);
      final state = jsonDecode(
        (await SharedPreferences.getInstance()).getString(
          'mizulog.demo.calibration.v1',
        )!,
      );
      expect(state['tank-1']['points'][1]['mm'], 950);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'privacy and contact are available offline without requesting an identity',
    (tester) async {
      var calls = 0;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        informationChannel,
        (call) async {
          calls++;
          return null;
        },
      );
      await tester.pumpWidget(
        const MaterialApp(home: MizulogInformationPage(page: 'privacy')),
      );
      await tester.pumpAndSettle();
      expect(find.text('プライバシーポリシー'), findsOneWidget);
      expect(find.textContaining('pxiaxiang@gmail.com'), findsOneWidget);
      expect(calls, 0);
      await tester.pumpWidget(const SizedBox());
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        informationChannel,
        null,
      );
    },
  );
}
