package de.clusterpatcher;

/**
 * Multi-page parameter switching by button trigger.
 *
 * Sources feeding onKeyStateSrc / onRawKeyEvent: KeyLockServiceImpl shadow ("hook"),
 * KeyPanelSub DSI notifications ("dsi"+inst), SlogKeyReader v2 ("slog", replay-safe).
 *
 * v3 bounce-back fixes:
 * - Per-rule press state arrays (no shared pressStartMs/longFired across different keys).
 * - Strict press lifecycle: long press requires observed pressActive (st==1 seen and not yet
 *   released). Stray/replayed st==3 or orphan st==0/st==100 without active press NEVER fire.
 * - Duplicate st==1 while a press is already active is ignored (never resets longFired timer).
 * - Global page-flip cooldown 1200 ms (was 400 ms); cross-channel (key,st) dedup 250 ms.
 * - Rules are only rebuilt when rule signature actually changes (never wipes active press
 *   state on periodic heartbeat tick).
 *
 * Java 1.3 source / Java 1.4 runtime only. Never throws.
 */
public final class MpTrigger {
    public static volatile int currentPage = 0;

    private static int mpEnabled = 0;
    private static int numPages = 2;
    private static int wantKey = 44;
    private static int mpKey2 = 0;
    private static int[] ruleKeys = new int[] { 44 };
    private static String[] ruleModes = new String[] { "long" };
    private static String mode = "long";
    private static int mpLogKeys = 0;
    private static int paramDbg = 0;
    private static String lastCfgSig = "";
    private static String lastBuiltRulesSig = null;

    // Per-rule state (indexed by rule index ridx in ruleKeys, max 16 rules)
    private static final boolean[] pressActiveArr = new boolean[16];
    private static final long[] pressStartArr = new long[16];
    private static final boolean[] longFiredArr = new boolean[16];
    private static final long[] lastReleaseArr = new long[16];
    private static long nextPressAllowedMs = 0L;
    private static long lastNowMs = 0L;

    private static long lastTapMs = 0L;
    private static long lastFireMs = 0L;

    private static final long LONG_PRESS_FALLBACK_MS = 800L;
    private static final long DOUBLE_TAP_WINDOW_MS = 450L;
    private static final long FIRE_COOLDOWN_MS = 1200L;
    private static final long SM_DEDUP_MS = 250L;

    static {
        try {
            Diag.log("MpTrigger V3 loaded (per-key strict lifecycle + anti-bounce)");
        } catch (Throwable t) {
        }
    }

    private MpTrigger() {
    }

    /** Hook called from KeyLockServiceImpl.processKeyEvent on HMI event thread. */
    public static void onRawKeyEvent(int kb, int key, int st) {
        try {
            onKeyStateInternal("hook", kb, key, st, System.currentTimeMillis());
        } catch (Throwable t) {
        }
    }

    public static void tick(ClusterConfig cfg) {
        try {
            if (cfg == null) {
                return;
            }
            synchronized (MpTrigger.class) {
                mpEnabled = cfg.getMpEnable();
                numPages = cfg.getMpPages();
                if (numPages < 2 || numPages > 3) numPages = 2;
                wantKey = cfg.getMpKey();
                mpKey2 = cfg.getMpKey2();
                String m = cfg.getMpMode();
                mode = (m == null || m.length() == 0) ? "long" : m;
                buildRulesIfChanged(cfg.getMpRules(), cfg.getMpKeysList(), wantKey, mpKey2, mode);
                mpLogKeys = cfg.getMpLogKeys();
                paramDbg = cfg.getParamDebug();

                if (mpEnabled == 0) {
                    if (currentPage != 0) {
                        Diag.log("MP disabled by config -> reset to page 1");
                    }
                    currentPage = 0;
                    clearPressStatesLocked();
                    lastTapMs = 0L;
                    nextPressAllowedMs = 0L;
                    lastNowMs = 0L;
                    lastCfgSig = "";
                    return;
                }
                if (currentPage >= numPages) {
                    currentPage = 0;
                }
                String sig = keysSig() + "/" + mode;
                if (!sig.equals(lastCfgSig)) {
                    lastCfgSig = sig;
                    Diag.log("MP config active V3 (rules=" + keysSig() + ")");
                }
            }
            KeyPanelSub.tick(mpEnabled != 0 || paramDbg != 0);
        } catch (Throwable t) {
        }
    }

    private static void clearPressStatesLocked() {
        for (int i = 0; i < 16; i++) {
            pressActiveArr[i] = false;
            pressStartArr[i] = 0L;
            longFiredArr[i] = false;
            lastReleaseArr[i] = 0L;
        }
    }

    private static String keysSig() {
        StringBuffer b = new StringBuffer();
        for (int i = 0; i < ruleKeys.length; i++) {
            if (i > 0) b.append(",");
            b.append(ruleKeys[i]).append(':').append(ruleModes[i]);
        }
        return b.toString();
    }

