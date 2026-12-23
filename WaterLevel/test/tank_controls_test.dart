import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/main.dart';

void main() {
  setUp(
    () => SharedPreferences.setMockInitialValues({
      'water.settings.v1': '{"debugMode":true}',
    }),
  );
  testWidgets('tank sliders change their own percent and accept empty/full', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1206, 2622);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const MaterialApp(home: WaterHomeScreen()));
    await tester.pump();
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('tank-slider-0')),
      250,
    );
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('tank-slider-0')),
      250,
    );
    await tester.drag(find.byType(ListView).first, const Offset(0, -100));
    await tester.pump();
    final first = find.byKey(const ValueKey('tank-slider-0'));
    final second = find.byKey(const ValueKey('tank-slider-1'));
    expect(tester.widget<Slider>(first).value, .78);
    expect(tester.widget<Slider>(second).value, .45);
    final box = tester.getRect(first);
    await tester.drag(first, Offset(-box.width, 0));
    await tester.pump();
    expect(tester.widget<Slider>(first).value, 0);
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('tank-percent-0'))).data,
      '0',
    );
    expect(tester.widget<Slider>(second).value, .45);
    await tester.drag(first, Offset(box.width, 0));
    await tester.pump();
    expect(tester.widget<Slider>(first).value, 1);
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('tank-percent-0'))).data,
      '100',
    );
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('tank-slider-2')),
      250,
    );
    expect(
      tester.widget<Slider>(find.byKey(const ValueKey('tank-slider-2'))).value,
      .18,
    );
    await tester.pumpWidget(const SizedBox());
  });
  testWidgets(
    'place A groups two tanks and percent colors follow warning boundaries',
    (tester) async {
      tester.view.physicalSize = const Size(1206, 2622);
      tester.view.devicePixelRatio = 3;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(const MaterialApp(home: WaterHomeScreen()));
      await tester.pump();
      final group = find.byKey(const ValueKey('watering-place-card-0'));
      expect(
        find.descendant(
          of: group,
          matching: find.byKey(const ValueKey('tank-card-0')),
        ),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: group,
          matching: find.byKey(const ValueKey('tank-card-1')),
        ),
        findsOneWidget,
      );
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('tank-slider-0')),
        250,
      );
      for (final sample in <double, Color>{
        .10: const Color(0xFFC44747),
        .30: const Color(0xFFB87519),
        .31: const Color(0xFF087E8D),
      }.entries) {
        tester
            .widget<Slider>(find.byKey(const ValueKey('tank-slider-0')))
            .onChanged!(sample.key);
        await tester.pump();
        expect(
          tester
              .widget<Text>(find.byKey(const ValueKey('tank-percent-0')))
              .style!
              .color,
          sample.value,
        );
      }
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets('tabs preserve levels and settings reset the shared demo', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1206, 2622);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const MaterialApp(home: WaterHomeScreen()));
    await tester.pump();
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('tank-slider-0')),
      300,
    );
    final slider = find.byKey(const ValueKey('tank-slider-0'));
    tester.widget<Slider>(slider).onChanged!(.25);
    await tester.pump();
    await tester.tap(find.text('詳細').last);
    await tester.pump();
    expect(find.text('25%'), findsOneWidget);
    expect(find.text('45%'), findsOneWidget);
    expect(find.byKey(const ValueKey('history-chart-0')), findsOneWidget);
    expect(find.byKey(const ValueKey('history-chart-1')), findsOneWidget);
    expect(find.byKey(const ValueKey('history-chart-2')), findsOneWidget);
    await tester.tap(find.text('7日'));
    await tester.pump();
    expect(
      tester
          .widget<CustomPaint>(find.byKey(const ValueKey('history-chart-0')))
          .painter,
      isA<TankHistoryPainter>().having((p) => p.hours, 'hours', 168),
    );
    await tester.tap(find.text('30日'));
    await tester.pump();
    expect(
      tester
          .widget<CustomPaint>(find.byKey(const ValueKey('history-chart-2')))
          .painter,
      isA<TankHistoryPainter>().having((p) => p.hours, 'hours', 720),
    );
    await tester.tap(find.text('設定').last);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    await tester.scrollUntilVisible(find.text('デモの残量をリセット'), 300);
    await tester.drag(find.byType(ListView).first, const Offset(0, -200));
    await tester.pump();
    await tester.drag(find.byType(Scrollable).first, const Offset(0, -240));
    await tester.pump();
    await tester.tap(find.text('デモの残量をリセット'));
    await tester.pump();
    await tester.tap(find.text('ホーム').last);
    await tester.pump();
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('tank-slider-0')),
      300,
    );
    expect(
      tester.widget<Slider>(find.byKey(const ValueKey('tank-slider-0'))).value,
      .78,
    );
    await tester.pumpWidget(const SizedBox());
  });
}
