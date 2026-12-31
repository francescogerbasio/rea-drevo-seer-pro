/* Battery gauge for the Drevo Seer PRO, hooked into stock firmware V1.10.
 * Fn+B in wireless mode measures the MCU's supply, which follows the battery.
 * Fn+V shows that voltage: three white digits with the LEDs off, three amber ones with them on.
 * Built by build.py. No calls between functions here: the code is not linked. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define V8(a) (*(volatile u8 *)(a))
#define V16(a) (*(volatile u16 *)(a))
#define V32(a) (*(volatile u32 *)(a))
#define CALL(a) ((void (*)(void))((a) | 1))()

/* stock variables */
#define KEY_CODE 0x2000013a
#define FN_HELD 0x2000014c
#define KEY_DOWN 0x2000014d
#define WIRELESS 0x200001e4
#define INPUTS 0x2000015c /* debounced; bit 1 = USB cable in (P2.15 low) */
#define LOW_BATTERY 0x200001e0 /* set while the module reports a low battery, makes Fn flash */
#define LED_R 0x20000968
#define LED_G 0x20000a64
#define LED_B 0x20000b60
#define LED_KEY_1 0x16 /* keys 1..0 are 0x16..0x1f */

/* our state: above the stock stack top (0x200015a8), so not zeroed at boot.
 * The magic half keeps power-on garbage from lighting the gauge. */
#define TIMER 0x200015b0
#define KEYS 0x200015b4 /* how many keys to light, 0 = measurement failed; kept as the last level */
#define CHARGING 0x40 /* added to KEYS when the cable is in */
#define BACKGROUND 0x200015b8 /* stock colours of keys 1..0: ten u16 each for R, G, B */
#define SAVED 0x20001600 /* copy of the LED buffers while the LEDs are off, up to 0x200018f4 */
#define LED_WORDS 189 /* the R, G and B buffers are contiguous: 3 * 126 u16 */
#define VOLTS 0x200018f4 /* 1 = showing the voltage, 0 = the bar */
#define DIGITS 0x200018f8 /* six u8: volts, tenths, hundredths, LEDs off then on */
#define MAGIC 0xba770000u

/* animation, in 2 ms ticks */
#define SHOW_TICKS 1750
#define FADE_IN 128
#define FILL_START 64
#define FILL_STEP 32 /* delay from one key to the next */
#define FILL_END (FILL_START + 10 * FILL_STEP + 128)
#define FADE_OUT 256
#define BREATH 512 /* one breathing cycle, see hook_draw */
#define DIGIT_TICKS 350 /* each digit: lit for DIGIT_LIT, then dark, so repeated digits can be told apart */
#define DIGIT_LIT 250
#define DIGIT_PAUSE 250 /* extra, between the two voltages */
#define VOLT_TICKS (FADE_IN + 6 * DIGIT_TICKS + DIGIT_PAUSE + FADE_OUT)
#define TRACK 8 /* faint white on the unlit keys, so the full scale is visible */

/* The LED interrupt loads 18 phases in turn (six rows each for R, G, B). Number-row phases are 1, 7, 13. */
#define SCAN_PHASE 0x20000262
#define SAFE_PHASES 0xc30c /* 2, 3, 8, 9, 14, 15: number row not due for several phases */

#define AHBCLKEN 0x4005e000
#define ADC_CLOCK (1u << 11)
#define ADC_ADM 0x40026000
#define ADC_ADB 0x40026004
/* AIN16 (internal 2 V reference), VDD as full scale, 12 bit, PCLK/16, enabled */
#define ADC_SETUP 0x18d90
#define ADC_START (1u << 6)
#define ADC_DONE (1u << 5)
#define SAMPLES 32 /* the stock watchdog runs and the LEDs are off meanwhile, so keep this short */
#define SETTLE 48000 /* loops, 4 to 5 ms: a full LED scan (2.3 ms), then time for the voltage to recover */
/* sum of all readings at a given supply voltage; a lower sum is a higher voltage */
#define SUM_AT(mv) (SAMPLES * 2000u * 4096u / (mv))
/* With the LEDs off this keyboard read 4.10 V after a charge and still ran without a low-battery
 * warning at 3.56 V. The steps in between are estimates. */
