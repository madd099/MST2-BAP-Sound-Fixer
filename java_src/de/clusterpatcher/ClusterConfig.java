package de.clusterpatcher;

import java.io.File;
import java.io.FileInputStream;

/**
 * ClusterPatcher configuration: /tsd/var/clusterpatcher.conf, or /dev/shmem/clusterpatcher.conf
 * when that file exists (tmpfs, handy for tests without mounting /tsd rw).
 *
 * Plain text, one "lineN=token" per line, unknown lines ignored:
 *
 *   # what to show in the 3 lines of the cluster "Sound" menu
 *   line1=oil
 *   line2=coolant
 *   line3=stock
 *
 * Tokens: stock (keep the stock line), empty, oil, coolant, steer, altitude, compass,
 * title, artist, album, track, carplay, text:&lt;literal&gt;. Without the file (or with all lines
 * "stock") the patched class behaves exactly like stock.
 *
 * Reloaded at most every 2 seconds (cheap mtime check). Java 1.3 source; never throws.
 */
public final class ClusterConfig {
    private static final String FILE_VAR = "/tsd/var/clusterpatcher.conf";
    private static final String FILE_SHMEM = "/dev/shmem/clusterpatcher.conf";
    private static final long RECHECK_MS = 2000L;
    private static final int MAX_FILE_BYTES = 8192;

    private static final Object LOCK = new Object();
    private static ClusterConfig current = null;
    private static long lastCheck = 0L;
    private static long lastMtime = -1L;
    private static String lastPath = null;

    private final String[] lines;

    private final String sourceNameToken;
    private final int piType;
    private final int siType;
    private final int tiType;
    private final String layoutName;
    private final int forceOpState;
    private final String labelsMode;
    private final String line4;
    private final int qiType;
    private final int infoState;
    private final int navOpState;
    private final int forceSourceType;
    private final int forceSourceRef;
    private final String autoTest;
    private int dpWatch;
    private int lsgProbe = 0;
    private String lsgSetHmi = "";
    private String wireLayout = "";
    private int fsgHandle = 0;
    private int phoneEnable;
    private int phoneOpState;
    private String[] phoneLines;
    private int mpEnable = 0;
    private int smartRadio = 0;
    private int paramDebug = 0;
    private int mpLogKeys = 0;
    private int mpKey2 = 0;
    private int slogReader = 0;
    private int steerScaleX1000 = 1000;
    private int rpmScaleX100 = 100;
    private int[] mpKeysList = new int[0];
    private String mpRulesRaw = "";
    private int mpKey = 35;
    private String mpMode = "long";
    private String[] page2Lines = new String[] { "stock", "stock", "stock" };
    private String[] page3Lines = new String[] { "stock", "stock", "stock" };
    private int mpPages = 2;

    private ClusterConfig(String l1, String l2, String l3) {
        this(l1, l2, l3, null, 68, 67, 72, null, 0, "auto");
    }

    private ClusterConfig(String l1, String l2, String l3, String srcName, int pi, int si, int ti,
                          String layout, int forceOp, String labelsMode) {
        this(l1, l2, l3, srcName, pi, si, ti, layout, forceOp, labelsMode,
            "stock", -1, -1, -1, -1, -1, null);
    }

    private ClusterConfig(String l1, String l2, String l3, String srcName, int pi, int si, int ti,
                          String layout, int forceOp, String labelsMode,
                          String line4, int qiType, int infoState, int navOpState,
                          int forceSourceType, int forceSourceRef, String autoTest) {
        this.lines = new String[] { norm(l1), norm(l2), norm(l3) };
        this.sourceNameToken = normOrNull(srcName);
        this.piType = pi;
        this.siType = si;
        this.tiType = ti;
        this.layoutName = layout;
        this.forceOpState = forceOp;
        this.labelsMode = labelsMode;
        this.line4 = norm(line4);
        this.qiType = qiType;
        this.infoState = infoState;
        this.navOpState = navOpState;
        this.forceSourceType = forceSourceType;
        this.forceSourceRef = forceSourceRef;
        this.autoTest = autoTest != null ? autoTest.trim().toLowerCase() : "";
        this.phoneEnable = 0;
        this.phoneOpState = -1;
        this.phoneLines = new String[] { "oil", "steer", "range", "coolant" };
    }

