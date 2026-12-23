import 'package:shared_preferences/shared_preferences.dart';
import 'dart:io';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/main.dart';

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  testWidgets('render empty, low, half and full levels for visual review', (
    tester,
  ) async {
    await tester.runAsync(() async {
      Directory('previews').createSync(recursive: true);
      final bytes = await rootBundle.load(
        'assets/images/tank-weathered-v3.png',
      );
      final codec = await ui.instantiateImageCodec(bytes.buffer.asUint8List());
      final frame = await codec.getNextFrame();
      codec.dispose();
      for (final level in [0.0, .18, .5, .78, 1.0]) {
        final recorder = ui.PictureRecorder();
        final canvas = Canvas(recorder);
        canvas.drawColor(Colors.white, BlendMode.src);
        TankWaterPainter(
          frame.image,
          level,
          .25,
        ).paint(canvas, const Size(821, 479));
        final picture = recorder.endRecording();
        final result = await picture.toImage(821, 479);
        final png = await result.toByteData(format: ui.ImageByteFormat.png);
        await File(
          'previews/water-review-${(level * 100).round()}.png',
        ).writeAsBytes(png!.buffer.asUint8List());
        result.dispose();
        picture.dispose();
      }
      frame.image.dispose();
    });
  });
}
