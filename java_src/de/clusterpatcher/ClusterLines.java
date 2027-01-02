package de.clusterpatcher;

import de.vw.mib.bap.mqbpq.common.api.stages.BAPStageContext;

/**
 * ClusterPatcher: renders the three lines of the PQ instrument-cluster "Sound" menu
 * (BAP AudioSD CurrentStationInfo_Status.infotext_1..3) from a small set of sources.
 *
 * Java 1.3 source (the J9 on the unit needs class files <= 47.0). Never throws.
 */
public final class ClusterLines {
    // ASL datapool property ids (generated.de.vw.mib.asl.internal.car.*PropertyManager)
    public static final int ALTITUDE = 10443;
    public static final int STEERING_ANGLE = 10444;            // DSI wheelAngle / 15 = degrees
    public static final int COMPASS_VALUE = 10445;
    public static final int BC_OIL_TEMPERATURE_VALUE = 10535;  // deg C
    public static final int OIL_TEMPERATURE_VALID = 10537;     // true for 50..150 deg C
    public static final int BC_COOLANT_TEMPERATURE_VALUE = 10538; // deg C
    public static final int BC_COOLANT_TEMPERATURE_VALID = 10540; // true for 50..130 deg C

    private ClusterLines() {
    }

    /**
     * Thin null-safe wrapper around the ASL datapool. Accepts the mqbpq BAPStageContext
     * (has getInteger/getBoolean) or anything else (mqbab2 context) -> finds the global
     * ASLDatapool reflectively from ServiceManager.aslPropertyManager once.
     */
    public static final class Pool {
        private static Object sharedDataPool = null;
        private static boolean tried = false;
        private final de.vw.mib.bap.mqbpq.common.api.stages.BAPStageContext ctx;
        private final Object dp;

        public Pool(Object ctx) {
            if (ctx instanceof de.vw.mib.bap.mqbpq.common.api.stages.BAPStageContext) {
                this.ctx = (de.vw.mib.bap.mqbpq.common.api.stages.BAPStageContext) ctx;
                this.dp = null;
            } else {
                this.ctx = null;
                this.dp = getSharedDataPool();
            }
        }

        private static Object getSharedDataPool() {
            synchronized (Pool.class) {
                if (tried) {
                    return sharedDataPool;
                }
                tried = true;
                try {
                    Object apm = de.vw.mib.asl.framework.internal.framework.ServiceManager.aslPropertyManager;
                    if (apm == null) {
                        return null;
                    }
                    if (apm instanceof de.vw.mib.datapool.ASLDatapool) {
                        sharedDataPool = apm;
                        return sharedDataPool;
                    }
                    Class c = apm.getClass();
                    while (c != null && sharedDataPool == null) {
                        java.lang.reflect.Field[] fs = c.getDeclaredFields();
                        for (int i = 0; i < fs.length; i++) {
                            try {
                                fs[i].setAccessible(true);
                                Object v = fs[i].get(apm);
                                if (v instanceof de.vw.mib.datapool.ASLDatapool) {
                                    sharedDataPool = v;
                                    break;
                                }
                            } catch (Throwable t) {
                            }
                        }
                        c = c.getSuperclass();
                    }
                } catch (Throwable t) {
                    sharedDataPool = null;
                }
                return sharedDataPool;
            }
        }

        public int getInt(int id, int def) {
            try {
                if (this.ctx != null) {
                    return this.ctx.getInteger(id, def);
                }
                if (this.dp != null) {
                    return ((de.vw.mib.datapool.ASLDatapool) this.dp).getInteger(id, def);
                }
            } catch (Throwable t) {
            }
            return def;
        }

        public boolean getBool(int id, boolean def) {
            try {
                if (this.ctx != null) {
                    return this.ctx.getBoolean(id, def);
                }
                if (this.dp != null) {
                    return ((de.vw.mib.datapool.ASLDatapool) this.dp).getBoolean(id, def);
                }
            } catch (Throwable t) {
            }
            return def;
        }

        public String getStr(int id, String def) {
            try {
                String s = null;
                if (this.ctx != null) {
                    s = this.ctx.getString(id, def);
                } else if (this.dp != null) {
                    s = ((de.vw.mib.datapool.ASLDatapool) this.dp).getString(id, def);
                }
                return s != null ? s : def;
            } catch (Throwable t) {
            }
            return def;
        }
    }

