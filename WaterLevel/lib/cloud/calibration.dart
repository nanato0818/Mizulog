import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'water_cloud.dart';

String? calibrationError(List<Map<String, num>> points) {
  if (points.length < 2 || points.length > 8) return '校正点は2〜8個にしてください。';
  if (points.first['percent'] != 100 || points.last['percent'] != 0) {
    return '満水100％と空0％が必要です。';
  }
  for (var i = 0; i < points.length; i++) {
    final mm = points[i]['mm']!, percent = points[i]['percent']!;
    if (!mm.isFinite ||
        mm < 30 ||
        mm > 4500 ||
        !percent.isFinite ||
        percent < 0 ||
        percent > 100) {
      return '距離は30〜4500mm、残量は0〜100％で入力してください。';
    }
    if (i > 0 &&
        (mm <= points[i - 1]['mm']! || percent >= points[i - 1]['percent']!)) {
      return '空の距離は満水より長く、中間点の距離・残量は順番になるようにしてください。';
    }
  }
  return null;
}

double? calibrationPreview(List<Map<String, num>> points, num? distance) {
  if (distance == null ||
      calibrationError(points) != null ||
      distance < points.first['mm']! ||
      distance > points.last['mm']!) {
    return null;
  }
  for (var i = 1; i < points.length; i++) {
    final a = points[i - 1], b = points[i];
    if (distance <= b['mm']!) {
      return a['percent']! +
          (b['percent']! - a['percent']!) *
              (distance - a['mm']!) /
              (b['mm']! - a['mm']!);
    }
  }
  return null;
}

class CalibrationClient {
  CalibrationClient(this.apiUrl, {this.demo = false});
  final String apiUrl;
  final bool demo;
  String? _passcode;
  DateTime? _expires;
  bool get signedIn =>
      demo ||
      (_passcode != null && (_expires?.isAfter(DateTime.now()) ?? false));

  Future<void> unlock(String passcode) async {
    logout();
    _passcode = passcode;
    _expires = DateTime.now().add(const Duration(minutes: 15));
    try {
      await request();
    } catch (_) {
      logout();
      rethrow;
    }
  }

  void logout() {
    _passcode = null;
    _expires = null;
  }

  Future<Map<String, dynamic>> request({Object? body}) async {
    if (demo) return _demoRequest(body);
    if (!signedIn) throw const CloudFailure('パスコードを入力してください。');
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 12);
    try {
      final req = await client
          .openUrl(
            body == null ? 'GET' : 'POST',
            Uri.parse('$apiUrl/app/calibration'),
          )
          .timeout(const Duration(seconds: 15));
      req.headers.set('x-calibration-passcode', _passcode!);
      if (body != null) {
        req.headers.contentType = ContentType.json;
        req.write(jsonEncode(body));
      }
      final res = await req.close().timeout(const Duration(seconds: 15));
      final data =
          jsonDecode(
                await utf8.decoder
                    .bind(res)
                    .join()
                    .timeout(const Duration(seconds: 15)),
              )
              as Map<String, dynamic>;
      if (res.statusCode == 401 || res.statusCode == 403) {
        logout();
        throw const CloudFailure('パスコードを確認してください。');
      }
      if (res.statusCode < 200 || res.statusCode >= 300) {
        throw CloudFailure(data['message'] as String? ?? '校正設定を取得・保存できませんでした。');
      }
      return data;
    } finally {
      client.close(force: true);
    }
  }

  Future<Map<String, dynamic>> _demoRequest(Object? body) async {
    const key = 'mizulog.demo.calibration.v1';
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(key);
    final rows = saved == null
        ? <String, dynamic>{}
        : jsonDecode(saved) as Map<String, dynamic>;
    if (body != null) {
      final input = body as Map;
      final points = (input['points'] as List)
          .map((p) => Map<String, num>.from(p as Map))
          .toList();
      final error = calibrationError(points);
      if (error != null) throw CloudFailure(error);
      final tankId = input['tankId'] as String;
      if (!['tank-1', 'tank-2', 'tank-3'].contains(tankId)) {
        throw const CloudFailure('水槽を確認してください。');
      }
      final revision = DateTime.now().microsecondsSinceEpoch.toString();
      rows[tankId] = {
        'points': points,
        'revision': revision,
        'status': 'applied',
      };
      await prefs.setString(key, jsonEncode(rows));
      return {'accepted': true, 'calibration': rows[tankId]};
    }
    return {
      'tanks': List.generate(3, (i) {
        final id = 'tank-${i + 1}';
        return {
          'tankId': id,
          'desired':
              rows[id] ??
              {
                'points': [
                  {'mm': 200, 'percent': 100},
                  {'mm': 800, 'percent': 0},
                ],
                'revision': 'demo-initial',
                'status': 'applied',
              },
          'measurement': {
            'distanceMm': [332, 530, 692][i],
            'measuredAt': DateTime.now().millisecondsSinceEpoch ~/ 1000,
            'fresh': true,
          },
        };
      }),
    };
  }
}

