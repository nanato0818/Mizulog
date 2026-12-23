import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/cloud/calibration.dart';

void main() {
  test(
    'two-point and intermediate calibration match the firmware interpolation',
    () {
      final points = <Map<String, num>>[
        {'mm': 200, 'percent': 100},
        {'mm': 500, 'percent': 60},
        {'mm': 800, 'percent': 0},
      ];
      expect(calibrationError(points), isNull);
      expect(calibrationPreview(points, 650), 30);
      expect(calibrationPreview(points, 900), isNull);
    },
  );
  test(
    'reject reversed or invalid calibration and do not invent empty values',
    () {
      expect(
        calibrationError([
          {'mm': 800, 'percent': 100},
          {'mm': 200, 'percent': 0},
        ]),
        isNotNull,
      );
      expect(
        calibrationError([
          {'mm': double.nan, 'percent': 100},
          {'mm': 800, 'percent': 0},
        ]),
        isNotNull,
      );
    },
  );
  testWidgets(
    'edit opens passcode and only successful verification unlocks fields',
    (tester) async {
      final client = UnlockCalibrationClient();
      await tester.pumpWidget(
        MaterialApp(
          home: CalibrationEditor(
            client: client,
            tankId: 'tank-1',
            name: '第1水槽',
          ),
        ),
      );
      await tester.tap(find.text('編集'));
      await tester.pumpAndSettle();
      expect(find.text('パスコード'), findsOneWidget);
      await tester.enterText(
        find.byKey(const ValueKey('calibration-passcode')),
        '0000',
      );
      await tester.tap(find.text('解除'));
      await tester.pumpAndSettle();
      expect(find.text('確認してください'), findsOneWidget);
      expect(client.signedIn, isFalse);
      await tester.enterText(
        find.byKey(const ValueKey('calibration-passcode')),
        '0818',
      );
      await tester.tap(find.text('解除'));
      await tester.pumpAndSettle();
      expect(client.signedIn, isTrue);
      expect(find.text('保存'), findsOneWidget);
      expect(find.text('管理者ログイン'), findsNothing);
      expect(
        tester
            .widgetList<TextField>(find.byType(TextField))
            .every((f) => f.enabled == true),
        isTrue,
      );
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(milliseconds: 500));
    },
  );
  testWidgets(
    'background refresh does not silently adopt a conflicting edit revision',
    (tester) async {
      final client = ConcurrentCalibrationClient();
      await tester.pumpWidget(
        MaterialApp(
          home: CalibrationEditor(
            client: client,
            tankId: 'tank-1',
            name: '水槽01',
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).first, '900');
      client.revision = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb';
      await tester.pump(const Duration(seconds: 11));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('保存'));
      await tester.tap(find.text('保存'));
      await tester.pumpAndSettle();
      expect(
        (client.submitted as Map)['expectedRevision'],
        'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
      );
      expect(((client.submitted as Map)['points'] as List).last['mm'], 900);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets(
    'editor shows empty/full fields and disables capture and write before login',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: CalibrationEditor(
            client: CalibrationClient('https://example.invalid'),
            tankId: 'tank-1',
            name: '水槽01',
          ),
        ),
      );
      expect(find.text('空'), findsOneWidget);
      expect(find.text('満水'), findsOneWidget);
      expect(find.text('編集'), findsOneWidget);
      final captures = tester.widgetList<TextButton>(
        find.widgetWithText(TextButton, '今の値'),
      );
      expect(captures.every((b) => b.onPressed == null), isTrue);
      expect(find.text('保存'), findsNothing);
      expect(find.textContaining('センサーから'), findsNothing);
      expect(
        tester
            .widgetList<TextField>(find.byType(TextField))
            .every((f) => f.enabled == false),
        isTrue,
      );
      await tester.pumpWidget(const SizedBox());
    },
  );
}

// Keep an editor's original revision even when background status polling sees a newer edit.
class ConcurrentCalibrationClient extends CalibrationClient {
  ConcurrentCalibrationClient() : super('https://example.invalid');
  String revision = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  Object? submitted;
  @override
  bool get signedIn => true;
  @override
  Future<Map<String, dynamic>> request({Object? body}) async {
    if (body != null) {
      submitted = body;
      throw Exception('別の画面で校正が変更されました');
    }
    return {
      'tanks': [
        {
          'tankId': 'tank-1',
          'desired': {
            'revision': revision,
            'status': 'pending',
            'points': [
              {'mm': 200, 'percent': 100},
              {'mm': 800, 'percent': 0},
            ],
          },
          'measurement': {
            'distanceMm': 500,
            'measuredAt': DateTime.now().millisecondsSinceEpoch ~/ 1000,
            'fresh': true,
          },
        },
      ],
    };
  }
}

class UnlockCalibrationClient extends ConcurrentCalibrationClient {
  bool unlocked = false;
  @override
  bool get signedIn => unlocked;
  @override
  Future<void> unlock(String passcode) async {
    if (passcode != '0818') throw Exception('invalid');
    unlocked = true;
  }
}