    private static int findRuleIndexLocked(int key) {
        for (int i = 0; i < ruleKeys.length; i++) {
            if (ruleKeys[i] == key) return i;
        }
        return -1;
    }

    private static void buildRulesIfChanged(String mpRules, int[] kl, int wk, int k2, String defMode) {
        StringBuffer rawSb = new StringBuffer();
        rawSb.append(mpRules == null ? "" : mpRules).append('|').append(wk).append('|').append(k2).append('|').append(defMode).append('|');
        if (kl != null) {
            for (int i = 0; i < kl.length; i++) rawSb.append(kl[i]).append(',');
        }
        String rawSig = rawSb.toString();
        if (rawSig.equals(lastBuiltRulesSig)) {
            return;
        }
        lastBuiltRulesSig = rawSig;

        String defM = (defMode == null || defMode.length() == 0) ? "long" : defMode;
        int[] ks = new int[16];
        String[] ms = new String[16];
        int n = 0;
        if (mpRules != null && mpRules.trim().length() > 0) {
            String s = mpRules.trim();
            int st = 0;
            while (st < s.length() && n < 16) {
                int cm = s.indexOf(',', st);
                String tok = (cm < 0) ? s.substring(st) : s.substring(st, cm);
                tok = tok.trim();
                int sep = tok.indexOf(':');
                if (sep < 0) sep = tok.indexOf('=');
                if (sep > 0) {
                    try {
                        int kv = Integer.parseInt(tok.substring(0, sep).trim());
                        String md = tok.substring(sep + 1).trim().toLowerCase();
                        if (md.equals("long") || md.equals("double") || md.equals("short")) {
                            ks[n] = kv; ms[n] = md; n++;
                        }
                    } catch (Throwable th) {
                    }
                }
                if (cm < 0) break;
                st = cm + 1;
            }
        }
        if (n == 0) {
            if (kl != null && kl.length > 0) {
                for (int i = 0; i < kl.length && n < 16; i++) { ks[n] = kl[i]; ms[n] = defM; n++; }
            } else if (k2 > 0) {
                ks[0] = wk; ms[0] = defM; ks[1] = k2; ms[1] = defM; n = 2;
            } else {
                ks[0] = wk; ms[0] = defM; n = 1;
            }
        }
        int[] rk = new int[n];
        String[] rm = new String[n];
        for (int i = 0; i < n; i++) { rk[i] = ks[i]; rm[i] = ms[i]; }
        ruleKeys = rk;
        ruleModes = rm;
        clearPressStatesLocked();
    }

    private static synchronized void fireLocked(long now, String reason) {
        long since = now - lastFireMs;
        if (lastFireMs > 0L && since < -60000L) {
            // System clock jumped backwards (RTC/NTP sync observed in car logs) -> rebase timers
            lastFireMs = now - FIRE_COOLDOWN_MS;
            nextPressAllowedMs = 0L;
            clearPressStatesLocked();
        }
        if (lastFireMs > 0L && now - lastFireMs >= 0L && now - lastFireMs < FIRE_COOLDOWN_MS) {
            Diag.log("MP switch ignored by cooldown reason=" + reason);
            return;
        }
        lastFireMs = now;
        nextPressAllowedMs = now + 2000L; // quiet re-arm gate: no NEW press starts for 2s after a flip
        currentPage = (currentPage + 1) % numPages;
        Diag.log("MP PAGE SWITCH (" + reason + ") -> page " + (currentPage + 1));
        if (paramDbg != 0) {
            ParamLogger.pushEvent("PAGE_SWITCH page=" + (currentPage + 1) + " reason=" + reason);
        }
    }

    private static int lastSmKey = -1;
    private static int lastSmSt = -1;
    private static long lastSmMs = 0L;
    private static int lastLogKb = -1, lastLogKey = -1, lastLogSt = -1;
    private static long lastLogMs = 0L;

    public static void onKeyStateSrc(String src, int kb, int key, int st, long now) {
        try {
            onKeyStateInternal(src, kb, key, st, now);
        } catch (Throwable t) {
        }
    }

    static void onKeyState(int kb, int key, int st, long now) {
        onKeyStateInternal("hook", kb, key, st, now);
    }