    private ClusterConfig withPhone(int phoneEn, int phoneOp, String pl1, String pl2, String pl3, String pl4) {
        return new ClusterConfig(this.lines[0], this.lines[1], this.lines[2], this.sourceNameToken,
            this.piType, this.siType, this.tiType, this.layoutName, this.forceOpState, this.labelsMode,
            this.line4, this.qiType, this.infoState, this.navOpState, this.forceSourceType, this.forceSourceRef,
            this.autoTest, phoneEn, phoneOp, pl1, pl2, pl3, pl4);
    }

    private ClusterConfig(String l1, String l2, String l3, String srcName, int pi, int si, int ti,
                          String layout, int forceOp, String labelsMode,
                          String line4, int qiType, int infoState, int navOpState,
                          int forceSourceType, int forceSourceRef, String autoTest,
                          int phoneEn, int phoneOp, String pl1, String pl2, String pl3, String pl4) {
        this(l1, l2, l3, srcName, pi, si, ti, layout, forceOp, labelsMode, line4, qiType, infoState,
            navOpState, forceSourceType, forceSourceRef, autoTest);
        this.phoneEnable = phoneEn;
        this.phoneOpState = phoneOp;
        this.phoneLines = new String[] { norm(pl1), norm(pl2), norm(pl3), norm(pl4) };
    }

    private static int[] layoutDefaults(String layout) {
        // {pi, si, ti}
        if (layout == null) {
            return new int[] { 68, 67, 72 };
        }
        String l = layout.trim().toLowerCase();
        if (l.equals("1line") || l.equals("single")) {
            return new int[] { 72, 73, 74 };
        }
        if (l.equals("track")) {
            return new int[] { 72, 73, 74 };
        }
        if (l.equals("plain")) {
            return new int[] { 72, 72, 72 };
        }
        if (l.equals("radio")) {
            return new int[] { 68, 67, 72 };
        }
        return new int[] { 68, 67, 72 };
    }

    private static int parseIntOr(String s, int def) {
        if (s == null) {
            return def;
        }
        try {
            return Integer.parseInt(s.trim());
        } catch (Throwable t) {
            return def;
        }
    }

    private static String normOrNull(String s) {
        if (s == null) {
            return null;
        }
        s = s.trim();
        if (s.length() == 0 || s.equalsIgnoreCase("stock")) {
            return null;
        }
        return s;
    }

    private static String norm(String s) {
        if (s == null) {
            return "stock";
        }
        s = s.trim();
        return s.length() == 0 ? "stock" : s;
    }

    public static ClusterConfig get() {
        synchronized (LOCK) {
            long now = System.currentTimeMillis();
            long dt = now - lastCheck;
            if (current != null && dt >= 0 && dt < RECHECK_MS) {
                return current;
            }
            lastCheck = now;
            try {
                String path = null;
                try {
                    path = System.getProperty("clusterpatcher.conf");   // desktop tests only
                } catch (Throwable t) {
                }
                if (path == null || path.length() == 0) {
                    path = FILE_VAR;
                    if (new File(FILE_SHMEM).exists()) {
                        path = FILE_SHMEM;
                    }
                }
                File f = new File(path);
                if (!f.exists()) {
                    current = new ClusterConfig(null, null, null);
                    lastMtime = -1L;
                    lastPath = path;
                    return current;
                }
                long mtime = f.lastModified();
                if (current != null && path.equals(lastPath) && mtime == lastMtime) {
                    return current;
                }
                current = parse(read(f));
                lastMtime = mtime;
                lastPath = path;
                return current;
            } catch (Throwable t) {
                if (current == null) {
                    current = new ClusterConfig(null, null, null);
                }
                return current;
            }
        }
    }

    private static String read(File f) throws Exception {
        FileInputStream in = null;
        try {
            int size = (int) f.length();
            if (size < 0) {
                size = 0;
            }
            if (size > MAX_FILE_BYTES) {
                size = MAX_FILE_BYTES;
            }
            byte[] buf = new byte[size];
            in = new FileInputStream(f);
            int off = 0;
            while (off < size) {
                int n = in.read(buf, off, size - off);
                if (n <= 0) {
                    break;
                }
                off += n;
            }
            return new String(buf, 0, off, "UTF-8");
        } finally {
            if (in != null) {
                try {
                    in.close();
                } catch (Throwable t) {
                }
            }
        }
    }

