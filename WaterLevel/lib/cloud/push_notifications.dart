import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../notification_settings.dart';
import 'water_cloud.dart';

class PushNotifications {
  PushNotifications(this.apiUrl, {bool? isIOS, bool? isAndroid})
    : isIOS = isIOS ?? Platform.isIOS,
      isAndroid = isAndroid ?? Platform.isAndroid;
  final bool isIOS;
  final bool isAndroid;
  final String apiUrl;
  static const channel = MethodChannel('water/notifications');
  Future<void> _queue = Future<void>.value();

  Future<void> sync(WaterSettings settings) {
    final body = <String, dynamic>{
      'enabled': settings.notifications,
      'threshold': settings.threshold,
      'repeat': settings.repeat,
      'disconnected': settings.disconnected,
      'debugMode': settings.debugMode,
      'names': List<String>.from(settings.tankNames),
    };
    final job = _queue.then((_) => _sync(body));
    _queue = job.catchError((Object _) {});
    return job;
  }

  Future<Map<String, dynamic>> identity() async {
    return (await channel.invokeMapMethod<String, dynamic>('installation'))!;
  }

  Future<void> _sync(Map<String, dynamic> body) async {
    if (!isIOS && !isAndroid) {
      if (body['enabled'] == true) {
        throw const CloudFailure('この端末は自動通知に対応していません。');
      }
      return;
    }
    final prefs = await SharedPreferences.getInstance();
    final active = body['enabled'] == true && body['debugMode'] != true;
    if (!active && prefs.getBool('mizulog.push.registered') != true) {
      await channel.invokeMethod<void>('stop');
      return;
    }
    final id = await identity();
    try {
      // Stop local Android delivery before an offline opt-out can fail.
      if (isAndroid && !active) await channel.invokeMethod<void>('stop');
      if (active) {
        final token = await channel.invokeMapMethod<String, dynamic>(
          'register',
        );
        body['deviceToken'] = token!['deviceToken'];
        body['platform'] = token['platform'];
      }
      // Keep a retry marker before sending: a timeout may hide a successful registration.
      if (active) await prefs.setBool('mizulog.push.registered', true);
      await request('/app/notifications/register', id, body);
      await prefs.setBool('mizulog.push.registered', active);
      if (isAndroid && active) {
        await channel.invokeMethod<void>('configured', {
          'apiUrl': apiUrl,
          'settings': body,
        });
      }
    } finally {
      if (!active) await channel.invokeMethod<void>('stop');
    }
  }

  Future<void> test() async {
    final id = await identity();
    await request('/app/notifications/test', id, {});
  }

  Future<void> request(
    String path,
    Map<String, dynamic> id,
    Map<String, dynamic> body,
  ) async {
    final http = HttpClient()..connectionTimeout = const Duration(seconds: 12);
    try {
      final req = await http
          .postUrl(Uri.parse('$apiUrl$path'))
          .timeout(const Duration(seconds: 15));
      req.headers.contentType = ContentType.json;
      req.headers.set('x-installation-secret', id['secret']);
      req.write(jsonEncode({...body, 'installationId': id['installationId']}));
      final res = await req.close().timeout(const Duration(seconds: 20));
      final text = await utf8.decoder
          .bind(res)
          .join()
          .timeout(const Duration(seconds: 15));
      if (res.statusCode < 200 || res.statusCode >= 300) {
        Map<String, dynamic> data = {};
        try {
          data = jsonDecode(text) as Map<String, dynamic>;
        } catch (_) {}
        throw CloudFailure(data['message'] as String? ?? '通知設定を同期できませんでした。');
      }
    } finally {
      http.close(force: true);
    }
  }
}
