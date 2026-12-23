# Mizulog システム構成・通知の流れ

作成日：2026年11月2日。ローカルの実装・AWS構成ファイルと、このチャットで確認した現地更新・通知到達の記録に基づく説明資料です。今回はAWSへログインして現在の設定・稼働を再確認していません。

![システム構成図](Mizulog-system.png)

## 全体の構成

```mermaid
flowchart LR
  subgraph farm[牧場・事務所]
    s12[水槽1・2の距離センサー] --> c1[子機01]
    s3[水槽3の距離センサー] --> c2[子機02]
    c1 -->|LoRa 測定・診断| parent[親機：受信・保存・水位％計算]
    c2 -->|LoRa 測定・診断| parent
    parent -.->|保存後のACK| c1
    parent -.->|保存後のACK| c2
    parent -->|2.4GHz Wi-Fi| router[事務所のWi-Fiルーター]
  end
  subgraph cloud[AWS：東京リージョン]
    api[API Gateway] --> logic[Lambda]
    logic <--> db[(DynamoDB)]
    web[S3：Web画面] --> cdn[CloudFront：HTTPS配信]
    auth[Cognito：管理者認証]
    timer[EventBridge：1分ごと] --> worker[通知用Lambda]
    db --> worker
    worker --> sns[Amazon SNS]
    fw[S3：非公開の更新ファイル]
  end
  router -->|インターネット・HTTPS| api
  app[Mizulog iPhone / Android] <-->|水位・履歴・通知登録| api
  browser[管理者コンソール：ブラウザー] <-->|詳細API| api
  cdn -->|画面の配信| browser
  browser <-->|ログイン・JWT| auth
  sns --> apns[Apple APNs]
  sns --> fcm[Google FCM]
  apns -->|プッシュ通知| app
  fcm -->|プッシュ通知| app
  fw -.->|署名付き取得URL・親機が検証| parent
```

子機はWi-FiやAWSへ直接接続しません。子機2台が3水槽を測定し、LoRaで親機に送ります。事務所の親機がWi-Fi経由でAWSへ送信します。自宅のアプリ・WebコンソールはAWSへアクセスするため、牧場と同じWi-Fiに接続する必要はありません。

## 各部分の役割

| 部分 | 役割 |
| --- | --- |
| 距離センサー3個 | センサーから水面までの距離を測定 |
| 子機01 | 水槽1・2の測定とLoRa送信 |
| 子機02 | 水槽3の測定とLoRa送信 |
| 親機 | 子機データの受信・内部保存・ACK返信、補正値に基づく水位％計算、AWS送信、再送、診断報告 |
| 事務所Wi-Fi | 親機をインターネットへ接続。親機は2.4GHzに対応 |
| API Gateway | 装置・アプリ・コンソールからのHTTPSリクエストの入口 |
| Lambda | データ検証・保存・取得、補正・動作設定などの処理 |
| DynamoDB | 水位・履歴・診断・再起動履歴・補正・動作設定・通知登録・通知状態を保存 |
| S3＋CloudFront | 管理コンソールや案内・USB更新ページのWebファイルをHTTPSで配信 |
| Cognito | 管理コンソールの管理者ログイン。ログイン後のJWTで詳細APIを利用 |
| EventBridge | 1分ごとに通知判定処理を起動 |
| 通知用Lambda | 最新データ・端末ごとの通知設定から、水不足や測定途絶を判定 |
| Amazon SNS | 登録された通知先端末へApple・Googleの通知サービスを通じて送信 |
| APNs / FCM | iPhone / Androidへ通知を配信 |
| CloudWatch Logs | AWS処理側のログ。Webコンソールの装置ログやUSBシリアルログとは別 |

## 水位が画面に表示されるまで

1. 子機が距離を測定し、測定状態・連番などとともにLoRaで親機へ送信します。
2. 親機は受信データを内部に保存し、ACKを返します。ACKは「親機に保存できた」という意味で、AWSへの保存完了ではありません。
3. 親機が補正値を使って距離を水位％へ変換します。有効な距離が空の基準以上なら0％、満水の基準以下なら100％として扱います。測定失敗を一律に0％や100％へ変換するわけではありません。
4. 親機がWi-Fi・インターネットを通してAWS APIへ測定・診断を送ります。
5. Lambdaが検証し、DynamoDBへ保存します。
6. アプリとWebコンソールがAPIから必要なデータを取得して表示します。水位の公開閲覧と、管理者ログインが必要な詳細ログは別経路です。

子機の測定・送信周期、アプリの画面更新周期、通知の判定周期は別です。画面を更新しても、子機の測定を即時に実行するわけではありません。

## 通知の初回登録

