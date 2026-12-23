package jp.ac.yuge.water_level

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

object MizulogPush {
    const val CHANNEL = "mizulog.water.alerts"
    private const val KEY_ALIAS = "mizulog.installation.v1"
    private const val API = "https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com"
    private val lock = Any()
    private fun prefs(context: Context) = context.getSharedPreferences("mizulog_push", Context.MODE_PRIVATE)
    private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it.toInt() and 255) }

    // The installation secret is encrypted with an app-specific Android Keystore key.
    fun identity(context: Context): Map<String, String> = synchronized(lock) {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (!store.containsAlias(KEY_ALIAS)) {
            KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
                init(KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
                generateKey()
            }
        }
        val key = store.getKey(KEY_ALIAS, null) as SecretKey
        val p = prefs(context)
        val saved = p.getString("identity", null)
        val secret = if (saved == null) {
            val plain = hex(ByteArray(32).also { SecureRandom().nextBytes(it) })
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key) }
            val encrypted = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
            check(p.edit().putString("identity", Base64.encodeToString(cipher.iv + encrypted, Base64.NO_WRAP)).commit())
            plain
        } else {
            val bytes = Base64.decode(saved, Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, bytes.copyOfRange(0, 12))) }
            String(cipher.doFinal(bytes.copyOfRange(12, bytes.size)), Charsets.UTF_8)
        }
        mapOf("secret" to secret, "installationId" to hex(MessageDigest.getInstance("SHA-256").digest(secret.toByteArray())).take(32))
    }

    // Read only: opening app information must not create an installation identity.
    fun notificationReference(context: Context): String? = synchronized(lock) {
        val saved = prefs(context).getString("identity", null) ?: return@synchronized null
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (!store.containsAlias(KEY_ALIAS)) return@synchronized null
        val key = store.getKey(KEY_ALIAS, null) as SecretKey
        val bytes = Base64.decode(saved, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, bytes.copyOfRange(0, 12)))
        }
        val secret = cipher.doFinal(bytes.copyOfRange(12, bytes.size))
        hex(MessageDigest.getInstance("SHA-256").digest(secret)).take(32)
    }

    fun createChannel(context: Context) {
        if (Build.VERSION.SDK_INT >= 26) {
            context.getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL, "水位・通信の通知", NotificationManager.IMPORTANCE_HIGH)
            )
        }
    }

    fun allowed(context: Context): Boolean {
        val manager = context.getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return false
        if (!manager.areNotificationsEnabled()) return false
        return Build.VERSION.SDK_INT < 26 || manager.getNotificationChannel(CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
    }

    fun configure(context: Context, apiUrl: String, settings: JSONObject) = synchronized(lock) {
        require(apiUrl.trimEnd('/') == API)
        prefs(context).edit().putBoolean("enabled", settings.optBoolean("enabled") && !settings.optBoolean("debugMode"))
            .putString("settings", settings.toString()).apply()
    }

    fun stop(context: Context) = synchronized(lock) {
        prefs(context).edit().putBoolean("enabled", false).apply()
        context.getSystemService(NotificationManager::class.java).cancelAll()
    }

    // FCM may rotate a token while Flutter is not running. Re-register the latest
    // preferences, then compensate if the user switched notifications off meanwhile.
    fun refreshToken(context: Context, token: String) {
        try {
            val body = synchronized(lock) {
                val p = prefs(context)
                if (!p.getBoolean("enabled", false)) return
                JSONObject(p.getString("settings", "{}")!!).put("platform", "GCM").put("deviceToken", token)
            }
            register(context, body)
            synchronized(lock) {
                if (!prefs(context).getBoolean("enabled", false)) body.put("enabled", false)
            }
            if (!body.optBoolean("enabled")) register(context, body)
        } catch (_: Exception) {
            // Flutter re-registers on the next launch/resume; never log secrets/tokens.
        }
    }

    private fun register(context: Context, body: JSONObject) {
        val id = identity(context)
        body.put("installationId", id.getValue("installationId"))
        val connection = URL("$API/app/notifications/register").openConnection() as HttpURLConnection
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = 10000
            connection.readTimeout = 10000
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setRequestProperty("x-installation-secret", id.getValue("secret"))
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            check(connection.responseCode in 200..299)
        } finally { connection.disconnect() }
    }

    fun show(context: Context, title: String, body: String, tankId: String) {
        if (!prefs(context).getBoolean("enabled", false) || !allowed(context)) return
        createChannel(context)
        val intent = Intent(context, MainActivity::class.java).apply { flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP }
        val pending = PendingIntent.getActivity(context, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(context, CHANNEL) else Notification.Builder(context)
        val notification = builder.setSmallIcon(R.drawable.ic_water_notification).setContentTitle(title).setContentText(body)
            .setStyle(Notification.BigTextStyle().bigText(body)).setAutoCancel(true).setContentIntent(pending)
            .setColor(0xFF29B6C8.toInt()).setCategory(Notification.CATEGORY_STATUS).build()
        context.getSystemService(NotificationManager::class.java).notify(if (tankId.isEmpty()) 818 else tankId.hashCode(), notification)
    }
}