    /**
     * Media values already pulled from the stage: the getters (getCurrentTitle/Artist/Album) are
     * protected on CurrentStationInfoStage and therefore not reachable from this package.
     */
    public static final class Media {
        public final String title;
        public final String artist;
        public final String album;
        public final int connType;   // 1 MirrorLink, 2 CarPlay, 3 Android Auto, 4 CarLife
        public final String stock1;      // stock main line (radio: station name or frequency)
        public final String stock2;      // stock line 2
        public final String stock3;      // stock line 3
        public final String stock4;      // stock line 4 (mqbab2 radio: RDS artist)
        public final String rdsTitle;    // RDS RadioText / RadioText+ title from RadioService
        public final String rdsArtist;   // RDS RadioText+ artist from RadioService (or stock4 on radio)
        public final String radioStation; // explicit radio station name / frequency string
        // Optional smart stock extras (set by shadows when source is radio; non-final defaults keep ctor compat)
        public boolean radioActive = false;
        public String pureStationName = "";
        public String pureFreqText = "";
        public long freqKey = 0L;
        public String rawRadioText = "";
        public boolean noSource = false;

        public Media(String title, String artist, String album, int connType) {
            this(title, artist, album, connType, "", "", "", "", "", "", "");
        }

        public Media(String title, String artist, String album, int connType,
                     String stock1, String stock2, String stock3, String stock4,
                     String rdsTitle, String rdsArtist, String radioStation) {
            this.title = title != null ? title : "";
            this.artist = artist != null ? artist : "";
            this.album = album != null ? album : "";
            this.connType = connType;
            this.stock1 = stock1 != null ? stock1 : "";
            this.stock2 = stock2 != null ? stock2 : "";
            this.stock3 = stock3 != null ? stock3 : "";
            this.stock4 = stock4 != null ? stock4 : "";
            this.rdsTitle = rdsTitle != null ? rdsTitle : "";
            this.rdsArtist = rdsArtist != null ? rdsArtist : "";
            this.radioStation = radioStation != null ? radioStation : "";
        }

        public String effArtist() {
            if (this.radioActive && this.rawRadioText != null && this.rawRadioText.length() > 0 && this.rdsArtist.length() > 0) return this.rdsArtist;
            return this.artist.length() > 0 ? this.artist : this.rdsArtist;
        }

        public String effTitle() {
            if (this.radioActive && this.rawRadioText != null && this.rawRadioText.length() > 0 && this.rdsTitle.length() > 0) return this.rdsTitle;
            return this.title.length() > 0 ? this.title : this.rdsTitle;
        }

        /** "Artist - Title" (whichever parts exist), falling back to media then radio strings. */
        private boolean isStationOrFreqStr(String s) {
            if (s == null) return true;
            String t = s.trim();
            if (t.length() == 0) return true;
            String ps = this.pureStationName != null ? this.pureStationName.trim() : "";
            String rs = this.radioStation != null ? this.radioStation.trim() : "";
            String pf = this.pureFreqText != null ? this.pureFreqText.trim() : "";
            if (ps.length() > 0 && t.equalsIgnoreCase(ps)) return true;
            if (rs.length() > 0 && t.equalsIgnoreCase(rs)) return true;
            if (pf.length() > 0 && t.equalsIgnoreCase(pf)) return true;
            return false;
        }

        /** Smart radio fallback (smart_radio=1): real track title or frequency (never duplicate station name). */
        public String smartRadioTitle() {
            if (!this.isStationOrFreqStr(this.rdsTitle)) return this.rdsTitle.trim();
            if (!this.isStationOrFreqStr(this.title)) return this.title.trim();
            return (this.pureFreqText != null && this.pureFreqText.length() > 0) ? this.pureFreqText : "";
        }

        /** Smart radio artist fallback: real artist or blank line (never duplicate station name or title/frequency). */
        public String smartRadioArtist() {
            String shown = this.smartRadioTitle();
            String a1 = (this.rdsArtist != null) ? this.rdsArtist : "";
            if (!this.isStationOrFreqStr(a1) && !a1.trim().equalsIgnoreCase(shown)) return a1.trim();
            String a2 = (this.artist != null) ? this.artist : "";
            if (!this.isStationOrFreqStr(a2) && !a2.trim().equalsIgnoreCase(shown)) return a2.trim();
            return "";
        }

        public String track() {
            String t = effTitle();
            String a = effArtist();
            if (a.length() > 0 && t.length() > 0) {
                return a + " - " + t;
            }
            return t.length() > 0 ? t : a;
        }

        public String mainStockLine() {
            return this.stock1.length() > 0 ? this.stock1 : (this.radioStation.length() > 0 ? this.radioStation : this.title);
        }
    }

