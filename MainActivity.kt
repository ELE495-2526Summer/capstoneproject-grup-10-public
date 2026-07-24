package com.bitirme.robotkontrol

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.bitirme.robotkontrol.databinding.ActivityMainBinding
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding

    private val notificationPermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) {
            // Izin verilmese de servis calisir; sadece bildirim gorunmez.
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        // Edge-to-edge cizimde sol ust gostergeler sistem durum cubugunun
        // (saat/bildirim alani) altinda kaliyordu: sistem cubugu insetleri
        // XML'deki taban padding'in ustune eklenir.
        val baseLeft = binding.root.paddingLeft
        val baseTop = binding.root.paddingTop
        val baseRight = binding.root.paddingRight
        val baseBottom = binding.root.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(binding.root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(baseLeft, baseTop + bars.top, baseRight, baseBottom + bars.bottom)
            insets
        }

        requestNotificationPermissionIfNeeded()
        startForegroundService(Intent(this, SocketService::class.java))

        // Gercek acilista oyunu sifirla (servis onceki oturumdan yasiyor olabilir).
        // Rotasyon gibi yeniden yaratmalarda savedInstanceState != null olur, reset atlanir.
        if (savedInstanceState == null) {
            startService(
                Intent(this, SocketService::class.java)
                    .setAction(SocketService.ACTION_RESET_GAME)
            )
        }

        binding.btnBaslat.setOnClickListener {
            val intent = Intent(this, SocketService::class.java)
                .setAction(SocketService.ACTION_SEND_BASLA)
            startService(intent)
        }

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                GameState.state.collect { render(it) }
            }
        }
    }

    private fun render(state: UiState) {
        // Baglanti gostergeleri
        binding.tvRobotStatus.text = getString(
            R.string.robot_status,
            if (state.robotConnected) "✓" else "✗"
        )
        binding.tvRobotStatus.setTextColor(
            ContextCompat.getColor(
                this,
                if (state.robotConnected) R.color.connected else R.color.disconnected
            )
        )
        binding.tvPotaStatus.text = getString(
            R.string.pota_status,
            if (state.potaConnected) "✓" else "✗"
        )
        binding.tvPotaStatus.setTextColor(
            ContextCompat.getColor(
                this,
                if (state.potaConnected) R.color.connected else R.color.disconnected
            )
        )

        // Skorboard
        binding.tvScore.text = state.totalScore.toString()
        binding.tvScoreBreakdown.text = getString(
            R.string.score_breakdown,
            state.twoPointCount,
            state.threePointCount
        )

        // Durum metni: sayi aninda kisa sure flash metni, yoksa DURUM cevirisi
        binding.tvDurum.text = state.scoreFlash ?: when (state.durum) {
            "HAREKET" ->
                "Hareket ediyorum: (${state.robotX?.toInt() ?: "-"}, ${state.robotY?.toInt() ?: "-"})"
            "NISAN" ->
                "Nişan alıyorum: (${state.robotX?.toInt() ?: "-"}, ${state.robotY?.toInt() ?: "-"})"
            "FIRLATIYORUM" -> getString(R.string.durum_firlatiyorum)
            else -> getString(R.string.durum_bekleniyor)
        }

        // BASLAT butonu: iki cihaz da bagli olmali, bir kez kullanilir
        binding.btnBaslat.isEnabled =
            state.robotConnected && state.potaConnected && !state.started
        binding.btnBaslat.text =
            if (state.started) getString(R.string.baslatildi)
            else getString(R.string.baslat)

        // Saha gorseli: robotun guncel konumu ve yonu
        // (yon once atanir ki X/Y hedefi degistiginde guncel H kullanilsin)
        binding.courtView.robotHeading = state.robotHeading
        binding.courtView.robotX = state.robotX
        binding.courtView.robotY = state.robotY
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
            != PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
}
