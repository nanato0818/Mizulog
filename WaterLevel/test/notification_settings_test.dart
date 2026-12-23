import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/notification_settings.dart';

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  test('threshold, names and notification choices survive reload', () async {
    final settings = await WaterSettings.load();
    expect(settings.threshold, 30);
    expect(settings.notifications, isFalse);
    expect(settings.debugMode, isFalse);
    settings.threshold = 22;
    settings.debugMode = true;
    settings.tankNames[1] = '林の水飲み場';
    settings.repeat = false;
    settings.disconnected = false;
    settings.notifications = true;
    await settings.save();
    final restored = await WaterSettings.load();
    expect(restored.threshold, 22);
    expect(restored.debugMode, isTrue);
    expect(restored.tankNames[1], '林の水飲み場');
    expect(restored.notifications, isTrue);
    expect(restored.repeat, isFalse);
    expect(restored.disconnected, isFalse);
  });
  test('damaged saved settings fall back to safe defaults', () async {
    SharedPreferences.setMockInitialValues({
      WaterSettings.storageKey: '{broken',
    });
    final settings = await WaterSettings.load();
    expect(settings.notifications, isFalse);
    expect(settings.debugMode, isFalse);
    expect(settings.threshold, 30);
    expect(settings.tankNames.length, 3);
  });
}