    /**
     * Returns the text for one config token, or null when the stock line must be kept.
     * Tokens: stock, empty, oil, coolant, steer, altitude, compass, title, artist, album,
     * track, carplay, text:&lt;literal&gt;.
     */
    /** Strips Unicode Private Use Area icons (0xE000-0xF8FF, e.g. stock 0xF85C freq icon -> square on PQ), controls, FFFD and trims outer spaces. Java 1.0 APIs. */
    /** Maps one VW MonospaceConstants PUA char to plain readable text, or null to drop unknown PUA/control chars. */
    /** Maps one VW MonospaceConstants PUA char to plain readable text, or null to drop unknown PUA/control chars. */
    /** Maps one VW MonospaceConstants PUA char to plain readable text, or null to drop unknown PUA/control chars. */
    private static String monospaceCharText(char ch) {
        // Cluster PUA icons/symbols live below 0xF800 (e.g. U+E009 ellipsis, U+E07C USB icon on PQ) or above Monospace band;
        // keep them intact so cluster can draw its native icons (only HMI Monospace 0xF800..0xF8FF icons are mapped/dropped below).
        if (ch < 0xF800) {
            return String.valueOf(ch);
        }
        // 7-segment digits 0xF810..0xF819 -> ASCII digits
        if (ch >= 0xF810 && ch <= 0xF819) {
            return String.valueOf((char) ('0' + (ch - 0xF810)));
        }
        switch (ch) {
            case 0xF85C: case 0xF848: return "\u041c\u0413\u0446"; // STRING_MHZ_RU / DE -> МГц
            case 0xF85D: case 0xF849: return "\u043a\u0413\u0446"; // STRING_KHZ_RU / DE -> кГц
            case 0xF84A: return "FM";
            case 0xF84B: return "AM";
            case 0xF870: return "\u043a\u043c";                     // STRING_KM_RU -> км
            case 0xF86F: return "km";
            case 0xF843: return "m";
            case 0xF875: case 0xF876: return "mi";
            case 0xF87F: case 0xF880: return "\u0447";                // STRING_H_RU/DE -> ч
            case 0xF8B0: return "\u00b0";                           // CHAR_DEGREES -> °
            case 0xF873: case 0xF874: return "\u00b0C";               // CHAR_CELSIUS -> °C
            case 0xF871: case 0xF872: return "\u00b0F";               // CHAR_FAHRENHEIT -> °F
            case 0xF84D: return "AM";
            case 0xF84E: return "PM";
            case 0xF851: return "HD";
            case 0xF852: return "HD1";
            case 0xF820: case 0xF821: return " ";                     // monospace space / minimal space
            case 0xF81A: return ":";
            case 0xF81B: return ".";
            case 0xF81C: return "-";
            default: return null;
        }
    }

    /** Translates known VW MonospaceConstants PUA unit glyphs to plain text, drops unknown PUA/icons & controls, trims outer spaces. */
    public static String cleanPqText(String s) {
        try {
            if (s == null) return "";
            StringBuffer b = new StringBuffer(s.length() + 8);
            for (int i = 0; i < s.length(); i++) {
                char ch = s.charAt(i);
                if (ch >= 0xE000 && ch <= 0xF8FF) {
                    String rep = monospaceCharText(ch);
                    if (rep != null) {
                        // avoid double space if preceding char is already a space and rep starts with space (our reps have no leading space)
                        b.append(rep);
                    }
                    continue;
                }
                if (ch < 32 || (ch >= 127 && ch <= 159) || ch == 0xFFFD) {
                    continue;
                }
                b.append(ch);
            }
            String r = b.toString();
            // collapse runs of multiple spaces to one space (in case icon mapping produced adjacent spaces)
            StringBuffer sbc = new StringBuffer(r.length());
            boolean prevSpace = false;
            for (int i = 0; i < r.length(); i++) {
                char ch = r.charAt(i);
                if (ch == ' ') {
                    if (!prevSpace) sbc.append(' ');
                    prevSpace = true;
                } else {
                    sbc.append(ch);
                    prevSpace = false;
                }
            }
            String q = sbc.toString();
            int st = 0, en = q.length();
            while (st < en && q.charAt(st) == ' ') st++;
            while (en > st && q.charAt(en - 1) == ' ') en--;
            return st == 0 && en == q.length() ? q : q.substring(st, en);
        } catch (Throwable t) {
            return s != null ? s : "";
        }
    }

    private static long lastRadioFreqKey = 0L;
    private static long lastFreqChangeMs = 0L;
    private static boolean freqTrackerInit = false;
    private static final long STOCK_FREQ_HOLD_MS = 6000L;

    public static synchronized void resetStockTrackerForTest() {
        lastRadioFreqKey = 0L;
        lastFreqChangeMs = 0L;
        freqTrackerInit = false;
    }

