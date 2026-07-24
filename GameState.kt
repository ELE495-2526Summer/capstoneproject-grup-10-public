package com.bitirme.robotkontrol

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/**
 * Tek ekranlik uygulamanin tum UI durumu.
 * Servis (arka plan soket thread'leri) yazar, MainActivity okur.
 */
data class UiState(
    val robotConnected: Boolean = false,
    val potaConnected: Boolean = false,
    /** Robot'tan gelen ham DURUM degeri: HAREKET / NISAN / FIRLATIYORUM (null = henuz veri yok). */
    val durum: String? = null,
    /** Robot'tan gelen son X koordinati (cm, origin sag alt kose, null = henuz veri yok). */
    val robotX: Float? = null,
    /** Robot'tan gelen son Y koordinati (cm, origin sag alt kose, null = henuz veri yok). */
    val robotY: Float? = null,
    /** Robot govde yonu (derece; 0 = pota yonu (+X), saat yonu pozitif, null = henuz veri yok). */
    val robotHeading: Float? = null,
    val totalScore: Int = 0,
    val twoPointCount: Int = 0,
    val threePointCount: Int = 0,
    /** Sayi aninda kisa sureligine gosterilen "2'LİK!" / "3'LÜK!" metni. */
    val scoreFlash: String? = null,
    /** BASLA komutu gonderildi mi (buton bir kez kullanilir). */
    val started: Boolean = false
)

object GameState {
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state.asStateFlow()

    fun update(transform: (UiState) -> UiState) = _state.update(transform)
}
