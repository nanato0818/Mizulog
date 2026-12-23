import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/main.dart';

void main() {
  testWidgets('review three history charts at phone size', (tester) async {
    SharedPreferences.setMockInitialValues({
      'water.settings.v1': '{"debugMode":true}',
    });
    tester.view.physicalSize = const Size(1206, 2622);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final boundary = GlobalKey();
    await tester.pumpWidget(
      RepaintBoundary(
        key: boundary,
        child: const MaterialApp(home: WaterHomeScreen()),
      ),
    );
    await tester.pump();
    await tester.tap(find.text('詳細').last);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    final render =
        boundary.currentContext!.findRenderObject() as RenderRepaintBoundary;
    await tester.runAsync(() async {
      Directory('previews').createSync(recursive: true);
      final image = await render.toImage(pixelRatio: 3);
      final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
      File(
        'previews/three-graphs-review.png',
      ).writeAsBytesSync(bytes!.buffer.asUint8List());
      image.dispose();
    });
    await tester.pumpWidget(const SizedBox());
  });
}
