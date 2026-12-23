import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';

const cloudAqua = Color(0xFF29B6C8);

class CloudConfig {
  const CloudConfig({required this.apiUrl});
  static const environment = CloudConfig(
    apiUrl: bool.fromEnvironment('WATER_DEMO')
        ? ''
        : String.fromEnvironment(
            'WATER_API_URL',
            defaultValue:
                'https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com',
          ),
  );
  final String apiUrl;
  bool get enabled => apiUrl.isNotEmpty;
}

class CloudFailure implements Exception {
  const CloudFailure(this.message);
  final String message;
  @override
  String toString() => message;
}

class WaterSample {
  const WaterSample(
    this.percent,
    this.measuredAt,
    this.isTest, {
    this.estimated = false,
    this.inferredUntil,
    this.serverStale,
  });
  final double percent;
  final DateTime measuredAt;
  final bool isTest;
  final bool estimated;
  final DateTime? inferredUntil;
  final bool? serverStale;
  double get level => percent / 100;
  bool get stale =>
      (serverStale ??
          (DateTime.now().difference(measuredAt) >
              const Duration(minutes: 30))) ||
      (estimated &&
          (inferredUntil == null || !DateTime.now().isBefore(inferredUntil!)));
  factory WaterSample.fromJson(Map<String, dynamic> json, {bool? serverStale}) {
    final percent = (json['percent'] as num).toDouble();
    if (!percent.isFinite || percent < 0 || percent > 100) {
      throw const FormatException('Invalid percentage');
    }
    return WaterSample(
      percent,
      DateTime.fromMillisecondsSinceEpoch(
        (json['measuredAt'] as num).toInt() * 1000,
        isUtc: true,
      ),
      json['source'] == 'test',
      serverStale: serverStale,
      estimated: json['measurementStatus'] == 'estimated_full',
      inferredUntil: json['inferredUntil'] is num
          ? DateTime.fromMillisecondsSinceEpoch(
              (json['inferredUntil'] as num).toInt() * 1000,
              isUtc: true,
            )
          : null,
    );
  }
}

/// Read-only client. No user account, token or AWS key is needed.
class WaterCloud extends ChangeNotifier {
  WaterCloud(this.config);
  final CloudConfig config;
  final HttpClient _http = HttpClient()
    ..connectionTimeout = const Duration(seconds: 12);
  List<WaterSample?> latest = [null, null, null];
  Map<String, dynamic> rainHints = {};
  bool rainPossible(int index) {
    final until = rainHints['tank-${index + 1}'];
    return error == null && until is int && serverNow < until;
  }

  Map<String, dynamic> maintenance = {};
  Duration serverOffset = Duration.zero;
  int get serverNow =>
      DateTime.now().add(serverOffset).millisecondsSinceEpoch ~/ 1000;
  Map<String, dynamic>? debugFor(int index) {
    final entry = maintenance[index == 2 ? 'water-02' : 'water-01'];
    if (entry is! Map<String, dynamic> ||
        (entry['until'] as num? ?? 0) <= serverNow) {
      return null;
    }
    return entry;
  }

  bool get fastPolling => [0, 2].any((i) => debugFor(i)?['state'] == 'active');
  bool loading = false;
  String? error;
  bool _disposed = false;

