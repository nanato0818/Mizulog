# Mizulog：App Store公開・通知・AWS連携の実践メモ

作成日：2026-10-30（日本時間）  
対象：今回開発したFlutterアプリ「Mizulog」、AWS管理コンソール、ESP32親機・子機。  
目的：初回公開と更新の手順、実際に起きた障害、その切り分け方法を次の開発にも再利用する。

> この文書はソース、作業記録、このチャットで確認できた結果を整理したもの。App Store ConnectやAWS全体を今回改めて操作して現在状態を確認したわけではない。各状態の確認日を参照する。秘密鍵・パスワード・デバイストークンは記載しない。

## 1. 最初に押さえること
査へ提出」も別。
- アプリのUIや端末内処理を変更した場合は、通常は新しいビルドをアップロードして配布する。公開版の更新には再審査がある。
- AWS側の処理だけの修正は、APIの互換性を保てば、アプリを再インストールせず反映できる。ただし審査や申告への影響がないという意味ではない。
- ESP32の動作を変更する場合はファームウェア更新が必要。遠隔設定に対応した後は、対応項目の設定変更だけなら再書き込みを減らせる。
- 通知の設定画面、テスト通知、自動判定、実機到達はそれぞれ別に検証する。

## 2. 今回の到達点と未完了事項

| 対象 | 最後に確認できた状態 | 根拠・注意 |
|---|---|---|
| iOSビルド | バージョン1.0.0／
- アプリをビルドする、iPhoneに入れる、TestFlightへ配る、審査へ提出する、一般公開する、は別々の作業。
- App Store Connectにビルドをアップロードしただけでは公開されない。「審査用に追加」と最後の「審ビルド2をアップロード | `release/20261029/upload-status.json` |
| App Store提出 | 2026-10-29 22:47時点で審査準備完了。最後の提出は未実施 | `release/20261029/submission-ready.json` の `finalButtonPressed=false` |
| 公開方法 | 手動リリースを選択 | 承認後の公開操作も区別する |
| スクリーンショット | iPhone 4枚、iPad 13インチ用1枚を準備・提出準備に使用 | 対応端末を変える場合は必要サイズを再確認 |
| iOSプッシュ通知 | Production APNs・AWS経由の実機到達を確認 | 2026-10-29。Appleからの直接送信とAWS経由の送信を切り分けて確認 |
| 自動通知 | AWS側の定期判定・送信処理を実装 | 実際の水不足・通信途絶での発火と復旧は、テスト通知の到達とは別に確認が必要 |
| 補正 | 3水槽とも親機適用後の `applied` を確認 | `console/verification/20261029-calibration-decimal-fix.json` |
| 親機の送信遅延対策 | 2.2.1を書き込み、最新測定を優先する動作を確認 | 受信からAWS保存まで約1〜5秒という当時の観測。常時保証ではない |
| 遠隔スリープ・送信間隔設定 | 親機・子機2台の書込み、AWS API・管理画面の公開、全水槽の更新を確認 | 2026-10-30追記：子機2台も書込み・測定を確認。全台同時通信と3水槽のAWS最新値更新も確認。AWS遠隔設定API・コンソールも反映済み。設定変更テストは未実施。設定値は未変更 |
| 遠隔設定の初期値 | スリープ無効／30秒間隔／待機時間は自動 | 明示的な保存までは現在の動作を変更しない |

自動通知の実装完了を「異常時の運用検証まで完了」と読み替えない。提出前は現在のApp Store Connectの状態を直接確認する。

## 3. システム構成

```text
距離センサー3個
  ├─ 子機1：水槽1・2
  └─ 子機2：水槽3
           │ LoRa／測定・診断・ACK
           ▼
        ESP32親機
           │ Wi-Fi／HTTPS
           ▼
     API Gateway → Lambda → DynamoDB
           │                 │
           │                 └─ 水位・履歴・診断・設定・通知先
           ├─ Flutterアプリ ← HTTPSで水位取得
           └─ Web管理画面 ← Cognitoで管理者認証

EventBridge（1分ごと）→ 通知判定Lambda → Amazon SNS → APNs → iPhone

Web管理画面の静的ファイル：S3 → CloudFront（HTTPS）
```

