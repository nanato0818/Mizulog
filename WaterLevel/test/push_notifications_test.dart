import 'dart:async';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/cloud/push_notifications.dart';
import 'package:water_level/notification_settings.dart';

class PushRecorder extends PushNotifications {
  PushRecorder({bool android = false})
    : super('https://example.invalid', isIOS: !android, isAndroid: android);
  final requests = <Map<String, dynamic>>[];
  bool fail = false;
  Completer<void>? gate;
  @override
  Future<Map<String, dynamic>> identity() async => {
    'installationId': 'installation',
    'secret': 'private',
  };
  @override
  Future<void> request(
    String path,
    Map<String, dynamic> id,
    Map<String, dynamic> body,
  ) async {
    requests.add(Map<String, dynamic>.from(body));
    if (gate != null) await gate!.future;
    if (fail) throw Exception('network');
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final calls = <String>[];
  setUp(() {
    calls.clear();
    SharedPreferences.setMockInitialValues({});
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(PushNotifications.channel, (call) async {
          calls.add(call.method);
          if (call.method == 'register') {
            return {'deviceToken': 'token', 'platform': 'APNS_SANDBOX'};
          }
          return null;
        });
  });
  tearDown(
    () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(PushNotifications.channel, null),
  );
  test(
    'Android registration persists native state and stops local delivery before a failed opt-out',
    () async {
      final push = PushRecorder(android: true);
      final settings = WaterSettings(notifications: true);
      await push.sync(settings);
      expect(calls, ['register', 'configured']);
      settings.notifications = false;
      push.fail = true;
      await expectLater(push.sync(settings), throwsException);
      expect(calls.sublist(2), ['stop', 'stop']);
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool('mizulog.push.registered'), isTrue);
    },
  );
  test(
    'turning notifications off unregisters even when server update fails, then retries',
    () async {
      final push = PushRecorder();
      final settings = WaterSettings(notifications: true);
      await push.sync(settings);
      expect(calls, ['register']);
      settings.notifications = false;
      push.fail = true;
      await expectLater(push.sync(settings), throwsException);
      expect(calls.last, 'stop');
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool('mizulog.push.registered'), isTrue);
      push.fail = false;
      await push.sync(settings);
      expect(prefs.getBool('mizulog.push.registered'), isFalse);
      expect(push.requests.last['enabled'], isFalse);
    },
  );
  test(
    'debugging never registers APNs and opt-out is sent in order after a pending enable',
    () async {
      final push = PushRecorder();
      final settings = WaterSettings(notifications: true);
      push.gate = Completer<void>();
      final enable = push.sync(settings);
      settings.debugMode = true;
      final disable = push.sync(settings);
      await Future<void>.delayed(Duration.zero);
      expect(push.requests.length, 1);
      expect(push.requests.first['debugMode'], isFalse);
      push.gate!.complete();
      await enable;
      await disable;
      expect(calls, ['register', 'stop']);
      expect(push.requests.last['debugMode'], isTrue);
      expect(push.requests.last.containsKey('deviceToken'), isFalse);
    },
  );
}