  Future<Map<String, dynamic>> _request(
    Uri uri, {
    String method = 'GET',
    Object? body,
    Map<String, String> headers = const {},
  }) async {
    final request = await _http
        .openUrl(method, uri)
        .timeout(const Duration(seconds: 15));
    headers.forEach(request.headers.set);
    if (body != null) {
      request.headers.contentType = ContentType.parse(
        headers['content-type'] ?? 'application/json',
      );
      request.write(jsonEncode(body));
    }
    final response = await request.close().timeout(const Duration(seconds: 15));
    final text = await utf8.decoder
        .bind(response)
        .join()
        .timeout(const Duration(seconds: 15));
    final data = jsonDecode(text) as Map<String, dynamic>;
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw const CloudFailure('接続できませんでした。時間をおいてお試しください。');
    }
    return data;
  }

  Future<Map<String, dynamic>> _get(
    String path, [
    Map<String, String>? query,
  ]) => _request(
    Uri.parse('${config.apiUrl}$path').replace(queryParameters: query),
  );

  Future<void> refresh() async {
    if (loading || !config.enabled) return;
    loading = true;
    _notify();
    try {
      final data = await _get('/tanks');
      final items = data['tanks'] as List;
      final next = List<WaterSample?>.filled(3, null);
      for (final item in items) {
        final index = [
          'tank-1',
          'tank-2',
          'tank-3',
        ].indexOf(item['tankId'] as String);
        if (index >= 0 && item['latest'] != null) {
          next[index] = WaterSample.fromJson(
            Map<String, dynamic>.from(item['latest'] as Map),
            serverStale: item['stale'] as bool?,
          );
        }
      }
      latest = next;
      rainHints = (data['rainHints'] as Map<String, dynamic>?) ?? {};

      maintenance = (data['debug'] as Map<String, dynamic>?) ?? {};
      if (data['serverTime'] is int) {
        serverOffset = DateTime.fromMillisecondsSinceEpoch(
          (data['serverTime'] as int) * 1000,
        ).difference(DateTime.now());
      }
      error = null;
    } catch (_) {
      error = '更新できませんでした。表示中の値は最後に受信したものです。';
    } finally {
      loading = false;
      _notify();
    }
  }

  Future<({List<WaterSample> samples, String? next})> historyPage(
    int index,
    int hours,
    String? cursor, {
    bool graph = false,
  }) async {
    final data = await _get('/tanks/tank-${index + 1}/history', {
      'hours': '$hours',
      'cursor': ?cursor,
      if (graph) 'view': 'graph1',
    });
    if (graph && data['points'] is List) {
      return (
        samples: [
          for (final p in data['points'] as List)
            WaterSample(
              (p[1] as num).toDouble(),
              DateTime.fromMillisecondsSinceEpoch(
                (p[0] as int) * 1000,
                isUtc: true,
              ),
              false,
              estimated: p[2] == 1,
            ),
        ],
        next: null,
      );
    }
    return (
      samples: (data['samples'] as List)
          .map((x) => WaterSample.fromJson(Map<String, dynamic>.from(x as Map)))
          .toList(),
      next: data['cursor'] as String?,
    );
  }

  Future<List<WaterSample>> history(int index, int hours) async {
    final samples = <WaterSample>[];
    final seen = <String>{};
    String? cursor;
    do {
      final page = await historyPage(index, hours, cursor);
      cursor = page.next;
      if (cursor != null && !seen.add(cursor)) {
        throw const CloudFailure('履歴のページを取得できませんでした。');
      }
      samples.addAll(page.samples);
    } while (cursor != null && !_disposed);
    return samples;
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _http.close(force: true);
    super.dispose();
  }
}

class CloudGate extends StatefulWidget {
  const CloudGate({
    super.key,
    required this.homeBuilder,
    this.config = CloudConfig.environment,
  });
  final Widget Function(WaterCloud? cloud) homeBuilder;
  final CloudConfig config;
  @override
  State<CloudGate> createState() => _CloudGateState();
}

class _CloudGateState extends State<CloudGate> {
  late final WaterCloud? cloud = widget.config.enabled
      ? WaterCloud(widget.config)
      : null;
  @override
  void initState() {
    super.initState();
    // Fetch while the launch animation is running.
    unawaited(cloud?.refresh());
  }

  @override
  void dispose() {
    cloud?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.homeBuilder(cloud);
}

String sampleTime(DateTime time) {
  final local = time.toLocal();
  String two(int x) => '$x'.padLeft(2, '0');
  return '${local.month}/${local.day} ${two(local.hour)}:${two(local.minute)}';
}
