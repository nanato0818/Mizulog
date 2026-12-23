import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter/cupertino.dart';
import 'package:flutter/foundation.dart';
import 'notification_settings.dart';
import 'app_information.dart';
import 'cloud/water_cloud.dart';
import 'cloud/calibration.dart';
import 'cloud/cloud_history.dart';
import 'cloud/push_notifications.dart';
import 'package:flutter/services.dart';

const aqua = Color(0xFF29B6C8);
Color tankLevelColor(double level, int warningThreshold) {
  final percent = (level * 100).round();
  if (percent <= 10) return const Color(0xFFC44747);
  if (percent <= warningThreshold) return const Color(0xFFB87519);
  return const Color(0xFF087E8D);
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarBrightness: Brightness.light,
      statusBarIconBrightness: Brightness.dark,
    ),
  );
  runApp(const WaterLevelApp());
}

class WaterLevelApp extends StatelessWidget {
  const WaterLevelApp({super.key});
  @override
  Widget build(BuildContext context) => CloudGate(
    homeBuilder: (cloud) => MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Mizulog',
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: aqua)),
      home: CowLoadingScreen(cloud: cloud),
    ),
  );
}

class CowLoadingScreen extends StatefulWidget {
  const CowLoadingScreen({super.key, this.cloud});
  final WaterCloud? cloud;
  @override
  State<CowLoadingScreen> createState() => _CowLoadingScreenState();
}

