package com.bitirme.robotkontrol

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStream
import java.net.ServerSocket
import java.net.Socket

/**
 * Iki bagimsiz TCP sunucusu calistiran on plan (foreground) servisi:
 *  - Port 5000: Robot (Raspberry Pi 5) — satir bazli "X:35.0;Y:60.0;DURUM:HAREKET" mesajlari.
 *  - Port 5001: Pota (Arduino/ESP8266) — ~100 Hz "0\n" / "1\n" satir akisi.
 *
 * Skor mantigi burada isler: DURUM == FIRLATIYORUM iken pota akisinda '1'
 * gorulur gorulmez robotun konumuna gore 2 veya 3 sayi eklenir, sonra
 * 1.5 sn boyunca gelen tum veriler yok sayilir (kenar algilama yok).
 * Yasak bolge: X 90..120 ve Y 20..60 dikdortgeni (pota onu) — buradan
 * atis sayilmaz. Geri kalan her yer serbest: X < 60 potadan uzak = 3'luk,
 * X >= 60 potaya yakin = 2'lik (pota X=112.5, Y=40'ta).
 */
class SocketService : Service() {

    companion object {
        const val ACTION_SEND_BASLA = "com.bitirme.robotkontrol.SEND_BASLA"
        const val ACTION_RESET_GAME = "com.bitirme.robotkontrol.RESET_GAME"
        private const val TAG = "SocketService"
        private const val ROBOT_PORT = 5000
        private const val POTA_PORT = 5001
        private const val CHANNEL_ID = "socket_service"
        private const val NOTIFICATION_ID = 1

        /** Yasak bolge dikdortgeni (pota onu): X 90..120, Y 20..60. */
        private const val YASAK_X_MIN = 90f
        private const val YASAK_X_MAX = 120f
        private const val YASAK_Y_MIN = 20f
        private const val YASAK_Y_MAX = 60f
        /** X < 60 cm: potadan uzak, 3'luk bolge; X >= 60 cm: potaya yakin, 2'lik bolge. */
        private const val IKI_UC_SINIR = 60f
        private const val FLASH_DURATION_MS = 1500L
        /** Sayi sonrasi seken topun sensoru tekrar kesmesini yok saymak icin bekleme suresi. */
        private const val DEBOUNCE_MS = 1500L
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private var robotServerSocket: ServerSocket? = null
    private var potaServerSocket: ServerSocket? = null

    /** Robot soketinin cikis akisi — BASLA gondermek icin. */
    @Volatile
    private var robotOutput: OutputStream? = null

    /** Son sayilan sayinin zamani (sessiz pencere icin, SystemClock.elapsedRealtime). */
    @Volatile
    private var lastScoreTime = 0L

    /** Kapi-hatasi loglarini bogmamak icin son log zamani. */
    private var lastGateLogTime = 0L

    private var flashJob: Job? = null

    override fun onCreate() {
        super.onCreate()
        startAsForeground()
        scope.launch { runServerLoop(ROBOT_PORT, isRobot = true) }
        scope.launch { runServerLoop(POTA_PORT, isRobot = false) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_SEND_BASLA -> sendBasla()
            ACTION_RESET_GAME -> {
                // Servis, uygulama kapatilip yeniden acilsa da yasamaya devam eder;
                // baglantilar korunur, yalnizca oyun durumu sifirlanir.
                val current = GameState.state.value
                GameState.update {
                    UiState(
                        robotConnected = current.robotConnected,
                        potaConnected = current.potaConnected
                    )
                }
                Log.i(TAG, "Oyun sifirlandi (uygulama yeniden acildi)")
            }
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        scope.cancel()
        runCatching { robotServerSocket?.close() }
        runCatching { potaServerSocket?.close() }
    }

    // ---------------------------------------------------------------- server

    /**
     * Verilen portta dinler; tek istemci kabul eder, baglanti koptugunda
     * sessizce yeni baglanti bekler (uyari/yeniden baglanma mantigi YOK,
     * bu bilincli bir tasarim karari).
     */
    private fun runServerLoop(port: Int, isRobot: Boolean) {
        val serverSocket = try {
            ServerSocket(port).also {
                if (isRobot) robotServerSocket = it else potaServerSocket = it
            }
        } catch (e: Exception) {
            Log.e(TAG, "Port $port dinlenemiyor", e)
            return
        }

        while (!serverSocket.isClosed) {
            val client: Socket = try {
                serverSocket.accept()
            } catch (e: Exception) {
                break // servis kapatiliyor
            }

            Log.i(TAG, "Port $port istemci baglandi: ${client.inetAddress}")
            setConnected(isRobot, true)

            try {
                if (isRobot) {
                    robotOutput = client.getOutputStream()
                    readRobotStream(client)
                } else {
                    readPotaStream(client)
                }
            } catch (e: Exception) {
                Log.w(TAG, "Port $port okuma sonlandi: ${e.message}")
            } finally {
                if (isRobot) robotOutput = null
                runCatching { client.close() }
                setConnected(isRobot, false)
                Log.i(TAG, "Port $port istemci ayrildi")
            }
        }
    }

    private fun setConnected(isRobot: Boolean, connected: Boolean) {
        GameState.update {
            if (isRobot) it.copy(robotConnected = connected)
            else it.copy(potaConnected = connected)
        }
    }

    // ----------------------------------------------------------------- robot

    /** Robot mesajlari satir bazlidir: "BAGLANTI_TAMAM", "BITTI" veya "X:35.0;Y:60.0;DURUM:HAREKET". */
    private fun readRobotStream(client: Socket) {
        val reader = BufferedReader(InputStreamReader(client.getInputStream()))
        while (true) {
            val line = reader.readLine() ?: break
            val msg = line.trim()
            if (msg.isEmpty()) continue
            if (msg == "BAGLANTI_TAMAM") continue // baglanti zaten accept ile isaretlendi

            if (msg == "BITTI") {
                // Robot rotayi tamamladi: skor KORUNUR (juri final skoru gormeli),
                // yalnizca konum/durum temizlenir ve BASLAT yeniden kullanilabilir
                // olur; baglanti durumlari korunur (soketler acik kalmaya devam ediyor).
                // Aktif scoreFlash varsa normal suresinde kendisi silinir.
                GameState.update {
                    it.copy(
                        durum = null,
                        robotX = null,
                        robotY = null,
                        robotHeading = null,
                        started = false
                    )
                }
                Log.i(TAG, "Robot rotayi tamamladi, skor korunarak durduruldu")
                continue
            }

            var x: Float? = null
            var y: Float? = null
            var h: Float? = null
            var durum: String? = null
            for (part in msg.split(';')) {
                val kv = part.split(':', limit = 2)
                if (kv.size != 2) continue
                when (kv[0].trim()) {
                    "X" -> x = kv[1].trim().toFloatOrNull()
                    "Y" -> y = kv[1].trim().toFloatOrNull()
                    // H istege bagli: eski firmware gondermez, gelmezse son deger korunur
                    "H" -> h = kv[1].trim().toFloatOrNull()
                    "DURUM" -> durum = kv[1].trim()
                }
            }
            if (durum == "FIRLATIYORUM") {
                // Atis penceresini robot yonetir: FIRLATIYORUM geldigi surece acik,
                // baska bir durum geldiginde kapali. Telefon tarafinda timer yok.
                Log.i(TAG, "Atis penceresi acildi - robot kontrollu")
            }
            if (x != null || y != null || h != null || durum != null) {
                GameState.update {
                    it.copy(
                        robotX = x ?: it.robotX,
                        robotY = y ?: it.robotY,
                        robotHeading = h ?: it.robotHeading,
                        durum = durum ?: it.durum
                    )
                }
            }
        }
    }

    /** BASLA komutunu robot soketine bir kez gonderir. */
    private fun sendBasla() {
        scope.launch {
            val out = robotOutput
            if (out == null) {
                Log.w(TAG, "BASLA gonderilemedi: robot bagli degil")
                return@launch
            }
            try {
                out.write("BASLA\n".toByteArray())
                out.flush()
                // Yeni tur basliyor: onceki turun skoru ancak simdi silinir
                // (BITTI sonrasi juri final skoru gorebilsin diye korunuyordu).
                GameState.update {
                    it.copy(
                        started = true,
                        totalScore = 0,
                        twoPointCount = 0,
                        threePointCount = 0,
                        scoreFlash = null
                    )
                }
                Log.i(TAG, "BASLA gonderildi, skor sifirlandi")
            } catch (e: Exception) {
                Log.e(TAG, "BASLA gonderme hatasi", e)
            }
        }
    }

    // ------------------------------------------------------------------ pota

    /**
     * Pota her 10 ms'de bir "0\n" veya "1\n" satiri yollar; satir sonlari
     * onemsiz oldugundan byte byte okunur, '0'/'1' disindaki her sey elenir.
     */
    private fun readPotaStream(client: Socket) {
        // Arduino guc kesildiginde TCP FIN gonderemez; 500 ms icinde veri
        // gelmezse read() SocketTimeoutException firlatir ve runServerLoop
        // baglantiyi kopmus sayar (Arduino ~10 ms periyotla gonderiyor).
        client.setSoTimeout(500)
        val input = client.getInputStream()
        while (true) {
            val b = input.read()
            if (b == -1) break
            when (b.toInt().toChar()) {
                '0' -> onPotaValue(0)
                '1' -> onPotaValue(1)
                // diger karakterler (CR/LF vb.) yok sayilir
            }
        }
    }

    /**
     * Seviye bazli sayma + sessiz pencere (kenar algilama YOK):
     * Akista '1' gorulur gorulmez sayi verilir, ardindan DEBOUNCE_MS boyunca
     * gelen HER veri ('0' ve '1' dahil) tamamen yok sayilir. Top sensoru ne
     * kadar kesik tutarsa tutsun pencere sayesinde tek sayi sayilir; '0'lar
     * hicbir sekilde islenmez. Sayi yalnizca DURUM == FIRLATIYORUM iken ve
     * robotun X koordinatina gore verilir.
     */
    private fun onPotaValue(value: Int) {
        if (value != 1) return

        // Sessiz pencere: son sayidan sonraki 1.5 sn icinde gelen tum veriler
        // degerlendirme disi. Arduino 10 ms'de bir ornek yolladigindan seken
        // top / sensor titremesi bu pencerede tamamen elenir.
        val now = android.os.SystemClock.elapsedRealtime()
        if (now - lastScoreTime < DEBOUNCE_MS) return

        val snapshot = GameState.state.value
        if (snapshot.durum != "FIRLATIYORUM") {
            // Arduino ~100 Hz gonderdigi icin log saniyede bir ile sinirlanir.
            if (now - lastGateLogTime >= 1000L) {
                lastGateLogTime = now
                Log.e(
                    TAG, "HATA: beklenmeyen top gecisi! " +
                        "DURUM=${snapshot.durum} X=${snapshot.robotX}"
                )
            }
            return
        }

        val x = snapshot.robotX ?: return
        val y = snapshot.robotY ?: return
        if (x in YASAK_X_MIN..YASAK_X_MAX && y in YASAK_Y_MIN..YASAK_Y_MAX) {
            Log.e(TAG, "HATA: yasak bolgeden atis! X=$x Y=$y")
            return
        }
        val points = if (x < IKI_UC_SINIR) 3 else 2 // uzak=3'luk, yakin=2'lik

        lastScoreTime = now
        val flashText = if (points == 2) "2'LİK!" else "3'LÜK!"
        GameState.update {
            it.copy(
                totalScore = it.totalScore + points,
                twoPointCount = it.twoPointCount + if (points == 2) 1 else 0,
                threePointCount = it.threePointCount + if (points == 3) 1 else 0,
                scoreFlash = flashText
            )
        }
        scheduleFlashClear(flashText)
    }

    /** Sayi metnini kisa bir sure sonra temizler; yeni sayi gelirse sure bastan baslar. */
    private fun scheduleFlashClear(flashText: String) {
        flashJob?.cancel()
        flashJob = scope.launch {
            delay(FLASH_DURATION_MS)
            GameState.update {
                if (it.scoreFlash == flashText) it.copy(scoreFlash = null) else it
            }
        }
    }

    // ---------------------------------------------------------- notification

    private fun startAsForeground() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(
                CHANNEL_ID,
                getString(R.string.notification_channel_name),
                NotificationManager.IMPORTANCE_LOW
            )
        )

        val contentIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE
        )

        val notification: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.notification_text))
            .setOngoing(true)
            .setContentIntent(contentIntent)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }
}