    /** Smart stock ("Сейчас играет"): on radio show station name normally and frequency only for ~6s after frequency change; on media main stock line. */
    private static boolean sameTxt(String a, String b) {
        String sa = a != null ? a.trim() : "";
        String sb = b != null ? b.trim() : "";
        if (sa.length() == 0 || sb.length() == 0) return false;
        return sa.equalsIgnoreCase(sb);
    }

    public static synchronized String smartStockLine(Media media, long nowMs) {
        return smartStockLine(media, nowMs, false);
    }

    /** Smart stock with optional title dedupe on media (SD/USB/BT): when title token is also shown on page,
     * stock must not repeat the track title -> use album (if distinct from title/artist) or blank line. */
    public static synchronized String smartStockLine(Media media, long nowMs, boolean dedupeTitleOnMedia) {
        if (media == null) return "";
        if (media.noSource) return "\u041d\u0435 \u0438\u0441\u043f\u043e\u043b\u043d.";
        if (!media.radioActive) {
            if (!dedupeTitleOnMedia) {
                // Never fall back to stale FM station name (radioStation like Relax FM) on non-radio source
                if (media.stock1.length() > 0) return media.stock1;
                return media.title.length() > 0 ? media.title : "";
            }
            String titleShown = media.effTitle();
            String artistShown = media.effArtist();
            String c1 = media.stock1 != null ? media.stock1 : "";
            if (c1.trim().length() > 0 && !c1.trim().equalsIgnoreCase(titleShown != null ? titleShown.trim() : "")) {
                return c1;
            }
            // stock1 duplicates title (typical SD/USB layout) -> try album, then stock3 if distinct
            String a1 = media.album != null ? media.album.trim() : "";
            if (a1.length() > 0 && !sameTxt(a1, titleShown) && !sameTxt(a1, artistShown)) return a1;
            String a2 = media.stock3 != null ? media.stock3.trim() : "";
            if (a2.length() > 0 && !sameTxt(a2, titleShown) && !sameTxt(a2, artistShown) && !sameTxt(a2, a1)) return a2;
            return "";
        }
        long key = media.freqKey != 0L ? media.freqKey : (long) media.pureFreqText.hashCode();
        if (!freqTrackerInit) {
            freqTrackerInit = true;
            lastRadioFreqKey = key;
            lastFreqChangeMs = nowMs - STOCK_FREQ_HOLD_MS - 1L;
        } else if (key != lastRadioFreqKey) {
            lastRadioFreqKey = key;
            lastFreqChangeMs = nowMs;
        }
        if (nowMs - lastFreqChangeMs < STOCK_FREQ_HOLD_MS && nowMs >= lastFreqChangeMs && media.pureFreqText.length() > 0) {
            return media.pureFreqText;
        }
        if (media.pureStationName.length() > 0) {
            return media.pureStationName;
        }
        return media.pureFreqText.length() > 0 ? media.pureFreqText : media.mainStockLine();
    }

    private static final String[] ICON_STRIP_LABELS = {
        "Запас: ", "Range: ", "Ср: ", "Avg: ", "Скор: ", "Spd: ", "Масло: ", "ОЖ: ", "Обороты: ", "RPM: ",
        "Снаружи: ", "Out: ", "Руль: ", "Пробег: ", "Время: ", "Temp: ", "Cool: ", "Ост: ",
        "АКБ: ", "Bat: ", "Надд: ", "Boost: ", "Давл: ", "MAP: ", "Oil: ", "Wheel: ", "Trip: ", "Ген: ", "Gen: ", "Мом: ", "Torq: ", "Мощ: ", "Pow: ", "Бок: ", "Lat: "
    };

    private static String stripLabelPrefix(String s) {
        if (s == null) return "";
        for (int i = 0; i < ICON_STRIP_LABELS.length; i++) {
            if (s.startsWith(ICON_STRIP_LABELS[i])) return s.substring(ICON_STRIP_LABELS[i].length());
        }
        return s;
    }

    private static final String[] UNIT_SUFFIXES = {
        " л/100", " l/100", " км/ч", " km/h", " °C", " км", " km", " бар", " bar", " В", " V", " мин", " min", "°C", "°", " об/мин", " rpm", " %", " Нм", " Nm", " кВт", " kW", " g"
    };

    private static String stripUnitsSuffix(String s) {
        if (s == null || s.length() == 0) return "";
        for (int i = 0; i < UNIT_SUFFIXES.length; i++) {
            String u = UNIT_SUFFIXES[i];
            if (s.length() > u.length() && s.endsWith(u)) {
                char prev = s.charAt(s.length() - u.length() - 1);
                if (Character.isDigit(prev)) return s.substring(0, s.length() - u.length());
            }
        }
        return s;
    }