class CalibrationPage extends StatefulWidget {
  const CalibrationPage({
    super.key,
    required this.names,
    required this.apiUrl,
    this.demo = false,
  });
  final List<String> names;
  final String apiUrl;
  final bool demo;
  @override
  State<CalibrationPage> createState() => _CalibrationPageState();
}

class _CalibrationPageState extends State<CalibrationPage> {
  late final client = CalibrationClient(widget.apiUrl, demo: widget.demo);
  List<dynamic> tanks = [];
  String? error;
  bool busy = false;
  Future<void> load() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await client.request();
      if (mounted) setState(() => tanks = result['tanks'] as List);
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  void initState() {
    super.initState();
    if (client.signedIn) load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    appBar: AppBar(
      title: const Text('水位の補正'),
      backgroundColor: const Color(0xFFF5FAFA),
    ),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        if (widget.demo)
          const Padding(
            padding: EdgeInsets.only(bottom: 12),
            child: Text('デモ', style: TextStyle(color: cloudAqua)),
          ),
        if (busy) const LinearProgressIndicator(),
        if (error != null)
          Text(error!, style: const TextStyle(color: Colors.red)),
        for (var i = 0; i < 3; i++)
          Card(
            color: Colors.white,
            elevation: 0,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(18),
            ),
            child: ListTile(
              leading: const Icon(Icons.water_drop_outlined, color: cloudAqua),
              title: Text(widget.names[i]),
              subtitle: i < tanks.length && tanks[i]['desired'] != null
                  ? Text(statusText(tanks[i]['desired'] as Map?))
                  : null,
              trailing: const Icon(Icons.chevron_right),
              onTap: () async {
                await Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => CalibrationEditor(
                      client: client,
                      tankId: 'tank-${i + 1}',
                      name: widget.names[i],
                    ),
                  ),
                );
                if (!mounted) return;
                if (client.signedIn) load();
              },
            ),
          ),
      ],
    ),
  );
}

Future<bool> requestCalibrationPasscode(
  BuildContext context,
  CalibrationClient client,
) async {
  final controller = TextEditingController();
  final accepted = await showDialog<bool>(
    context: context,
    builder: (context) {
      bool busy = false;
      String? error;
      return StatefulBuilder(
        builder: (context, setState) {
          Future<void> submit() async {
            if (busy) return;
            setState(() {
              busy = true;
              error = null;
            });
            try {
              await client.unlock(controller.text);
              if (context.mounted) Navigator.pop(context, true);
            } catch (e) {
              if (context.mounted) {
                setState(() {
                  busy = false;
                  error = e is CloudFailure ? e.message : '確認してください';
                });
              }
            }
          }

          return PopScope(
            canPop: !busy,
            child: AlertDialog(
              title: const Text('パスコード'),
              content: TextField(
                key: const ValueKey('calibration-passcode'),
                controller: controller,
                autofocus: true,
                obscureText: true,
                enableSuggestions: false,
                autocorrect: false,
                maxLength: 4,
                keyboardType: TextInputType.number,
                enabled: !busy,
                decoration: InputDecoration(counterText: '', errorText: error),
                onSubmitted: (_) => submit(),
              ),
              actions: [
                TextButton(
                  onPressed: busy ? null : () => Navigator.pop(context, false),
                  child: const Text('キャンセル'),
                ),
                FilledButton(
                  onPressed: busy ? null : submit,
                  child: Text(busy ? '確認中…' : '解除'),
                ),
              ],
            ),
          );
        },
      );
    },
  );
  // Dispose after the dialog's exit animation releases its field.
  Future<void>.delayed(const Duration(milliseconds: 400), controller.dispose);
  return accepted ?? false;
}

