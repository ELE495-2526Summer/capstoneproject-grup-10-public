#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GRUP 10
"""

import lgpio
import smbus2
import time
import signal
import sys
import os
import math
import socket
import subprocess
import threading
import board
import busio
import adafruit_bno055
import VL53L0X

# =================================================================
# 1. AYARLAR
# =================================================================
SOL_RPWM, SOL_LPWM = 23, 22
SAG_RPWM, SAG_LPWM = 17, 27
XSHUT_ON  = 26
XSHUT_YAN = 16

# ---- Flywheel (BTS7960B, iki motor ters polarite paralel) ----
FLY_RPWM, FLY_LPWM = 6, 5   # 5,6 ters yon dondurdugu icin takasli
PWM_FREQ = 1000

# ---- Sensor -> Flywheel ofsetleri (govde cercevesi, cm) ----
OFSET_ON_CM  = 9.0    # flywheel on sensorden bu kadar GERIDE
OFSET_YAN_CM = 9.0   # flywheel yan sensorden bu kadar ICERIDE

# ---- Firlatma fizigi ----
H_FARK_CM   = 3.0     # pota cemberi - top cikis noktasi yukseklik farki
K_SLIP      = 0.08    # 
R_TEKER_M   = 0.0585 / 2.0
MAX_RPM     = 3000.0  # %100 duty varsayimi (11.1V gercek ~2775, kalibre edilmeli)
G_YERCEKIM  = 9.81
MIN_D_PAY_M = 0.02
FIRLAT_SURE = 10.0    # sn

POTA_X = 112.5
POTA_Y = 40.0
SAHA_UZUNLUK  = 120.0
SAHA_GENISLIK =  80.0

# ---- Ilerleme ----
DUZ_DUTY    = 17.5
DUZ_KP      = 1.2
DUZ_CLIP    = 12
GUVENLIK_CM = 10.0

# ---- Kalkis Kick ----
D_KICK = 25
T_KICK = 0.1

# ---- Donus ----
DON_TOLERANS = 1.5
DON_ZAMAN    = 12.0
HIZ_KABA     = 30
HIZ_INCE     = 17.5

# ---- v7.4: TAKILMA KURTARMA (aciya_don) ----
# Normal donus <1 sn (kaba) + ince ayar <5 sn. 3 sn ilerleme yoksa
# motor stall demektir: dur, nefes al, DAHA YUKSEK duty ile ayni
# MUTLAK hedefe tekrar bas. hedef_yaw mutlak oldugu icin "kalan aci"
# hesaplanmaz -- dongu taze yaw okur, kalani kendi bulur.
DON_DENEME_SURE = 3.0     # bir denemenin ilerlemesiz ust siniri (s)
DON_MAX_DENEME  = 4       # 30/17.5 -> 40/23 -> 53/30 -> 60/30
DON_ESKALASYON  = 1.33    # deneme basi duty carpani
DON_KABA_TAVAN  = 40.0
DON_INCE_TAVAN  = 20.0    # ince duty tavani: overshoot butcesi (~1.5 deg)
DON_ARA_DURUS   = 0.2     # denemeler arasi motor kesme (surucu + akim otursun)

# ---- v7.4: TAKILMA KURTARMA (nisan_al) ----
# KRITIK: v7.3'te nisan_al ic dongusunde HIC zaman asimi yoktu.
# TOL_NISAN'a ulasamayan bir takilma sonsuza kadar oturuyordu.
NISAN_DENEME_SURE = 2.0   # ic dongu ust siniri (s)
NISAN_TOPLAM_SURE = 12.0  # nisan_al mutlak ust siniri (s)
NISAN_ESKALASYON  = 1.30  # takilma sonrasi duty carpani (azaltma DEGIL)
NISAN_DUTY_TAVAN  = 40.0

# ---- Iki-fazli nisan esigi ----
NISAN_IKI_FAZ_ESIK = 90.0

# ---- Settle-dogrulamali final nisan (v7.0) ----
TOL_NISAN        = 1.5    # derece, YERLESIK (durmus) hata toleransi
NISAN_DUTY_ILK   = 40.0
NISAN_DUTY_MIN   = 16   # DON_DUTY_MIN kalibrasyonuyla guncelle (min etkili x1.1)
NISAN_DECAY      = 0.90  # v7.7: kademe basi -%10 (eski 0.75 cok agresif,
                          # 2 adimda tabana cakilip etkisiz-duty otmesine giriyordu)
NISAN_MAX_DENEME = 15
SETTLE_SURE      = 0.4    # sn; kayma bitsin + BNO fuzyonu otursun

# ---- ToF okuma disiplini ----
TOF_ARALIK      = 0.06
TOF_MIN_CM      = 3.0
TOF_MAX_CM      = 200.0
# v7.5: tek esik ikiye ayrildi. Eskiden GECERSIZ_LIMIT=30 hem "dur"
# hem "sensoru bastan kur" kararini tetikliyordu; pahali islemi seyrek
# tutmak icin buyuk secilmis, bu yuzden DURMA da 30x0.09 = ~2.7 sn
# gecikiyordu (~13 cm kor yol). Artik ucuz karar erken, pahali karar
# gec veriliyor.
GECERSIZ_DUR    = 3     # ardisik gecersiz -> MOTOR KES (ucuz, geri alinabilir)
GECERSIZ_KURTAR = 25    # ardisik gecersiz -> tof_kurtar() (pahali, sinirsiz)
KOR_TOPLAM_MAX  = 10.0  # bir ilerle() icindeki TOPLAM korluk bekleme butcesi (s)

# ---- Kurtarma ----
KURTARMA_BEKLE  = 1.0   # v7.4: denemeler arasi bekleme (s), limit YOK

# ---- Olcum sureleri ----
KALIBRE_SURE = 2.0
KONUM_SURE   = 2.0
NISAN_BEKLE  = 2.5   # v7.0'dan beri kullanilmiyor (yerini FIRLAT akisi aldi)

# ---- Telefon (v7.1) ----
TELEFON_PORT             = 5000
TELEFON_CONNECT_TIMEOUT  = 3.0    # tek baglanti denemesi ust siniri (s)
TELEFON_GONDERIM_TIMEOUT = 0.05   # tek gonderim ust siniri (s) - best effort
GONDERIM_ARALIK          = 0.1    # periyodik telemetri araligi (s) = 10 Hz
TELEFON_RETRY_SN         = 3.0    # yeniden baglanma deneme araligi (s)
FIRLAT_KUYRUK            = 2.0    # flywheel sonrasi FIRLATIYORUM kuyrugu (s)

# =================================================================
# GLOBAL DURUM
# =================================================================
chip = None
calisiyor = True
YON = 0
SIFIR_YAW = None
X, Y = 0.0, 0.0
FLY_X, FLY_Y = None, None   # v7.0: nisan icin flywheel koordinati
ATIS_MESAFE = None
kurtarma_sayac = 0

YON_AD = {0: "+X", 1: "-Y", 2: "-X", 3: "+Y"}

bno = None
sensor_on = None
sensor_yan = None

# ---- Telefon durumu (v7.1) ----
telefon_sock = None        # aktif soket veya None (bagli degil / koptu)
_son_gonderim = 0.0        # rate-limit icin son gonderim zamani
SON_DURUM = "BEKLIYOR"     # robotun son bildirdigi durum (bekci force
                           # paketinde kullanilir; kopukken de guncellenir)
_telefon_kilit = threading.Lock()


_sinyal_sayac = 0

def durdur(signum=None, frame=None):
    """v7.3: Ilk sinyal normal iptal (finally calisir, sensorler ve
    GPIO temiz kapanir). IKINCI sinyal sert cikis: ana thread bir
    C-extension I2C cagrisinda asili kaldiysa KeyboardInterrupt
    islenemez — kill -9'a mecbur kalmamak icin os._exit. Sert cikista
    finally CALISMAZ; sonraki acilis XSHUT resetiyle toparlar."""
    global calisiyor, _sinyal_sayac
    _sinyal_sayac += 1
    if _sinyal_sayac >= 2:
        os._exit(1)
    calisiyor = False
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, durdur)
signal.signal(signal.SIGINT,  durdur)
signal.signal(signal.SIGTSTP, durdur)


# =================================================================
# 1.5 TELEFON HABERLESMESI (v7.1)
# =================================================================
def dinamik_telefon_ip_bul():
    """Hotspot'ta varsayilan ag gecidi = telefonun kendisi.
    'ip route' ciktisindan gateway IP'si cekilir; IP sabitlemeye
    gerek yok (Android 11+ hotspot alt agini rastgeleleyebiliyor)."""
    try:
        cikti = subprocess.check_output("ip route | grep default",
                                        shell=True).decode()
        return cikti.split()[2]
    except Exception:
        return None


def _telefon_kur(ip):
    """Tek baglanti denemesi. Basarida telefon_sock kurulur,
    basarisizlikta exception firlatir (cagiran karar verir)."""
    global telefon_sock
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(TELEFON_CONNECT_TIMEOUT)
        s.connect((ip, TELEFON_PORT))
        # Nagle kapali: 10 Hz'lik kucuk paketler kumelenip 200ms
        # gecikmesin (Arduino tarafindaki setNoDelay dersinin aynisi).
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(TELEFON_GONDERIM_TIMEOUT)
        s.sendall(b"BAGLANTI_TAMAM\n")
    except Exception:
        try:
            s.close()
        except Exception:
            pass
        raise
    with _telefon_kilit:
        telefon_sock = s


def _telefon_kopart():
    """Kopan soketi kapatir ve isaretler; sonraki gonderimler atlanir,
    bekci thread'i (calisiyorsa) yeniden kurar."""
    global telefon_sock
    with _telefon_kilit:
        s = telefon_sock
        telefon_sock = None
    if s is not None:
        try:
            s.close()
        except Exception:
            pass