    private static String iconCharFromHex(String hexPart) {
        try {
            if (hexPart == null || hexPart.length() == 0 || hexPart.length() > 4) return "";
            int code = Integer.parseInt(hexPart, 16);
            if (code < 32 || code > 0xFFFF) return "";
            return String.valueOf((char) code);
        } catch (Throwable t) {
            return "";
        }
    }

    public static String render(String token, Pool pool, Media media, int audioComponent) {
        return renderDepth(token, pool, media, audioComponent, 0);
    }

    private static String decodeUtf8Hex(String hx) {
        try {
            if (hx == null || (hx.length() % 2) != 0 || hx.length() > 8192) return "";
            int n = hx.length() / 2;
            byte[] b = new byte[n];
            for (int i = 0; i < n; i++) {
                int hi = Character.digit(hx.charAt(i * 2), 16);
                int lo = Character.digit(hx.charAt(i * 2 + 1), 16);
                if (hi < 0 || lo < 0) return "";
                b[i] = (byte) ((hi << 4) | lo);
            }
            return new String(b, 0, n, "UTF-8");
        } catch (Throwable t) {
            return "";
        }
    }

    private static String renderIconBody(String iconHex, String bodyHex, Pool pool, Media media, int audioComponent, int depth) {
        try {
            if (iconHex == null || iconHex.length() == 0 || iconHex.length() > 4) return "";
            int code = Integer.parseInt(iconHex, 16);
            if (code < 0 || code > 0xFFFF) return "";
            String bodyTok = decodeUtf8Hex(bodyHex);
            String rb = renderDepth(bodyTok, pool, media, audioComponent, depth + 1);
            return String.valueOf((char) code) + " " + (rb == null ? "" : rb);
        } catch (Throwable t) {
            return "";
        }
    }

