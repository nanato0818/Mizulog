import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';

class WaterSettings {
  static const storageKey = 'water.settings.v1';
  static const repeatInterval = Duration(hours: 2);
  final List<String> tankNames;
  bool notifications;
  int threshold;
  bool repeat;
  bool disconnected;
  bool debugMode;
  WaterSettings({
    List<String>? tankNames,
    this.notifications = false,
    this.threshold = 30,
    this.repeat = true,
    this.disconnected = true,
    this.debugMode = false,
  }) : tankNames = tankNames ?? ['第1水槽', '第2水槽', '第3水槽'];

  static Future<WaterSettings> load() async {
    final prefs = await SharedPreferences.getInstance();
    final text = prefs.getString(storageKey);
    if (text == null) return WaterSettings();
    try {
      final json = jsonDecode(text) as Map<String, dynamic>;
      final names = json['names'];
      return WaterSettings(
        tankNames:
            names is List &&
                names.length == 3 &&
                names.every((n) => n is String && n.trim().isNotEmpty)
            ? names.cast<String>().toList()
            : null,
        notifications: json['notifications'] == true,
        debugMode: json['debugMode'] == true,
        threshold: json['threshold'] is int
            ? (json['threshold'] as int).clamp(0, 100)
            : 30,
        repeat: json['repeat'] is bool ? json['repeat'] as bool : true,
        disconnected: json['disconnected'] is bool
            ? json['disconnected'] as bool
            : true,
      );
    } catch (_) {
      return WaterSettings();
    }
  }

  Future<void> save() async {
    final text = jsonEncode({
      'names': tankNames,
      'notifications': notifications,
      'debugMode': debugMode,
      'threshold': threshold,
      'repeat': repeat,
      'disconnected': disconnected,
    });
    final prefs = await SharedPreferences.getInstance();
    if (!await prefs.setString(storageKey, text)) {
      throw StateError('設定を保存できませんでした');
    }
  }
}
