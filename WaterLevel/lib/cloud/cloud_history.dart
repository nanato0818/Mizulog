import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'water_cloud.dart';

// Within each horizontal interval retain the actual first, low, high and last
// measurement in chronological order. A break always starts a new path.
class _Series {
  _Series(this.start, this.end);
  final DateTime start, end;
  final runs = <List<WaterSample>>[];
  WaterSample? latest;
  int bucket = -1;
  WaterSample? first, low, high;
  int fixedLength = 0;
  int revision = 0;
  void append(List<WaterSample> page) {
    for (final s in page) {
      if (s.isTest ||
          s.measuredAt.isBefore(start) ||
          s.measuredAt.isAfter(end)) {
        continue;
      }
      final prev = latest;
      if (prev != null && !s.measuredAt.isAfter(prev.measuredAt)) continue;
      final nextBucket =
          s.measuredAt.difference(start).inMilliseconds *
          160 ~/
          end.difference(start).inMilliseconds;
      final gap =
          prev == null ||
          s.measuredAt.difference(prev.measuredAt) >
              const Duration(minutes: 30);
      if (gap) runs.add([]);
      final run = runs.last;
      if (gap || nextBucket != bucket) {
        fixedLength = run.length;
        first = low = high = s;
        bucket = nextBucket;
      } else {
        if (s.percent < low!.percent) low = s;
        if (s.percent > high!.percent) high = s;
      }
      latest = s;
      final points = {first!, low!, high!, s}.toList()
        ..sort((a, b) => a.measuredAt.compareTo(b.measuredAt));
      run.replaceRange(fixedLength, run.length, points);
      revision++;
    }
  }
}

class _TankLoad {
  _TankLoad(DateTime start, DateTime end) : series = _Series(start, end);
  final _Series series;
  final seen = <String>{};
  String? cursor;
  bool complete = false, busy = false, failed = false;
}

class CloudHistory extends StatefulWidget {
  const CloudHistory({super.key, required this.cloud, required this.names});
  final WaterCloud cloud;
  final List<String> names;
  @override
  State<CloudHistory> createState() => _CloudHistoryState();
}

class _CloudHistoryState extends State<CloudHistory> {
  int hours = 24;
  final windows = <int, List<_TankLoad>>{};
  @override
  void initState() {
    super.initState();
    select(24);
  }

  void select(int value) {
    hours = value;
    final now = DateTime.now();
    final old = windows[value];
    if (old == null ||
        now.difference(old.first.series.end) > const Duration(minutes: 5)) {
      windows[value] = List.generate(
        3,
        (_) => _TankLoad(now.subtract(Duration(hours: value)), now),
      );
    }
    for (int i = 0; i < 3; i++) {
      load(i, value, windows[value]![i]);
    }
  }