def telefon_baglan():
    """Telefona baglanana kadar bloklar (acilis akisi). Uygulamadaki
    'Robot' tiki TCP accept aninda yanar."""
    while calisiyor:
        ip = dinamik_telefon_ip_bul()
        if ip is None:
            print("[TELEFON] Hotspot ag gecidi yok — Wi-Fi bagli mi?"
                  " %g sn sonra tekrar..." % TELEFON_RETRY_SN)
            time.sleep(TELEFON_RETRY_SN)
            continue
        print("[TELEFON] Hedef %s:%d — baglaniliyor..."
              % (ip, TELEFON_PORT))
        try:
            _telefon_kur(ip)
            print("[TELEFON] Baglanti BASARILI (uygulamada Robot tik).")
            return True
        except Exception as e:
            print("[TELEFON] Ulasilamadi (%s) — uygulama acik mi?"
                  " %g sn sonra tekrar..." % (e, TELEFON_RETRY_SN))
            time.sleep(TELEFON_RETRY_SN)
    return False


def telefon_gonder(x, y, durum, force=False):
    """Best-effort konum/durum gonderimi. ASLA uzun bloklamaz
    (50 ms soket timeout); hata durumunda mesaj sessizce duser ve
    baglanti kopuk isaretlenir. force=False ise GONDERIM_ARALIK (10 Hz)
    rate-limit'i uygulanir.

    v7.3: H (aci) alani ve icteki bno_oku() KALDIRILDI. Boylece bu
    fonksiyon HICBIR I2C erisimi yapmaz — bekci thread'inden veya
    firlatma (maks EMI) sirasinda cagrilmasi sensorlere dokunamaz.
    Uygulamaya giden tek bilgi: konum + durum."""
    global _son_gonderim, SON_DURUM
    SON_DURUM = durum
    s = telefon_sock
    if s is None:
        return
    simdi = time.time()
    if not force and (simdi - _son_gonderim) < GONDERIM_ARALIK:
        return
    mesaj = "X:%.1f;Y:%.1f;DURUM:%s\n" % (x, y, durum)
    try:
        s.sendall(mesaj.encode())
        _son_gonderim = simdi
    except Exception:
        _telefon_kopart()
        print("\n[TELEFON] Gonderim hatasi — baglanti koptu"
              " (bekci yeniden deneyecek), robot devam ediyor.")


def telefon_basla_bekle():
    """Uygulamadan BASLA gelene kadar bloklar. Baglanti koparsa yeniden
    baglanip beklemeye DEVAM eder — BASLA alinmadan gorev BASLAMAZ
    (v6.4'teki 'hata olursa dus, gorev yine de baslasin' acigi kapali)."""
    print("[TELEFON] Uygulamadaki BASLAT butonu bekleniyor...")
    while calisiyor:
        if telefon_sock is None:
            if not telefon_baglan():
                return False
        try:
            telefon_sock.settimeout(None)   # bloklu satir okuma
            dosya = telefon_sock.makefile("r")
            while calisiyor:
                satir = dosya.readline()
                if not satir:
                    raise ConnectionError("uygulama baglantiyi kapatti")
                mesaj = satir.strip()
                if mesaj:
                    print("[TELEFON-GELEN] '%s'" % mesaj)
                if mesaj == "BASLA":
                    print("[TELEFON] >>> BASLA ALINDI —"
                          " GOREV BASLIYOR <<<")
                    try:
                        telefon_sock.settimeout(TELEFON_GONDERIM_TIMEOUT)
                    except Exception:
                        _telefon_kopart()   # bekci sonradan kurar
                    return True
        except Exception as e:
            print("[TELEFON] BASLA beklerken kopma (%s) —"
                  " yeniden baglaniliyor..." % e)
            _telefon_kopart()
            time.sleep(1.0)
    return False


def telefon_bitti():
    """Gorev sonunda BITTI gonderir. (Uygulamanin guncel surumunde
    BITTI skoru KORUR; yalnizca konum/durum temizlenir ve BASLAT
    yeniden aktif olur.)"""
    s = telefon_sock
    if s is None:
        return
    try:
        s.sendall(b"BITTI\n")
        print("[TELEFON] BITTI gonderildi.")
    except Exception:
        _telefon_kopart()


def _telefon_bekci():
    """Arka plan (daemon): baglanti koptuysa sessizce yeniden kurar ve
    son durumu force paketle bildirir (FIRLATIYORUM penceresi ortasinda
    kopma dahil — pencere yeniden acilir). Gorev thread'ini bloklamaz."""
    while calisiyor:
        if telefon_sock is None:
            ip = dinamik_telefon_ip_bul()
            if ip is not None:
                try:
                    _telefon_kur(ip)
                    print("\n[TELEFON] Yeniden baglandi.")
                    telefon_gonder(X, Y, SON_DURUM, force=True)
                except Exception:
                    pass
        time.sleep(TELEFON_RETRY_SN)


def bekci_baslat():
    threading.Thread(target=_telefon_bekci, daemon=True,
                     name="telefon-bekci").start()


