import 'package:flutter_test/flutter_test.dart';
import '../lib/cloud/water_cloud.dart';
void main() {
  test('inferred full is distinct from measurement and expires', () {
    final now = DateTime.now().millisecondsSinceEpoch ~/ 1000;
    final sample = WaterSample.fromJson({'percent':100,'measuredAt':now,'source':'sensor','measurementStatus':'estimated_full','inferredUntil':now+60});
    expect(sample.estimated,true);expect(sample.stale,false);
    final expired = WaterSample.fromJson({'percent':100,'measuredAt':now,'source':'sensor','measurementStatus':'estimated_full','inferredUntil':now-1});
    expect(expired.stale,true);
    final unknownExpiry = WaterSample.fromJson({'percent':100,'measuredAt':now,'source':'sensor','measurementStatus':'estimated_full'});
    expect(unknownExpiry.stale,true);
  });
  test('legacy measured samples remain compatible', () {
    final sample=WaterSample.fromJson({'percent':0,'measuredAt':1800000000,'source':'sensor'});
    expect(sample.estimated,false);expect(sample.level,0);
  });
}