```mermaid
sequenceDiagram
  actor user as 利用者
  participant app as Mizulogアプリ
  participant os as iOS / Android
  participant api as API・Lambda
  participant sns as Amazon SNS
  participant db as DynamoDB
  user->>app: 設定で「通知を受け取る」をON
  app->>os: 通知の許可・プッシュ登録を要求
  os-->>user: OSの通知許可画面（必要な場合）
  user->>os: 許可
  os-->>app: APNs / FCMの端末トークン
  app->>api: トークン・端末識別情報・通知条件を登録
  api->>sns: 通知先エンドポイントの作成・有効化
  sns-->>api: 通知先の識別情報
  api->>db: 通知先・条件・登録情報を保存
  api-->>app: 登録結果
```

- アプリの通知ONとOSの通知許可の両方が必要です。デモモード中は実通知の対象外です。
- 通知条件には、水不足のしきい値・繰り返し・測定途絶の通知設定などがあります。
- 管理コンソールのCognitoログインとは別で、通知登録はアプリのインストールごとの識別情報で管理します。
- iPhoneの配信には、Apple Developerで作成したAPNsキーをAWS SNSに設定します。秘密鍵をアプリに組み込む方式ではありません。
- AndroidはFirebaseのFCMを使用し、AWS SNSからFCMへ配信します。

## 自動通知の配信

```mermaid
sequenceDiagram
  participant ev as EventBridge
  participant w as 通知用Lambda
  participant db as DynamoDB
  participant sns as Amazon SNS
  participant push as Apple APNs / Google FCM
  participant phone as スマホOS
  ev->>w: 1分ごとの定期実行
  w->>db: 最新の水位・時刻・通知設定・前回通知状態を取得
  db-->>w: 判定に必要なデータ
  alt 水不足・測定途絶の通知条件を満たす
    w->>sns: 登録済み端末へ通知送信
    sns->>push: プラットフォーム別に配信依頼
    push->>phone: 通知を配信
    phone-->>phone: 通知許可・集中モード等に従い表示
    w->>db: 通知状態・送信時刻を更新
  else 通知不要・通知OFF・デモモード
    w-->>w: 通知しない
  end
```

- 水不足：新しい有効データの残量が、利用者の設定したしきい値以下の場合に判定します。
- 測定途絶：新しい有効データを一定時間取得できない場合に判定します。コード上の基準は30分と「子機の報告周期×3＋120秒」の大きい方です。親機・通信・センサーのどこに原因があるかまでは、この通知だけでは確定できません。
- 同じ状態での通知連発を防ぎ、水不足の繰り返し通知ON時は2時間間隔で再通知します。
- アプリを開いていなくてもAWSが判定します。ただし端末の通信状況・OSの制限などによって表示は遅れたり届かなかったりするため、即時到達を保証する仕組みではありません。

### 「通知を試す」の流れ

アプリ → `POST /app/notifications/test` → Lambda → SNS → APNs / FCM → スマホです。自動判定の次の1分を待つ必要はありません。テスト連打を防ぐため、約1分の間隔制限があります。APIやSNSが受け付けたことと、スマホに実際に届いたことは別に確認します。

## 補正・動作設定・更新の流れ

- 補正：アプリのパスコード認証等 → API → AWSに設定を保存 → 親機が設定を取得・保存 → 装置側の反映状況を報告します。AWSへの保存だけでは装置への反映完了ではありません。
- 動作設定：Webコンソールから保存した設定を親機が取得し、必要な子機設定はLoRa側で受け渡します。現在値を確認してから明示的に保存する運用です。
- USB更新：現地PCのChrome / Edge → 専用書き込みページ → USB接続した装置へ書き込みます。USBシリアルモニターも現地PCで使用する機能です。
- 親機OTA：親機が端末認証付きAPIへ問い合わせ → 更新指示があれば非公開S3から取得 → 署名・対象機・バージョン・期限・ハッシュ等を検証 → 別のプログラム領域へ書き込み・再起動します。子機OTAは未実装です。

## 確認済みの範囲

| 項目 | 確認記録 |
| --- | --- |
| 現地の親機 | 2.4.0へのUSB更新・更新後のAWS受信をチャットで確認 |
| iPhone通知 | AWS経由のテスト通知の実機到達を利用者が確認 |
| Android通知 | 10月30日の記録では仮想端末でテスト通知・水不足通知の前面／背面表示を確認。実端末・強制停止後などは未検証 |
| 次回訪問用2.5.0 | ローカルの更新候補。現地書き込み・実機確認は未実施 |
| 親機OTA | 機能・AWS側取得経路を導入。実際のOTA更新・現地ロールバック試験は未実施 |
| 現在のAWS状態 | 本資料作成時にはライブ確認していない |

## 参照した主な実装

- アプリ：`lib/cloud/push_notifications.dart`、`lib/cloud/water_cloud.dart`
- API：`backend/handler-console.py`、`backend/notifications.py`
- 通知の定期実行：`console/deploy/update-notifications.py`
- Web配信・認証：`console/deploy/web-template.json`、`console/README.md`
- Android到達確認：`console/verification/android-20261030/README.md`
- 親機：`WaterLevel_node/src/parent.cpp`、`include/parent_ota.h`

構成図にWi-Fiパスワード、APNs秘密鍵、端末認証情報は記載していません。