# =================================================================
# 2. DUSUK SEVIYE FONKSIYONLAR
# =================================================================
def motor_sur(sol_hiz, sag_hiz):
    if chip is None:
        return
    sol_hiz = max(-100, min(100, sol_hiz))
    sag_hiz = max(-100, min(100, sag_hiz))

    if sol_hiz >= 0:
        lgpio.tx_pwm(chip, SOL_RPWM, 1000, sol_hiz)
        lgpio.tx_pwm(chip, SOL_LPWM, 1000, 0)
    else:
        lgpio.tx_pwm(chip, SOL_RPWM, 1000, 0)
        lgpio.tx_pwm(chip, SOL_LPWM, 1000, abs(sol_hiz))

    if sag_hiz >= 0:
        lgpio.tx_pwm(chip, SAG_RPWM, 1000, sag_hiz)
        lgpio.tx_pwm(chip, SAG_LPWM, 1000, 0)
    else:
        lgpio.tx_pwm(chip, SAG_RPWM, 1000, 0)
        lgpio.tx_pwm(chip, SAG_LPWM, 1000, abs(sag_hiz))


def flywheel_sur(duty):
    """Flywheel BTS7960B. 0..100 duty. Iki motor ters polarite paralel
    bagli oldugu icin tek yonde surmek yeterli."""
    if chip is None:
        return
    duty = max(0.0, min(100.0, duty))
    lgpio.tx_pwm(chip, FLY_RPWM, PWM_FREQ, duty)
    lgpio.tx_pwm(chip, FLY_LPWM, PWM_FREQ, 0)


# ---- Firlatma fizigi (v7.2: tablo yok, dogrudan hesap) ----
def rpm_hesapla(D_cm):
    """45 derece atis icin gerekli RPM. D <= dh+pay ise None
    (fiziksel olarak imkansiz atis bekcisi)."""
    D = D_cm / 100.0
    dh = H_FARK_CM / 100.0
    if D <= dh + MIN_D_PAY_M:
        return None
    v0 = math.sqrt(G_YERCEKIM * D * D / (D - dh))
    v_teker = v0 / (1.0 - K_SLIP)
    return v_teker / R_TEKER_M * 60.0 / (2.0 * math.pi)


def rpm_to_duty(rpm):
    duty = rpm / MAX_RPM * 100.0
    if duty > 100.0:
        print("   [UYARI] RPM %.0f kapasiteyi asiyor, %%100'e kirpildi." % rpm)
        duty = 100.0
    return duty


def firlat(rpm, sure=FIRLAT_SURE):
    """Flywheel'i hedef RPM karsiligi duty ile 'sure' saniye calistirir.

    v7.1 FIRLATIYORUM PENCERESI: servo YOK, top ELLE birakiliyor.
    Pencere bu yuzden tek bir besleme ani degil: TUM flywheel suresi +
    FIRLAT_KUYRUK (top, flywheel durduktan hemen sonra da cemberden
    geciyor olabilir). Uygulama pota IR yukselen kenarini yalnizca
    DURUM == FIRLATIYORUM iken sayar; acilis paketi force=True ile
    garanti edilir (skorun dogru X'ten sayilmasi icin sart)."""
    duty = rpm_to_duty(rpm)
    print("   [FIRLAT] hedef %.0f RPM -> duty %%%.1f | sure %.0f sn"
          % (rpm, duty, sure))

    telefon_gonder(X, Y, "FIRLATIYORUM", force=True)   # pencere ACILDI
    flywheel_sur(duty)
    t0 = time.time()
    try:
        while calisiyor and (time.time() - t0) < sure:
            telefon_gonder(X, Y, "FIRLATIYORUM")       # rate-limit'li
            time.sleep(0.05)
    finally:
        flywheel_sur(0)
    print("   [FIRLAT] Flywheel durduruldu, pencere kuyrugu %.1f sn..."
          % FIRLAT_KUYRUK)

    t0 = time.time()
    while calisiyor and (time.time() - t0) < FIRLAT_KUYRUK:
        telefon_gonder(X, Y, "FIRLATIYORUM")
        time.sleep(0.05)

    telefon_gonder(X, Y, "NISAN", force=True)          # pencere KAPANDI
    print("   [FIRLAT] Atis penceresi kapandi.")


def bno_oku():
    try:
        yaw = bno.euler[0]
        if yaw is not None:
            return yaw
    except Exception:
        pass
    return None


def yaw_farki(hedef, mevcut):
    """[-180,180] araliginda en kisa yol farki. fark>0 -> CW gerekli."""
    return (hedef - mevcut + 180) % 360 - 180


def tof_cm(sensor):
    if sensor is None:
        return None
    try:
        mm = sensor.get_distance()
    except Exception:
        return None
    cm = mm / 10.0
    if TOF_MIN_CM < cm < TOF_MAX_CM:
        return cm
    return None


def tof_gecerli_bekle(sensor, timeout=3.0):
    t_son = time.time() + timeout
    while time.time() < t_son and calisiyor:
        r = tof_cm(sensor)
        if r is not None:
            return r
        time.sleep(TOF_ARALIK)
    return None


# =================================================================
# 3. ToF KURTARMA SISTEMI (degismedi)
# =================================================================
def _adres_degistir(eski, yeni):
    with smbus2.SMBus(1) as bus:
        bus.write_byte_data(eski, 0x8A, yeni)
    time.sleep(0.05)


def tof_probe():
    durum = {}
    try:
        with smbus2.SMBus(1) as bus:
            for adr in (0x29, 0x30):
                try:
                    bus.read_byte(adr)
                    durum[adr] = "VAR"
                except Exception:
                    durum[adr] = "KAYIP"
    except Exception as e:
        print("   [PROBE] I2C acilamadi: %s" % e)
        return
    print("   [PROBE] 0x29(yan fabrika): %s | 0x30(on atanmis): %s"
          % (durum.get(0x29, "?"), durum.get(0x30, "?")))
    if durum.get(0x30) == "KAYIP" and durum.get(0x29) == "VAR":
        print("   [PROBE] TESHIS: on sensor resetlenip 0x29'a donmus"
              " (adres kaybi dogrulandi).")


def _adres_var(adr):
    """Verilen I2C adresinde cihaz ACK'liyor mu?"""
    try:
        with smbus2.SMBus(1) as bus:
            bus.read_byte(adr)
        return True
    except Exception:
        return False


