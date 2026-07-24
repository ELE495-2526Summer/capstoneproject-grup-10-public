package com.bitirme.robotkontrol

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.util.AttributeSet
import android.view.View
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.exp
import kotlin.math.hypot

/**
 * Sematik saha gorseli (olcekli DEGIL, referans eskize gore):
 *  - Ust bolge (kirmizi/pembe): pota (panolu cember), mavi taramali YASAK BOLGE
 *    (gercek saha koordinatlarindan cizilir: X 90..120, Y 20..60 dikdortgeni).
 *  - Alt bolge (yesil): sol altta "BAŞLANGIÇ" etiketli sari baslangic kutusu.
 *  - Kesikli cizgi: X=60 2/3'luk siniri (sari).
 * Robot, ustten gorunum paletli obus sprite'i olarak cizilir; ham (X, Y, H)
 * hedefine kare bazli ussel yumusatma ile kayarak/donerek yaklasir
 * (paketler arasi sicramayi gizler, 100 ms ve 300 ms periyotta calisir).
 * Saha koordinat sistemi: origin sag alt kose, +X pota yonu (120 cm),
 * +Y sol duvar yonu (80 cm); ekranda pota ustte oldugu icin
 * screenX = (1 - y/80) * w, screenY = (1 - x/120) * h.
 * Yon 0 = +X (ekranda yukari), saat yonu pozitif; Canvas.rotate() de saat
 * yonu pozitif oldugu icin ekran donusu dogrudan H'ye esittir.
 */
class CourtView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {

    companion object {
        /** Konum yumusatma zaman sabiti (s). */
        private const val TAU_POS = 0.18f
        /** Yon yumusatma zaman sabiti (s). */
        private const val TAU_HEAD = 0.15f
        /** Bu hatalarin altina inilince animasyon karesi istemeyi birak. */
        private const val SETTLE_POS_CM = 0.3f
        private const val SETTLE_HEAD_DEG = 0.5f
        /** H alani yokken yonun turetilmesi icin gereken minimum hareket (cm). */
        private const val DERIVE_MIN_CM = 1.5f
        /** Kare arasi maksimum dt (s) — duraklamalardan sonra buyuk ziplama olmasin. */
        private const val MAX_DT = 0.1f
    }

    /** Robotun saha X koordinati (cm) veya null (henuz veri yok). Ham ag hedefi. */
    var robotX: Float? = null
        set(value) {
            if (field != value) {
                field = value
                onTargetChanged()
            }
        }

    /** Robotun saha Y koordinati (cm) veya null (henuz veri yok). Ham ag hedefi. */
    var robotY: Float? = null
        set(value) {
            if (field != value) {
                field = value
                onTargetChanged()
            }
        }

    /** Robot govde yonu (derece; 0 = pota yonu (+X), saat yonu pozitif) veya null. */
    var robotHeading: Float? = null
        set(value) {
            if (field != value) {
                field = value
                onTargetChanged()
            }
        }

    // Ekranda gosterilen yumusatilmis ara degerler (saha cm / derece)
    private var dispX = 0f
    private var dispY = 0f
    private var dispH = 0f
    private var hasFix = false
    /** Son kare zamani; 0 = anchor sifirlandi, sonraki karede dt = 0 alinir. */
    private var lastFrameNanos = 0L

    // H alani yokken yon, paketler arasi hareket vektorunden turetilir
    private var prevTargetX: Float? = null
    private var prevTargetY: Float? = null
    private var derivedHeading = 0f