- Apple：アプリの配布・署名・APNsによる端末への配送を担当。
- AWS：データ保存、異常判定、通知先管理、APNsへの送信を担当。
- iPhone：通知許可を取得し、APNsデバイストークンをAWSへ登録する。
- アプリを閉じても通知できるのは、AWS側の判定がアプリと独立して動くため。
- サーバーは必ずしもAWSである必要はない。ただし常時稼働・認証・鍵保管・監視が必要で、今回は既存AWS基盤にまとめた。
- AWSの標準HTTPS URLで動くため、独自ドメインの購入は必須ではない。

### プロジェクトの識別情報

| 項目 | 今回の値 |
|---|---|
| アプリ名 | Mizulog |
| iOS Bundle ID | `jp.ac.yuge.waterLevel`（大文字小文字も保持） |
| Apple Team ID | `6UK3RZU7RH` |
| App Store Connect App ID | `6828302543` |
| AWSリージョン | `ap-northeast-1`（東京） |
| AWSスタック | `waterlevel`、Webは `mizulog-console-web` |
| API Lambda | `waterlevel-api` |
| 通知ワーカー | `waterlevel-notifications` |
| API | https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com |
| Webコンソール | https://d2zawdpnxdsds2.cloudfront.net/ |
| iOS SNS Platform Application | `Mizulog`／`APNS` |

これらは識別子であり秘密鍵ではない。移行時はコピーして決め打ちせず、実際のアカウント・リージョン・配布先と照合する。

## 4. App Store初回公開の順番

### 4.1 Apple DeveloperとXcode

1. 有料Apple Developer Programの契約と、最新の契約への同意を確認する。今回は未同意が原因でアップロードが止まった。
2. Apple Developerの「Certificates, Identifiers & Profiles」→「Identifiers」で明示的なApp IDを作成する。種類は通常のアプリなら「App」。
3. XcodeのBundle IDと一致させ、Push Notificationsを有効にする。
4. XcodeのSigning & Capabilitiesで正しいTeam・署名・通知機能を確認する。Flutterは `ios/Runner.xcworkspace` を開く。
5. AppIconを設定する。App Store Connectにアイコンを手入力するだけの工程ではなく、アップロードするビルドにも正しいアイコンが必要。
6. 配布用アーカイブの署名と `aps-environment` を確認する。今回の設定はDebugがdevelopment、Release／Profileがproduction。

契約への同意は本人が内容を確認して行う。署名エラーをコードの問題と決めつけない。

### 4.2 App Store Connectでアプリを登録

「マイApp」→「＋」→新規アプリから、名前・主言語・Bundle ID・SKUを設定する。

- SKU：開発者内部の管理番号。例 `mizulog-ios-001`。Bundle IDとは別で、ユーザー向け商品名でもない。
- 「ユーザアクセス」：App Store Connect内で作業できるチームメンバーの範囲。一般ユーザーがアプリを利用できるか、アプリ内にパスワードがあるか、という設定ではない。
- Bundle IDはXcode・Developer側と一致させる。

### 4.3 アーカイブをアップロード

1. Flutter側のバージョン／ビルド番号を設定する。更新するたびに新しいビルド番号を使う。
2. Xcodeで配布用の実機ターゲットを選び、「Product」→「Archive」。
3. Organizerでアーカイブを検証し、「Distribute App」→App Store Connectへのアップロードを進める。
4. アップロード完了後、App Store Connectの処理完了を待つ。
5. 対象バージョンの「ビルド」で、そのビルドを選択して保存する。