def _tof_baslat_sirali():
    """v7.5: Adres varsayimi YOK — olcup karar verir.

    Saha kaniti (25.07 log): XSHUT_ON hatti sensore ulasmadiginda
    GPIO26 LOW'ken bile on sensor 0x30'da cevap veriyor; eski kod
    kosulsuz 0x29'a yazip Errno 121 ile dususe geciyordu.
    Yeni mantik:
      - 0x29'da cihaz VARSA: fabrika adresinde, normal yol -> 0x30'a tasi
      - 0x29 YOK ama 0x30'da VARSA: onceki calismadan yapisik (XSHUT
        resetleyememis) -> adres tasima ATLANIR, dogrudan 0x30'da
        yeniden acilir. Guc cevrimi yapilamadigi icin sensorun ic
        durumu derin takiliysa bu yetmeyebilir — ama I2C ACK'liyorsa
        ranging'i yeniden baslatmak pratikte toparliyor.
      - Ikisi de YOKSA: on sensor gercekten kayip -> hata (kablo/guc).
    Yan sensor degismedi: XSHUT_YAN calisiyor, 0x29 normal yol."""
    lgpio.gpio_write(chip, XSHUT_ON, 1)
    time.sleep(0.15)

    if _adres_var(0x29):
        _adres_degistir(0x29, 0x30)
    elif _adres_var(0x30):
        print("   [TOF-ON] 0x30'da yapisik bulundu (XSHUT reset"
              " ETKISIZ — hatti kontrol et); dogrudan yeniden aciliyor.")
    else:
        raise RuntimeError("ON sensor ne 0x29 ne 0x30'da —"
                           " guc/kablo kontrol et.")
    s_on = VL53L0X.VL53L0X(i2c_bus=1, i2c_address=0x30)
    s_on.open()
    s_on.start_ranging(VL53L0X.Vl53l0xAccuracyMode.LONG_RANGE)

    lgpio.gpio_write(chip, XSHUT_YAN, 1)
    time.sleep(0.15)
    if not _adres_var(0x29):
        # Yan sensor XSHUT sonrasi ayaga kalkmadi — kisa bir sans daha
        time.sleep(0.3)
    s_yan = VL53L0X.VL53L0X(i2c_bus=1, i2c_address=0x29)
    s_yan.open()
    s_yan.start_ranging(VL53L0X.Vl53l0xAccuracyMode.LONG_RANGE)

    return s_on, s_yan


def _tof_kurtar_tek():
    """Tek kurtarma denemesi: kapat -> XSHUT reset -> sirali baslat ->
    dogrula. Basarida True."""
    global sensor_on, sensor_yan

    for s in (sensor_on, sensor_yan):
        try:
            if s: s.stop_ranging()
        except Exception:
            pass
        try:
            if s: s.close()
        except Exception:
            pass
    sensor_on, sensor_yan = None, None

    lgpio.gpio_write(chip, XSHUT_ON,  0)
    lgpio.gpio_write(chip, XSHUT_YAN, 0)
    time.sleep(0.15)

    try:
        sensor_on, sensor_yan = _tof_baslat_sirali()
    except Exception as e:
        print("   [KURTARMA] Deneme basarisiz: %s" % e)
        return False

    r_on  = tof_gecerli_bekle(sensor_on,  timeout=2.0)
    r_yan = tof_gecerli_bekle(sensor_yan, timeout=2.0)
    if r_on is None or r_yan is None:
        print("   [KURTARMA] Dogrulama basarisiz (on=%s yan=%s)."
              % (r_on, r_yan))
        return False

    print("   [KURTARMA] BASARILI. on=%.1f cm, yan=%.1f cm" % (r_on, r_yan))
    return True


def tof_kurtar():
    """v7.4: SINIRSIZ kurtarma. Demo mantigi: sensorsuz robot zaten
    hicbir sey yapamaz, pes etmenin kazandiracagi bir sey yok — sensor
    geri gelene kadar dene. Denemeler arasi KURTARMA_BEKLE nefes payi
    (rail'in oturmasi + terminale mudahale sansi). Ctrl+C (calisiyor
    False) dongusunden her an cikarir. kurtarma_sayac artik yalnizca
    log/istatistik."""
    global kurtarma_sayac

    while calisiyor:
        kurtarma_sayac += 1
        print("   [KURTARMA %d] ToF'lar yeniden baslatiliyor..."
              % kurtarma_sayac)
        tof_probe()
        if _tof_kurtar_tek():
            return True
        time.sleep(KURTARMA_BEKLE)
    return False


# =================================================================
# 4. DONUS
# =================================================================
def aciya_don(hedef_yaw, zaman_asimi=DON_ZAMAN, etiket="DON"):
    """v7.4: TAKILMA KURTARMA eklendi.

    Bir deneme DON_DENEME_SURE boyunca hedefe ulasamazsa motor stall
    kabul edilir: motorlar kesilir, DON_ARA_DURUS beklenir ve AYNI
    MUTLAK hedefe daha yuksek duty ile yeniden basilir. hedef_yaw
    mutlak oldugu icin "kalan aci" hesabi YAPILMAZ -- dongu her tur
    taze yaw okur, yaw_farki() kalani zaten verir. 53 dereceden
    30'da donduysa yeni deneme dogal olarak 23 dereceyi doner.

    Tolerans icinde kalinan tur takilma SAYILMAZ (t_deneme sifirlanir);
    aksi halde settle-dogrulama sirasindaki salinim bosuna eskalasyon
    tetiklerdi. Mutlak ust sinir yine zaman_asimi.

    v7.3 notu korunuyor: dongu ici telemetri yok."""
    t_genel = time.time()
    son_yaw = None

    for deneme in range(1, DON_MAX_DENEME + 1):
        kat    = DON_ESKALASYON ** (deneme - 1)
        h_kaba = min(DON_KABA_TAVAN, HIZ_KABA * kat)
        h_ince = min(DON_INCE_TAVAN, HIZ_INCE * kat)

        if deneme > 1:
            motor_sur(0, 0)
            time.sleep(DON_ARA_DURUS)
            print("   [%s] !!! TAKILDI -> deneme %d/%d | duty %.0f/%.0f"
                  " | yaw=%s hedef=%.1f"
                  % (etiket, deneme, DON_MAX_DENEME, h_kaba, h_ince,
                     "?" if son_yaw is None else "%.1f" % son_yaw,
                     hedef_yaw))

        t_deneme = time.time()

        while calisiyor:
            if time.time() - t_genel > zaman_asimi:
                motor_sur(0, 0)
                print("   [%s] ZAMAN ASIMI (%.0fs)! Hedef %.1f birakildi."
                      % (etiket, zaman_asimi, hedef_yaw))
                return False

            if time.time() - t_deneme > DON_DENEME_SURE:
                break   # -> eskalasyon

            mevcut_yaw = bno_oku()
            if mevcut_yaw is None:
                continue
            son_yaw = mevcut_yaw

            fark = yaw_farki(hedef_yaw, mevcut_yaw)

            if abs(fark) <= DON_TOLERANS:
                motor_sur(0, 0)
                time.sleep(0.15)
                m2 = bno_oku()
                if m2 is not None:
                    son_yaw = m2
                    f2 = yaw_farki(hedef_yaw, m2)
                    if abs(f2) <= DON_TOLERANS:
                        print("   [%s] Kilitlendi: %.1f (hata %.1f)"
                              % (etiket, m2, f2))
                        return True
                # Tolerans icindeyiz = takilma yok, sadece dogrulama
                # salinimi. Deneme saatini sifirla ki bosuna eskale etme.
                t_deneme = time.time()
                continue

            hiz = h_kaba if abs(fark) > 20 else h_ince
            if fark > 0:
                motor_sur(hiz, -hiz)    # CW
            else:
                motor_sur(-hiz, hiz)    # CCW
            time.sleep(0.01)

        if not calisiyor:
            break

    motor_sur(0, 0)
    print("   [%s] %d denemede donulemedi (hedef %.1f, son yaw %s)."
          % (etiket, DON_MAX_DENEME, hedef_yaw,
             "?" if son_yaw is None else "%.1f" % son_yaw))
    return False


