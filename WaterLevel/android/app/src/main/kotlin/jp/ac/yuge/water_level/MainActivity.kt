package jp.ac.yuge.water_level

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import com.google.firebase.FirebaseApp
import com.google.firebase.messaging.FirebaseMessaging
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import org.json.JSONObject

class MainActivity : FlutterActivity() {
    private var permissionResult: MethodChannel.Result? = null
    private var tokenResult: MethodChannel.Result? = null
    private val handler = Handler(Looper.getMainLooper())

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "water/information")
            .setMethodCallHandler { call, result ->
                try {
                    when (call.method) {
                        "version" -> {
                            val info = packageManager.getPackageInfo(packageName, 0)
                            val build = if (Build.VERSION.SDK_INT >= 28) info.longVersionCode else info.versionCode.toLong()
                            result.success(mapOf("version" to info.versionName, "build" to build.toString()))
                        }
                        "notificationReference" -> result.success(MizulogPush.notificationReference(this))
                        "openURL" -> {
                            val uri = Uri.parse(call.arguments as String)
                            val isWeb = uri.scheme == "https" && uri.host == "d2zawdpnxdsds2.cloudfront.net"
                            val isMail = uri.scheme == "mailto" && uri.schemeSpecificPart.substringBefore('?') == "pxiaxiang@gmail.com"
                            require(isWeb || isMail || uri.toString() == "https://open-meteo.com/")
                            startActivity(Intent(if (isMail) Intent.ACTION_SENDTO else Intent.ACTION_VIEW, uri))
                            result.success(null)
                        }
                        else -> result.notImplemented()
                    }
                } catch (_: Exception) {
                    result.error("information", "開けませんでした。", null)
                }
            }
        MizulogPush.createChannel(this)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "water/notifications")
            .setMethodCallHandler { call, result ->
                try {
                    when (call.method) {
                        "installation" -> result.success(MizulogPush.identity(this))
                        "authorize" -> {
                            if (Build.VERSION.SDK_INT >= 33 &&
                                checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                                if (permissionResult != null) {
                                    result.error("busy", "通知の許可を確認中です。", null)
                                } else {
                                    permissionResult = result
                                    requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 818)
                                }
                            } else result.success(MizulogPush.allowed(this))
                        }
                        "register" -> {
                            if (!MizulogPush.allowed(this)) {
                                result.error("permission", "端末の設定で通知を許可してください。", null)
                            } else if (FirebaseApp.getApps(this).isEmpty() && FirebaseApp.initializeApp(this) == null) {
                                result.error("configuration", "Android通知の設定がまだ完了していません。", null)
                            } else if (tokenResult != null) {
                                result.error("busy", "通知を登録中です。", null)
                            } else {
                                tokenResult = result
                                FirebaseMessaging.getInstance().isAutoInitEnabled = true
                                FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
                                    if (tokenResult !== result) return@addOnCompleteListener
                                    tokenResult = null
                                    if (task.isSuccessful) {
                                        result.success(mapOf("deviceToken" to task.result, "platform" to "GCM"))
                                    } else result.error("registration", "通知を登録できませんでした。通信を確認してください。", null)
                                }
                                handler.postDelayed({
                                    if (tokenResult === result) {
                                        tokenResult = null
                                        result.error("timeout", "通知の登録がタイムアウトしました。", null)
                                    }
                                }, 20000)
                            }
                        }
                        "configured" -> {
                            val args = call.arguments as Map<*, *>
                            MizulogPush.configure(this, args["apiUrl"] as String, JSONObject(args["settings"] as Map<*, *>))
                            result.success(null)
                        }
                        "stop" -> {
                            MizulogPush.stop(this)
                            if (FirebaseApp.getApps(this).isNotEmpty()) FirebaseMessaging.getInstance().isAutoInitEnabled = false
                            result.success(null)
                        }
                        else -> result.notImplemented()
                    }
                } catch (_: Exception) {
                    result.error("notifications", "通知設定を確認してください。", null)
                }
            }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 818) {
            permissionResult?.success(MizulogPush.allowed(this))
            permissionResult = null
        }
    }

    override fun onDestroy() {
        permissionResult?.error("cancelled", "通知の許可が中断されました。", null)
        permissionResult = null
        tokenResult?.error("cancelled", "通知の登録が中断されました。", null)
        tokenResult = null
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
}
