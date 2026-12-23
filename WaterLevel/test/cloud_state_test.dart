import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/cloud/water_cloud.dart';
import 'package:water_level/main.dart';

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  test('sample rejects invalid percentages and distinguishes test data', () {
    final s = WaterSample.fromJson({
      'percent': 45,
      'measuredAt': 1000,
      'source': 'test',
    });
    expect(s.level, .45);
    expect(s.isTest, true);
    expect(s.stale, true);
    expect(
      () => WaterSample.fromJson({'percent': 101, 'measuredAt': 1000}),
      throwsFormatException,
    );
  });
  testWidgets('configured app opens home without a login screen', (
    tester,
  ) async {
    WaterCloud? connected;
    bool? loadingOnFirstBuild;
    await tester.pumpWidget(
      MaterialApp(
        home: CloudGate(
          config: const CloudConfig(apiUrl: 'https://example.com'),
          homeBuilder: (cloud) {
            connected = cloud;
            loadingOnFirstBuild ??= cloud?.loading;
            return const Text('ホーム');
          },
        ),
      ),
    );
    expect(find.text('ホーム'), findsOneWidget);
    expect(find.byType(TextField), findsNothing);
    expect(connected, isNotNull);
    expect(loadingOnFirstBuild, isTrue);
    await tester.pumpWidget(const SizedBox());
  });
  testWidgets(
    'cloud home never presents missing samples as measured zero or exposes demo sliders',
    (tester) async {
      tester.view.physicalSize = const Size(430, 932);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final cloud = WaterCloud(
        const CloudConfig(apiUrl: 'https://example.com'),
      );
      await tester.pumpWidget(MaterialApp(home: WaterHomeScreen(cloud: cloud)));
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('—'), findsNWidgets(3));
      expect(find.text('まだ測定データがありません'), findsNothing);
      expect(find.textContaining('オンライン'), findsNothing);
      expect(find.byKey(const ValueKey('tank-slider-0')), findsNothing);
      cloud.latest = [WaterSample(45, DateTime.now(), false), null, null];
      cloud.notifyListeners();
      await tester.pump();
      expect(find.text('45'), findsOneWidget);
      expect(find.textContaining('テスト · '), findsNothing);
      cloud.latest = [
        WaterSample(0, DateTime.now(), false),
        WaterSample(
          60,
          DateTime.now().subtract(const Duration(minutes: 31)),
          false,
        ),
        WaterSample(70, DateTime.now(), true),
      ];
      cloud.notifyListeners();
      await tester.pump();
      expect(
        tester.widget<Text>(find.byKey(const ValueKey('tank-percent-0'))).data,
        '0',
      );
      expect(
        tester.widget<Text>(find.byKey(const ValueKey('tank-percent-1'))).data,
        '60',
      );
      expect(
        tester.widget<Text>(find.byKey(const ValueKey('tank-percent-2'))).data,
        '—',
      );
      final now = DateTime.now().millisecondsSinceEpoch ~/ 1000;
      cloud.latest[0] = WaterSample.fromJson({
        'percent': 45,
        'measuredAt': now - 2700,
      }, serverStale: false);
      cloud.notifyListeners();
      await tester.pump();
      expect(find.text('45'), findsOneWidget);
      expect(find.byKey(const ValueKey('tank-warning-0')), findsNothing);
      cloud.latest[0] = WaterSample(
        100,
        DateTime.now(),
        false,
        estimated: true,
        inferredUntil: DateTime.now().add(const Duration(minutes: 10)),
      );
      cloud.maintenance = {
        'water-01': {
          'state': 'active',
          'until': now + 300,
          'at': now,
          'sensors': {
            'tank-1': {'state': 0, 'percent': 45, 'mm': 300},
          },
        },
      };
      cloud.notifyListeners();
      await tester.pump();
      expect(find.text('45'), findsOneWidget);
      expect(find.text('推定'), findsNothing);
      cloud.maintenance.clear();
      cloud.rainHints = {'tank-1': now + 60};
      cloud.notifyListeners();
      await tester.pump();
      expect(find.textContaining('雨がセンサーに影響'), findsOneWidget);
      cloud.rainHints = {'tank-1': now - 1};
      cloud.notifyListeners();
      await tester.pump();
      expect(find.textContaining('雨がセンサーに影響'), findsNothing);
      cloud.latest[0] = WaterSample(45, DateTime.now(), false);
      cloud.error = 'offline';
      cloud.notifyListeners();
      await tester.pump();
      expect(find.text('45'), findsOneWidget);
      expect(find.textContaining('通信できません · 最終測定'), findsNWidgets(2));
      await tester.tap(find.byKey(const ValueKey('tank-warning-0')));
      await tester.pump(const Duration(milliseconds: 300));
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('通信できません'), findsOneWidget);
      final sheet = tester.getRect(
        find.byKey(const ValueKey('tank-status-sheet')),
      );
      expect(sheet.width, closeTo(430, 1));
      expect(sheet.left, closeTo(0, 1));
      expect(sheet.bottom, lessThanOrEqualTo(932));
      await tester.pumpWidget(const SizedBox());
      cloud.dispose();
    },
  );
}
