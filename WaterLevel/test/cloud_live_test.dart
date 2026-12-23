// Run explicitly: flutter test test/cloud_live_test.dart --dart-define=WATER_LIVE_TEST=true
import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/cloud/water_cloud.dart';
import 'package:water_level/main.dart';

class RealNetwork extends HttpOverrides {}

// Fetch on the real event loop first: Flutter's host widget-test clock cannot
// drive socket work started during a frame. The renderer uses those AWS results.
class ReviewCloud extends WaterCloud {
  ReviewCloud(super.config);
  final cache = <String, List<WaterSample>>{};
  @override
  Future<({List<WaterSample> samples, String? next})> historyPage(
    int index,
    int hours,
    String? cursor, {
    bool graph = false,
  }) async {
    if (cursor == null && cache.containsKey('$index/$hours'))
      return (samples: cache['$index/$hours']!, next: null);
    return super.historyPage(index, hours, cursor);
  }

  @override
  Future<List<WaterSample>> history(int index, int hours) async {
    final key = '$index/$hours';
    if (cache.containsKey(key)) return cache[key]!;
    return cache[key] = await super.history(index, hours);
  }
}

void main() {
  const live = bool.fromEnvironment('WATER_LIVE_TEST');
  testWidgets('deployed test records stay out of normal home and history', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    tester.view.physicalSize = const Size(430, 932);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final cloud = HttpOverrides.runWithHttpOverrides(
      () => ReviewCloud(CloudConfig.environment),
      RealNetwork(),
    );
    await tester.runAsync(() async {
      await cloud.refresh();
      expect(cloud.error, isNull);
      expect(cloud.latest.map((s) => s!.percent), [78, 45, 18]);
      expect(cloud.latest.every((s) => s!.isTest), isTrue);
      for (var i = 0; i < 3; i++) {
        for (final hours in [24, 168, 720]) {
          final samples = await cloud.history(i, hours);
          expect(samples.length, 5);
          expect(samples.last.percent, [78, 45, 18][i]);
        }
      }
    });
    final boundary = GlobalKey();
    await tester.pumpWidget(
      RepaintBoundary(
        key: boundary,
        child: MaterialApp(home: WaterHomeScreen(cloud: cloud)),
      ),
    );
    await tester.pump();
    expect(find.text('—'), findsNWidgets(3));
    await tester.tap(find.text('詳細'));
    await tester.pump();
    for (
      var i = 0;
      i < 100 && find.text('この期間の測定データはありません。').evaluate().isEmpty;
      i++
    ) {
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 100)),
      );
      await tester.pump();
    }
    expect(find.text('残量の推移'), findsOneWidget);
    expect(find.text('78%'), findsNothing);
    expect(find.text('この期間の測定データはありません。'), findsNWidgets(3));
    expect(find.text('テストデータを含みます'), findsNothing);
    await tester.runAsync(() async {
      final image =
          await (boundary.currentContext!.findRenderObject()
                  as RenderRepaintBoundary)
              .toImage();
      final data = await image.toByteData(format: ui.ImageByteFormat.png);
      await File(
        'previews/aws-detail-connected.png',
      ).writeAsBytes(data!.buffer.asUint8List());
      image.dispose();
    });
    await tester.pumpWidget(const SizedBox());
    cloud.dispose();
  }, skip: !live);
}