    private static synchronized void onKeyStateInternal(String src, int kb, int key, int st, long now) {
        if (mpEnabled == 0 && paramDbg == 0) {
            return;
        }
        if (!(kb == lastLogKb && key == lastLogKey && st == lastLogSt && now - lastLogMs >= 0L && now - lastLogMs < 200L)) {
            lastLogKb = kb; lastLogKey = key; lastLogSt = st; lastLogMs = now;
            if (paramDbg != 0) {
                ParamLogger.pushEvent("MPKEY src=" + src + " kb=" + kb + " key=" + key + " st=" + st);
            }
            if (mpLogKeys != 0) {
                Diag.log("MP KEY src=" + src + " kb=" + kb + " key=" + key + " st=" + st);
            }
        }
        if (mpEnabled == 0) {
            return;
        }
        if (lastNowMs != 0L && now < lastNowMs - 5000L) {
            Diag.log("MP clock jumped backward (" + lastNowMs + "->" + now + ") -> rebasing timers");
            clearPressStatesLocked();
            lastTapMs = 0L;
            lastFireMs = now;
            nextPressAllowedMs = now + 500L;
            for (int i = 0; i < 16; i++) lastReleaseArr[i] = now;
        }
        lastNowMs = now;
        // Cross-channel identical (key, st) dedup within 250 ms
        if (key == lastSmKey && st == lastSmSt && (now - lastSmMs) >= 0L && (now - lastSmMs) < SM_DEDUP_MS) {
            // normal cross-channel dedup
            return;
        }
        lastSmKey = key;
        lastSmSt = st;
        lastSmMs = now;

        int ridx = findRuleIndexLocked(key);
        if (ridx < 0) {
            return;
        }
        String rmode = ruleModes[ridx];

        if (rmode.equals("long")) {
            if (st == 1) {
                long relGap = now - lastReleaseArr[ridx];
                boolean relOk = (lastReleaseArr[ridx] == 0L) || (relGap >= 500L && relGap < 3600000L);
                if (!pressActiveArr[ridx] && now >= nextPressAllowedMs && relOk) {
                    pressActiveArr[ridx] = true;
                    pressStartArr[ridx] = now;
                    longFiredArr[ridx] = false;
                }
            } else if (st == 3 || st == 4) {
                if (pressActiveArr[ridx] && !longFiredArr[ridx]) {
                    longFiredArr[ridx] = true;
                    fireLocked(now, "long");
                }
            } else if (st == 0 || st == 100) {
                if (pressActiveArr[ridx]) {
                    long held = now - pressStartArr[ridx];
                    if (!longFiredArr[ridx] && held >= LONG_PRESS_FALLBACK_MS && held < 10000L) {
                        fireLocked(now, "long_rel");
                    }
                    pressActiveArr[ridx] = false;
                    pressStartArr[ridx] = 0L;
                    longFiredArr[ridx] = false;
                    lastReleaseArr[ridx] = now;
                }
            }
        } else if (rmode.equals("double")) {
            if (st == 1) {
                if (!pressActiveArr[ridx] && now >= nextPressAllowedMs) {
                    pressActiveArr[ridx] = true;
                    pressStartArr[ridx] = now;
                }
            } else if (st == 2 || st == 101) {
                pressActiveArr[ridx] = false;
                pressStartArr[ridx] = 0L;
                lastTapMs = 0L;
                fireLocked(now, "multi");
            } else if (st == 0 || st == 100) {
                if (pressActiveArr[ridx]) {
                    long held = now - pressStartArr[ridx];
                    if (held >= 0L && held < 700L) {
                        if (lastTapMs > 0L && (now - lastTapMs) >= 0L && (now - lastTapMs) <= DOUBLE_TAP_WINDOW_MS) {
                            lastTapMs = 0L;
                            fireLocked(now, "double");
                        } else {
                            lastTapMs = now;
                        }
                    }
                    pressActiveArr[ridx] = false;
                    pressStartArr[ridx] = 0L;
                    lastReleaseArr[ridx] = now;
                }
            }
        } else {
            if (st == 1) {
                fireLocked(now, "short");
            }
        }
    }

    // ---- package-private helpers for PC unit tests ----
    static synchronized void configureForTest(int enabled, int key, String m) {
        mpEnabled = enabled;
        numPages = 2;
        wantKey = key;
        mpKey2 = 0;
        ruleKeys = new int[] { key };
        ruleModes = new String[] { (m == null) ? "long" : m };
        mode = (m == null) ? "long" : m;
        mpLogKeys = 0;
        paramDbg = 0;
        currentPage = 0;
        clearPressStatesLocked();
        lastTapMs = 0L;
        lastFireMs = 0L;
        nextPressAllowedMs = 0L;
        lastNowMs = 0L;
        lastSmKey = -1;
        lastSmSt = -1;
        lastSmMs = 0L;
        lastLogMs = 0L;
        lastBuiltRulesSig = "test_" + enabled + "_" + key + "_" + m;
    }

    public static void onAuxKeyInfo(String tag, int inst, int a, int b, int c, int d, int e) {
        try {
            if (paramDbg != 0) ParamLogger.pushEvent(tag + " inst=" + inst + " a=" + a + " b=" + b + " c=" + c + " d=" + d + " e=" + e);
            if (mpLogKeys != 0) Diag.log("MP " + tag + " a=" + a + " b=" + b + " c=" + c + " d=" + d);
        } catch (Throwable t) {}
    }
}
