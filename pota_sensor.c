const uint8_t  SENSOR_PIN[3]      = {4, 5, 6};
const int      KESIK_SEVIYE       = LOW;
const uint32_t SAMPLE_INTERVAL_MS = 10UL;
const uint32_t TUTMA_MS           = 50UL;
const uint32_t BAUD_RATE          = 9600UL;

unsigned long sonOrnekMs = 0;
unsigned long sonKesikMs = 0;
bool tutmaAktif = false;

void setup() {
  for (byte i = 0; i < 3; i++) pinMode(SENSOR_PIN[i], INPUT_PULLUP);
  Serial.begin(BAUD_RATE);
}

void loop() {
  unsigned long t = millis();
  if (t - sonOrnekMs < SAMPLE_INTERVAL_MS) return;
  sonOrnekMs = t;

  bool anlikKesik = false;
  for (byte i = 0; i < 3; i++) {
    if (digitalRead(SENSOR_PIN[i]) == KESIK_SEVIYE) { anlikKesik = true; break; }
  }

  bool cikis = anlikKesik;
  if (anlikKesik) {
    sonKesikMs = t;
    tutmaAktif = true;
  } else if (tutmaAktif) {
    if (t - sonKesikMs < TUTMA_MS) cikis = true;
    else tutmaAktif = false;
  }

  Serial.print(cikis ? '1' : '0');
  Serial.print('\n');
}