    static ClusterConfig parse(String text) {
        String[] out = new String[] { "stock", "stock", "stock" };
        String srcName = null;
        String piS = null, siS = null, tiS = null;
        String layoutS = null;
        String forceOpS = null;
        String labelsS = null;
        String line4S = null, qiS = null, infoS = null, navOpS = null, srcTypeS = null, srcRefS = null, autoTestS = null;
        String phoneEnS = null, phoneOpS = null, dpWatchS = null, lsgProbeS = null, lsgSetHmiS = null, wireLayoutS = null, fsgHandleS = null;
        String[] plS = new String[4];
        String smartRadS = null;
        String mpEnS = null, mpKeyS = null, mpModeS = null, paramDbgS = null, mpLogKS = null, mpKey2S = null, mpKeysListS = null, mpRulesS = null, slogReaderS = null, steerScaleS = null, rpmScaleS = null;
        String[] page2S = new String[3];
        String[] page3S = new String[3];
        String mpPagesS = null;
        if (text != null) {
            int start = 0;
            int len = text.length();
            while (start < len) {
                int nl = text.indexOf('\n', start);
                String line = nl < 0 ? text.substring(start) : text.substring(start, nl);
                start = nl < 0 ? len : nl + 1;
                line = line.trim();
                if (line.length() == 0 || line.charAt(0) == '#') {
                    continue;
                }
                int eq = line.indexOf('=');
                if (eq <= 0) {
                    continue;
                }
                String key = line.substring(0, eq).trim().toLowerCase();
                String val = line.substring(eq + 1).trim();
                if (key.equals("line1") || key.equals("1")) {
                    out[0] = norm(val);
                } else if (key.equals("line2") || key.equals("2")) {
                    out[1] = norm(val);
                } else if (key.equals("line3") || key.equals("3")) {
                    out[2] = norm(val);
                } else if (key.equals("source_name") || key.equals("sourcename")) {
                    srcName = normOrNull(val);
                } else if (key.equals("pi_type")) {
                    piS = val;
                } else if (key.equals("si_type")) {
                    siS = val;
                } else if (key.equals("ti_type")) {
                    tiS = val;
                } else if (key.equals("layout")) {
                    layoutS = normOrNull(val);
                } else if (key.equals("force_op_state")) {
                    forceOpS = val;
                } else if (key.equals("labels")) {
                    labelsS = normOrNull(val);
                } else if (key.equals("line4") || key.equals("4")) {
                    line4S = val;
                } else if (key.equals("qi_type")) {
                    qiS = val;
                } else if (key.equals("info_state")) {
                    infoS = val;
                } else if (key.equals("nav_op_state")) {
                    navOpS = val;
                } else if (key.equals("force_source_type")) {
                    srcTypeS = val;
                } else if (key.equals("force_source_ref")) {
                    srcRefS = val;
                } else if (key.equals("auto_test")) {
                    autoTestS = normOrNull(val);
                } else if (key.equals("wire_layout")) {
                    wireLayoutS = val;
                } else if (key.equals("fsg_handle")) {
                    fsgHandleS = val;
                } else if (key.equals("lsg_probe")) {
                    lsgProbeS = val;
                } else if (key.equals("lsg_set_hmi")) {
                    lsgSetHmiS = val;
                } else if (key.equals("dp_watch")) {
                    dpWatchS = val;
                } else if (key.equals("phone_enable")) {
                    phoneEnS = val;
                } else if (key.equals("phone_op_state")) {
                    phoneOpS = val;
                } else if (key.equals("phone_line1")) {
                    plS[0] = val;
                } else if (key.equals("phone_line2")) {
                    plS[1] = val;
                } else if (key.equals("phone_line3")) {
                    plS[2] = val;
                } else if (key.equals("phone_line4")) {
                    plS[3] = val;
                } else if (key.equals("smart_radio")) {
                    smartRadS = val;
                } else if (key.equals("mp_enable")) {
                    mpEnS = val;
                } else if (key.equals("mp_key")) {
                    mpKeyS = val;
                } else if (key.equals("mp_mode")) {
                    mpModeS = val;
                } else if (key.equals("page2_line1")) {
                    page2S[0] = val;
                } else if (key.equals("page2_line2")) {
                    page2S[1] = val;
                } else if (key.equals("page2_line3")) {
                    page2S[2] = val;
                } else if (key.equals("page3_line1")) {
                    page3S[0] = val;
                } else if (key.equals("page3_line2")) {
                    page3S[1] = val;
                } else if (key.equals("page3_line3")) {
                    page3S[2] = val;
                } else if (key.equals("mp_pages")) {
                    mpPagesS = val;
                } else if (key.equals("param_debug")) {
                    paramDbgS = val;
                } else if (key.equals("mp_log_keys")) {
                    mpLogKS = val;
                } else if (key.equals("mp_key2")) {
                    mpKey2S = val;
                } else if (key.equals("mp_keys")) {
                    mpKeysListS = val;
                } else if (key.equals("mp_rules")) {
                    mpRulesS = val;
                } else if (key.equals("slog_reader")) {
                    slogReaderS = val;
                } else if (key.equals("steer_scale_x1000")) {
                    steerScaleS = val;
                } else if (key.equals("rpm_scale_x100")) {
                    rpmScaleS = val;
                }
            }
        }
        int[] def = layoutDefaults(layoutS);
        String lm = labelsS != null ? labelsS.toLowerCase() : "auto";
        if (!lm.equals("ru") && !lm.equals("latin") && !lm.equals("en")) {
            lm = "auto";
        }
        if (lm.equals("en")) {
            lm = "latin";
        }
        ClusterConfig base = new ClusterConfig(out[0], out[1], out[2], srcName,
            parseIntOr(piS, def[0]), parseIntOr(siS, def[1]), parseIntOr(tiS, def[2]), layoutS,
            parseIntOr(forceOpS, 0), lm,
            norm(line4S), parseIntOr(qiS, -1), parseIntOr(infoS, -1), parseIntOr(navOpS, -1),
            parseIntOr(srcTypeS, -1), parseIntOr(srcRefS, -1), autoTestS);
        ClusterConfig res = base.withPhone(
            parseIntOr(phoneEnS, 0), parseIntOr(phoneOpS, -1),
            plS[0] != null ? plS[0] : "oil", plS[1] != null ? plS[1] : "steer",
            plS[2] != null ? plS[2] : "range", plS[3] != null ? plS[3] : "coolant");
        res.dpWatch = parseIntOr(dpWatchS, 0);
        res.lsgProbe = parseIntOr(lsgProbeS, 0);
        if (lsgSetHmiS != null) {
            res.lsgSetHmi = lsgSetHmiS.trim();
        }
        if (wireLayoutS != null) {
            res.wireLayout = wireLayoutS.trim().toLowerCase();
        }
        res.fsgHandle = parseIntOr(fsgHandleS, 0);
        res.mpEnable = parseIntOr(mpEnS, 0);
        res.smartRadio = parseIntOr(smartRadS, 0);
        res.paramDebug = parseIntOr(paramDbgS, 0);
        res.mpLogKeys = parseIntOr(mpLogKS, 0);
        res.mpKey2 = parseIntOr(mpKey2S, 0);
        if (mpKeysListS != null) {
            res.mpKeysList = parseIntList(mpKeysListS);
        }
        res.slogReader = parseIntOr(slogReaderS, 0);
        res.steerScaleX1000 = parseIntOr(steerScaleS, 1000);
        res.rpmScaleX100 = parseIntOr(rpmScaleS, 100);
        if (mpRulesS != null) {
            res.mpRulesRaw = mpRulesS.trim();
        }
        res.mpKey = parseIntOr(mpKeyS, 35);
        if (mpModeS != null) {
            String mm = mpModeS.trim().toLowerCase();
            if (mm.equals("double") || mm.equals("short") || mm.equals("long")) {
                res.mpMode = mm;
            }
        }
        res.page2Lines = new String[] {
            page2S[0] != null ? norm(page2S[0]) : res.lines[0],
            page2S[1] != null ? norm(page2S[1]) : res.lines[1],
            page2S[2] != null ? norm(page2S[2]) : res.lines[2]
        };
        res.page3Lines = new String[] {
            page3S[0] != null ? norm(page3S[0]) : res.page2Lines[0],
            page3S[1] != null ? norm(page3S[1]) : res.page2Lines[1],
            page3S[2] != null ? norm(page3S[2]) : res.page2Lines[2]
        };
        int mp = 0;
        if (mpPagesS != null) {
            try { mp = Integer.parseInt(mpPagesS.trim()); } catch (Throwable th) { mp = 0; }
        }
        if (mp == 3 || (mp != 2 && page3S[0] != null)) {
            res.mpPages = 3;
        } else {
            res.mpPages = 2;
        }
        return res;
    }

