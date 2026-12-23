# iPhoneへRelease版を直接インストール

## 初回だけ必要な準備

1. Xcodeを開き、**Xcode → Settings → Accounts**でAppleアカウントにログインします。
2. `ios/Runner.xcworkspace`を開き、**Runner → Signing & Capabilities**で、自分のアカウントのTeamを選びます。Automatically manage signingはオンにします。
3. iPhoneをMacに接続してロックを解除し、初めての接続なら「このコンピュータを信頼」を選びます。
4. iPhoneの**設定 → プライバシーとセキュリティ → デベロッパモード**を有効にします。端末が再起動や確認を求めた場合は、端末上で完了してください。

## 毎回のインストール

このフォルダーの **iPhoneにインストール.command** をダブルクリックします。

最新のソースからRelease版をビルドし、署名を検証してから、指定のiPhoneにインストール・起動します。準備済みの古いアプリを黙ってインストールする方式ではありません。

既定の端末は、今回確認した「夏々翔のiPhone」（iPhone 14）です。別の端末へ勝手に切り替えません。接続できなければ失敗理由を表示します。

## インストールせず準備する

```sh
python3 scripts/install_iphone.py --prepare
```

署名付きRelease版を作り、検証するだけです。iPhoneへのインストール・起動は行いません。

署名なしで実機用ビルドを確認する場合:

```sh
python3 scripts/install_iphone.py --check-build
```

これは署名を含まないため、そのまま実機に入れることはできません。

## 保存場所

- ビルド結果: `~/Library/Caches/WaterLevel/ios/Release-iphoneos/Runner.app`
- ログ・検証結果: `output/iphone/`
- 署名成功時の有効期限: `output/iphone/prepared-build.json`

macOSのFinder付加情報による署名失敗を避けるため、ビルド結果はDocumentsの外に置きます。

## 注意点

- Release版はMacから切り離して起動できますが、署名プロファイルには有効期限があります。無料のPersonal Teamではプロファイルの期限は7日です。必要なら同じ手順で再ビルド・再インストールします。
- アプリを削除せず上書きインストールするので、通常は既存のアプリ設定を維持します。バンドルID・Teamを変えた場合は別途確認が必要です。
- これはApp Store配布・TestFlight公開ではありません。
- 水位表示はまだデモです。Releaseビルドにしても、未接続のセンサーや自動通知は有効になりません。

Apple公式資料:
- https://developer.apple.com/documentation/xcode/testing-a-release-build
- https://developer.apple.com/help/account/basics/about-your-developer-account
