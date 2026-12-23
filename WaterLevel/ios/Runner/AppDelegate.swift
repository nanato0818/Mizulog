import Flutter
import UIKit
import UserNotifications
import AuthenticationServices
import CryptoKit
import Security

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  private var adminAuth = WaterAdminAuth()
  private var adminChannel: FlutterMethodChannel?
  private var waterNotifications: FlutterMethodChannel?
  private var waterInformation: FlutterMethodChannel?
  private var pushResult: FlutterResult?
  private var pushTimeout: DispatchWorkItem?

  // A directly installed Release build may still have a development profile.
  // Use the signed profile's environment instead of guessing from DEBUG.
  private func pushPlatform() -> String {
    if let url = Bundle.main.url(forResource: "embedded", withExtension: "mobileprovision"),
       let data = try? Data(contentsOf: url),
       let start = data.range(of: Data("<?xml".utf8)),
       let end = data.range(of: Data("</plist>".utf8), in: start.lowerBound..<data.endIndex),
       let plist = try? PropertyListSerialization.propertyList(from: data.subdata(in: start.lowerBound..<end.upperBound), options: [], format: nil) as? [String: Any],
       let entitlements = plist["Entitlements"] as? [String: Any],
       let environment = entitlements["aps-environment"] as? String {
      return environment == "development" ? "APNS_SANDBOX" : "APNS"
    }
    #if DEBUG
    return "APNS_SANDBOX"
    #else
    return "APNS"
    #endif
  }

  private func installation() throws -> [String: String] {
    let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: "Mizulog.PushInstallation", kSecAttrAccount as String: "identity"]
    var item: CFTypeRef?
    let status = SecItemCopyMatching(query.merging([kSecReturnData as String: true]) { _, new in new } as CFDictionary, &item)
    let secret: String
    if status == errSecSuccess, let data = item as? Data, let saved = String(data: data, encoding: .utf8) {
      secret = saved
    } else if status == errSecItemNotFound {
      var bytes = [UInt8](repeating: 0, count: 32)
      guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else { throw NSError(domain: "push", code: 1) }
      secret = bytes.map { String(format: "%02x", $0) }.joined()
      var add = query
      add[kSecValueData as String] = Data(secret.utf8)
      add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
      guard SecItemAdd(add as CFDictionary, nil) == errSecSuccess else { throw NSError(domain: "push", code: 2) }
    } else { throw NSError(domain: "push", code: Int(status)) }
    let id = SHA256.hash(data: Data(secret.utf8)).map { String(format: "%02x", $0) }.joined().prefix(32)
    return ["installationId": String(id), "secret": secret]
  }

  override func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
    super.application(application, didRegisterForRemoteNotificationsWithDeviceToken: deviceToken)
    pushTimeout?.cancel()
    let token = deviceToken.map { String(format: "%02x", $0) }.joined()
    let platform = pushPlatform()
    pushResult?(["deviceToken": token, "platform": platform]); pushResult = nil
  }
  override func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
    super.application(application, didFailToRegisterForRemoteNotificationsWithError: error)
    pushTimeout?.cancel()
    pushResult?(FlutterError(code: "registration", message: "プッシュ通知に登録できませんでした。", details: nil)); pushResult = nil
  }

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    if let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "NativeWaterTabs") {
      let information = FlutterMethodChannel(name: "water/information", binaryMessenger: registrar.messenger())
      waterInformation = information
      information.setMethodCallHandler { call, result in
        switch call.method {
        case "version":
          result(["version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "—",
                  "build": Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "—"])
        case "notificationReference":
          let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "Mizulog.PushInstallation", kSecAttrAccount as String: "identity",
            kSecReturnData as String: true]
          var item: CFTypeRef?
          if SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
             let data = item as? Data {
            result(String(SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined().prefix(32)))
          } else { result(nil) }
        case "openURL":
          guard let text = call.arguments as? String, let url = URL(string: text),
                (url.scheme == "https" && url.host == "d2zawdpnxdsds2.cloudfront.net") || text == "https://open-meteo.com/" ||
                (url.scheme == "mailto" && url.path == "pxiaxiang@gmail.com") else {
            result(FlutterError(code: "url", message: "リンクを開けませんでした。", details: nil)); return
          }
          UIApplication.shared.open(url, options: [:]) { opened in
            if opened { result(nil) }
            else { result(FlutterError(code: "url", message: "リンクを開けませんでした。", details: nil)) }
          }
        default: result(FlutterMethodNotImplemented)
        }
      }
      let authChannel = FlutterMethodChannel(name: "water/admin-auth", binaryMessenger: registrar.messenger())
      adminChannel = authChannel
      authChannel.setMethodCallHandler { [weak self] call, result in
        if call.method == "login" { self?.adminAuth.login(result: result) }
        else { result(FlutterMethodNotImplemented) }
      }
      let channel = FlutterMethodChannel(name: "water/notifications", binaryMessenger: registrar.messenger())
      waterNotifications = channel
      UNUserNotificationCenter.current().delegate = self
      channel.setMethodCallHandler { [weak self] call, result in
        let center = UNUserNotificationCenter.current()
        switch call.method {
        case "installation":
          do { result(try self?.installation()) }
          catch { result(FlutterError(code: "identity", message: "通知情報を保存できませんでした。", details: nil)) }
        case "stop":
          UIApplication.shared.unregisterForRemoteNotifications(); result(nil)
        case "register":
          center.getNotificationSettings { settings in
            DispatchQueue.main.async {
              guard let self = self else { result(FlutterError(code: "registration", message: "通知を登録できませんでした。", details: nil)); return }
              guard [.authorized, .provisional, .ephemeral].contains(settings.authorizationStatus) else {
                result(FlutterError(code: "denied", message: "iPhoneの設定で通知を許可してください。", details: nil)); return
              }
              guard self.pushResult == nil else { result(FlutterError(code: "busy", message: "登録中です。", details: nil)); return }
              self.pushResult = result
              let timeout = DispatchWorkItem { [weak self] in
                self?.pushResult?(FlutterError(code: "timeout", message: "通知の登録がタイムアウトしました。", details: nil)); self?.pushResult = nil
              }
              self.pushTimeout = timeout
              DispatchQueue.main.asyncAfter(deadline: .now()+20, execute: timeout)
              UIApplication.shared.registerForRemoteNotifications()
            }
          }
        case "authorize":
          center.requestAuthorization(options: [.alert, .sound, .badge]) { allowed, error in
            DispatchQueue.main.async {
              if let error = error { result(FlutterError(code: "authorization", message: error.localizedDescription, details: nil)) }
              else { result(allowed) }
            }
          }
        case "test":
          center.requestAuthorization(options: [.alert, .sound, .badge]) { allowed, error in
            guard allowed else {
              DispatchQueue.main.async { result(FlutterError(code: "denied", message: "通知が許可されていません", details: nil)) }
              return
            }
            let content = UNMutableNotificationContent()
            content.title = "水飲み場のテスト通知"
            content.body = "通知を受け取れています。これは動作確認用の通知です。"
            content.sound = .default
            let request = UNNotificationRequest(identifier: "water.notification-test", content: content,
              trigger: UNTimeIntervalNotificationTrigger(timeInterval: 3, repeats: false))
            center.add(request) { error in
              DispatchQueue.main.async {
                if let error = error { result(FlutterError(code: "schedule", message: error.localizedDescription, details: nil)) }
                else { result(nil) }
              }
            }
          }
        default: result(FlutterMethodNotImplemented)
        }
      }
      registrar.register(WaterTabsFactory(messenger: registrar.messenger(), parent: registrar.viewController),
        withId: "water/native-tabs")
    }
  }
  override func userNotificationCenter(_ center: UNUserNotificationCenter,
      willPresent notification: UNNotification,
      withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
    if notification.request.identifier == "water.notification-test" || notification.request.content.userInfo["mizulog"] != nil {
      if #available(iOS 14.0, *) {
        completionHandler([.banner, .sound, .list])
      } else {
        completionHandler([.alert, .sound])
      }
    } else {
      super.userNotificationCenter(center, willPresent: notification, withCompletionHandler: completionHandler)
    }
  }

}