「Missing Compliance／コンプライアンスがありません」は暗号化に関する回答等が未完了である可能性がある。クラッシュしたビルドという意味ではない。実装を確認して質問に回答する。単に警告を消すために「暗号化なし」と回答しない。詳細は[Appleの輸出コンプライアンス案内](https://developer.apple.com/help/app-store-connect/test-a-beta-version/provide-export-compliance-information-for-beta-builds/)を参照する。

### 4.4 ストア情報と審査資料

- アプリ説明、キーワード、カテゴリ、著作権、サポートURL、プライバシーポリシーURL。
- 年齢区分、価格、配信地域、アプリのプライバシー申告。
- 対応端末・指定サイズに合うスクリーンショット。
- App Reviewの連絡先、機器との関係、審査で試せる操作、必要な認証情報。
- 公開タイミング。今回は手動リリースを選択。

今回の画面資料：`release/20261029/app-store/`。iPhone画像4枚は1290×2796px。ホーム、履歴、補正、未取得状態を、実際の画面とiPhoneモックで作成した。元画像は `raw/`、合成後は `images/`。デモデータを実測データのように見せない。

クリエイティブアセットのヘッダ・検索結果用画像と、通常のスクリーンショット・アプリアイコンは別物。必須項目と任意項目を混同しない。モックのDynamic Island、端末の大きさ、下余白も全画像で揃える。

ハードウェアが必要なアプリは、審査担当者が装置なしで確認できる範囲を説明する。デモは明示し、必要ならセンサー連動の動画を用意する。特定牧場向けだから必ず不合格、非掲載配布だから審査が簡単、とは判断しない。

### 4.5 最後の提出と公開

不足項目を埋めてビルドを選び、「審査用に追加」→提出内容の確認→「審査へ提出」を進める。これは[Appleの提出手順](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-app/)に沿う。

審査中は追加質問や却下理由を確認する。承認後、手動公開を選んでいれば別途リリース操作を行う。提出した日から24時間で完了する保証はない。[Appleの審査状況の説明](https://developer.apple.com/help/app-review/after-submitting-for-review/review-status)も変更されるため、その都度確認する。

## 5. TestFlightと実機確認

1. App Store ConnectのTestFlightで対象ビルドを確認する。
2. 暗号化関連の質問を済ませ、テスター／グループへ追加する。
3. テスターはiPhoneにTestFlightを入れ、招待を受けてMizulogをインストールする。
4. ホーム、履歴、補正、未取得状態、通知登録、通知到達を確認する。

他のApple AccountのiPhoneにもTestFlightで配布できる。外部テストにはベータ審査が必要になる場合がある。TestFlightのビルドは通常、アップロードから最大90日間テストできる。最新条件は[公式案内](https://developer.apple.com/help/app-store-connect/test-a-beta-version/testflight-overview/)を確認する。

USB・Wi-Fi経由の開発インストールはTestFlightとは別。Wi-Fi接続にはXcodeとのペアリングや開発用接続が必要で、ケーブルをつなぐだけで全端末へ同条件で配布できるわけではない。

## 6. APNs通知を設定する

### 6.1 Apple側で用意するもの

- Push Notificationsを有効にしたApp ID／Bundle ID。
- 正しい署名・通知entitlementを持つアプリ。
- APNs認証キー（`.p8`）、Key ID、Team ID。
- 対象のAPNs環境と、キーの範囲。

Developerの「Keys」→作成→Apple Push Notifications serviceのConfigureで環境と制限を設定する。今回ダウンロードしたキーは **Production** 用。

- Team Scoped：チーム内の複数トピックを扱うキー。
- Topic Specific：指定したアプリ等のトピックに制限するキー。
- Topic Specificの選択肢にアプリが出ない場合は、App IDの登録とPush Notifications設定、選んだTeamを先に確認する。

`.p8`は安全な場所へ保管する。Appleの画面から再ダウンロードできないため、紛失時は再作成等が必要。環境や範囲は保存後に変更できないものがあるので、作成画面を確認する。[Apple公式のキー作成手順](https://developer.apple.com/help/account/keys/create-a-private-key/)を参照。

### 6.2 環境を揃える

| 配布・実行方法 | 通常のAPNs環境 | SNS側 |
|---|---|---|
| 開発用署名の実機Debug | Sandbox | APNS_SANDBOX |
| TestFlight／App Storeの配布ビルド | Production | APNS |

Debugで届いてもTestFlightの確認にはならない。今回のRelease／ProfileはProduction。実際の署名済みentitlementと配布ビルドで確認する。App Store Server Notificationsなど、名前が似た別サービスの環境ルールと混同しない。

### 6.3 AWS側にキーを登録する理由

AWSがAPNsへ「Mizulogの正規の送信者である」と証明するために使う。サーバー用の秘密鍵をアプリに入れる必要はない。

SNSのモバイルプッシュ用Platform Applicationへ、APNsキーと識別情報を設定する。iPhoneのデバイストークンは、そのアプリのPlatform Endpointとして登録する。SNSの[CreatePlatformEndpoint](https://docs.aws.amazon.com/sns/latest/api/API_CreatePlatformEndpoint.html)は端末とアプリの通知先を作る操作。

Bundle ID、Team ID、Key ID、キーの環境、SNSのAPNS／APNS_SANDBOX、端末トークンの環境を一式で照合する。[APNsのトークン認証](https://developer.apple.com/documentation/usernotifications/establishing-a-token-based-connection-to-apns)も参照。

### 6.4 アプリから通知を有効にする

1. 実機でMizulogを開く。
2. 設定のデモモードをOFFにする。
3. 「通知を受け取る」をONにして、iOSの通知許可を認める。
4. 通知先の登録が成功したことを確認する。
5. 「通知を試す」を押す。連続操作せず、再試行は1分以上空ける。
6. ホームへ戻るかロックし、通知センター・ロック画面を確認する。

iPhoneの「設定」→「通知」→Mizulogも確認する。集中モード、通知の要約、通知表示先の設定によって見え方やタイミングが変わる。アプリ前面でバナーが見えないだけで未配送と断定しない。

## 7. 通知が届かなかった今回の原因

### 7.1 登録時の権限不足

`通知を登録できませんでした` の原因のひとつは、LambdaのSNS操作権限だった。

実際に修正した操作：`sns:CreatePlatformEndpoint`、`sns:SetEndpointAttributes`。
今回確認した権限構成ではこの2操作は `Resource: "*"` とし、`aws:RequestedRegion` で東京リージョンに制限した。この範囲はユーザーに説明して承認を得た。ほかのAWS操作まで一律に `*` に広げない。次回は最新のAWSサービス認可資料と実際のAccessDeniedを再確認する。

### 7.2 送信時の対象ARNの取り違え

EndpointへのPublishでも、今回のSNS認可エラーはPlatform Application ARN側で判定されていた。Endpoint ARNだけを想定した許可では通らず、MizulogのAPNSとAndroid GCMのPlatform Applicationを対象に修正した。

`登録できた` → `SNSがPublishを受理した` → `APNsが受理した` → `iPhoneで表示された` は別段階。IAMの修正が成功しただけで実機通知完了とはしない。

### 7.3 到達確認で行った切り分け

1. AWSへの通知先登録を確認。
2. SNS Publishの成功／権限エラーを確認。
3. Appleへ直接送ってHTTP 200と実機表示を確認。
4. AWS経由で再送信し、実機で確認。
5. 一時的な詳細ログ・診断コード・認証ファイルを片付ける。

ロック画面の画像には「通知の配信確認です。」「Appleからの配信確認です。」が両方表示されていた。あとで「AWS経由の配信確認です。」の到達もユーザーが確認した。したがって「最初はすべて未配送だった」とは言い切れない。通知センターに溜まっていた通知も確認する。

根拠：`release/20261029/notification-permission-fix.json`。この記録ではアプリ内テストボタンの独立した再検証と、水不足・通信途絶の実条件テストには留保がある。

## 8. 自動通知の設計と検証

- EventBridgeが1分ごとに判定Lambdaを起動する。
- DynamoDBから各水槽の最新値と、端末ごとの通知設定を取得する。
- 水不足・通信途絶を判定し、必要な通知だけSNSへ送信する。
- デモモード・通知OFFでは送らない。
- 閾値、繰り返し設定、状態変化、重複送信防止、最初の登録直後の誤通知を考慮する。
- 端末のトークン更新や再インストールを考慮し、登録し直せるようにする。

最低限の実条件テスト：通常→水不足→復旧、通信あり→途絶→復旧、通知OFF、デモON、同じ異常が継続、複数端末。テストでは本番の水位履歴を偽データで上書きしない。

遠隔設定対応コードでは、実機が報告した送信間隔を通信途絶判定へ反映する。未適用の「希望間隔」だけで判定を延ばすと、本当に止まった装置を見逃す。この判定処理も2026-10-30にAWSへ反映済み。実際に間隔を変えた異常判定テストは未実施。

## 9. 水位の更新と遅延対策

子機の測定間隔、親機のAWS送信、診断送信、アプリの取得間隔、Webの再読込は別の周期。

| 処理 | 今回の設定・確認 |
|---|---|
| 子機の測定・送信 | 現在はスリープ無効で30秒ごと |
| 親機の水位送信 | 最新データを優先。修正後の実測で受信から保存まで約1〜5秒 |
| 親機の診断送信 | 通常60秒ごと |
| Flutterホームの自動取得 | 60秒ごと |
| 管理コンソールの画面更新 | 10／30／60秒から選択 |
| 補正・遠隔設定の取得 | 親機側で通常30秒ごと。通信処理による遅れはありうる |

今回の主原因は、親機が過去の送信待ちデータに時間を使い、最新の水位が後回しになっていたこと。対策は、最新データと過去データの送信・再試行を分けたこと。新しい測定が来たら最新候補を更新し、古いHTTP応答で新しい候補を消さないようにした。

履歴は保持し、過去データが遅れて届いてもDynamoDBの最新値を巻き戻さない。アプリで見えるまでの時間には、さらに次の60秒ポーリングまでの待ち時間が加わる。

## 10. 補正と数値の意味

センサーが測るのは「センサーから水面までの距離」。そのまま水深や残量％ではない。満水・空の距離を設定し、必要なら中間点を追加して残量へ変換する。

- 補正点は2〜8個。距離は30〜4500mm。
- 満水100％から空0％へ、距離は増加、残量は減少する並び。
- 古い測定、測定失敗の値を「今の値」として取り込まない。
- 希望設定と実機適用状態を分離する。保存は「反映待ち」、親機が保存してACKした後に「反映済み」。
- 更新競合はrevisionで検出し、409時は再取得する。
- 過去の測定には測定時の補正条件を保持し、あとから設定した値で履歴を勝手に書き換えない。
- 未取得は `—`。失敗や範囲外を0％として偽装しない。0％は正常に空と判断できた場合の値。

### DynamoDB Decimalで起きたHTTP 400

DynamoDBから読み戻した数値がPythonの `Decimal` だった。`json.dumps()` を経由して変換する処理がこれを扱えず、親機の補正適用ACKがHTTP 400になっていた。

修正：既存のDecimalは保持し、floatだけ再帰的にDecimalへ変換する。DynamoDBと同じ数値型を使った回帰テストを追加した。整数だけを返すFakeではこの問題を見逃す。単体テストのデータ型も本番に合わせる。

## 11. Webだけ更新されなかった障害

Overviewは `epoch` を利用していたが、モジュールからのimportが抜けていた。再起動情報が入るとその表示経路で例外が起き、ほかのページは更新されてもOverviewだけ止まった。

対策：importを修正し、再起動履歴を含むデータで実際に描画・再描画するテストを追加。公開ファイルの一致とCloudFront反映に加え、画面上の同期時刻・値が更新されることまで確認した。

教訓：API成功だけでは画面更新成功を証明できない。空データだけでなく、履歴が増えた状態や、エラー・未取得を含む状態でも確認する。

## 12. 遠隔スリープ・送信間隔設定の準備状況

2026-10-30：親機2.3.0・子機2台の書込み、3台同時通信、3水槽のAWS最新値更新を確認。遠隔設定APIと管理コンソールも公開済み。管理画面の2台の現在値はスリープ無効・30秒間隔。実機へ異なる設定を保存して適用するテストは、現在値を維持するため未実施。

- Web：端末モニターの「動作設定」。省電力ON／OFF、測定・送信間隔、詳細の待機時間。
- API：管理者JWTで `/console/runtime`、親機のデバイス認証で `/device/runtime`。
- 親機がAWSから取得し、子機の次回送信に対するACKで設定を渡す。
- 子機はノード別HMAC、起動ID・シーケンス、revisionを検証して保存する。
- 設定値を不揮発保存し、停電・Deep sleep復帰でも維持する。
- 希望値と実際の報告値が一致して初めて反映済み。スリープ中は即時変更できない。
- 親機は子機の受信を続けるので常時起動とする。
- いまの基板はESP32を寝かせてもセンサー給電が続く。装置全体の省電力効果は実測する。

書き込み予定ファイルは `WaterLevel_node/dist/20261030-runtime/`。使う環境は `water_parent`、`water_child_1_awake`、`water_child_2_awake`。通常の `water_child_1/2` は従来の10分・スリープ有効のため取り違えない。

詳細：`PlatformIO/Projects/WaterLevel_node/RUNTIME_SETTINGS.md`。準備記録：同プロジェクトの `verification/runtime-ready-20261030.json`。

## 13. UI/UXで次回も引き継ぐ方針

- アプリは淡い背景、白いカード、水色〜ティールのアクセント。管理コンソールは暗色のサイバー調。両方を同じテーマへ無理に揃えない。
- ホームは3水槽の状態をひと目で確認できることを優先する。
- 説明文を常時並べず、操作名を短くし、詳細へ分ける。
- 未取得や古いデータを、現在の実測値と同じ見た目で表示しない。
- デモのスライダー・仮グラフは明示し、実データや通知へ混入させない。
- 補正はアプリ設定から開く。管理者ログインとアプリの補正用コードは用途を分ける。
- アイコンは採用したティール背景・白い水槽形状・水面の画像を継続する。
- ローカルのソース変更だけで完了せず、最新版を起動して見た目と操作を確認する。

## 14. プライバシー・認証・鍵の扱い

通知トークン、端末ID、水槽名、通知設定などをAWSへ送るため、単純に「データを収集しない」と申告しない。今回の申告方針はアプリ機能目的、端末への関連付けあり、トラッキングなし。実際のビルド・サーバー・SDKと一致させる。

App Store Connectの申告、公開プライバシーポリシー、PrivacyInfo.xcprivacy、実装は別の管理対象。どれか一つを更新しただけで全部完了とはしない。`release/20261028/APP_PRIVACY.md` は当時の入力案なので、現在の提出状況の根拠として単独で使わない。

`.p8`、Wi-Fiパスワード、Cognitoのパスワード、校正用コード、親機のBearerトークン、ノード別HMAC鍵、iPhoneの通知トークンをこの文書や公開資料へ転載しない。`runtime_keys.h` は除外対象であり、アプリやWeb配布物へ含めない。

今回の実水位は公開閲覧を許可した運用。別牧場や別顧客へ拡張するときは、この公開方針と固定コードをそのまま流用せず、所有者・閲覧範囲・管理権限を設計し直す。詳細診断はCognitoの管理者認証で保護する。

## 15. 変更箇所別の更新手順

| 変更するもの | 必要な作業 | 主な確認 |
|---|---|---|
| Flutter画面・端末内処理・ネイティブ権限 | 新ビルド→TestFlight→審査→公開 | 署名、通知、画面、既存設定の保持 |
| Lambda・通知判定 | AWS側を更新 | 既存API互換性、権限、ログ、実機到達 |
| Web画面 | ビルド→S3→CloudFront反映 | 配布ファイルと画面更新の両方 |
| ESP32のコード | バックアップ→識別→適切な環境で書込み | Wi-Fi、LoRa、距離、ACK、AWS保存 |
| 対応済み遠隔設定 | 管理画面から明示的に保存 | 次回通信で取得、実際の設定報告 |

AWSは現在のCloudFormationテンプレートを基準に変更し、Cognito・通知キー・IAM・既存リソースを古いローカルテンプレートで上書きしない。変更セットの差分を確認する。CloudShellのログイン切れはコード不具合と分けて扱う。

ESP32書込み前に親機・子機を識別し、フラッシュをバックアップする。NVS／LittleFSを保持する更新では `erase_flash` や `uploadfs` を安易に行わない。コードのビルド成功と、書込み成功と、装置間通信成功は別の確認項目。

## 16. 次回も使える検証の順番

1. センサー単体で距離を確認する。対象物・取り付け位置・センサーの種類・配線を確認。
2. 子機が測り、LoRaで送信することを確認。
3. 親機が受信し、不揮発保存してACKすることを確認。ACKはAWS保存済みという意味ではない。
4. AWSの保存応答と測定時刻を確認。HTTP 201だけで最新値が正しいと決めつけない。
5. APIの最新値と履歴を確認。遅れて来た古い値で巻き戻らないことを確認。
6. WebとiPhoneで、実際に値と最終更新が変わることを確認。
7. 通知登録→送信→ロック画面到達→自動通知条件を順に確認。
8. 初期化、通信断、古いデータ、補正範囲外、再起動、重複受信、設定競合を確認。

## 17. 主なファイルと確認記録

プロジェクト：`WaterLevel`  
ファームウェア：`PlatformIO/Projects/WaterLevel_node`

| 場所 | 役割 |
|---|---|
| `lib/main.dart` | Flutterの主要画面・定期取得 |
| `lib/cloud/water_cloud.dart` | 水位API取得 |
| `lib/cloud/calibration.dart` | 補正UI・API |
| `lib/cloud/push_notifications.dart` | 通知先登録・テスト要求 |
| `ios/Runner/Runner.entitlements` | APNs entitlement |
| `ios/Runner.xcodeproj/project.pbxproj` | Bundle ID、署名、環境設定 |
| `backend/handler-console.py` | 水位・診断・補正・遠隔設定API |
| `backend/notifications.py` | 通知登録・送信・定期判定 |
| `console/src/app.js`、`model.js` | 管理画面と状態判定 |
| `console/src/runtime.js` | 遠隔動作設定の画面 |
| `console/deploy/prepare-runtime.py` | 遠隔設定用のAWS変更案を作成。実行してもデプロイはしない |
| `release/20261029/submission-ready.json` | 最後に確認した審査提出準備の状態 |
| `release/20261029/notification-permission-fix.json` | SNS権限修正と実機到達の証跡 |
| `console/verification/overview-20261029/` | Overview修正の公開確認 |
| `WaterLevel_node/verification/parent-latest-priority-20261029.json` | 最新測定の送信優先修正 |
| `WaterLevel_node/verification/runtime-ready-20261030.json` | 遠隔設定の書込み準備状況 |

`release` や `verification` の古い記録は当時の状態。新しい結果で上書きされた現在状態と混同しない。秘密情報を含むバックアップや生成物を、そのまま公開リポジトリへ置かない。

## 18. 次のアプリ開発へ持ち越すこと

- 最初にBundle ID、Team、開発／本番環境、サーバー認証を決める。
- 通知は後回しにせず、早い段階で配布ビルドから実機へ1通届ける。
- 公開資料、プライバシー、審査で試す方法も開発項目に含める。
- モックデータだけでなく、未取得・異常・再接続のUIを先に設計する。
- 最新値と履歴の用途を分離し、過去データの再送が現在表示を遅らせないようにする。
- 非同期の設定変更では、希望値・受信済み・実機適用済みを区別する。
- 本番DBの型、再試行、競合、重複、部分的成功をテストに含める。
- 実測した時間と、設定した周期と、保証できる性能を分けて説明する。
- 「準備」「アップロード」「反映」「到達」「提出」「公開」を、それぞれ証跡付きで記録する。

## 19. 遠隔設定の公開で分かったCloudFormationの注意点

2026-10-30にAPIと管理コンソールを公開。成功した変更セットは `runtime-settings-1793363262`。

- 新規API Routeの作成と、StageのRouteSettings（経路別の通信制限）には依存関係が必要。
- 先にStageを更新すると未作成の経路が見つからず404となる。今回UPDATE_ROLLBACK_FAILEDに至り、Stageをスキップしてロールバックを完了後、DependsOnを追加して再更新した。最終状態はUPDATE_COMPLETE。
- 通知ワーカーのコード更新でも、参照関係にある既存スケジュールとLambda Permissionが変更セットへ現れることがある。テンプレートの実設定が変わっていないことを照合し、IAMを広げず扱う。
- 公開後はアセットの一致、認証なしの拒否、デバイス認証ありの取得、管理画面の2台の現在値まで確認する。
- 今回は希望設定を作成せず、省電力OFF・30秒を維持。実機へ異なる設定を保存して適用するテストは未実施。

公開記録：`console/verification/runtime-20261029/published-20261030.json`。

初回移行用の `apply-runtime.py` は公開済み構成へそのまま再実行しない。以降の更新は現在のテンプレートとコードを取得し、差分を作る。
