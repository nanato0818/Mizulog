import 'dart:io';
import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:water_level/cloud/calibration.dart';

void main() {
  test(
    'passcode is verified by server and failed unlock clears credentials',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      addTearDown(() => server.close(force: true));
      server.listen((req) async {
        expect(req.uri.path, '/app/calibration');
        final valid = req.headers.value('x-calibration-passcode') == '0818';
        req.response.statusCode = valid ? 200 : 401;
        req.response.headers.contentType = ContentType.json;
        req.response.write(
          jsonEncode(valid ? {'tanks': []} : {'message': 'invalid'}),
        );
        await req.response.close();
      });
      final client = CalibrationClient('http://127.0.0.1:${server.port}');
      await expectLater(client.unlock('0000'), throwsException);
      expect(client.signedIn, isFalse);
      await client.unlock('0818');
      expect(client.signedIn, isTrue);
      client.logout();
      expect(client.signedIn, isFalse);
    },
  );
}