  Future<void> load(int index, int period, _TankLoad tank) async {
    if (tank.complete || tank.busy) return;
    tank.busy = true;
    tank.failed = false;
    bool current() => mounted && identical(windows[period]?[index], tank);
    try {
      while (current() && hours == period && !tank.complete) {
        final page = await widget.cloud.historyPage(
          index,
          period,
          tank.cursor,
          graph: period != 24,
        );
        if (!current()) return;
        if (page.next != null && !tank.seen.add(page.next!)) {
          throw const FormatException('Repeated history cursor');
        }
        tank.series.append(page.samples);
        tank.cursor = page.next;
        tank.complete = page.next == null;
      }
    } catch (_) {
      tank.failed = true;
    } finally {
      tank.busy = false;
      if (current() && hours == period) setState(() {});
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    body: SafeArea(
      bottom: false,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 130),
        children: [
          const Text(
            '残量の推移',
            style: TextStyle(
              fontSize: 25,
              fontWeight: FontWeight.w700,
              color: Color(0xFF203B40),
            ),
          ),
          const SizedBox(height: 16),
          CupertinoSlidingSegmentedControl<int>(
            groupValue: hours,
            children: const {
              24: Text('24時間'),
              168: Text('7日'),
              720: Text('30日'),
            },
            onValueChanged: (v) {
              if (v != null && v != hours) setState(() => select(v));
            },
          ),
          const SizedBox(height: 16),
          if (windows[hours]!.any((tank) => tank.failed))
            Column(
              children: [
                const Text('一部の水槽の履歴を取得できませんでした。'),
                TextButton(
                  onPressed: () {
                    final tanks = windows[hours]!;
                    for (var i = 0; i < tanks.length; i++) {
                      if (tanks[i].failed) load(i, hours, tanks[i]);
                    }
                    setState(() {});
                  },
                  child: const Text('再取得'),
                ),
              ],
            )
          else
            for (int i = 0; i < 3; i++) card(i, windows[hours]![i]),
        ],
      ),
    ),
  );

  Widget card(int index, _TankLoad tank) {
    final series = tank.series;
    final ready = windows[hours]!.every((item) => item.complete);
    final last = ready ? series.latest : null;
    const muted = TextStyle(fontSize: 12, color: Color(0xFF526D73));
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            widget.names[index],
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          if (!ready && !tank.failed) ...[
            const SizedBox(height: 12),
            const LinearProgressIndicator(
              color: cloudAqua,
              minHeight: 2,
              semanticsLabel: '水位の履歴を読み込み中',
            ),
            const SizedBox(height: 5),
            const Text('履歴を読み込み中…', style: muted),
          ],
          if (last != null) ...[
            Wrap(
              spacing: 10,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  '${last.percent.round()}%',
                  style: const TextStyle(
                    fontSize: 28,
                    fontWeight: FontWeight.w700,
                    color: Color(0xFF087E8D),
                  ),
                ),
                Text(
                  '${sampleTime(last.measuredAt)} 時点${last.estimated ? " · 推定" : ""}',
                  style: muted,
                ),
              ],
            ),
            const SizedBox(height: 10),
            SizedBox(
              height: 108,
              child: Row(
                children: [
                  const Column(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text('100%', style: muted),
                      Text('50%', style: muted),
                      Text('0%', style: muted),
                    ],
                  ),
                  const SizedBox(width: 7),
                  Expanded(
                    child: Stack(
                      fit: StackFit.expand,
                      children: [
                        const CustomPaint(painter: _HistoryGrid()),
                        TweenAnimationBuilder<double>(
                          key: ObjectKey(series),
                          tween: Tween(begin: 0, end: 1),
                          duration: MediaQuery.disableAnimationsOf(context)
                              ? Duration.zero
                              : const Duration(milliseconds: 260),
                          builder: (context, value, child) =>
                              Opacity(opacity: value, child: child),
                          child: CustomPaint(
                            painter: _HistoryPainter(series, series.revision),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.only(left: 38, top: 5),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: List.generate(4, (i) {
                  final t = series.start.add(
                    Duration(minutes: hours * 60 * i ~/ 3),
                  );
                  return Text(
                    hours == 24
                        ? '${t.hour.toString().padLeft(2, "0")}:${t.minute.toString().padLeft(2, "0")}'
                        : '${t.month}/${t.day}',
                    style: muted,
                  );
                }),
              ),
            ),
          ],
          if (last == null && ready)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 18),
              child: Text('この期間の測定データはありません。', style: muted),
            ),
        ],
      ),
    );
  }
}

class _HistoryGrid extends CustomPainter {
  const _HistoryGrid();
  @override
  void paint(Canvas canvas, Size size) {
    final grid = Paint()..color = const Color(0xFFE4EEEE);
    final height = size.height - 10;
    for (final fraction in [0, .5, 1]) {
      final y = 5 + height * fraction;
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
  }

  @override
  bool shouldRepaint(_HistoryGrid old) => false;
}

class _HistoryPainter extends CustomPainter {
  _HistoryPainter(this.series, this.revision);
  final _Series series;
  final int revision;
  @override
  void paint(Canvas canvas, Size size) {
    final height = size.height - 10;
    final line = Paint()
      ..color = const Color(0xFF178D9A)
      ..strokeWidth = 2
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke;
    final dot = Paint()..color = line.color;
    final span = series.end.difference(series.start).inMilliseconds;
    Offset point(WaterSample s) => Offset(
      s.measuredAt.difference(series.start).inMilliseconds / span * size.width,
      5 + (1 - s.level) * height,
    );
    for (final run in series.runs) {
      if (run.length == 1) {
        canvas.drawCircle(point(run.first), 2, dot);
        continue;
      }
      final p = point(run.first);
      final path = Path()..moveTo(p.dx, p.dy);
      for (final sample in run.skip(1)) {
        final v = point(sample);
        path.lineTo(v.dx, v.dy);
      }
      canvas.drawPath(path, line);
    }
  }

  @override
  bool shouldRepaint(_HistoryPainter old) =>
      old.series != series || old.revision != revision;
}
