import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/main.dart';
import 'package:water_level/cloud/cloud_history.dart';
import 'package:water_level/cloud/water_cloud.dart';

class DebugReviewCloud extends WaterCloud {
  DebugReviewCloud()
    : super(const CloudConfig(apiUrl: 'https://example.invalid'));
  int historyRequests = 0;
  int refreshRequests = 0;
  @override
  Future<void> refresh() async {
    refreshRequests++;
    notifyListeners();
  }

  @override
  Future<({List<WaterSample> samples, String? next})> historyPage(
    int index,
    int hours,
    String? cursor, {
    bool graph = false,
  }) async {
    historyRequests++;
    return (
      samples: [
        WaterSample(
          55,
          DateTime.now().subtract(const Duration(seconds: 1)),
          false,
        ),
        WaterSample(90, DateTime.now(), true),
      ],
      next: null,
    );
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  testWidgets(
    'debug mode separates sliders and fake charts from live readings and restores live mode',
    (tester) async {
      tester.view.physicalSize = const Size(430, 932);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final cloud = DebugReviewCloud();
      cloud.latest = [WaterSample(55, DateTime.now(), false), null, null];
      await tester.pumpWidget(MaterialApp(home: WaterHomeScreen(cloud: cloud)));
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('55'), findsOneWidget);
      expect(find.byKey(const ValueKey('tank-slider-0')), findsNothing);
      await tester.tap(find.text('設定').last);
      await tester.pump();
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('debug-mode')),
        200,
      );
      await tester.tap(find.text('デモモード'));
      await tester.pump();
      await tester.tap(find.text('ホーム').last);
      await tester.pump();
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('tank-slider-0')),
        250,
      );
      tester
          .widget<Slider>(find.byKey(const ValueKey('tank-slider-0')))
          .onChanged!(.33);
      await tester.pump();
      cloud.latest[0] = WaterSample(66, DateTime.now(), false);
      cloud.notifyListeners();
      await tester.pump();
      expect(
        tester
            .widget<Slider>(find.byKey(const ValueKey('tank-slider-0')))
            .value,
        .33,
      );
      expect(cloud.latest[0]!.percent, 66);
      await tester.tap(find.text('詳細').last);
      await tester.pump();
      expect(find.text('33%'), findsOneWidget);
      expect(find.byKey(const ValueKey('history-chart-0')), findsOneWidget);
      expect(cloud.historyRequests, 0);
      await tester.tap(find.text('設定').last);
      await tester.pump();
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('debug-mode')),
        200,
      );
      await tester.tap(find.text('デモモード'));
      await tester.pump();
      await tester.tap(find.text('ホーム').last);
      await tester.pump();
      expect(find.text('66'), findsOneWidget);
      expect(find.byKey(const ValueKey('tank-slider-0')), findsNothing);
      await tester.tap(find.text('詳細').last);
      await tester.pump();
      await tester.pump();
      expect(find.byType(CloudHistory), findsOneWidget);
      expect(cloud.historyRequests, 3);
      expect(find.text('55%'), findsNWidgets(3));
      expect(find.text('90%'), findsNothing);
      await tester.pumpWidget(const SizedBox());
      cloud.dispose();
    },
  );
}