class _CowLoadingScreenState extends State<CowLoadingScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController walk = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 780),
  )..repeat();
  ui.Image? cow;
  Timer? departure;
  @override
  void initState() {
    super.initState();
    loadCow();
  }

  Future<void> loadCow() async {
    final data = await rootBundle.load('assets/images/cow-flat-v2.png');
    final codec = await ui.instantiateImageCodec(data.buffer.asUint8List());
    final frame = await codec.getNextFrame();
    codec.dispose();
    if (!mounted) {
      frame.image.dispose();
      return;
    }
    setState(() => cow = frame.image);
    // Start the minimum display time after the cow's first visible frame.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      departure = Timer(const Duration(seconds: 1), openHome);
    });
  }

  void openHome() {
    if (!mounted) return;
    final cloud = widget.cloud;
    final reducedMotion = MediaQuery.disableAnimationsOf(context);
    Navigator.of(context).pushReplacement(
      PageRouteBuilder<void>(
        transitionDuration: Duration(milliseconds: reducedMotion ? 0 : 1000),
        pageBuilder: (context, animation, secondaryAnimation) =>
            WaterHomeScreen(cloud: cloud),
        transitionsBuilder: (context, animation, secondaryAnimation, child) {
          final ease = CurvedAnimation(
            parent: animation,
            curve: Curves.easeInOutCubic,
          );
          return AnimatedBuilder(
            animation: animation,
            builder: (context, _) => Stack(
              fit: StackFit.expand,
              children: [
                // Blending aqua over the outgoing aqua screen fades only the cow.
                Opacity(
                  opacity: ease.value,
                  child: const ColoredBox(color: aqua),
                ),
                ClipPath(
                  clipper: RisingWaveClipper(ease.value, animation.value),
                  child: child,
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  @override
  void dispose() {
    departure?.cancel();
    walk.dispose();
    cow?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final still = MediaQuery.disableAnimationsOf(context);
    return Scaffold(
      backgroundColor: aqua,
      body: Center(
        child: Semantics(
          label: '読み込み中',
          child: AnimatedBuilder(
            animation: walk,
            builder: (context, child) => SizedBox(
              width: 220,
              height: 158,
              child: cow == null
                  ? null
                  : CustomPaint(
                      painter: CowWalkPainter(cow!, still ? 0 : walk.value),
                    ),
            ),
          ),
        ),
      ),
    );
  }
}

class CowWalkPainter extends CustomPainter {
  CowWalkPainter(this.image, this.phase);
  final ui.Image image;
  final double phase;

  Path region(List<Offset> points) => Path()..addPolygon(points, true);
  @override
  void paint(Canvas c, Size size) {
    c.scale(size.width / 1536);
    final t = phase * math.pi * 2;
    c.drawOval(
      const Rect.fromLTWH(350, 981, 750, 30),
      Paint()..color = const Color(0xFF163E46).withValues(alpha: .12),
    );
    c.save();
    c.translate(0, -math.cos(t * 2) * 10);
    final paint = Paint()..filterQuality = FilterQuality.high;
    void leg(Path mask, Offset pivot, double step) {
      c.save();
      c.translate(pivot.dx, pivot.dy);
      c.rotate(step * .28);
      c.translate(-pivot.dx, -pivot.dy);
      c.clipPath(mask);
      c.drawImage(image, Offset.zero, paint);
      c.restore();
    }

    // The image is composited as a torso and four overlapping leg regions.
    // Upper leg overlap hides the joints while each lower leg swings independently.
    leg(
      region(const [
        Offset(505, 747),
        Offset(657, 747),
        Offset(675, 985),
        Offset(513, 985),
        Offset(482, 795),
      ]),
      const Offset(540, 755),
      math.sin(t + math.pi),
    );
    leg(
      region(const [
        Offset(978, 748),
        Offset(1095, 748),
        Offset(1130, 988),
        Offset(984, 988),
        Offset(944, 803),
      ]),
      const Offset(1007, 755),
      math.sin(t),
    );
    leg(
      region(const [
        Offset(335, 744),
        Offset(507, 744),
        Offset(483, 808),
        Offset(510, 989),
        Offset(337, 989),
      ]),
      const Offset(420, 755),
      math.sin(t),
    );
    leg(
      region(const [
        Offset(816, 744),
        Offset(972, 744),
        Offset(942, 808),
        Offset(986, 990),
        Offset(811, 990),
      ]),
      const Offset(906, 755),
      math.sin(t + math.pi),
    );
    c.save();
    c.clipRect(const Rect.fromLTWH(0, 0, 1536, 779));
    c.drawImage(image, Offset.zero, paint);
    c.restore();
    c.restore();
  }

  @override
  bool shouldRepaint(covariant CowWalkPainter oldDelegate) =>
      oldDelegate.phase != phase || oldDelegate.image != image;
}

class WaterHomeScreen extends StatefulWidget {
  const WaterHomeScreen({super.key, this.cloud});
  final WaterCloud? cloud;
  @override
  State<WaterHomeScreen> createState() => _WaterHomeScreenState();
}

class _WaterHomeScreenState extends State<WaterHomeScreen>
    with SingleTickerProviderStateMixin, WidgetsBindingObserver {
  int selectedTab = const int.fromEnvironment(
    'WATER_INITIAL_TAB',
    defaultValue: 0,
  ).clamp(0, 2);
  int historyPeriod = 0;
  final List<int?> inspectedSamples = [null, null, null];
  bool animateWater = true;
  WaterSettings settings = WaterSettings();
  bool settingsLoaded = false;
  bool notificationBusy = false;
  String? notificationError;
  late final push = PushNotifications(
    widget.cloud?.config.apiUrl ?? CloudConfig.environment.apiUrl,
  );
  static const notificationsChannel = MethodChannel('water/notifications');
  final levels = <double>[.78, .45, .18];
  late final AnimationController water;
  ui.Image? tank;
  Timer? cloudTimer;
  bool foreground = true;
  void scheduleCloud() {
    cloudTimer?.cancel();
    final cloud = widget.cloud;
    if (cloud == null || !foreground) return;
    final fast = selectedTab == 0 && !settings.debugMode && cloud.fastPolling;
    cloudTimer = Timer(Duration(seconds: fast ? 2 : 60), () async {
      if (!mounted || !foreground) return;
      if (ModalRoute.of(context)?.isCurrent == true) await cloud.refresh();
      if (mounted) scheduleCloud();
    });
  }

  bool get live => widget.cloud != null && !settings.debugMode;
  Map<String, dynamic>? activeDebug(int index) {
    final debug = widget.cloud?.debugFor(index);
    return !settings.debugMode && debug?['state'] == 'active' ? debug : null;
  }

  WaterSample? homeSample(int index) {
    final debug = activeDebug(index);
    final sensor = debug?['sensors']?['tank-${index + 1}'];
    final at = debug?['at'];
    if (at is int && sensor?['state'] == 0 && sensor?['percent'] is num) {
      return WaterSample(
        (sensor['percent'] as num).toDouble(),
        DateTime.fromMillisecondsSinceEpoch(at * 1000, isUtc: true),
        false,
        serverStale: widget.cloud!.serverNow - at > 15,
      );
    }
    final sample = widget.cloud?.latest[index];
    if (sample == null ||
        sample.isTest ||
        sample.measuredAt.isAfter(
          DateTime.now().add(const Duration(minutes: 5)),
        ))
      return null;
    return sample;
  }

  String? homeStatus(int index, WaterSample? sample) {
    if (settings.debugMode) return null;
    if (widget.cloud?.error != null) return '通信できません';
    if (activeDebug(index) case final debug?) {
      final sensor = debug['sensors']?['tank-${index + 1}'];
      if (sensor?['state'] != 0 || sensor?['percent'] == null)
        return 'デバッグ測定待ち';
    }
    if (widget.cloud?.rainPossible(index) == true) return '測定失敗が続いています';
    if (sample == null) return '未取得';
    if (sample.stale) return '測定の更新停止';
    return null;
  }

  Future<void> refreshHome() async {
    if (!settings.debugMode) await widget.cloud?.refresh();
  }

  void showTankStatus(int index) {
    final sample = homeSample(index);
    final reason = homeStatus(index, sample) ?? '測定済み';
    showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      useSafeArea: true,
      showDragHandle: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => SizedBox(
        key: const ValueKey('tank-status-sheet'),
        width: double.infinity,
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 0, 24, 28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  settings.tankNames[index],
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 12),
                Text(reason),
                if (sample != null && !sample.isTest)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text(
                      '最終測定 ${sampleTime(sample.measuredAt)}',
                      style: const TextStyle(color: Color(0xFF71878B)),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void cloudChanged() {
    if (!mounted) return;
    setState(() {});
    if (widget.cloud?.loading == false) scheduleCloud();
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    water = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 4),
    )..repeat();
    loadTank();
    loadSettings();
    if (widget.cloud != null) {
      cloudChanged();
      widget.cloud!.addListener(cloudChanged);
      scheduleCloud();
    }
  }

  Future<void> loadSettings() async {
    final saved = await WaterSettings.load();
    if (!mounted) return;
    setState(() {
      settings = saved;
      settingsLoaded = true;
    });
    syncNotificationSettings();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    scheduleCloud();
    if (foreground && settingsLoaded) {
      refreshHome();
      syncNotificationSettings();
    }
  }

  Future<bool> syncNotificationSettings() async {
    try {
      await push.sync(settings);
      if (mounted) setState(() => notificationError = null);
      return true;
    } catch (e) {
      if (mounted) {
        setState(
          () => notificationError = e is CloudFailure
              ? e.message
              : e is PlatformException
              ? e.message
              : '通知設定の同期待ち',
        );
      }
      return false;
    }
  }

  Future<void> saveSettings({bool sync = true}) async {
    try {
      await settings.save();
      if (sync) await syncNotificationSettings();
    } catch (_) {
      message('設定を保存できませんでした。もう一度お試しください。');
    }
  }

  void message(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> enableNotifications(bool value) async {
    if (notificationBusy) return;
    setState(() => notificationBusy = true);
    try {
      if (value) {
        final allowed =
            await notificationsChannel.invokeMethod<bool>('authorize') ?? false;
        if (!mounted) return;
        if (!allowed) {
          message('端末の設定で通知を許可してください。');
          return;
        }
      }
      if (!mounted) return;
      setState(() => settings.notifications = value);
      await saveSettings(sync: false);
      final ok = await syncNotificationSettings();
      if (!ok && value && mounted) {
        setState(() => settings.notifications = false);
        await saveSettings(sync: false);
        final reason = notificationError ?? '通知を登録できませんでした。';
        await syncNotificationSettings();
        message(reason);
      }
    } on PlatformException catch (e) {
      message(e.message ?? '通知を登録できませんでした。');
    } on MissingPluginException {
      message('この端末では通知を利用できません。');
    } finally {
      if (mounted) setState(() => notificationBusy = false);
    }
  }

  Future<void> testNotification() async {
    if (notificationBusy || !settings.notifications || settings.debugMode) {
      return;
    }
    setState(() => notificationBusy = true);
    try {
      if (await syncNotificationSettings()) {
        await push.test();
        message('テスト通知を送信しました。');
      } else {
        message(notificationError ?? '通知を登録できませんでした。');
      }
    } catch (e) {
      message(e is CloudFailure ? e.message : 'テスト通知を送れませんでした。');
    } finally {
      if (mounted) setState(() => notificationBusy = false);
    }
  }

  Future<void> renameTank(int index) async {
    final text = TextEditingController(text: settings.tankNames[index]);
    final name = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('水槽の名前'),
        content: TextField(
          controller: text,
          maxLength: 20,
          autofocus: true,
          decoration: const InputDecoration(hintText: '設置場所など'),
          onSubmitted: (value) {
            if (value.trim().isNotEmpty) {
              Navigator.pop(dialogContext, value.trim());
            }
          },
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('キャンセル'),
          ),
          TextButton(
            onPressed: () {
              if (text.text.trim().isNotEmpty) {
                Navigator.pop(dialogContext, text.text.trim());
              }
            },
            child: const Text('保存'),
          ),
        ],
      ),
    );
    Future<void>.delayed(const Duration(milliseconds: 400), text.dispose);
    if (name == null || !mounted) return;
    setState(() => settings.tankNames[index] = name);
    await saveSettings();
  }

  Widget settingsGroup(List<Widget> children) => Material(
    color: Colors.white,
    borderRadius: BorderRadius.circular(22),
    clipBehavior: Clip.antiAlias,
    child: Column(children: children),
  );

  Future<void> loadTank() async {
    final data = await rootBundle.load('assets/images/tank-weathered-v3.png');
    final codec = await ui.instantiateImageCodec(data.buffer.asUint8List());
    final frame = await codec.getNextFrame();
    codec.dispose();
    if (!mounted) {
      frame.image.dispose();
      return;
    }
    setState(() => tank = frame.image);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    cloudTimer?.cancel();
    widget.cloud?.removeListener(cloudChanged);
    water.dispose();
    tank?.dispose();
    super.dispose();
  }

  Widget maintenanceResult(int index, Map<String, dynamic> debug) {
    final state = debug['state'];
    final sample = debug['sensors']?['tank-${index + 1}'];
    final now = widget.cloud!.serverNow;
    final remaining = ((debug['until'] as int) - now).clamp(0, 900);
    final normal = widget.cloud?.latest[index];
    const statuses = [
      '有効',
      '近距離・範囲外',
      '遠距離・範囲外',
      'センサー応答なし',
      'フレーム受信不良',
      '測定数不足',
    ];
    final lines = <String>[
      if (state == 'waiting')
        'デバッグ開始待ち · 子機の起床待ち'
      else if (state == 'stopping')
        '停止指示済み · 子機の応答待ち'
      else
        '最速デバッグ · 残り ${remaining ~/ 60}:${(remaining % 60).toString().padLeft(2, "0")}',
      if (sample != null)
        '今回の測定　${sample["mm"] == null ? "" : "${sample["mm"]} mm · "}${statuses[sample["state"] as int]}',
      if (sample != null) '最終受信　${math.max(0, now - (debug["at"] as int))}秒前',
      if (normal != null && !normal.isTest && !normal.estimated)
        '直近の実測水位　${normal.percent.toStringAsFixed(1)}% · ${sampleTime(normal.measuredAt)}',
    ];
    return Align(
      alignment: Alignment.centerLeft,
      child: Text(
        lines.join('\n'),
        style: const TextStyle(
          fontSize: 12,
          height: 1.5,
          color: Color(0xFF23636B),
        ),
      ),
    );
  }

  Widget tankSection(BuildContext context, int index) {
    final sample = homeSample(index);
    final status = homeStatus(index, sample);
    final level = settings.debugMode ? levels[index] : sample?.level;
    return Padding(
      key: ValueKey('tank-card-$index'),
      padding: EdgeInsets.symmetric(horizontal: 18, vertical: 12),
      child: Column(
        children: [
          if (!settings.debugMode)
            if (widget.cloud?.debugFor(index)
                case final Map<String, dynamic> debug)
              maintenanceResult(index, debug),
          SizedBox(
            height: 28,
            child: Row(
              children: [
                Text(
                  settings.tankNames[index],
                  style: const TextStyle(
                    fontSize: 14,
                    color: Color(0xFF526D73),
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const Spacer(),
                if (!settings.debugMode && sample?.estimated == true)
                  const Padding(
                    padding: EdgeInsets.only(right: 6),
                    child: Text(
                      '推定',
                      style: TextStyle(fontSize: 11, color: Color(0xFFB87519)),
                    ),
                  ),
                if (status != null)
                  IconButton(
                    key: ValueKey('tank-warning-$index'),
                    tooltip: '状態',
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(
                      minWidth: 36,
                      minHeight: 28,
                    ),
                    onPressed: () => showTankStatus(index),
                    icon: const Icon(
                      Icons.error_outline_rounded,
                      size: 17,
                      color: Color(0xFFB87519),
                    ),
                  ),
                Text(
                  level != null ? '${(level * 100).round()}' : '—',
                  key: ValueKey('tank-percent-$index'),
                  style: TextStyle(
                    fontSize: 28,
                    height: 1,
                    fontWeight: FontWeight.w700,
                    color: status != null || level == null
                        ? const Color(0xFF71878B)
                        : tankLevelColor(level, settings.threshold),
                  ),
                ),
                Text(
                  ' %',
                  style: TextStyle(
                    fontSize: 11,
                    color: status != null || level == null
                        ? const Color(0xFF71878B)
                        : tankLevelColor(level, settings.threshold),
                  ),
                ),
              ],
            ),
          ),
          if (status != null)
            Align(
              alignment: Alignment.centerLeft,
              child: Text(
                sample == null
                    ? (status == '未取得' ? status : '$status · 未取得')
                    : '$status · 最終測定 ${sampleTime(sample.measuredAt)}',
                style: const TextStyle(fontSize: 12, color: Color(0xFF526D73)),
              ),
            ),
          if (status == '測定失敗が続いています') ...[
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.grain, size: 17, color: Color(0xFF287584)),
                  SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      '牧場周辺で降雨が推定されています。雨がセンサーに影響している可能性があります。',
                      style: TextStyle(
                        fontSize: 12,
                        height: 1.4,
                        color: Color(0xFF37656E),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                onPressed: () =>
                    openMizulogLink(context, 'https://open-meteo.com/'),
                child: const Text(
                  '気象データ：Open-Meteo',
                  style: TextStyle(fontSize: 12),
                ),
              ),
            ),
          ],
          const SizedBox(height: 8),
          Opacity(
            opacity: status == null ? 1 : 0.55,
            child: LayoutBuilder(
              builder: (context, constraints) {
                final width = constraints.maxWidth;
                // Crop only transparent asset margins; preserve the tank's pixel scale.
                return ClipRect(
                  child: SizedBox(
                    width: width,
                    height: width * 840 / 1642,
                    child: OverflowBox(
                      alignment: Alignment.topCenter,
                      minHeight: width * 958 / 1642,
                      maxHeight: width * 958 / 1642,
                      child: Transform.translate(
                        offset: Offset(0, -width * 60 / 1642),
                        child: SizedBox(
                          width: width,
                          height: width * 958 / 1642,
                          child: tank == null
                              ? null
                              : AnimatedBuilder(
                                  animation: water,
                                  builder: (context, _) => CustomPaint(
                                    painter: TankWaterPainter(
                                      tank!,
                                      level ?? 0,
                                      status != null ||
                                              !animateWater ||
                                              MediaQuery.disableAnimationsOf(
                                                context,
                                              )
                                          ? 0
                                          : water.value,
                                      available: level != null,
                                    ),
                                  ),
                                ),
                        ),
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget homeContent(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    body: SafeArea(
      child: Padding(
        padding: EdgeInsets.zero,
        child: LayoutBuilder(
          builder: (context, viewport) {
            const cardGap = 14.0;
            return RefreshIndicator(
              color: aqua,
              onRefresh: refreshHome,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(18, 12, 18, 130),
                children: [
                  if (settings.debugMode)
                    const Align(
                      alignment: Alignment.centerRight,
                      child: Padding(
                        padding: EdgeInsets.only(bottom: 8),
                        child: Text(
                          'デモ',
                          style: TextStyle(
                            fontSize: 11,
                            color: Color(0xFF71878B),
                          ),
                        ),
                      ),
                    ),
                  for (int group = 0; group < 2; group++) ...[
                    if (group == 1) const SizedBox(height: 20),
                    SizedBox(
                      height: 28,
                      child: Row(
                        children: [
                          Container(
                            width: 3,
                            height: 16,
                            decoration: BoxDecoration(
                              color: aqua,
                              borderRadius: BorderRadius.circular(2),
                            ),
                          ),
                          const SizedBox(width: 9),
                          Text(
                            group == 0 ? '水飲み場A' : '水飲み場B',
                            key: ValueKey(
                              'watering-place-${group == 0 ? 'a' : 'b'}',
                            ),
                            style: const TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF203B40),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 8),
                    Container(
                      key: ValueKey('watering-place-card-$group'),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Column(
                        children: [
                          if (group == 0) ...[
                            tankSection(context, 0),
                            const SizedBox(height: cardGap),
                            tankSection(context, 1),
                          ] else
                            tankSection(context, 2),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: 24),
                  if (settings.debugMode)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                      decoration: BoxDecoration(
                        color: const Color(0xFFE7F3F4),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Padding(
                            padding: EdgeInsets.only(top: 4, left: 4),
                            child: Text(
                              'デモ · 水位調整',
                              style: TextStyle(
                                fontSize: 9,
                                color: Color(0xFF71878B),
                              ),
                            ),
                          ),
                          Row(
                            children: List.generate(
                              3,
                              (index) => Expanded(
                                child: Column(
                                  children: [
                                    Text(
                                      settings.tankNames[index],
                                      style: const TextStyle(
                                        fontSize: 9,
                                        color: Color(0xFF526D73),
                                      ),
                                    ),
                                    SizedBox(
                                      height: 30,
                                      child: SliderTheme(
                                        data: SliderTheme.of(context).copyWith(
                                          activeTrackColor: aqua,
                                          thumbColor: aqua,
                                          trackHeight: 2,
                                          inactiveTrackColor: const Color(
                                            0xFFCCDDE0,
                                          ),
                                          overlayShape:
                                              const RoundSliderOverlayShape(
                                                overlayRadius: 12,
                                              ),
                                          thumbShape:
                                              const RoundSliderThumbShape(
                                                enabledThumbRadius: 5,
                                              ),
                                        ),
                                        child: Slider(
                                          key: ValueKey('tank-slider-$index'),
                                          value: levels[index],
                                          label:
                                              '${(levels[index] * 100).round()}%',
                                          semanticFormatterCallback: (v) =>
                                              '${settings.tankNames[index]}、${(v * 100).round()}パーセント',
                                          onChanged: (v) =>
                                              setState(() => levels[index] = v),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            );
          },
        ),
      ),
    ),
  );
  @override
  Widget build(BuildContext context) => Stack(
    children: [
      Positioned.fill(
        child: selectedTab == 0
            ? homeContent(context)
            : selectedTab == 1
            ? detailContent(context)
            : settingsContent(context),
      ),
      Positioned(
        left: 0,
        right: 0,
        bottom: 0,
        child: NativeWaterTabs(
          selected: selectedTab,
          onSelected: (index) {
            setState(() => selectedTab = index);
            scheduleCloud();
            if (index == 0) refreshHome();
          },
        ),
      ),
    ],
  );

  Widget heading(String title, Widget child) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.fromLTRB(24, 28, 24, 130),
        children: [
          Text(
            title,
            style: const TextStyle(
              fontSize: 28,
              fontWeight: FontWeight.w700,
              color: Color(0xFF203B40),
            ),
          ),
          const SizedBox(height: 24),
          child,
        ],
      ),
    ),
  );

  Widget tankPreview(int index) => AspectRatio(
    aspectRatio: 1642 / 958,
    child: tank == null
        ? const SizedBox.shrink()
        : AnimatedBuilder(
            animation: water,
            builder: (context, _) => CustomPaint(
              painter: TankWaterPainter(
                tank!,
                levels[index],
                !animateWater || MediaQuery.disableAnimationsOf(context)
                    ? 0
                    : water.value,
              ),
            ),
          ),
  );

  List<List<double>> demoHistory() {
    final hours = [24, 168, 720][historyPeriod];
    final step = [1, 2, 8][historyPeriod];
    const consumption = [.024, .034, .045];
    const cycleLength = [32.0, 24.0, 18.0];
    const offsets = [8.0, 15.0, 17.0];
    return List.generate(
      3,
      (tank) => List.generate(hours ~/ step + 1, (point) {
        final age = hours - point * step;
        if (age == 0) return levels[tank];
        final cycle = (offsets[tank] - age) % cycleLength[tank];
        return (.97 - cycle * consumption[tank] + math.sin(age * .4) * .008)
            .clamp(.04, .98);
      }),
    );
  }

  Widget detailContent(BuildContext context) {
    if (live) {
      return CloudHistory(cloud: widget.cloud!, names: settings.tankNames);
    }
    if (!settings.debugMode) {
      return heading('残量の推移', const Text('データなし'));
    }
    final history = demoHistory();
    final hours = [24, 168, 720][historyPeriod];
    return Scaffold(
      backgroundColor: const Color(0xFFF6F8F8),
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(22, 22, 22, 130),
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                const Text(
                  '残量の推移',
                  style: TextStyle(
                    fontSize: 25,
                    fontWeight: FontWeight.w700,
                    letterSpacing: -.6,
                    color: Color(0xFF203B40),
                  ),
                ),
                const Spacer(),
                const Text(
                  'デモ',
                  style: TextStyle(fontSize: 11, color: Color(0xFF899A9D)),
                ),
              ],
            ),
            const SizedBox(height: 20),
            CupertinoSlidingSegmentedControl<int>(
              groupValue: historyPeriod,
              backgroundColor: const Color(0xFFE9EEEE),
              thumbColor: Colors.white,
              padding: const EdgeInsets.all(4),
              children: {
                for (int i = 0; i < 3; i++)
                  i: Padding(
                    key: ValueKey('period-$i'),
                    padding: const EdgeInsets.symmetric(
                      vertical: 7,
                      horizontal: 12,
                    ),
                    child: Text(
                      ['24時間', '7日', '30日'][i],
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: historyPeriod == i
                            ? FontWeight.w600
                            : FontWeight.w400,
                        color: historyPeriod == i
                            ? const Color(0xFF203B40)
                            : const Color(0xFF839396),
                      ),
                    ),
                  ),
              },
              onValueChanged: (value) {
                if (value == null) return;
                setState(() {
                  historyPeriod = value;
                  inspectedSamples.fillRange(0, 3, null);
                });
              },
            ),
            const SizedBox(height: 22),
            for (int index = 0; index < 3; index++) ...[
              Container(
                key: ValueKey('history-card-$index'),
                padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        Container(
                          width: 3,
                          height: 16,
                          decoration: BoxDecoration(
                            color: aqua,
                            borderRadius: BorderRadius.circular(3),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          settings.tankNames[index],
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                            color: Color(0xFF526D73),
                          ),
                        ),
                        const Spacer(),
                        if (inspectedSamples[index] != null)
                          Padding(
                            padding: const EdgeInsets.only(right: 8),
                            child: Text(
                              historyMoment(
                                hours,
                                history[index].length,
                                inspectedSamples[index]!,
                              ),
                              style: const TextStyle(
                                fontSize: 10,
                                color: Color(0xFF899A9D),
                              ),
                            ),
                          ),
                        Text(
                          '${(history[index][inspectedSamples[index] ?? history[index].length - 1] * 100).round()}%',
                          key: ValueKey('history-percent-$index'),
                          style: const TextStyle(
                            fontSize: 24,
                            fontWeight: FontWeight.w600,
                            letterSpacing: -.7,
                            color: Color(0xFF203B40),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    LayoutBuilder(
                      builder: (context, constraints) {
                        void inspect(double x) => setState(() {
                          inspectedSamples[index] =
                              ((x - 30) /
                                      (constraints.maxWidth - 40) *
                                      (history[index].length - 1))
                                  .round()
                                  .clamp(0, history[index].length - 1);
                        });
                        return GestureDetector(
                          onTapDown: (event) => inspect(event.localPosition.dx),
                          onHorizontalDragUpdate: (event) =>
                              inspect(event.localPosition.dx),
                          onDoubleTap: () =>
                              setState(() => inspectedSamples[index] = null),
                          child: Semantics(
                            label:
                                '第${index + 1}水槽、${['24時間', '7日', '30日'][historyPeriod]}のデモ残量グラフ',
                            child: SizedBox(
                              height: 112,
                              width: double.infinity,
                              child: CustomPaint(
                                key: ValueKey('history-chart-$index'),
                                painter: TankHistoryPainter(
                                  history[index],
                                  hours,
                                  inspectedSamples[index],
                                ),
                              ),
                            ),
                          ),
                        );
                      },
                    ),
                  ],
                ),
              ),
              if (index < 2) const SizedBox(height: 12),
            ],
            const SizedBox(height: 18),
            const Text(
              '仮データ',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 10, color: Color(0xFF899A9D)),
            ),
          ],
        ),
      ),
    );
  }

  Widget settingsContent(BuildContext context) => heading(
    '設定',
    !settingsLoaded
        ? const Center(child: CircularProgressIndicator(color: aqua))
        : Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                '水槽の名前',
                style: TextStyle(
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF526D73),
                ),
              ),
              const SizedBox(height: 10),
              settingsGroup(
                List.generate(
                  3,
                  (index) => ListTile(
                    title: Text(settings.tankNames[index]),
                    leading: const Icon(Icons.water_drop_outlined, color: aqua),
                    trailing: const Icon(
                      Icons.chevron_right_rounded,
                      color: Color(0xFF91A3A6),
                    ),
                    onTap: () => renameTank(index),
                  ),
                ),
              ),
              const SizedBox(height: 26),
              settingsGroup([
                ListTile(
                  key: const ValueKey('tank-calibration'),
                  title: const Text('水位の補正'),
                  leading: const Icon(Icons.straighten, color: aqua),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => CalibrationPage(
                        names: List<String>.from(settings.tankNames),
                        demo: settings.debugMode,
                        apiUrl:
                            widget.cloud?.config.apiUrl ??
                            CloudConfig.environment.apiUrl,
                      ),
                    ),
                  ),
                ),
              ]),
              const SizedBox(height: 26),
              settingsGroup([
                SwitchListTile.adaptive(
                  key: const ValueKey('debug-mode'),
                  title: const Text('デモモード'),
                  value: settings.debugMode,
                  activeTrackColor: aqua,
                  onChanged: (value) {
                    setState(() {
                      settings.debugMode = value;
                      inspectedSamples.fillRange(0, 3, null);
                    });
                    saveSettings();
                    if (!value) refreshHome();
                  },
                ),
              ]),
              const SizedBox(height: 26),
              const Text(
                '通知',
                style: TextStyle(
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF526D73),
                ),
              ),
              const SizedBox(height: 10),
              settingsGroup([
                SwitchListTile.adaptive(
                  key: const ValueKey('notifications-enabled'),
                  title: const Text('通知を受け取る'),
                  value: settings.notifications,
                  activeTrackColor: aqua,
                  onChanged: notificationBusy ? null : enableNotifications,
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 18, 16, 6),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Expanded(child: Text('通知する残量')),
                          Text(
                            '${settings.threshold}％以下',
                            key: const ValueKey('threshold-label'),
                            style: const TextStyle(
                              color: Color(0xFF087E8D),
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      const Text(
                        '3つの水槽に共通',
                        style: TextStyle(
                          color: Color(0xFF71878B),
                          fontSize: 12,
                        ),
                      ),
                      Slider(
                        key: const ValueKey('notification-threshold'),
                        min: 0,
                        max: 100,
                        divisions: 100,
                        activeColor: aqua,
                        value: settings.threshold.toDouble(),
                        label: '${settings.threshold}％',
                        onChanged: (value) =>
                            setState(() => settings.threshold = value.round()),
                        onChangeEnd: (_) => saveSettings(),
                      ),
                    ],
                  ),
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                SwitchListTile.adaptive(
                  key: const ValueKey('repeat-notification'),
                  title: const Text('水が少ないままなら再通知'),
                  subtitle: const Text('2時間ごと・補充されたら停止'),
                  value: settings.repeat,
                  activeTrackColor: aqua,
                  onChanged: (value) {
                    setState(() => settings.repeat = value);
                    saveSettings();
                  },
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                SwitchListTile.adaptive(
                  key: const ValueKey('disconnected-notification'),
                  title: const Text('通信が途切れたら知らせる'),
                  value: settings.disconnected,
                  activeTrackColor: aqua,
                  onChanged: (value) {
                    setState(() => settings.disconnected = value);
                    saveSettings();
                  },
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                ListTile(
                  title: const Text('通知を試す'),
                  leading: const Icon(
                    Icons.notifications_active_outlined,
                    color: aqua,
                  ),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap:
                      notificationBusy ||
                          !settings.notifications ||
                          settings.debugMode
                      ? null
                      : testNotification,
                ),
              ]),
              const SizedBox(height: 12),
              Text(
                settings.debugMode
                    ? 'デモ中は自動通知を停止します。'
                    : notificationError ?? 'アプリを閉じていても通知します。',
                style: TextStyle(
                  color: Color(0xFF71878B),
                  fontSize: 12,
                  height: 1.7,
                ),
              ),
              const SizedBox(height: 24),
              if (settings.debugMode)
                settingsGroup([
                  ListTile(
                    leading: const Icon(Icons.restart_alt_rounded, color: aqua),
                    title: const Text('デモの残量をリセット'),
                    subtitle: const Text('78%・45%・18%に戻す'),
                    onTap: () =>
                        setState(() => levels.setAll(0, [.78, .45, .18])),
                  ),
                ]),
              const SizedBox(height: 24),
              settingsGroup([
                ListTile(
                  key: const ValueKey('app-information'),
                  title: const Text('アプリ情報'),
                  leading: const Icon(Icons.info_outline, color: aqua),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => const MizulogAboutPage(),
                    ),
                  ),
                ),
              ]),
            ],
          ),
  );
}

class TankWaterPainter extends CustomPainter {
  TankWaterPainter(this.image, this.level, this.phase, {this.available = true});
  final bool available;
  final ui.Image image;
  final double level;
  final double phase;
  Path polygon(List<Offset> points) => Path()..addPolygon(points, true);

  // Matching corner pairs trace the chamfered interior from rim to floor.
  static const top = <Offset>[
    Offset(239, 89),
    Offset(1398, 89),
    Offset(1486, 123),
    Offset(1600, 346),
    Offset(1543, 402),
    Offset(145, 402),
    Offset(42, 346),
    Offset(145, 122),
  ];
  static const bottom = <Offset>[
    Offset(270, 565),
    Offset(1371, 565),
    Offset(1438, 592),
    Offset(1498, 831),
    Offset(1440, 878),
    Offset(201, 878),
    Offset(137, 831),
    Offset(184, 592),
  ];

  @override
  void paint(Canvas c, Size size) {
    c.scale(size.width / 1642, size.height / 958);
    if (!available) {
      c.drawImage(
        image,
        Offset.zero,
        Paint()
          ..filterQuality = FilterQuality.high
          ..colorFilter = const ColorFilter.matrix([
            .2126,
            .7152,
            .0722,
            0,
            0,
            .2126,
            .7152,
            .0722,
            0,
            0,
            .2126,
            .7152,
            .0722,
            0,
            0,
            0,
            0,
            0,
            .4,
            0,
          ]),
      );
      return;
    }
    final imagePaint = Paint()..filterQuality = FilterQuality.high;
    final face = polygon(const [
      Offset(34, 367),
      Offset(142, 421),
      Offset(1548, 421),
      Offset(1610, 366),
      Offset(1504, 850),
      Offset(1440, 898),
      Offset(199, 898),
      Offset(129, 852),
    ]);
    final bounds = Path()..addRect(const Rect.fromLTWH(0, 0, 1642, 958));
    c.save();
    c.clipPath(Path.combine(PathOperation.difference, bounds, face));
    c.drawImage(image, Offset.zero, imagePaint);
    c.restore();

    if (level > 0) {
      final fill = level.clamp(0.0, 1.0);
      final edge = List<Offset>.generate(
        8,
        (i) => Offset.lerp(bottom[i], top[i], fill)!,
      );
      // Front and chamfered side faces share the SAME corners as the surface.
      final column = polygon([
        edge[7],
        edge[0],
        edge[1],
        edge[2],
        edge[3],
        bottom[3],
        bottom[4],
        bottom[5],
        bottom[6],
        edge[6],
      ]);
      c.drawPath(
        column,
        Paint()
          ..shader = const LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0xAE4BAAB4), Color(0xC1227C8C)],
          ).createShader(column.getBounds()),
      );

      // All eight corners meet the tank's inner walls; waves vanish at the corners.
      final surface = Path()..moveTo(edge[0].dx, edge[0].dy);
      for (int segment = 0; segment < 8; segment++) {
        final start = edge[segment];
        final end = edge[(segment + 1) % 8];
        for (int j = 1; j <= 24; j++) {
          final u = j / 24;
          final point = Offset.lerp(start, end, u)!;
          final wave =
              math.sin(u * math.pi * 2 + phase * math.pi * 2) *
              math.sin(u * math.pi) *
              1.6 *
              math.sin(fill * math.pi);
          surface.lineTo(point.dx, point.dy + wave);
        }
      }
      surface.close();
      c.drawPath(
        surface,
        Paint()
          ..shader = const LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0xEF528E95), Color(0xDD72C1C8), Color(0xE93DA6B4)],
          ).createShader(surface.getBounds()),
      );
      c.save();
      c.clipPath(surface);
      // Contact shadows soften the meeting of metal and water, rather than leaving gaps.
      c.drawPath(
        surface,
        Paint()
          ..color = const Color(0xFF153F43).withValues(alpha: .35)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 15
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 7),
      );
      c.drawPath(
        surface,
        Paint()
          ..color = Colors.white.withValues(alpha: .18)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2,
      );
      final shimmer = Paint()
        ..color = Colors.white.withValues(alpha: .13)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..strokeCap = StrokeCap.round;
      for (int j = 0; j < 5; j++) {
        final y = edge[0].dy + (edge[5].dy - edge[0].dy) * (.2 + j * .14);
        final x = 330 + j * 170 + math.sin(phase * math.pi * 2 + j) * 12;
        c.drawPath(
          Path()
            ..moveTo(x, y)
            ..cubicTo(x + 55, y - 3, x + 105, y + 3, x + 170, y),
          shimmer,
        );
      }
      c.restore();
    }
    // Reintroduce the weathered front as a translucent metal cutaway.
    // It covers both the surface and water column, keeping one continuous volume.
    c.save();
    c.clipPath(face);
    c.drawImage(
      image,
      Offset.zero,
      Paint()
        ..filterQuality = FilterQuality.high
        ..color = const Color(0x9CFFFFFF),
    );
    c.restore();
    final outerLip = polygon(const [
      Offset(18, 347),
      Offset(121, 96),
      Offset(234, 59),
      Offset(1404, 59),
      Offset(1500, 104),
      Offset(1627, 347),
      Offset(1560, 438),
      Offset(139, 438),
    ]);
    c.save();
    c.clipPath(Path.combine(PathOperation.difference, outerLip, polygon(top)));
    c.drawImage(image, Offset.zero, imagePaint);
    c.restore();
  }

  @override
  bool shouldRepaint(covariant TankWaterPainter oldDelegate) =>
      available != oldDelegate.available ||
      image != oldDelegate.image ||
      level != oldDelegate.level ||
      phase != oldDelegate.phase;
}

class RisingWaveClipper extends CustomClipper<Path> {
  const RisingWaveClipper(this.progress, this.time);
  final double progress;
  final double time;
  @override
  Path getClip(Size size) {
    if (progress >= 1) return Path()..addRect(Offset.zero & size);
    if (progress <= 0) return Path();
    final amplitude = 22 * math.sin(progress * math.pi);
    final waterline = size.height * (1 - progress);
    double wave(double x) =>
        waterline +
        math.sin(x / size.width * math.pi * 3 + time * math.pi * 2) * amplitude;
    final path = Path()..moveTo(0, wave(0));
    for (double x = 4; x < size.width; x += 4) {
      path.lineTo(x, wave(x));
    }
    return path
      ..lineTo(size.width, wave(size.width))
      ..lineTo(size.width, size.height)
      ..lineTo(0, size.height)
      ..close();
  }

  @override
  bool shouldReclip(covariant RisingWaveClipper oldClipper) =>
      progress != oldClipper.progress || time != oldClipper.time;
}

class NativeWaterTabs extends StatefulWidget {
  const NativeWaterTabs({
    super.key,
    required this.selected,
    required this.onSelected,
  });
  final int selected;
  final ValueChanged<int> onSelected;
  @override
  State<NativeWaterTabs> createState() => _NativeWaterTabsState();
}

class _NativeWaterTabsState extends State<NativeWaterTabs> {
  MethodChannel? channel;
  @override
  void didUpdateWidget(covariant NativeWaterTabs oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.selected != oldWidget.selected) {
      channel?.invokeMethod<void>('select', widget.selected);
    }
  }

  @override
  void dispose() {
    channel?.setMethodCallHandler(null);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.iOS) {
      return SizedBox(
        height: 110 + MediaQuery.paddingOf(context).bottom / 2,
        child: UiKitView(
          viewType: 'water/native-tabs',
          onPlatformViewCreated: (id) {
            channel = MethodChannel('water/native-tabs/$id');
            channel!.setMethodCallHandler((call) async {
              if (call.method == 'selected' && mounted) {
                widget.onSelected(call.arguments as int);
              }
            });
            channel!.invokeMethod<void>('select', widget.selected);
          },
        ),
      );
    }
    return NavigationBar(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: aqua.withValues(alpha: .14),
      height: 72,
      selectedIndex: widget.selected,
      onDestinationSelected: widget.onSelected,
      destinations: const [
        NavigationDestination(icon: Icon(Icons.home_outlined), label: 'ホーム'),
        NavigationDestination(icon: Icon(Icons.bar_chart_rounded), label: '詳細'),
        NavigationDestination(icon: Icon(Icons.settings_outlined), label: '設定'),
      ],
    );
  }
}

String historyMoment(int hours, int count, int index) {
  final age = (hours * (1 - index / (count - 1))).round();
  if (age == 0) return '現在';
  return age < 24 ? '$age時間前' : '${(age / 24).round()}日前';
}

class TankHistoryPainter extends CustomPainter {
  TankHistoryPainter(this.values, this.hours, this.inspected);
  final List<double> values;
  final int hours;
  final int? inspected;
  void label(
    Canvas c,
    String value,
    Offset at, {
    bool center = false,
    bool right = false,
  }) {
    final tp = TextPainter(
      text: TextSpan(
        text: value,
        style: const TextStyle(fontSize: 9, color: Color(0xFF99A8AA)),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    tp.paint(
      c,
      at -
          Offset(
            center
                ? tp.width / 2
                : right
                ? tp.width
                : 0,
            0,
          ),
    );
  }

  @override
  void paint(Canvas c, Size size) {
    final area = Rect.fromLTRB(30, 6, size.width - 10, size.height - 23);
    Offset point(int index) => Offset(
      area.left + index / (values.length - 1) * area.width,
      area.bottom - values[index].clamp(0, 1) * area.height,
    );
    for (int tick = 0; tick <= 2; tick++) {
      final y = area.bottom - tick / 2 * area.height;
      c.drawLine(
        Offset(area.left, y),
        Offset(area.right, y),
        Paint()
          ..color = const Color(0xFFF0F4F4)
          ..strokeWidth = 1,
      );
      label(c, '${tick * 50}%', Offset(0, y - 5));
    }
    label(
      c,
      hours == 24 ? '24時間前' : '${hours ~/ 24}日前',
      Offset(area.left, area.bottom + 10),
    );
    label(
      c,
      hours == 24
          ? '12時間前'
          : hours == 168
          ? '3.5日前'
          : '15日前',
      Offset(area.center.dx, area.bottom + 10),
      center: true,
    );
    label(c, '現在', Offset(area.right, area.bottom + 10), right: true);
    final line = Path();
    for (int index = 0; index < values.length; index++) {
      final p = point(index);
      if (index == 0) {
        line.moveTo(p.dx, p.dy);
      } else {
        line.lineTo(p.dx, p.dy);
      }
    }
    final fill = Path.from(line)
      ..lineTo(area.right, area.bottom)
      ..lineTo(area.left, area.bottom)
      ..close();
    c.save();
    c.clipRect(area.inflate(3));
    c.drawPath(
      fill,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [aqua.withValues(alpha: .12), aqua.withValues(alpha: .01)],
        ).createShader(area),
    );
    c.drawPath(
      line,
      Paint()
        ..color = aqua
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round,
    );
    c.drawCircle(point(values.length - 1), 2.5, Paint()..color = aqua);
    if (inspected != null) {
      final p = point(inspected!);
      c.drawLine(
        Offset(p.dx, area.top),
        Offset(p.dx, area.bottom),
        Paint()
          ..color = aqua.withValues(alpha: .25)
          ..strokeWidth = 1,
      );
      c.drawCircle(p, 4.5, Paint()..color = Colors.white);
      c.drawCircle(p, 3, Paint()..color = aqua);
    }
    c.restore();
  }

  @override
  bool shouldRepaint(covariant TankHistoryPainter oldDelegate) =>
      values != oldDelegate.values ||
      hours != oldDelegate.hours ||
      inspected != oldDelegate.inspected;
}
