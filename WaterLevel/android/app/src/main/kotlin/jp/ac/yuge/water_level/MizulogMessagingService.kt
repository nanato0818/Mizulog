package jp.ac.yuge.water_level

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage

class MizulogMessagingService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        MizulogPush.refreshToken(this, token)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        if (message.data["mizulog"] != "1") return
        MizulogPush.show(this, message.data["title"] ?: "Mizulog", message.data["body"] ?: "", message.data["tankId"] ?: "")
    }
}