def nisan_al(hedef_yaw, etiket="NISAN-FINAL"):
    """v7.0: Settle-dogrulamali iteratif nisan (SADECE final adimda).
    don -> dur -> settle -> yerlesik hatayi olc -> gerekirse kuculen
    duty ile tekrar. Karar HEP durmus robottan alinir.
    v7.3: dongu ici telemetri kaldirildi — yaw okumasi ile motor
    komutu arasinda soket kaynakli gecikme kalmadi."""
    duty = NISAN_DUTY_ILK
    fark = None
    t_genel = time.time()

    for deneme in range(1, NISAN_MAX_DENEME + 1):
        takildi = False
        t_deneme = time.time()

        while calisiyor:
            # v7.4 KRITIK: v7.3'te bu dongude HIC zaman asimi yoktu.
            # TOL_NISAN'a ulasamayan bir stall sonsuza kadar tiz sesle
            # oturuyordu. Artik iki katmanli sinir var.
            if time.time() - t_genel > NISAN_TOPLAM_SURE:
                motor_sur(0, 0)
                print("   [%s] TOPLAM ZAMAN ASIMI (%.0fs), son hata %s."
                      % (etiket, NISAN_TOPLAM_SURE,
                         "?" if fark is None else "%+.1f" % fark))
                return False
            if time.time() - t_deneme > NISAN_DENEME_SURE:
                takildi = True
                break

            yaw = bno_oku()
            if yaw is None:
                continue
            fark = yaw_farki(hedef_yaw, yaw)
            if abs(fark) <= TOL_NISAN:
                break
            h = duty if abs(fark) > 20.0 else max(NISAN_DUTY_MIN, duty * 0.7)
            if fark > 0:
                motor_sur(h, -h)    # CW
            else:
                motor_sur(-h, h)    # CCW
            time.sleep(0.01)
        motor_sur(0, 0)
        if not calisiyor:
            return False

        if takildi:
            # Takilma: duty AZALTILMAZ, ARTIRILIR. Azaltma mantigi
            # yalnizca "hedefe vardim ama yerlesik hata var" durumu icin.
            eski = duty
            duty = min(NISAN_DUTY_TAVAN, duty * NISAN_ESKALASYON)
            print("   [%s] !!! TAKILDI (%.1fs ilerleme yok) -> duty"
                  " %%%.0f -> %%%.0f" % (etiket, NISAN_DENEME_SURE,
                                         eski, duty))
            time.sleep(DON_ARA_DURUS)
            continue

        time.sleep(SETTLE_SURE)
        yaw = None
        t0 = time.time()
        while yaw is None and (time.time() - t0) < 1.0:
            yaw = bno_oku()
        if yaw is None:
            print("   [%s] IMU okunamadi, iptal." % etiket)
            return False
        fark = yaw_farki(hedef_yaw, yaw)
        print("   [%s] Deneme %d: yerlesik hata %+.1f (duty %%%.0f)"
              % (etiket, deneme, fark, duty))

        if abs(fark) <= TOL_NISAN:
            print("   [%s] Kilitlendi: %.1f (hata %+.1f)"
                  % (etiket, yaw, fark))
            return True

        duty = max(NISAN_DUTY_MIN, duty * NISAN_DECAY)

    print("   [%s] %d denemede kilitlenemedi, son hata %+.1f."
          % (etiket, NISAN_MAX_DENEME, fark))
    return False


def grid_yaw(yon):
    return (SIFIR_YAW + yon * 90.0) % 360.0


def rotaya_otur(etiket="ROTAYA-OTUR"):
    if SIFIR_YAW is None:
        return
    aciya_don(grid_yaw(YON), etiket=etiket)


def en_yakin_grid_yon(hedef_yaw):
    """4 grid adayindan (YON=0..3) hedef_yaw'a en yakinini bulur.
    Esitlik (tam 45 fark) durumunda SAAT YONU (CW) tercih edilir."""
    en_iyi_yon = 0
    en_iyi_fark_mutlak = None
    en_iyi_fark_isaretli = None

    for yon_aday in range(4):
        g = grid_yaw(yon_aday)
        fark = yaw_farki(g, hedef_yaw)     # grid - hedef, [-180,180]
        fark_mutlak = abs(fark)

        if en_iyi_fark_mutlak is None or fark_mutlak < en_iyi_fark_mutlak - 1e-6:
            en_iyi_yon = yon_aday
            en_iyi_fark_mutlak = fark_mutlak
            en_iyi_fark_isaretli = fark
        elif abs(fark_mutlak - en_iyi_fark_mutlak) <= 1e-6:
            # Esitlik: CW tarafi (pozitif fark) tercih edilir
            if fark > en_iyi_fark_isaretli:
                en_iyi_yon = yon_aday
                en_iyi_fark_mutlak = fark_mutlak
                en_iyi_fark_isaretli = fark

    return en_iyi_yon


# =================================================================
# 5. KONUM OLCUMU (degismedi)
# =================================================================
def _konum_olc_ham(sure, etiket):
    on_buf, yan_buf = [], []
    bitis = time.time() + sure
    while time.time() < bitis and calisiyor:
        r_on  = tof_cm(sensor_on)
        r_yan = tof_cm(sensor_yan)
        if r_on  is not None: on_buf.append(r_on)
        if r_yan is not None: yan_buf.append(r_yan)
        time.sleep(TOF_ARALIK)

    if not on_buf or not yan_buf:
        print("   [%s] Gecerli okuma yok (ON:%d YAN:%d)"
              % (etiket, len(on_buf), len(yan_buf)))
        return None
    return (sum(on_buf) / len(on_buf), sum(yan_buf) / len(yan_buf),
            len(on_buf), len(yan_buf))


def konum_olc(sure=KONUM_SURE, etiket="KONUM"):
    global X, Y, FLY_X, FLY_Y

    sonuc = _konum_olc_ham(sure, etiket)
    if sonuc is None:
        if tof_kurtar():
            sonuc = _konum_olc_ham(sure, etiket + "-TEKRAR")
    if sonuc is None:
        return None

    d_on, d_sag, n_on, n_yan = sonuc

    if   YON == 0: x, y = SAHA_UZUNLUK - d_on,  d_sag
    elif YON == 1: x, y = d_sag,                d_on
    elif YON == 2: x, y = d_on,                 SAHA_GENISLIK - d_sag
    else:          x, y = SAHA_UZUNLUK - d_sag, SAHA_GENISLIK - d_on

    # v7.0: Flywheel koordinati. Ofsetler GOVDE cercevesinde sabit
    # oldugu icin ham mesafelere eklenip AYNI YON tablosundan gecirilir.
    df_on  = d_on  + OFSET_ON_CM
    df_sag = d_sag + OFSET_YAN_CM
    if   YON == 0: fx, fy = SAHA_UZUNLUK - df_on,  df_sag
    elif YON == 1: fx, fy = df_sag,                df_on
    elif YON == 2: fx, fy = df_on,                 SAHA_GENISLIK - df_sag
    else:          fx, fy = SAHA_UZUNLUK - df_sag, SAHA_GENISLIK - df_on

    X, Y = x, y
    FLY_X, FLY_Y = fx, fy
    print("   [%s] d_on=%.1f d_sag=%.1f (n=%d/%d) | YON=%s -> X=%.1f Y=%.1f"
          % (etiket, d_on, d_sag, n_on, n_yan, YON_AD[YON], X, Y))
    print("   [%s] FLYWHEEL -> X=%.1f Y=%.1f (ofset on+%.0f yan+%.0f)"
          % (etiket, FLY_X, FLY_Y, OFSET_ON_CM, OFSET_YAN_CM))
    return (x, y)