#define HIGH_MV 3750
#define LOW_MV 3550
/* the charger raises the voltage, so the bar has its own steps with the cable in; it was flat at 4.10 V at the end,
 * so the last step leaves room for drift */
#define CHARGE_HIGH_MV 4050
#define CHARGE_MID_MV 3700
#define RISE_MV 60 /* extra voltage needed to go back up a level, so the colour does not flicker at a limit */

/* replaces "r0 = KEY_CODE" at 0x3720; returning 0 drops the key */
u32 hook_key(void) {
  u32 code = V8(KEY_CODE), volts = code == 0x19, sum = 0, last = V8(KEYS), i, wait, pass;
  /* key-up always passes, so a B or V pressed before Fn cannot get stuck */
  if ((code != 0x05 && !volts) || !V8(FN_HELD) || !V8(KEY_DOWN) || V8(WIRELESS) != 1) return code;
  wait = V32(TIMER);
  if (wait > MAGIC && wait <= (MAGIC | VOLT_TICKS) && V8(VOLTS) == volts) { /* already showing: no new measurement, it would blink the bar */
    /* bar near the end: hold for one more breathing cycle, so nothing jumps */
    if (!volts && wait <= (MAGIC | (SHOW_TICKS - FILL_END - BREATH))) V32(TIMER) = wait + BREATH;
    V8(KEY_CODE) = 0;
    return 0;
  }
  V32(AHBCLKEN) |= ADC_CLOCK;
  for (pass = !volts; pass < 2; pass++) { /* 0: LEDs as they are, only for Fn+V; 1: LEDs off */
    if (pass) {
      /* LEDs off, so the lighting effect's load does not change the reading */
      for (i = 0; i < LED_WORDS * 4; i += 4) {
        V32(SAVED + i) = V32(LED_R + i);
        V32(LED_R + i) = 0;
      }
      for (wait = 0; wait < SETTLE; wait++) __asm__ volatile("nop");
    }
    V32(ADC_ADM) = ADC_SETUP; /* again for the second pass: clears a conversion that never finished */
    sum = 0;
    for (i = 0; i < SAMPLES; i++) {
      for (wait = 0; wait < 2400; wait++) __asm__ volatile("nop"); /* ADC needs 100 us after enabling; also spreads the readings over the LED scan */
      V32(ADC_ADM) |= ADC_START;
      for (wait = 0; wait < 5000 && !(V32(ADC_ADM) & ADC_DONE); wait++) {}
      if (wait == 5000) break;
      sum += V32(ADC_ADB) & 0xfff;
    }
    if (i < SAMPLES) sum = 0; /* failed */
    if (volts) { /* 200 * 4096 * SAMPLES / sum hundredths of a volt, rounded; counted up, as there is no divide */
      u32 a = 0, b = 0, c = 0, n;
      for (n = sum; n <= 400u * 4096u * SAMPLES && a < 10; n += 2 * sum)
        if (++c == 10) {
          c = 0;
          if (++b == 10) b = 0, a++;
        }
      V8(DIGITS + 3 - 3 * pass) = a;
      V8(DIGITS + 4 - 3 * pass) = b;
      V8(DIGITS + 5 - 3 * pass) = c;
    }
  }
  V32(ADC_ADM) = 0;
  V32(AHBCLKEN) &= ~ADC_CLOCK;
  for (i = 0; i < LED_WORDS * 4; i += 4) V32(LED_R + i) = V32(SAVED + i);
  if (!sum || (volts && V8(DIGITS + 3) > 9)) V8(KEYS) = volts = 0; /* the bar shows the failure */
  else if (!volts)
    V8(KEYS) = V8(INPUTS) & 2 ? CHARGING | (sum <= SUM_AT(CHARGE_HIGH_MV) ? 10 : sum <= SUM_AT(CHARGE_MID_MV) ? 7 : 3)
             : V8(LOW_BATTERY) ? 3
             : sum <= (last == 7 || last == 3 ? SUM_AT(HIGH_MV + RISE_MV) : SUM_AT(HIGH_MV)) ? 10
             : sum <= (last == 3 ? SUM_AT(LOW_MV + RISE_MV) : SUM_AT(LOW_MV)) ? 7 : 3;
  V8(VOLTS) = volts;
  V32(TIMER) = MAGIC | (volts ? VOLT_TICKS : SHOW_TICKS);
  V8(KEY_CODE) = 0;
  return 0;
}