    public int getParamDebug() {
        return this.paramDebug;
    }

    public int getRpmScaleX100() { return this.rpmScaleX100; }

    public int getSteerScaleX1000() {
        return this.steerScaleX1000;
    }

    public int getSlogReader() {
        return this.slogReader;
    }

    public String getMpRules() {
        return this.mpRulesRaw;
    }

    public int[] getMpKeysList() {
        return this.mpKeysList;
    }

    private static int[] parseIntList(String s) {
        if (s == null) return new int[0];
        int[] tmp = new int[s.length() + 1];
        int n = 0;
        int st = 0;
        while (st <= s.length()) {
            int cm = s.indexOf(',', st);
            String part = (cm < 0) ? s.substring(st) : s.substring(st, cm);
            String t = part.trim();
            if (t.length() > 0) {
                try {
                    tmp[n++] = Integer.parseInt(t);
                } catch (Throwable th) {
                }
            }
            if (cm < 0) break;
            st = cm + 1;
        }
        int[] out = new int[n];
        for (int i = 0; i < n; i++) out[i] = tmp[i];
        return out;
    }

    public int getMpKey2() {
        return this.mpKey2;
    }

    public int getMpLogKeys() {
        return this.mpLogKeys;
    }

    public boolean isSmartRadio() { return this.smartRadio != 0; }