def _dx_dy_hedefyaw_hesapla():
    """v7.0: FLYWHEEL konumundan (FLY_X, FLY_Y) dx, dy, theta_mat,
    hedef_yaw hesaplar. dx<=0 durumunda None doner (bekci - KALDIRMA)."""
    if FLY_X is None or FLY_Y is None:
        return None
    dx = POTA_X - FLY_X
    dy = POTA_Y - FLY_Y
    if dx <= 0:
        return None
    theta_mat = math.degrees(math.atan2(dy, dx))
    hedef_yaw = (SIFIR_YAW - theta_mat) % 360.0
    return (dx, dy, theta_mat, hedef_yaw)


# =================================================================
# 6. KULLANICI KOMUTLARI (API)
# =================================================================
def _tahmini_konum(gidilen_cm):
    """ilerle() sirasinda EKRAN AMACLI konum tahmini: baslangic (X,Y)
    + YON eksenine yansitilmis kat edilen mesafe. Global X,Y'ye
    YAZMAZ — sadece gosterim; her nisandaki konum_olc gercegi gonderir
    ve tahmin hatasini sifirlar (kabul edilen v6.4 tasarimi)."""
    if   YON == 0: return X + gidilen_cm, Y
    elif YON == 1: return X, Y - gidilen_cm
    elif YON == 2: return X - gidilen_cm, Y
    else:          return X, Y + gidilen_cm


def ilerle(hedef_cm):
    print("\n-> ILERLE: %g cm" % hedef_cm)

    bas = tof_gecerli_bekle(sensor_on)
    if bas is None:
        if tof_kurtar():
            bas = tof_gecerli_bekle(sensor_on)
        if bas is None:
            print("   [IPTAL] Baslangic okunamadi (kurtarma sonrasi da).")
            return None

    hedef_duvar = bas - hedef_cm
    if hedef_duvar < GUVENLIK_CM:
        print("   [UYARI] Hedef %.1f < guvenlik %.1f -> kirpildi."
              % (hedef_duvar, GUVENLIK_CM))
        hedef_duvar = GUVENLIK_CM
        if bas - hedef_duvar < 1.0:
            print("   [IPTAL] Zaten duvara cok yakin (%.1f cm)." % bas)
            return None

    hedef_grid = grid_yaw(YON)
    zaman_asimi = time.time() + max(hedef_cm / 5.0 * 3.0, 5.0)
    print("   >> bas=%.1f -> hedef=%.1f cm | grid=%.1f | timeout=%.0fs"
          % (bas, hedef_duvar, hedef_grid, zaman_asimi - time.time()))

    # v7.1: hareket basliyor (mevcut son bilinen konumla)
    telefon_gonder(X, Y, "HAREKET", force=True)

    print("   [KICK] D=%.0f%% | %.2fs (sensor okunmuyor, kor ilerleme)"
          % (D_KICK, T_KICK))
    motor_sur(D_KICK, D_KICK)
    time.sleep(T_KICK)

    gecersiz = 0
    son_gecerli = bas
    cikis = "?"
    duruyor    = False   # v7.5: korluk nedeniyle duraklatildi mi
    kor_basla  = None    # v7.5: mevcut korluk baslangic damgasi
    kor_toplam = 0.0     # v7.5: bu ilerle() icinde birikmis korluk suresi

    motor_sur(DUZ_DUTY, DUZ_DUTY)
    try:
        while calisiyor:
            if time.time() > zaman_asimi:
                cikis = "ZAMAN ASIMI"
                break

            r = tof_cm(sensor_on)

            # ================= KOR =================
            if r is None:
                gecersiz += 1

                # (a) UCUZ KARAR: hemen dur. Maliyeti yok, geri alinabilir.
                #     Duvara korlemesine girmeyi engelleyen asil kalkan.
                if gecersiz >= GECERSIZ_DUR and not duruyor:
                    motor_sur(0, 0)
                    duruyor   = True
                    kor_basla = time.time()
                    print("\n   [KOR] %d ardisik gecersiz -> DURDU"
                          " (son duvar %.1f cm), goru bekleniyor..."
                          % (gecersiz, son_gecerli))

                # Korlukte gecen sure hareket butcesini yemesin; robot
                # zaten duruyor. Ama sinirsiz da beklemesin.
                if duruyor and kor_basla is not None:
                    if kor_toplam + (time.time() - kor_basla) > KOR_TOPLAM_MAX:
                        cikis = "KORLUK BUTCESI DOLDU (%.0fs)" % KOR_TOPLAM_MAX
                        break

                # (b) PAHALI KARAR: sensor gercekten gitmis, bastan kur.
                if gecersiz >= GECERSIZ_KURTAR:
                    motor_sur(0, 0)
                    duruyor = True
                    if kor_basla is None:
                        kor_basla = time.time()
                    print("   [SENSOR KAYBI] %d ardisik gecersiz ->"
                          " kurtarma deneniyor..." % gecersiz)
                    if tof_kurtar():
                        gecersiz = 0
                        continue      # duruyor=True; asagida kick ile kalkar
                    cikis = "SENSOR KAYBI (kurtarma basarisiz)"
                    break

                time.sleep(TOF_ARALIK)
                continue

            # ================= GORU VAR =================
            gecersiz = 0
            son_gecerli = r
            gidilen = bas - r
            print("   [CANLI] duvar=%.1f | gidilen %.1f/%.1f   "
                  % (r, gidilen, hedef_cm), end="\r")

            if r <= hedef_duvar:
                cikis = "HEDEF"
                break

            # v7.5: KORLUKTEN CIKIS. Duragan robotu DUZ_DUTY tek basina
            # kaldirmayabilir (donusteki stall ile ayni statik surtunme
            # fizigi), o yuzden kalkista tekrar kick. Beklenen sure
            # zaman_asimi'na geri eklenir — robot o sure hic yol almadi.
            if duruyor:
                bekleme = 0.0 if kor_basla is None else (time.time() - kor_basla)
                kor_toplam += bekleme
                zaman_asimi += bekleme
                print("\n   [KOR-BITTI] goru geldi (duvar %.1f cm),"
                      " %.1f sn beklendi -> kick ile devam." % (r, bekleme))
                motor_sur(D_KICK, D_KICK)
                time.sleep(T_KICK)
                duruyor   = False
                kor_basla = None

            yaw = bno_oku()
            if yaw is not None:
                e = yaw_farki(hedef_grid, yaw)
                u = max(-DUZ_CLIP, min(DUZ_CLIP, DUZ_KP * e))
            else:
                u = 0
            motor_sur(DUZ_DUTY + u, DUZ_DUTY - u)

            # v7.1: tahmini konum (10 Hz rate-limit'li) — kontrol
            # komutundan SONRA gonderilir, gecikme kontrole yansimasin
            tx, ty = _tahmini_konum(gidilen)
            telefon_gonder(tx, ty, "HAREKET")

            time.sleep(TOF_ARALIK)
    finally:
        motor_sur(0, 0)

    gercek = bas - son_gecerli
    # v7.1: hareket bitti — son tahmini konum force ile
    tx, ty = _tahmini_konum(gercek)
    telefon_gonder(tx, ty, "HAREKET", force=True)

    print("\n   [Bitti: %s] son=%.1f cm | gercek=%.1f/%.1f cm"
          % (cikis, son_gecerli, gercek, hedef_cm))
    return gercek


