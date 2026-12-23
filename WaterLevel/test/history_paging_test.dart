import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/cloud/cloud_history.dart';
import 'package:water_level/cloud/water_cloud.dart';

class PagedCloud extends WaterCloud {
  PagedCloud() : super(const CloudConfig(apiUrl: ''));
  final pending = Completer<void>();
  final firstPage = Completer<void>();
  bool fail = true;
  final calls = <String>[];
  @override
  Future<({List<WaterSample> samples, String? next})> historyPage(
    int index,
    int hours,
    String? cursor, {
    bool graph = false,
  }) async {
    calls.add('$index/$hours/$cursor');
    if (hours == 168 && index == 0 && cursor == null) await firstPage.future;
    if (hours == 168 && index == 0 && cursor != null) {
      await pending.future;
      if (fail) throw const CloudFailure('offline');
    }
    return (
      samples: [
        WaterSample(
          hours == 168 ? (index == 0 ? (cursor == null ? 41 : 42) : 64) : 80,
          DateTime.now().subtract(Duration(hours: cursor == null ? 2 : 1)),
          false,
        ),
      ],
      next: hours == 168 && index == 0 && cursor == null ? 'page2' : null,
    );
  }
}

void main() {
  testWidgets(
    'each graph waits for its full period and resumes after a failed page',
    (tester) async {
      final cloud = PagedCloud();
      await tester.pumpWidget(
        MaterialApp(
          home: CloudHistory(cloud: cloud, names: const ['A', 'B', 'C']),
        ),
      );
      await tester.pump();
      await tester.tap(find.text('7日'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.bySemanticsLabel(RegExp('水位の履歴を読み込み中')), findsWidgets);
      cloud.firstPage.complete();
      await tester.pump();
      expect(find.bySemanticsLabel(RegExp('水位の履歴を読み込み中')), findsWidgets);
      expect(find.text('41%'), findsNothing);
      expect(find.text('64%'), findsNothing);
      await tester.tap(find.text('30日'));
      await tester.pump();
      await tester.pump();
      expect(find.text('42%'), findsNothing);
      expect(find.text('80%'), findsWidgets);
      cloud.pending.complete();
      await tester.pump();
      await tester.tap(find.text('7日'));
      await tester.pump();
      await tester.pump();
      expect(find.text('再取得'), findsOneWidget);
      expect(find.text('履歴を読み込み中…'), findsNothing);
      cloud.fail = false;
      await tester.tap(find.text('再取得'));
      await tester.pump();
      await tester.pump();
      expect(find.text('再取得'), findsNothing);
      expect(find.text('42%'), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp('水位の履歴を読み込み中')), findsNothing);
      expect(cloud.calls.where((s) => s == '0/168/null').length, 1);
      await tester.pumpWidget(const SizedBox());
      cloud.dispose();
    },
  );
}