// UIKit draws its own system tab bar. No simulated blur or glass material.
final class WaterTabsFactory: NSObject, FlutterPlatformViewFactory {
  let messenger: FlutterBinaryMessenger
  weak var parent: UIViewController?
  init(messenger: FlutterBinaryMessenger, parent: UIViewController?) {
    self.messenger = messenger; self.parent = parent
  }
  func create(withFrame frame: CGRect, viewIdentifier viewId: Int64,
              arguments args: Any?) -> FlutterPlatformView {
    WaterTabsView(frame: frame, id: viewId, messenger: messenger, parent: parent)
  }
}

final class WaterTabsView: NSObject, FlutterPlatformView, UITabBarControllerDelegate {
  let controller = UITabBarController()
  let channel: FlutterMethodChannel
  init(frame: CGRect, id: Int64, messenger: FlutterBinaryMessenger, parent: UIViewController?) {
    channel = FlutterMethodChannel(name: "water/native-tabs/\(id)", binaryMessenger: messenger)
    super.init()
    let labels = ["ホーム", "詳細", "設定"]
    let icons = ["house", "chart.bar.xaxis", "gearshape"]
    let selectedIcons = ["house.fill", "chart.bar.xaxis", "gearshape.fill"]
    let pages = labels.enumerated().map { index, label -> UIViewController in
      let page = UIViewController()
      page.view.backgroundColor = .clear
      page.tabBarItem = UITabBarItem(title: label, image: UIImage(systemName: icons[index]),
        selectedImage: UIImage(systemName: selectedIcons[index]))
      page.tabBarItem.tag = index
      return page
    }
    controller.setViewControllers(pages, animated: false)
    controller.delegate = self
    controller.view.backgroundColor = .clear
    controller.tabBar.tintColor = UIColor(red: 41/255, green: 182/255, blue: 200/255, alpha: 1)
    controller.view.frame = frame
    parent?.addChild(controller)
    controller.didMove(toParent: parent)
    channel.setMethodCallHandler { [weak self] call, result in
      if call.method == "select", let index = call.arguments as? Int, (0...2).contains(index) {
        self?.controller.selectedIndex = index
        result(nil)
      } else { result(FlutterMethodNotImplemented) }
    }
  }
  func view() -> UIView { controller.view }
  func tabBarController(_ tabBarController: UITabBarController, didSelect viewController: UIViewController) {
    channel.invokeMethod("selected", arguments: viewController.tabBarItem.tag)
  }
  deinit {
    channel.setMethodCallHandler(nil)
    controller.willMove(toParent: nil)
    controller.removeFromParent()
  }
}


