# Mizulog

水槽の水位を計測し、アプリと管理コンソールで残量、変化、端末の状態を確認するシステムです。

| 場所 | 内容 |
| --- | --- |
| [WaterLevel](WaterLevel) | iOS・Android向けFlutterアプリ |
| [バックエンド](WaterLevel/backend) | AWSの受信、保存、通知、設定、テスト |
| [管理コンソール](WaterLevel/console) | 水位、通信、端末診断、運用設定 |
| [インストーラー](WaterLevel/installer) | ブラウザでの書き込みとシリアルモニター |
| [WaterLevel_node](PlatformIO/Projects/WaterLevel_node) | 従来の単体親機と水位子機、PlatformIO、OTAツール |
| [統合親機](unified_gateway) | Cowlogとの共用親機と対応する水位子機 |
| [資料](WaterLevel/docs) | システム構成図、導入時の記録 |

## 開発を始める

- `WaterLevel` で `flutter pub get` と `flutter test` を実行します。デモは `flutter run --dart-define=WATER_DEMO=true` で起動します。
- `WaterLevel/backend` では `python3 -m unittest discover -s tests`、`WaterLevel/console` では `npm test` と `npm run build` を実行します。
- Androidの通知設定には `WaterLevel/android/app/google-services.json` を別途用意してください。署名鍵、クラウド認証情報、校正用の認証ファイル、実測ログ、配布バイナリは含みません。

## ファームウェア

単体機用の `PlatformIO/Projects/WaterLevel_node/include/runtime_keys.h` は端末と対応するものを別途復元してください。共用親機は `unified_gateway` の `unified_s3` を使います。`private/` に親機の `wifi_local.h`、`cloud_local.h`、`ota_local.h`、`config_key_local.h` と水位計の `runtime_keys.h` を復元します。単体機と統合機の配布ファイルは区別してください。

統合親機のテストは [Cowlog-Private](https://github.com/nanato0818/Cowlog-Private) と同じ親フォルダに複製し、PlatformIOで親機をビルドしてから `unified_gateway` で `bash tests/run.sh --gateway-only` を実行します。両リポジトリの統合親機は初回登録時に同一のコピーを保存しています。以降の変更は自動同期されません。

2026年12月23日のソースを初回登録しました。個別の手順書や導入記録には過去の版の情報も含まれます。