/* replaces the stock render call at 0xe0a8, once per lighting-effect frame */
void hook_render(void) {
  u32 t = V32(TIMER), i;
  /* the render briefly puts stock colours back: do it while the number row is not being loaded */
  if (t > MAGIC && t <= (MAGIC | VOLT_TICKS))
    for (i = 0; i < 6000 && !(SAFE_PHASES >> V8(SCAN_PHASE) & 1); i++) {}
  CALL(0xa59e);
  for (i = 0; i < 20; i += 2) {
    V16(BACKGROUND + i) = V16(LED_R + LED_KEY_1 * 2 + i);
    V16(BACKGROUND + 20 + i) = V16(LED_G + LED_KEY_1 * 2 + i);
    V16(BACKGROUND + 40 + i) = V16(LED_B + LED_KEY_1 * 2 + i);
  }
}

/* replaces the call at 0xe0ae, on every main-loop pass, so the speed of the
 * lighting effect does not limit the animation */
void hook_draw(void) {
  u32 t, age, keys, charging, color, fade, i, c, volts = V8(VOLTS) == 1, digit = 10, glow = 0;
  CALL(0xa546);
  t = V32(TIMER);
  if (t <= MAGIC || t > (MAGIC | (volts ? VOLT_TICKS : SHOW_TICKS))) return;
  t -= MAGIC;
  age = (volts ? VOLT_TICKS : SHOW_TICKS) - t;
  fade = age < FADE_IN ? age * (256 / FADE_IN) : t < FADE_OUT ? t : 256;
  keys = V8(KEYS);
  charging = keys & CHARGING;
  keys &= ~CHARGING;
  color = keys == 10 || charging ? 0x00ff00 : keys == 7 ? 0xff6000 : keys == 3 ? 0xff0000 : 0x0000ff; /* blue: measurement failed */
  if (!keys) keys = 1;
  if (volts) {
    keys = 0;
    for (i = 0; i < 6; i++) {
      u32 x = age - (FADE_IN + i * DIGIT_TICKS + (i > 2 ? DIGIT_PAUSE : 0));
      if (x >= DIGIT_LIT) continue; /* also when this digit has not started: x wraps around */
      digit = V8(DIGITS + i);
      digit = digit ? digit - 1 : 9; /* 0 is the last key */
      glow = x < 32 ? x * 8 : x > DIGIT_LIT - 32 ? (DIGIT_LIT - x) * 8 : 256;
      color = i < 3 ? 0xffffff : 0xff6000;
    }
  }
  for (i = 0; i < 10; i++) {
    u32 start = FILL_START + i * FILL_STEP, level = i == digit ? glow : 0, white = 0, track;
    if (i < keys && age > start) {
      u32 x = age - start;
      level = x < 64 ? x * 4 : 256;
      level = level * level >> 8; /* the eye is more sensitive to dim light */
      if (x < 128) white = 128 - x; /* each key arrives pale, then settles */
      if (charging ? i == keys - 1 : keys == 3) { /* charging: the last key breathes; low: all of them */
        u32 p = age >> 1 & 255;
        level = level * (256 - (p < 128 ? p : 255 - p)) >> 8;
      }
    }
    track = TRACK * (256 - level) >> 8;
    for (c = 0; c < 3; c++) {
      u32 v = color >> (16 - 8 * c) & 255;
      v = (v + ((255 - v) * white >> 8)) * level >> 8;
      if (v < track) v = track;
      V16(LED_R + c * (LED_G - LED_R) + (LED_KEY_1 + i) * 2) =
          (V16(BACKGROUND + c * 20 + i * 2) * (256 - fade) + v * fade) >> 8;
    }
  }
}

/* replaces the indicator timer call at 0x06f0 (interrupt context) */
void hook_tick(void) {
  u32 t;
  CALL(0xe504);
  t = V32(TIMER);
  if (t > MAGIC && t <= (MAGIC | VOLT_TICKS)) V32(TIMER) = t - 1;
}