String statusText(Map? desired) => desired == null
    ? '未設定'
    : desired['status'] == 'applied'
    ? '反映済み'
    : '反映待ち';

class CalibrationEditor extends StatefulWidget {
  const CalibrationEditor({
    super.key,
    required this.client,
    required this.tankId,
    required this.name,
  });
  final CalibrationClient client;
  final String tankId, name;
  @override
  State<CalibrationEditor> createState() => _CalibrationEditorState();
}

class _CalibrationEditorState extends State<CalibrationEditor> {
  final empty = TextEditingController(), full = TextEditingController();
  final middle = <(TextEditingController, TextEditingController)>[];
  Map<String, dynamic>? tank;
  String? error;
  bool busy = false, loaded = false;
  String? editRevision;
  Timer? timer;
  bool get fresh {
    final m = tank?['measurement'] as Map?;
    final at = (m?['measuredAt'] as num?)?.toInt();
    return m?['fresh'] == true &&
        at != null &&
        DateTime.now().millisecondsSinceEpoch ~/ 1000 - at <= 120;
  }

  List<Map<String, num>> get points => [
    {'mm': num.tryParse(full.text) ?? double.nan, 'percent': 100},
    ...middle.map(
      (p) => {
        'mm': num.tryParse(p.$1.text) ?? double.nan,
        'percent': num.tryParse(p.$2.text) ?? double.nan,
      },
    ),
    {'mm': num.tryParse(empty.text) ?? double.nan, 'percent': 0},
  ];
  Future<void> refresh({bool fill = false}) async {
    if (!widget.client.signedIn || busy) return;
    try {
      final data = await widget.client.request();
      final next = Map<String, dynamic>.from(
        (data['tanks'] as List).firstWhere((x) => x['tankId'] == widget.tankId),
      );
      if (!mounted) return;
      setState(() {
        tank = next;
        if (fill) {
          editRevision = next['desired']?['revision'] as String?;
        }
        loaded = true;
        if (fill) error = null;
      });
      if (fill) {
        final rows =
            (next['desired']?['points'] ?? next['current']?['points']) as List?;
        if (rows != null && rows.length >= 2) {
          full.text = '${rows.first['mm']}';
          empty.text = '${rows.last['mm']}';
          for (final p in middle) {
            p.$1.dispose();
            p.$2.dispose();
          }
          middle.clear();
          for (final p in rows.skip(1).take(rows.length - 2)) {
            middle.add((
              TextEditingController(text: '${p['mm']}'),
              TextEditingController(text: '${p['percent']}'),
            ));
          }
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          error = '$e';
          loaded = false;
        });
      }
    }
  }

  @override
  void initState() {
    super.initState();
    refresh(fill: true);
    timer = Timer.periodic(const Duration(seconds: 10), (_) => refresh());
  }

  @override
  void dispose() {
    timer?.cancel();
    empty.dispose();
    full.dispose();
    for (final p in middle) {
      p.$1.dispose();
      p.$2.dispose();
    }
    super.dispose();
  }

  Future<void> save() async {
    final validation = calibrationError(points);
    if (validation != null) {
      setState(() => error = validation);
      return;
    }
    if (!loaded) {
      setState(() => error = 'パスコードを入力してください。');
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final response = await widget.client.request(
        body: {
          'tankId': widget.tankId,
          'points': points,
          'expectedRevision': editRevision,
        },
      );
      editRevision = response['calibration']['revision'] as String;
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('保存しました')));
      }
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) {
        setState(() => busy = false);
        await refresh();
      }
    }
  }

  Widget distance(String label, TextEditingController controller) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: Row(
      children: [
        SizedBox(
          width: 48,
          child: Text(
            label,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        ),
        Expanded(
          child: TextField(
            controller: controller,
            enabled: widget.client.signedIn && !busy,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            textAlign: TextAlign.right,
            style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w600),
            decoration: InputDecoration(
              hintText: '—',
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 12,
                vertical: 10,
              ),
              border: InputBorder.none,
            ),
            onChanged: (_) => setState(() {}),
          ),
        ),
        const Text('mm', style: TextStyle(color: Color(0xFF71878B))),
        TextButton(
          onPressed: widget.client.signedIn && fresh && !busy
              ? () => setState(
                  () =>
                      controller.text = '${tank!['measurement']['distanceMm']}',
                )
              : null,
          child: const Text('今の値'),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final m = tank?['measurement'] as Map?;
    final unlocked = widget.client.signedIn;
    return Scaffold(
      backgroundColor: const Color(0xFFF5FAFA),
      appBar: AppBar(
        title: Text(widget.name),
        backgroundColor: const Color(0xFFF5FAFA),
        actions: [
          if (unlocked)
            IconButton(
              tooltip: '再取得',
              onPressed: busy ? null : () => refresh(fill: true),
              icon: const Icon(Icons.refresh),
            ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(20, 12, 20, 16),
        child: FilledButton(
          onPressed: busy
              ? null
              : !unlocked
              ? () async {
                  final ok = await requestCalibrationPasscode(
                    context,
                    widget.client,
                  );
                  if (!mounted || !ok) return;
                  setState(() {});
                  await refresh(fill: true);
                }
              : loaded
              ? save
              : null,
          child: Text(
            busy
                ? '保存中…'
                : unlocked
                ? '保存'
                : '編集',
          ),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (widget.client.demo)
            const Padding(
              padding: EdgeInsets.only(bottom: 12),
              child: Text('デモ · この端末だけに保存', style: TextStyle(color: cloudAqua)),
            ),
          if (tank?['desired'] != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: Text(
                statusText(tank?['desired'] as Map?),
                style: const TextStyle(color: cloudAqua),
              ),
            ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(18),
            ),
            child: Column(
              children: [
                distance('空', empty),
                const Divider(height: 1),
                distance('満水', full),
              ],
            ),
          ),
          if (unlocked)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 14),
              child: Text(
                fresh ? '現在 ${m?['distanceMm']} mm' : '測定待ち',
                style: const TextStyle(color: Color(0xFF71878B)),
              ),
            ),
          if (unlocked)
            ExpansionTile(
              title: const Text('詳細'),
              children: [
                for (var i = 0; i < middle.length; i++)
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: middle[i].$1,
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          decoration: const InputDecoration(labelText: 'mm'),
                          onChanged: (_) => setState(() {}),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: TextField(
                          controller: middle[i].$2,
                          keyboardType: const TextInputType.numberWithOptions(
                            decimal: true,
                          ),
                          decoration: const InputDecoration(labelText: '％'),
                          onChanged: (_) => setState(() {}),
                        ),
                      ),
                      IconButton(
                        onPressed: () => setState(() {
                          final p = middle.removeAt(i);
                          p.$1.dispose();
                          p.$2.dispose();
                        }),
                        icon: const Icon(Icons.remove_circle_outline),
                      ),
                    ],
                  ),
                TextButton(
                  onPressed: middle.length < 6
                      ? () => setState(
                          () => middle.add((
                            TextEditingController(),
                            TextEditingController(),
                          )),
                        )
                      : null,
                  child: const Text('追加'),
                ),
              ],
            ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(error!, style: const TextStyle(color: Colors.red)),
            ),
        ],
      ),
    );
  }
}