    private static String renderDepth(String token, Pool pool, Media media, int audioComponent, int depth) {
        if (depth > 14) {
            return "";
        }
        if (token == null) {
            return null;
        }
        String t = token.trim();
        if (t.length() == 0) {
            return null;
        }
        if (t.length() > 2 && t.startsWith("t:")) {
            return decodeUtf8Hex(t.substring(2));
        }
        if (t.length() > 2 && t.startsWith("v:")) {
            String innerV = decodeUtf8Hex(t.substring(2));
            String rv = renderDepth(innerV, pool, media, audioComponent, depth + 1);
            return stripLabelPrefix(rv == null ? "" : rv);
        }
        if (t.length() > 2 && t.startsWith("u:")) {
            String innerU = decodeUtf8Hex(t.substring(2));
            String ru = renderDepth(innerU, pool, media, audioComponent, depth + 1);
            return stripUnitsSuffix(stripLabelPrefix(ru == null ? "" : ru));
        }
        if (t.length() > 2 && t.startsWith("w:")) {
            String innerW = decodeUtf8Hex(t.substring(2));
            String rw = renderDepth(innerW, pool, media, audioComponent, depth + 1);
            return stripUnitsSuffix(rw == null ? "" : rw);
        }
        if (t.length() > 2 && t.startsWith("m:")) {
            String bodyM = t.substring(2);
            StringBuffer sbM = new StringBuffer();
            int stM = 0;
            while (stM <= bodyM.length()) {
                int barM = bodyM.indexOf('|', stM);
                String partM = (barM < 0) ? bodyM.substring(stM) : bodyM.substring(stM, barM);
                if (partM.length() > 0) {
                    String rm = renderDepth(partM, pool, media, audioComponent, depth + 1);
                    if (rm != null) sbM.append(rm);
                }
                if (barM < 0) break;
                stM = barM + 1;
            }
            return sbM.toString();
        }
        if (t.length() > 2 && t.startsWith("a:")) {
            int c2 = t.indexOf(':', 2);
            if (c2 > 2) {
                String innerA = decodeUtf8Hex(t.substring(2, c2));
                String innerB = decodeUtf8Hex(t.substring(c2 + 1));
                String ra = renderDepth(innerA, pool, media, audioComponent, depth + 1);
                String rb = renderDepth(innerB, pool, media, audioComponent, depth + 1);
                return (ra == null ? "" : ra) + (rb == null ? "" : rb);
            }
            return "";
        }
        if (t.length() > 4 && (t.startsWith("i:") || t.startsWith("s:"))) {
            int ci2 = t.indexOf(':', 2);
            if (ci2 > 2) {
                return renderIconBody(t.substring(2, ci2), t.substring(ci2 + 1), pool, media, audioComponent, depth + 1);
            }
            return "";
        }
        if (t.length() > 5 && t.substring(0, 5).equalsIgnoreCase("text:")) {
            return t.substring(5);
        }
        if (t.length() > 6 && t.substring(0, 5).equalsIgnoreCase("icon:")) {
            return iconCharFromHex(t.substring(5));
        }
        if (t.length() > 4 && t.substring(0, 3).equalsIgnoreCase("ic:")) {
            int colon2 = t.indexOf(':', 3);
            if (colon2 > 3 && colon2 + 1 < t.length()) {
                String ic = iconCharFromHex(t.substring(3, colon2));
                String baseTok = t.substring(colon2 + 1);
                if (ic.length() == 0) return renderDepth(baseTok, pool, media, audioComponent, depth + 1);
                if (baseTok.toLowerCase().startsWith("ic:") || baseTok.toLowerCase().startsWith("icon:")) return ic;
                String val = renderDepth(baseTok, pool, media, audioComponent, depth + 1);
                if (val == null) val = "";
                String body = stripLabelPrefix(val);
                return body.length() > 0 ? (ic + " " + body) : ic;
            }
        }
        String lc = t.toLowerCase();
        if (lc.equals("stock")) {
            boolean titleAlsoOnPage = false;
            ClusterConfig cfgSt = ClusterConfig.get();
            if (cfgSt != null) {
                for (int li = 0; li < 3; li++) {
                    String lt = cfgSt.getLine(li);
                    if (lt != null && lt.indexOf("title") >= 0) { titleAlsoOnPage = true; break; }
                }
            }
            return smartStockLine(media, System.currentTimeMillis(), titleAlsoOnPage);
        }
        if (lc.equals("stock1")) {
            return media.stock1.length() > 0 ? media.stock1 : media.mainStockLine();
        }
        if (lc.equals("stock2")) {
            return media.stock2;
        }
        if (lc.equals("stock3")) {
            return media.stock3;
        }
        if (lc.equals("stock4")) {
            return media.stock4.length() > 0 ? media.stock4 : media.rdsArtist;
        }
        if (lc.equals("radio") || lc.equals("station")) {
            String rs = media.radioStation.length() > 0 ? media.radioStation : media.mainStockLine();
            return rs;
        }
        if (lc.equals("rds_title") || lc.equals("rdstitle")) {
            return media.rdsTitle;
        }
        if (lc.equals("rds_artist") || lc.equals("rdsartist")) {
            return media.rdsArtist;
        }
        if (lc.equals("empty")) {
            return "";
        }
        ClusterConfig cfgL = ClusterConfig.get();
        boolean oilLat = cfgL != null && cfgL.isLatinLabel(lc);
        if (lc.equals("oil")) {
            String ol = oilLat ? "Oil: " : "Масло: ";
            if (RawTemps.hasOil()) {
                float raw = RawTemps.oilValue();
                if (raw > -35f && raw < 200f) {
                    int v = Math.round(raw);
                    return ol + v + " °C";
                }
            }
            if (pool.getBool(OIL_TEMPERATURE_VALID, false)) {
                return ol + pool.getInt(BC_OIL_TEMPERATURE_VALUE, 0) + " °C";
            }
            return ol + "--";
        }
        if (lc.equals("oil50")) {
            String ol2 = oilLat ? "Oil: " : "Масло: ";
            if (pool.getBool(OIL_TEMPERATURE_VALID, false)) {
                return ol2 + pool.getInt(BC_OIL_TEMPERATURE_VALUE, 0) + " °C";
            }
            return ol2 + "--";
        }
        if (lc.equals("range")) {
            return BCData.rangeText(cfgL == null || cfgL.isLatinLabel("range"));
        }
        if (lc.equals("cons1")) {
            return BCData.consText(false, cfgL == null || cfgL.isLatinLabel("cons1"));
        }
        if (lc.equals("cons2")) {
            return BCData.consText(true, cfgL == null || cfgL.isLatinLabel("cons2"));
        }
        if (lc.equals("speed1")) {
            return BCData.speedText(false, cfgL == null || cfgL.isLatinLabel("speed1"));
        }
        if (lc.equals("speed2")) {
            return BCData.speedText(true, cfgL == null || cfgL.isLatinLabel("speed2"));
        }
        boolean cLat = cfgL != null && cfgL.isLatinLabel(lc);
        if (lc.equals("coolant")) {
            String cl = cLat ? "Cool: " : "ОЖ: ";
            if (CanReader.hasCoolant()) {
                return cl + CanReader.coolantRounded() + " °C";
            }
            if (pool.getBool(BC_COOLANT_TEMPERATURE_VALID, false)) {
                return cl + pool.getInt(BC_COOLANT_TEMPERATURE_VALUE, 0) + " °C";
            }
            return cl + "--";
        }
        if (lc.equals("volt")) {
            String vl = cLat ? "Bat: " : "АКБ: ";
            if (CanReader.hasVolt()) return vl + CanReader.fmt1(CanReader.volt()) + (cLat ? " V" : " В");
            return vl + "--";
        }
        if (lc.equals("map")) {
            String ml = cLat ? "MAP: " : "Давл: ";
            if (CanReader.hasMap()) return ml + CanReader.fmt2(CanReader.mapAbs()) + (cLat ? " bar" : " бар");
            return ml + "--";
        }
        if (lc.equals("dfm")) {
            String dl = cLat ? "Gen: " : "Ген: ";
            if (CanReader.hasDfm()) return dl + Math.round(CanReader.dfmPct()) + " %";
            return dl + "--";
        }
        if (lc.equals("torque")) {
            String tl = cLat ? "Torq: " : "Мом: ";
            if (CanReader.hasTorque()) return tl + Math.round(CanReader.torqueNm()) + (cLat ? " Nm" : " Нм");
            return tl + "--";
        }
        if (lc.equals("power")) {
            String pl = cLat ? "Pow: " : "Мощ: ";
            if (CanReader.hasPower()) return pl + CanReader.fmt1(CanReader.powerKw()) + (cLat ? " kW" : " кВт");
            return pl + "--";
        }
        if (lc.equals("latg")) {
            String gl = cLat ? "Lat: " : "Бок: ";
            if (CanReader.hasLatG()) return gl + CanReader.fmt2(CanReader.latG()) + " g";
            return gl + "--";
        }
        if (lc.equals("oilcan")) {
            String olc = cLat ? "Oil: " : "Масло: ";
            if (CanReader.hasOilCan()) return olc + Math.round(CanReader.oilCanC()) + " °C";
            return olc + "--";
        }
        if (lc.equals("rpmcan")) {
            String rcl = cLat ? "RPM: " : "Обороты: ";
            if (CanReader.hasRpmCan()) return rcl + CanReader.rpmCanRounded() + (cLat ? " rpm" : " об/мин");
            return rcl + "--";
        }
        if (lc.equals("steer")) {
            // 10444 is coarse 6-degree bar step (raw/15) for Offroad display; prefer raw DSICarVehicleStates wheelAngle*0.4 deg
            int deg;
            if (VehicleStatesSub.hasRecentRaw(15000L)) {
                int scale = (cfgL != null) ? cfgL.getSteerScaleX1000() : 1000;
                deg = VehicleStatesSub.computeSteerDegrees(VehicleStatesSub.getRawWheelAngle(), scale);
            } else {
                deg = pool.getInt(STEERING_ANGLE, 0) * 6;
            }
            return (cLat ? "Wheel: " : "Руль: ") + deg + "°";
        }
        if (lc.equals("rpm")) {
            int rv = VehicleStatesSub.getRawEngineRpm();
            if (!VehicleStatesSub.hasRecentRaw(15000L)) return (cLat ? "RPM: " : "Обороты: ") + "--";
            int sc = (cfgL != null) ? cfgL.getRpmScaleX100() : 100;
            return (cLat ? "RPM: " : "Обороты: ") + String.valueOf((int)(((long)rv * (long)sc + 50L) / 100L)) + (cLat ? " rpm" : " об/мин");
        }
        if (lc.equals("altitude")) {
            return (cLat ? "Alt: " : "Высота: ") + pool.getInt(ALTITUDE, 0) + (cLat ? " m" : " м");
        }
        if (lc.equals("compass")) {
            return (cLat ? "Comp: " : "Компас: ") + pool.getInt(COMPASS_VALUE, 0) + "°";
        }
        if (lc.equals("title")) {
            // Smart radio title is built-in default on radio (no config flag needed):
            // real track title or frequency, never a duplicate of station name.
            if (media != null && media.radioActive) return media.smartRadioTitle();
            return media.effTitle();
        }
        if (lc.equals("artist")) {
            // Smart radio artist: real artist or blank line (never station name/title duplicate).
            if (media != null && media.radioActive) return media.smartRadioArtist();
            return media.effArtist();
        }
        if (lc.equals("album")) {
            return media.album;
        }
        if (lc.equals("track")) {
            if (media.radioActive && media.rawRadioText != null && media.rawRadioText.length() > 0) {
                return media.rawRadioText;
            }
            String trk = media.track();
            if (trk.length() == 0) {
                // Fallback to current source's main stock line (not stale FM station from RadioService)
                trk = (media.stock1.length() > 0) ? media.stock1 : media.radioStation;
            }
            return trk;
        }
        if (lc.equals("trip_dist") || lc.equals("tripdist")) {
            return BCData.tripDistText(cfgL == null || cfgL.isLatinLabel("trip_dist"));
        }
        if (lc.equals("trip_time") || lc.equals("triptime")) {
            return BCData.tripTimeText(cfgL == null || cfgL.isLatinLabel("trip_time"));
        }
        if (lc.equals("carplay")) {
            if (media.connType == 2) {
                String tr = media.track();
                return tr.length() > 0 ? ("CarPlay: " + tr) : "Apple CarPlay";
            }
            return "";
        }
        if (lc.equals("out_temp") || lc.equals("outside")) {
            int raw = pool.getInt(1614, 0);      // OUTSIDE_TEMPERATURE in 0.1 deg C
            boolean okT = pool.getBool(1677, false);
            String olab = cLat ? "Out: " : "Снаружи: ";
            if (!okT && raw == 0) {
                return olab + "--";
            }
            return olab + fmtDeci(raw) + " °C";
        }
        if (lc.equals("speed") || lc.equals("vspeed")) {
            int v = pool.getInt(1595, 0);        // CURRENT_VELOCITY km/h
            if (v < 0 || v > 400) v = 0;
            return cLat ? ("Spd: " + v + " km/h") : ("Скор: " + v + " км/ч");
        }
        if (lc.equals("tank") || lc.equals("fuel")) {
            int v = pool.getInt(10607, -1);
            if (v < 0) v = pool.getInt(10135, -1);
            calibLog("tank", "10607=" + pool.getInt(10607, -999) + " 10135=" + pool.getInt(10135, -999));
            return "Fuel: " + (v >= 0 ? String.valueOf(v) : "--");
        }
        if (lc.equals("boost")) {
            String bl = cLat ? "Boost: " : "Надд: ";
            if (CanReader.hasBoost()) {
                return bl + CanReader.fmt2(CanReader.boostRel()) + (cLat ? " bar" : " бар");
            }
            int bv = pool.getInt(10397, 0);
            calibLog("boost", "raw=" + bv + " unit=" + pool.getInt(10399, -1) + " ok=" + pool.getBool(10400, false));
            if (bv < 0 || bv > 450) bv = 0;
            return bl + fmtCenti(bv);
        }
        if (lc.equals("power")) {
            int pv = pool.getInt(10394, 0);
            calibLog("power", "v=" + pv + " unit=" + pool.getInt(10395, -1) + " ok=" + pool.getBool(10396, false));
            return "Pwr: " + pv;
        }
        if (lc.equals("g_meter")) {
            int gv = pool.getInt(10401, 0);      // lateral+longitudinal g magnitude * 100
            if (gv < 0) gv = 0;
            return "G: " + fmtCenti(gv);
        }
        if (lc.equals("oil_level")) {
            int olv = pool.getInt(10256, -1);
            calibLog("oil_level", "lv=" + olv + " warn=" + pool.getInt(10257, -1) + " avail=" + pool.getBool(10588, false));
            return "OilLv: " + (olv >= 0 ? String.valueOf(olv) : "--");
        }
        if (lc.equals("oil_refill")) {
            int rf = pool.getInt(10258, -1);
            calibLog("oil_refill", "ml=" + rf + " unit=" + pool.getInt(10584, -1));
            return "Add: " + (rf >= 0 ? String.valueOf(rf) + " ml" : "--");
        }
        if (lc.equals("blink")) {
            int bv = pool.getInt(10260, 0);
            return "Blink: " + bv;
        }
        // unknown token: keep the stock text
        return null;
    }

    private static java.util.Hashtable calibLast = new java.util.Hashtable();

    private static void calibLog(String key, String val) {
        try {
            Object prev = calibLast.get(key);
            if (prev == null || !prev.equals(val)) {
                calibLast.put(key, val);
                Diag.log("CALIB " + key + ": " + val);
            }
        } catch (Throwable t) {
        }
    }

    /** Format tenths (164 -> "16.4", -35 -> "-3.5") without locale float strings. */
    static String fmtDeci(int d) {
        int whole = d / 10;
        int frac = d % 10;
        if (frac < 0) frac = -frac;
        String w = String.valueOf(whole);
        if (d < 0 && whole == 0) w = "-0";
        return w + "." + frac;
    }

    /** Format hundredths (145 -> "1.45", 5 -> "0.05") without locale float strings. */
    static String fmtCenti(int c) {
        int whole = c / 100;
        int frac = c % 100;
        if (frac < 0) frac = -frac;
        return whole + "." + (frac < 10 ? "0" : "") + frac;
    }
}
