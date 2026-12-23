# WaterLevel AWS接続

## 2026-10-15 認証なし送信への変更準備
ユーザー希望により `template-public-ingest.json` と `handler-public.py` を準備。送信ルートをNONEにし、Lambda内のIAMチェックも外す。HTTPS・入力検証・時刻検証・流量制限は維持。ローカルで匿名保存・読み戻し・不正値拒否を確認済み。**AWS反映済み**。変更セット `waterlevel-public-ingest-20261015` はUPDATE_COMPLETE。実親機から署名なしPOSTが201、第1水槽77%・source=test・measuredAt=1792049996を最新と履歴で確認。以下のAWS_IAMに関する記述は従来の稼働設定。
親機の `water_parent_aws_probe` は認証情報なしのPOST試験用であり、source=testの77%を1件送る。実センサーの継続送信ではない。空・満水の距離校正はまだ未設定。


2026-10-14: ユーザーがログイン不要版の変更セットを実行し、AWSはCREATE_COMPLETE。アプリに実際の接続先を設定し、iPhone 18 Pro（iOS 27）のシミュレーターでAWSのテスト値78%・45%・18%の表示を確認。3基の履歴は各5件で、24時間・7日・30日の取得も確認。

接続先: `https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com`
テーブル: `waterlevel-Table-1VWZYBX09ZAY`。関数: `waterlevel-api`。

重要: 提供SSOロールは `execute-api:Invoke` が **explicitDeny**。署名付きPOST /measurementsは403になるため、センサー送信経路の実通信確認は未完了。権限は変更していない。データは `seed_preview.py` で空のテーブルに管理用操作として登録したもので、source=testと明示している。この登録は送信APIの成功を証明するものではない。実機送信時には事務局側で許可される認証・送信経路を確認する必要がある。

アカウント: 511100781044 / 東京。スタック: `waterlevel`。
実行済み変更セット: `waterlevel-no-login-review`。以前の `waterlevel-initial-review` はログインありの旧案なので実行しない。
新案の変更セットID: `arn:aws:cloudformation:ap-northeast-1:511100781044:changeSet/waterlevel-no-login-review/19e845f5-b6bc-4101-b924-c576558680c3`。
CloudShellに `/home/cloudshell-user/template-no-login.json` をアップロード済み。スタックは作成済みなのでCREATE操作を再実行しない。
iOSビルドは新しいXcode 27の対応範囲に合わせ、コマンド上で `IPHONEOS_DEPLOYMENT_TARGET=15.0` を指定して成功（プロジェクト設定は未変更）。

## 構成
東京リージョン（ap-northeast-1）。DynamoDBに最新値と90日分の履歴、Lambda、API Gateway HTTP API、ログイン機能なし。常時起動サーバーは使用しない。
水飲み場A=tank-1/tank-2、水飲み場B=tank-3。
読み取りは認証なし。接続URLを知っている人は水位と履歴を閲覧できる。個人情報や位置情報は保存・返却しない。書き込みはAWS IAM署名必須。アプリからデータを書き込む権限はない。
Lambdaの権限は、この新規テーブルのGetItem/PutItem/Queryと、この関数のログの書き込みのみ。ログは14日保存。テーブルはスタック削除時にも保持し、復元機能を有効にする。

## 作成と接続
1. `python3 backend/build_template.py` で `template.json` を生成。
2. AWSにテンプレートをアップロードしCloudFormationでスタック `waterlevel` の作成内容を確認する。
3. 公開閲覧と権限追加を確認してから新しい変更セットを実行する。既存リソースには変更しない。
4. アプリ用アカウントの作成は不要。Cognitoも使用しない。
5. CloudShellで `export_config.py` を実行。生成された `water-cloud.json` をプロジェクト直下にダウンロードする。このファイルには接続先と公開IDのみを含む。
6. `flutter run --dart-define-from-file=water-cloud.json` で起動する。ホームをすぐ表示し、そのままAWSのデータ取得を開始する。
7. CloudShellで `send_test.py` を実行。3つの水槽にテスト値を送信し、アプリの更新・履歴と、署名なしの書き込みが拒否され、ログインなしの読み取りが成功することを確認する。

## データ
POST /measurements (AWS IAM署名)
```json
{"tankId":"tank-1","percent":45.0,"measuredAt":1791964800,"source":"sensor","distanceMm":250}
```
measuredAtはUTCのUNIX秒。percentは0〜100。sourceはsensorまたはtest。任意のdistanceMmは0〜10000。24時間以上過去、5分以上未来のデータは拒否する。同じ水槽・同じ測定秒は重複として扱う。古いイベントは新しい最新値を上書きしない。実機の空・満水距離や容量は未確定なので推測で設定しない。水位から体積の割合へ変換する校正は、実際の容器の形と寸法を測って実機側で行う。

GET /tanks: 3基の最新値。未受信はnull。30分以上更新がないとstale。
GET /tanks/tank-1/history?hours=24: 24/168/720時間の履歴。500件ごとのcursorをアプリで継続取得。
アプリは60秒ごとに最新値を更新。取得失敗時は最終受信値を保ち、エラーと測定時刻を表示。未受信は「—」。テストは明示。クラウドモードではデバッグスライダーを非表示。

## 未対応・注意
- 実機のLoRa親機からAWSへの送信はまだ未接続。親機のネット接続方式が決まってから専用認証を整える。AWS管理者のアクセスキーをESP32やFlutterに入れない。
- バックグラウンドの水不足・通信途絶のプッシュ通知はまだ未対応。既存の通知設定とテスト通知を維持している。
- ログイン・ログアウトの画面や処理はない。パスワード・トークン・AWS管理者キーをアプリに持たせない。
- 現段階はiOS/Android向け。通信処理はdart:ioを使用しておりWebビルドは対象外。
- 従量課金。APIは秒5件・バースト10件に制限。課金ゼロや月額を保証するものではない。
- 通常起動は作成済みのAWSへ接続する。`--dart-define=WATER_DEMO=true` を付けた場合だけ表示デモになる。接続失敗時にデモへ自動切り替えしない。別の接続先は `WATER_API_URL` で指定できる。

## 検証
`python3 -m unittest discover -s backend/tests -v`
`flutter analyze`
`flutter test`
実AWSへの読み取り検証: `flutter test test/cloud_live_test.dart --dart-define=WATER_LIVE_TEST=true`（手動実行専用、現在のテストデータ5件/基を前提）。