def don(yon_adim=1):
    """v7.6: Yonlu donus.
      don(1)  -> 90 derece SAAT YONU (CW),  YON indeksi +1 (0->1->2->3->0)
      don(-1) -> 90 derece SAAT YONU TERSI (CCW), YON indeksi -1 (0->3)
    (YON + adim) % 4 negatif adimda da dogru sarar (Python mod).
    Fiziksel donus yonu ayrica komutlanmaz: aciya_don mutlak hedefe
    yaw_farki'nin [-180,180] normalizasyonuyla EN KISA yoldan gider —
    -90 hedef farki dogal olarak CCW donus uretir."""
    global YON
    if yon_adim not in (1, -1):
        raise ValueError("don(): yon_adim 1 (CW) veya -1 (CCW) olmali,"
                         " %r verildi" % (yon_adim,))
    YON = (YON + yon_adim) % 4
    hedef = grid_yaw(YON)
    print("\n-> DONUS: 90 %s -> YON=%s (mutlak %.1f)"
          % ("CW" if yon_adim == 1 else "CCW", YON_AD[YON], hedef))
    aciya_don(hedef, etiket="DON-GRID")
    print("   [Tamamlandi] YON=%s" % YON_AD[YON])


def _nisan_geri_don(yon_giris):
    """v7.1 SECENEK B: nisan oncesi yonelime TEK donusle mutlak geri
    donus. YON restore edilir — iki-fazli dalin kalici YON degisikligi
    geri alinir. Boylece nisanal() hangi dali calistirirsa calistirsin
    (89/91 sinir belirsizligi dahil) rota HEP ayni yonelimden devam
    eder. Mutlak yaw hedefli kontrolcude son yonelim hatasi yalnizca
    SON donusun toleransi oldugundan, -θ/-90 iki adimli donus ayni
    dogrulugu 2x surede verirdi; bu yuzden tek donus."""
    global YON
    if YON != yon_giris:
        print("   [GERI-DONUS] YON restore: %s -> %s"
              % (YON_AD[YON], YON_AD[yon_giris]))
    YON = yon_giris
    rotaya_otur(etiket="NISAN-SONRASI GERI DONUS")


def nisanal():
    """v6.3 iki-fazli nisan + v7.0 flywheel + v7.1 telefon & Secenek B.

    Iki-fazli mantik AYNEN: |Δθ| > 90 ise once en yakin grid'e don,
    konumu YENIDEN olc, final hedefi taze konumdan hesapla, kilitlen.
    ATIS_MESAFE yalnizca final olcumden.

    v7.2: atis RPM'i dogrudan mesafe_final'den (rpm_hesapla) — hucre
    tablosu ve kuantalama hatasi yok.

    v7.1 GERI DONUS (Senaryo 1'in YERINE, Secenek B): giriste YON_giris
    kaydedilir; atis (veya iptal) sonrasi YON = YON_giris restore edilip
    grid_yaw(YON_giris)'e TEK donus yapilir. Ara grid donusu YAPILMIS
    tum cikis yollari (iptaller dahil) restore eder — rota, nisanal
    sonrasi her zaman giristeki yonelimden devam eder."""
    global ATIS_MESAFE, YON

    print("\n=== NISAN AL ===")

    telefon_gonder(X, Y, "NISAN", force=True)

    rotaya_otur(etiket="NISAN-ONCESI")
    time.sleep(0.3)

    YON_giris = YON   # v7.1: Secenek B referansi

    if konum_olc(etiket="NISAN-KONUM") is None:
        print("   [NISAN IPTAL] Konum olculemedi.\n")
        return

    telefon_gonder(X, Y, "NISAN", force=True)

    sonuc0 = _dx_dy_hedefyaw_hesapla()
    if sonuc0 is None:
        print("   !!! [NISAN IPTAL] dx<=0 — konum/sensor hatali.\n")
        return
    dx0, dy0, theta0, hedef_yaw0 = sonuc0

    mevcut_yaw = bno_oku()
    if mevcut_yaw is None:
        print("   [NISAN IPTAL] BNO okunamadi.\n")
        return

    delta0 = yaw_farki(hedef_yaw0, mevcut_yaw)
    print("   Konum (%.1f, %.1f) -> Pota (%.1f, %.1f)"
          % (X, Y, POTA_X, POTA_Y))
    print("   dx=%.1f dy=%.1f | theta=%.1f -> hedef_yaw=%.1f | Δθ=%.1f"
          % (dx0, dy0, theta0, hedef_yaw0, delta0))

    if abs(delta0) > NISAN_IKI_FAZ_ESIK:
        # --- IKI FAZLI SUREC ---
        yeni_yon = en_yakin_grid_yon(hedef_yaw0)
        ara_grid = grid_yaw(yeni_yon)
        print("   [IKI-FAZLI] |Δθ|=%.1f > %.0f -> once en yakin grid'e"
              " don: YON %s -> %s (grid=%.1f)"
              % (abs(delta0), NISAN_IKI_FAZ_ESIK, YON_AD[YON],
                 YON_AD[yeni_yon], ara_grid))

        aciya_don(ara_grid, etiket="NISAN-ARA-GRID")
        YON = yeni_yon    # v7.1: GECICI — cikista YON_giris'e restore

        if konum_olc(etiket="NISAN-KONUM-2 (ara sonrasi)") is None:
            print("   [NISAN IPTAL] Ara donus sonrasi konum olculemedi.\n")
            _nisan_geri_don(YON_giris)
            return

        telefon_gonder(X, Y, "NISAN", force=True)

        sonuc1 = _dx_dy_hedefyaw_hesapla()
        if sonuc1 is None:
            print("   !!! [NISAN IPTAL] Ara donus sonrasi dx<=0.\n")
            _nisan_geri_don(YON_giris)
            return
        dx_final, dy_final, theta_final, hedef_yaw_final = sonuc1
        print("   [FINAL] dx=%.1f dy=%.1f | theta=%.1f -> hedef_yaw=%.1f"
              % (dx_final, dy_final, theta_final, hedef_yaw_final))
    else:
        # --- TEK FAZLI (mevcut davranis) ---
        dx_final, dy_final, hedef_yaw_final = dx0, dy0, hedef_yaw0

    mesafe_final = math.hypot(dx_final, dy_final)

    kilitlendi = nisan_al(hedef_yaw_final, etiket="NISAN-FINAL")

    # ATIS_MESAFE: SADECE final (gercek kilitlenme) olcumunden
    ATIS_MESAFE = mesafe_final

    if kilitlendi:
        # v7.2: RPM dogrudan olculen mesafeden — tablo/kuantalama yok
        hedef_rpm = rpm_hesapla(mesafe_final)
        print("   [KILITLENDI] d=%.1f cm (flywheel->pota, dogrudan)"
              % mesafe_final)
        if hedef_rpm is None:
            print("   [FIRLAT IPTAL] Bu konumdan 45 derece ile atis"
                  " fiziksel olarak mumkun degil (D<=dh).")
        else:
            time.sleep(0.5)   # mekanik oturma payi
            firlat(hedef_rpm, FIRLAT_SURE)
    else:
        print("   [FIRLAT IPTAL] Nisan kilitlenemedi, atis yapilmiyor.")

    # --- v7.1 Secenek B: giris yonelimine tek donusle geri don ---
    _nisan_geri_don(YON_giris)
    print("=== NISAN TAMAMLANDI ===")


