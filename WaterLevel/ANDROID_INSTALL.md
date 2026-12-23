# Mizulog Android（APK配布）

Androidパッケージ名は `jp.ac.yuge.water_level`。iOSの `jp.ac.yuge.waterLevel` は変更しません。
Android 7.0以降を対象。FCM通知にはGoogle Play開発者サービスが必要です。機種2台の実情報は未確認です。

## 配布と更新

- 今回の更新版は `python3 scripts/build_android.py --build-number 3` で作成します。
- 配布のたびにbuild-numberを増やします。同じ署名キーで上書き更新します。
- 出力は `output/android/Mizulog-<version>-<build>.apk`。
- 最初のインストール時だけ、共有リンクを開いたアプリについて「不明なアプリのインストール」を許可します。
- アンインストールすると端末内の設定が消えるため、更新時は削除せず上書きします。
- 署名キーとパスワードは `~/Library/Application Support/Mizulog/android-signing/` に保存します。このフォルダを安全な別の場所にもバックアップしてください。APK・ソースと一緒に共有しません。
- build 2から、iPhone版に実際に設定されている水槽＋波アイコンを共用しています。`scripts/sync_android_icon.py` で各サイズとAndroid 8以降のAdaptive Iconを生成できます。
- build 3では最新の共通コードを反映し、使い方・お問い合わせ・プライバシーをオフラインでも表示します。Androidのバージョン表示、既存の通知照会IDの表示、Web・メール画面を開く処理を追加しました。
- デモ中の補正は端末内だけに保存し、装置には反映しません。アプリ情報を開くだけでは通知用IDを新規作成しません。

## Firebaseと通知

- プロジェクト `mizulog-c39e0`。通知用。Analytics/Geminiは追加しない構成。
- `android/app/google-services.json` は実ファイルを取得済み。Androidだけに適用するためiOSのAPNsはそのままです。
- 送信用サービスアカウント秘密鍵はAPKへ入れません。SNSの `MizulogAndroid`（GCM）に登録します。
- Firebase設定ファイルだけでAWSから通知できるわけではありません。SNSの送信資格情報とバックエンド更新が必要です。
- Android 13以降ではOSの通知許可を要求。OFF/デバッグ時はサーバー購読を止め、受信側も表示しません。
- FCM dataメッセージを受け取って通知を表示します。アプリ画面が閉じていても対象。ただしOS設定の「強制停止」、メーカー独自の省電力制限、通信不可の状態では配信を保証できません。
- 通知タップでMizulogのホームを開きます。
- iOSのネイティブタブは維持。Androidは同じ3項目の下部ナビゲーション。

## 公開前の確認

1. 実端末で水位・履歴・補正PIN・デバッグを確認。
2. 通知許可をONにし、AWSに登録できることを確認。
3. テスト通知を前面と画面を閉じた状態の両方で確認。
4. 通知OFF/デバッグ中に配信されないことを確認。
5. 2回目の署名付きAPKを上書きし、設定が残ることを確認。

Google Playへの提出・公開は行いません。