    private val zonePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 4f
        color = Color.DKGRAY
    }
    private val hatchPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 6f
        color = Color.parseColor("#1E88E5") // mavi tarama
    }
    private val hatchBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 6f
        color = Color.parseColor("#1E88E5")
    }
    private val labelPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.BLACK
        textAlign = Paint.Align.CENTER
        isFakeBoldText = true
    }

    private val upperZoneColor = Color.parseColor("#E57373") // kirmizi/pembe
    private val lowerZoneColor = Color.parseColor("#81C784") // yesil
    private val yellowBoxColor = Color.parseColor("#FFF176") // sari
    private val hoopColor = Color.parseColor("#FF6F00")

    // Robot sprite'i: paletli obus (ustten gorunum) + koordinat etiketi
    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#3B3B3B")
    }
    private val hullPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#5C6B3C")
    }
    private val barrelPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#42502B")
    }
    private val turretPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#49582E")
    }
    private val spriteOutlinePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f
        color = Color.parseColor("#26301A")
    }
    /** Sprite parcalari icin tek yeniden kullanilan RectF (kare basina tahsis yok). */
    private val spriteRect = RectF()
    private val coordPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textAlign = Paint.Align.CENTER
        isFakeBoldText = true
    }

    // Bolge sinir cizgisi (kesikli): X=60 iki/uc sayilik
    private val ikiUcSinirPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = Color.parseColor("#FFD600")
        strokeWidth = 5f
        pathEffect = android.graphics.DashPathEffect(floatArrayOf(20f, 10f), 0f)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 0 || h <= 0) return

        val upperZone = RectF(0f, 0f, w, h * 0.58f)
        val lowerZone = RectF(0f, h * 0.58f, w, h)

        // Bolgeler
        zonePaint.color = upperZoneColor
        canvas.drawRect(upperZone, zonePaint)
        zonePaint.color = lowerZoneColor
        canvas.drawRect(lowerZone, zonePaint)
        canvas.drawRect(0f, 0f, w, h, strokePaint)
        canvas.drawLine(0f, upperZone.bottom, w, upperZone.bottom, strokePaint)

        // Bolge siniri: 2/3'luk siniri (X=60, sari)
        val ikiUcY = (1f - 60f / 120f) * h
        canvas.drawLine(0f, ikiUcY, w, ikiUcY, ikiUcSinirPaint)

        // Pota: ust ortada pano (dikdortgen) + cember
        val backboardW = w * 0.28f
        val backboardH = h * 0.07f
        val backboardTop = h * 0.03f
        val backboard = RectF(
            (w - backboardW) / 2f, backboardTop,
            (w + backboardW) / 2f, backboardTop + backboardH
        )
        zonePaint.color = Color.WHITE
        canvas.drawRect(backboard, zonePaint)
        canvas.drawRect(backboard, strokePaint)

        val hoopRadius = w * 0.06f
        zonePaint.color = hoopColor
        canvas.drawCircle(w / 2f, backboard.bottom + hoopRadius + 6f, hoopRadius, zonePaint)
        canvas.drawCircle(w / 2f, backboard.bottom + hoopRadius + 6f, hoopRadius, strokePaint)

        // Yasak bolge: X 90..120, Y 20..60 dikdortgeni, saha->ekran donusumuyle
        // (screenX = (1 - y/80) * w, screenY = (1 - x/120) * h):
        // sol = Y=60, sag = Y=20, ust = X=120, alt = X=90.
        drawForbiddenZone(
            canvas,
            RectF(
                (1f - 60f / 80f) * w,   // Y=60 -> 0.25w
                (1f - 120f / 120f) * h, // X=120 -> ust kenar
                (1f - 20f / 80f) * w,   // Y=20 -> 0.75w
                (1f - 90f / 120f) * h   // X=90 -> 0.25h
            )
        )

        // Baslangic kutusu: sol altta sari kutu + "BAŞLANGIÇ" etiketi
        val box = RectF(w * 0.03f, h * 0.88f, w * 0.30f, h * 0.98f)
        zonePaint.color = yellowBoxColor
        canvas.drawRect(box, zonePaint)
        canvas.drawRect(box, strokePaint)
        drawFittedLabel(canvas, "BAŞLANGIÇ", box)

        // Robot sprite'i: ham hedefe ussel yumusatma ile yaklasan ara konumda cizilir
        val rx = robotX
        val ry = robotY
        if (hasFix && rx != null && ry != null) {
            val now = System.nanoTime()
            val dt = if (lastFrameNanos == 0L) 0f
            else ((now - lastFrameNanos) / 1e9f).coerceIn(0f, MAX_DT)
            lastFrameNanos = now

            val targetH = robotHeading ?: derivedHeading
            if (dt > 0f) {
                // alpha = 1 - exp(-dt/tau): kare hizindan bagimsiz ussel yaklasim
                val alphaPos = 1f - exp(-dt / TAU_POS)
                dispX += (rx - dispX) * alphaPos
                dispY += (ry - dispY) * alphaPos
                // Yon farki sarmal (wrap) duyarli alinir: -170 -> 170 kisa yoldan doner
                val alphaHead = 1f - exp(-dt / TAU_HEAD)
                val dh = norm180(targetH - dispH)
                dispH = norm180(dispH + dh * alphaHead)
            }

            // Origin sag alt, +X pota yonu (ekranda yukari), +Y sol duvar (ekranda sola)
            val screenX = (1f - dispY / 80f) * w
            val screenY = (1f - dispX / 120f) * h
            drawHowitzer(canvas, screenX, screenY, dispH, w)

            // Koordinat etiketi (debug icin, DONDURULMEDEN sprite ustune cizilir)
            coordPaint.textSize = w * 0.045f
            canvas.drawText(
                "(${rx.toInt()}, ${ry.toInt()})",
                screenX,
                screenY - w * 0.115f,
                coordPaint
            )

            // Hedefe yeterince yaklasilana kadar animasyon karesi istemeye devam et
            val posErr = hypot(rx - dispX, ry - dispY)
            val headErr = abs(norm180(targetH - dispH))
            if (posErr > SETTLE_POS_CM || headErr > SETTLE_HEAD_DEG) {
                postInvalidateOnAnimation()
            } else {
                lastFrameNanos = 0L // sonraki paket dev bir dt uretmesin
            }
        }
    }

    /** Yeni ham hedef (X/Y/H) geldiginde animasyon durumunu gunceller. */
    private fun onTargetChanged() {
        val tx = robotX
        val ty = robotY
        if (tx == null || ty == null) {
            // BITTI / reset: tum animasyon durumu temizlenir, sprite cizilmez
            hasFix = false
            lastFrameNanos = 0L
            prevTargetX = null
            prevTargetY = null
            derivedHeading = 0f
            invalidate()
            return
        }

        // H alani yoksa yon hareket vektorunden turetilir; +Y sol duvar oldugu
        // icin atan2(-dy, dx) saha cercevesinde saat yonu pozitif aci verir
        val px = prevTargetX
        val py = prevTargetY
        if (px != null && py != null) {
            val dx = tx - px
            val dy = ty - py
            if (hypot(dx, dy) > DERIVE_MIN_CM) {
                derivedHeading = Math.toDegrees(atan2(-dy.toDouble(), dx.toDouble())).toFloat()
            }
        }
        prevTargetX = tx
        prevTargetY = ty

        if (!hasFix) {
            // Ilk konum: ekran disindan kaymamasi icin dogrudan hedefe atla
            dispX = tx
            dispY = ty
            dispH = robotHeading ?: derivedHeading
            hasFix = true
        }
        postInvalidateOnAnimation()
    }

    /** Aciyi [-180, 180) araligina indirger (Kotlin % isareti bolunenden alir). */
    private fun norm180(deg: Float): Float {
        val m = (deg + 180f) % 360f
        return (if (m < 0f) m + 360f else m) - 180f
    }

    /**
     * Ustten gorunum paletli obus sprite'i. Yerel cerceve: ileri = -Y
     * (sprite yukari bakar cizilir), sonra heading kadar saat yonunde donderilir.
     * Tum olculer l = 0.17 * genislik olcegine oranlidir.
     */
    private fun drawHowitzer(canvas: Canvas, cx: Float, cy: Float, headingDeg: Float, viewW: Float) {
        val l = viewW * 0.17f
        canvas.save()
        canvas.translate(cx, cy)
        canvas.rotate(headingDeg)

        // Paletler (sol + sag)
        spriteRect.set(-0.31f * l, -0.33f * l, -0.18f * l, 0.33f * l)
        canvas.drawRoundRect(spriteRect, 0.04f * l, 0.04f * l, trackPaint)
        canvas.drawRoundRect(spriteRect, 0.04f * l, 0.04f * l, spriteOutlinePaint)
        spriteRect.set(0.18f * l, -0.33f * l, 0.31f * l, 0.33f * l)
        canvas.drawRoundRect(spriteRect, 0.04f * l, 0.04f * l, trackPaint)
        canvas.drawRoundRect(spriteRect, 0.04f * l, 0.04f * l, spriteOutlinePaint)

        // Govde
        spriteRect.set(-0.20f * l, -0.30f * l, 0.20f * l, 0.30f * l)
        canvas.drawRoundRect(spriteRect, 0.06f * l, 0.06f * l, hullPaint)
        canvas.drawRoundRect(spriteRect, 0.06f * l, 0.06f * l, spriteOutlinePaint)

        // Namlu: govdenin onunden iyice tasar (obus gorunumu)
        spriteRect.set(-0.035f * l, -0.52f * l, 0.035f * l, 0.04f * l)
        canvas.drawRect(spriteRect, barrelPaint)
        canvas.drawRect(spriteRect, spriteOutlinePaint)

        // Namlu freni
        spriteRect.set(-0.055f * l, -0.52f * l, 0.055f * l, -0.45f * l)
        canvas.drawRect(spriteRect, barrelPaint)
        canvas.drawRect(spriteRect, spriteOutlinePaint)

        // Taret
        canvas.drawCircle(0f, 0.06f * l, 0.13f * l, turretPaint)
        canvas.drawCircle(0f, 0.06f * l, 0.13f * l, spriteOutlinePaint)

        canvas.restore()
    }

    /** Verilen dikdortgeni 45 derecelik mavi cizgilerle tarar ve cerceveler. */
    private fun drawForbiddenZone(canvas: Canvas, rect: RectF) {
        canvas.save()
        canvas.clipRect(rect)
        val spacing = rect.width() / 5f
        // 45 derece: (x, bottom) -> (x + rectHeight, top) dogrulari
        var x = rect.left - rect.height()
        while (x < rect.right) {
            canvas.drawLine(x, rect.bottom, x + rect.height(), rect.top, hatchPaint)
            x += spacing
        }
        canvas.restore()
        canvas.drawRect(rect, hatchBorderPaint)
    }

    /** Etiketi kutunun icine sigacak boyutta ortalayarak cizer. */
    private fun drawFittedLabel(canvas: Canvas, text: String, box: RectF) {
        var size = box.height() * 0.5f
        labelPaint.textSize = size
        val maxWidth = box.width() * 0.92f
        if (labelPaint.measureText(text) > maxWidth) {
            size *= maxWidth / labelPaint.measureText(text)
            labelPaint.textSize = size
        }
        val textY = box.centerY() - (labelPaint.descent() + labelPaint.ascent()) / 2f
        canvas.drawText(text, box.centerX(), textY, labelPaint)
    }
}