# =================================================================
# 7. KOREOGRAFI
# =================================================================
def hareket_semasi():
    print("\n" + "=" * 40)
    print("GOREV BASLIYOR")
    print("=" * 40)

    nisanal()
    don(1)
    ilerle(10)
    nisanal()
    ilerle(20)
    nisanal()
    don(-1)
    ilerle(15)
    nisanal()
    ilerle(15)
    nisanal()
    don(1)
    don(1)
    ilerle(15)
    nisanal()
    ilerle(15)
    nisanal()
    don(1)
    ilerle(10)
    ilerle(10)
    nisanal()
    don(1)
    ilerle(10)
    nisanal()
    ilerle(10)
    nisanal()


    print("\n--- GOREV BITTI ---")
    print("Son konum: X=%.1f Y=%.1f YON=%s | kurtarma=%d kez"
          % (X, Y, YON_AD[YON], kurtarma_sayac))

    # v7.1: uygulamaya gorev bitti (skor uygulamada KORUNUR)
    telefon_bitti()


# =================================================================
# 8. SISTEM BASLATMA / KAPATMA
# =================================================================
def sistemi_baslat():
    """Donanim acilisi + OZ-TEST. Yaw referansi BURADA ALINMAZ
    (gorev_referanslari_al, BASLA sonrasi calisir). Acilistaki konum
    olcumu yalnizca oz-testtir: ToF'lar boot'ta calismiyorsa BASLA
    beklenirken journal'da gorunsun."""
    global chip, bno, sensor_on, sensor_yan

    try:
        chip = lgpio.gpiochip_open(4)
    except Exception:
        chip = lgpio.gpiochip_open(0)

    for pin in [SOL_RPWM, SOL_LPWM, SAG_RPWM, SAG_LPWM,
                FLY_RPWM, FLY_LPWM, XSHUT_ON, XSHUT_YAN]:
        lgpio.gpio_claim_output(chip, pin, 0)   # baslangic LOW

    motor_sur(0, 0)
    flywheel_sur(0)

    # v7.3: ONCEKI calismadan (Ctrl+C / kill -9) kalan durumu acilista
    # GARANTI temizle. gpio_free sonrasi XSHUT'lar floating kalir ve
    # modul uzerindeki dahili pull-up'lar sensorleri 0x29'da yeniden
    # ayaga kaldirir — yani "kapaniste adres reseti" yazilimla garanti
    # edilemez; otoriter reset noktasi BURASIDIR. Uzun LOW darbesi
    # (0.5 s) + 3 denemeli baslatma: yarim kalmis I2C durumunda tek
    # deneme yetmeyebiliyor.
    print("ToF sensorleri baslatiliyor...")
    tof_probe()   # onceki calismadan kalan adres durumunu logla
    sensor_on, sensor_yan = None, None
    for deneme in range(1, 4):
        lgpio.gpio_write(chip, XSHUT_ON,  0)
        lgpio.gpio_write(chip, XSHUT_YAN, 0)
        time.sleep(0.5)   # tam guc-kapama reset darbesi
        try:
            sensor_on, sensor_yan = _tof_baslat_sirali()
            break
        except Exception as e:
            print("   [TOF-BASLAT %d/3] Hata: %s" % (deneme, e))
            for s in (sensor_on, sensor_yan):
                try:
                    if s: s.close()
                except Exception:
                    pass
            sensor_on, sensor_yan = None, None
    if sensor_on is None or sensor_yan is None:
        raise RuntimeError("ToF sensorleri 3 denemede baslatilamadi —"
                           " kablolari/XSHUT hatlarini kontrol et.")

    print("BNO055 baslatiliyor...")
    i2c = busio.I2C(board.SCL, board.SDA)
    bno = adafruit_bno055.BNO055_I2C(i2c)

    print("\nSISTEM HAZIR — oz-test konum olcumu...")
    if konum_olc(etiket="OZTEST-KONUM") is None:
        print("!!! UYARI: oz-test konumu olculemedi —"
              " ToF donanimini kontrol et.")


def gorev_referanslari_al():
    """v7.1: BASLA SONRASI referans alma. SIFIR_YAW acilista degil
    burada alinir: boot ile BASLAT arasinda dakikalar gecebilir, BNO055
    fuzyon referansi bu surede kayabilir/sicrayabilir ve robot elle
    duzeltilmis olabilir. Otoriter baslangic konumu da burada olculur.
    Bu ~4 sn boyunca robota DOKUNMAYIN."""
    global SIFIR_YAW, kurtarma_sayac

    # v7.4: sayac artik yalnizca istatistik (limit yok); gorev
    # loglarinin temiz baslamasi icin sifirlanir.
    kurtarma_sayac = 0

    print("\n" + "=" * 40)
    print("REFERANS ALINIYOR (%g sn) — ROBOTA DOKUNMAYIN!" % KALIBRE_SURE)
    print("=" * 40 + "\n")

    start_time = time.time()
    while time.time() - start_time < KALIBRE_SURE:
        okuma = bno_oku()
        if okuma is not None:
            SIFIR_YAW = okuma
        time.sleep(0.05)

    if SIFIR_YAW is None:
        sayac = 0
        while SIFIR_YAW is None and calisiyor:
            SIFIR_YAW = bno_oku()
            time.sleep(0.1)
            sayac += 1
            if sayac % 15 == 0:
                print("Uyari: BNO055'ten hala aci verisi alinamiyor...")

    print("Referans Aci (+X yonu): %.1f" % SIFIR_YAW)

    if konum_olc(etiket="BASLANGIC-KONUM") is None:
        print("!!! UYARI: baslangic konumu olculemedi.")

    # Uygulamada tank, gorev basinda gercek konumunda belirsin
    telefon_gonder(X, Y, "BEKLIYOR", force=True)


def sistemi_kapat():
    # v7.0 guvenli kapanis: PWM kes -> statik LOW -> bekle -> free.
    # NOT: gpio_free sonrasi pin FLOATING olur; BTS7960 RPWM girisine
    # 10k pull-down (GND'ye) sart - crash/kill -9 senaryosunun tek
    # gercek guvencesi donanimda.
    _telefon_kopart()
    motor_pinleri = [SOL_RPWM, SOL_LPWM, SAG_RPWM, SAG_LPWM,
                     FLY_RPWM, FLY_LPWM]
    if chip is not None:
        for pin in motor_pinleri:
            try: lgpio.tx_pwm(chip, pin, PWM_FREQ, 0)
            except Exception: pass
        for pin in motor_pinleri:
            try: lgpio.gpio_write(chip, pin, 0)
            except Exception: pass
        time.sleep(0.2)
    for s in (sensor_on, sensor_yan):
        try:
            if s: s.stop_ranging()
        except Exception:
            pass
        try:
            if s: s.close()
        except Exception:
            pass
    if chip is not None:
        for p in (XSHUT_ON, XSHUT_YAN):
            try: lgpio.gpio_write(chip, p, 0)
            except Exception: pass
        time.sleep(0.2)   # v7.3: sensorler resette otursun, sonra free
        for pin in motor_pinleri + [XSHUT_ON, XSHUT_YAN]:
            try: lgpio.gpio_free(chip, pin)
            except Exception: pass
        lgpio.gpiochip_close(chip)


if __name__ == "__main__":
    try:
        sistemi_baslat()

        # v7.1 akisi: baglan -> BASLA bekle -> referans al -> gorev.
        # BASLA alinmadan motorlar ASLA donmez.
        telefon_baglan()
        if telefon_basla_bekle():
            gorev_referanslari_al()
            bekci_baslat()
            hareket_semasi()
        else:
            print("\n[IPTAL] BASLA alinmadan durduruldu.")
    except KeyboardInterrupt:
        print("\n[Durduruldu] Kullanici iptali.")
    except Exception as e:
        print("\n[HATA] %s" % e)
    finally:
        sistemi_kapat()
        print("Sistem guvenle kapatildi.")