    public int getMpPages() { return this.mpPages; }

    public int getMpEnable() {
        return this.mpEnable;
    }

    public int getMpKey() {
        return this.mpKey;
    }

    public String getMpMode() {
        return this.mpMode;
    }

    public int getLsgProbe() {
        return this.lsgProbe;
    }

    public String getLsgSetHmi() {
        return this.lsgSetHmi;
    }

    public String getWireLayout() {
        return this.wireLayout;
    }

    public int getFsgHandle() {
        return this.fsgHandle;
    }

    public int getDpWatch() {
        return this.dpWatch;
    }

    public int getPhoneEnable() {
        return this.phoneEnable;
    }

    public int getPhoneOpState() {
        return this.phoneOpState;
    }

    public String getPhoneLine(int i) {
        if (i < 0 || i > 3) {
            return "stock";
        }
        return this.phoneLines[i];
    }

    public String getAutoTest() {
        return this.autoTest;
    }

    public String getLine4() {
        return this.line4;
    }

    public boolean isLine4Overridden() {
        return this.line4 != null && this.line4.length() > 0 && !this.line4.equalsIgnoreCase("stock");
    }

    public int getQiType() {
        return this.qiType;
    }

    public int getInfoState() {
        return this.infoState;
    }

    public int getNavOpState() {
        return this.navOpState;
    }

    public int getForceSourceType() {
        return this.forceSourceType;
    }

    public int getForceSourceRef() {
        return this.forceSourceRef;
    }

    /** Token for ActiveSourceName override (config key source_name=...) or null. */
    public int getPiType() {
        return this.piType;
    }

    public int getSiType() {
        return this.siType;
    }

    public int getForceOpState() {
        return this.forceOpState;
    }

    public String getLabelsMode() {
        return this.labelsMode;
    }

    public boolean isLatinLabel(String key) {
        if (this.labelsMode.equals("latin")) {
            return true;
        }
        if (this.labelsMode.equals("ru")) {
            return false;
        }
        // auto: oil keeps Russian ("Масло" verified legible on cluster), others Latin
        return !"oil".equals(key) && !"oil50".equals(key);
    }

    public int getTiType() {
        return this.tiType;
    }

    public String getSourceNameToken() {
        return this.sourceNameToken;
    }

    public boolean hasOverride() {
        return this.isOverridden(0) || this.isOverridden(1) || this.isOverridden(2);
    }

    public boolean isOverridden(int i) {
        String s = getLine(i);
        return s != null && s.length() > 0;
    }

    public String getLine(int i) {
        if (i < 0 || i > 2) {
            return "stock";
        }
        if (this.mpEnable != 0) {
            int pg = MpTrigger.currentPage;
            if (pg >= this.mpPages || pg < 0) {
                pg = 0;
            }
            if (pg == 2) {
                return this.page3Lines[i];
            }
            if (pg == 1) {
                return this.page2Lines[i];
            }
        }
        return this.lines[i];
    }
}