final class WaterAdminAuth: NSObject, ASWebAuthenticationPresentationContextProviding {
  private var session: ASWebAuthenticationSession?
  private var running = false
  private let domain = "https://mizulog-511100781044-console.auth.ap-northeast-1.amazoncognito.com"
  private let client = "79smmnd1hu18jo5h61ikhdjhse"
  private let callback = "mizulog://auth/callback"
  func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
    UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap { $0.windows }.first { $0.isKeyWindow } ?? ASPresentationAnchor()
  }
  private func base64(_ data: Data) -> String {
    data.base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
  }
  func login(result: @escaping FlutterResult) {
    guard !running else { result(FlutterError(code: "busy", message: "ログイン中です", details: nil)); return }
    var bytes = [UInt8](repeating: 0, count: 48)
    guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
      result(FlutterError(code: "random", message: "ログインを開始できません", details: nil)); return
    }
    let verifier = base64(Data(bytes))
    let state = UUID().uuidString
    let challenge = base64(Data(SHA256.hash(data: Data(verifier.utf8))))
    var url = URLComponents(string: domain + "/oauth2/authorize")!
    url.queryItems = [URLQueryItem(name: "response_type", value: "code"), URLQueryItem(name: "client_id", value: client),
      URLQueryItem(name: "redirect_uri", value: callback), URLQueryItem(name: "scope", value: "openid mizulog/read"),
      URLQueryItem(name: "code_challenge_method", value: "S256"), URLQueryItem(name: "code_challenge", value: challenge), URLQueryItem(name: "state", value: state)]
    running = true
    session = ASWebAuthenticationSession(url: url.url!, callbackURLScheme: "mizulog") { [weak self] callbackURL, error in
      guard let self = self else { return }
      guard error == nil, let callbackURL = callbackURL, callbackURL.host == "auth", callbackURL.path == "/callback",
            let query = URLComponents(url: callbackURL, resolvingAgainstBaseURL: false)?.queryItems,
            query.first(where: { $0.name == "state" })?.value == state,
            let code = query.first(where: { $0.name == "code" })?.value else {
        DispatchQueue.main.async { self.running = false; self.session = nil; result(FlutterError(code: "cancelled", message: "ログインが中断されました", details: nil)) }; return
      }
      var req = URLRequest(url: URL(string: self.domain + "/oauth2/token")!)
      req.httpMethod = "POST"; req.timeoutInterval = 20
      req.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
      let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-._~"))
      let values = ["grant_type": "authorization_code", "client_id": self.client, "redirect_uri": self.callback, "code": code, "code_verifier": verifier]
      req.httpBody = values.map { $0.key + "=" + $0.value.addingPercentEncoding(withAllowedCharacters: allowed)! }.joined(separator: "&").data(using: .utf8)
      URLSession.shared.dataTask(with: req) { data, response, error in
        DispatchQueue.main.async {
          self.running = false; self.session = nil
          guard error == nil, (response as? HTTPURLResponse)?.statusCode == 200, let data = data,
                let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                let token = json["access_token"] as? String, let expires = json["expires_in"] as? Int else {
            result(FlutterError(code: "token", message: "ログインを完了できませんでした", details: nil)); return
          }
          result(["accessToken": token, "expiresIn": expires])
        }
      }.resume()
    }
    session?.presentationContextProvider = self
    // Ephemeral auth prevents adding saved credentials or persistent shared sessions.
    session?.prefersEphemeralWebBrowserSession = true
    if session?.start() != true { running = false; session = nil; result(FlutterError(code: "start", message: "ログイン画面を開けませんでした", details: nil)) }
  }
}
