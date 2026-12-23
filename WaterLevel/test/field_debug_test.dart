import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:water_level/cloud/water_cloud.dart';
import 'package:water_level/main.dart';

class DebugCloud extends WaterCloud {
  DebugCloud() : super(const CloudConfig(apiUrl: ''));
  int requests = 0;
  void changed() => notifyListeners();
  @override
  Future<void> refresh() async {
    requests++;
  }
}

void main() {
  testWidgets('fast polling follows confirmed session, foreground and stop', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    final cloud = DebugCloud();
    final end = cloud.serverNow + 900;
    cloud.maintenance = {
      'water-01': {'state': 'waiting', 'until': end},
    };
    await tester.pumpWidget(MaterialApp(home: WaterHomeScreen(cloud: cloud)));
    await tester.pump();
    await tester.pump(const Duration(seconds: 3));
    expect(cloud.requests, 0);
    cloud.maintenance = {
      'water-01': {
        'state': 'active',
        'until': end,
        'at': cloud.serverNow,
        'seq': 3,
        'sensors': {
          'tank-1': {'state': 1, 'mm': 12, 'percent': null},
        },
      },
    };
    // Model publishes this notification on a completed /tanks request.
    cloud.changed();
    await tester.pump();
    expect(find.textContaining('12 mm'), findsOneWidget);
    await tester.pump(const Duration(seconds: 2));
    expect(cloud.requests, 1);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump(const Duration(seconds: 4));
    expect(cloud.requests, 1);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    cloud.maintenance = {};
    cloud.changed();
    await tester.pump();
    final count = cloud.requests;
    await tester.pump(const Duration(seconds: 4));
    expect(cloud.requests, count);
    await tester.pumpWidget(const SizedBox());
    cloud.dispose();
  });
}
