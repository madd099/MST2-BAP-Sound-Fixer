package de.clusterpatcher;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.util.Hashtable;

/**
 * Special debug-only datapool and vehicle-parameter logger.
 * ACTIVE ONLY when config key param_debug=1 (default 0; written only when user opts into debug log checkbox in GUI).
 *
 * - Registers passive ASLDatapoolObserver on curated ~725 car/HMI datapool IDs (from DpWatch).
 * - Records change stream (per-ID min interval 150 ms, plus exact change counters) into memory buffer,
 *   flushed once per second by a daemon MIN_PRIORITY thread DIRECTLY to USB flash in Diag/param_debug/
 *   (fallback /tsd/var/param_debug if no USB writable). No small RAM-disk rotation loss on 16 GB stick.
 * - Writes full compact CSV snapshots of all watched IDs (int and bool) every 5 s plus human-readable
 *   KEY line (raw oil/cool from RawTemps, datapool oil/cool 10535..10542, speed 1595, steer 10444,
 *   outside 1614/1677, tank 10135/10606/10607, range tokens, active multi-page and active line tokens).
 * - MPKEY and PAGE_SWITCH events from MpTrigger share the chronological stream (EVT lines).
 *
 * Java 1.3 source / Java 1.4 runtime only. Never throws.
 */
public final class ParamLogger implements de.vw.mib.datapool.ASLDatapoolObserver {
    private static final long FILE_MAX = 26214400L;      // 25 MB per file, keep last 4 rotations (max ~125 MB)
    private static final int MAX_ROT = 4;
    private static final long PER_ID_MIN_MS = 150L;      // max ~6-7 lines/s per fast ID
    private static final int MAX_BUF_CHARS = 600000;     // safety cap against RAM buildup if USB stalls

    private static boolean started = false;
    private static ParamLogger self = null;
    private static String outDir = null;

    private de.vw.mib.datapool.ASLDatapool dp = null;
    private int count = 0;
    private int[] ids = null;
    private String[] names = null;
    private long[] lastLogMs = null;
    private int[] chgCnt = null;
    private String[] lastVal = null;
    private final Hashtable idToIdx = new Hashtable();

    private final Object lock = new Object();
    private StringBuffer pending = new StringBuffer(65536);
    private long droppedLines = 0L;
    private String snapPath = null;
    private String chgPath = null;
    private FileOutputStream chgFos = null;
    private FileOutputStream snapFos = null;
    private long lastSnapMs = 0L;

    private static StringBuffer globalEvents = new StringBuffer(8192);

    private ParamLogger() {
    }

    public static void pushEvent(String line) {
        try {
            if (self == null) {
                return;
            }
            synchronized (self.lock) {
                if (self.pending.length() < MAX_BUF_CHARS) {
                    self.pending.append(System.currentTimeMillis()).append(" EVT ").append(line).append('\n');
                } else {
                    self.droppedLines++;
                }
            }
        } catch (Throwable t) {
        }
    }

    public static void tick(ClusterConfig cfg) {
        try {
            int want = cfg != null ? cfg.getParamDebug() : 0;
            if (want == 0) {
                return; // dormant in normal user builds
            }
            if (!started) {
                started = true;
                Thread th = new Thread() {
                    public void run() {
                        try {
                            self = new ParamLogger();
                            if (!self.init()) {
                                started = false;
                                self = null;
                                return;
                            }
                            self.workerLoop();
                        } catch (Throwable t) {
                        }
                    }
                };
                th.setDaemon(true);
                th.setPriority(Thread.MIN_PRIORITY);
                th.start();
            }
        } catch (Throwable t) {
        }
    }

    private static String findWritableUsbDir() {
        // Look for Toolbox USB volume first (/media/mp000..mp011), then any writable /media entry
        for (int i = 0; i <= 11; i++) {
            String base = "/media/mp00" + i;
            if (tryDir(base)) {
                return base;
            }
        }
        try {
            File mroot = new File("/media");
            String[] list = mroot.list();
            if (list != null) {
                for (int i = 0; i < list.length; i++) {
                    if (list[i] == null || list[i].startsWith(".") || list[i].equals("mp000")) {
                        continue;
                    }
                    String cand = "/media/" + list[i];
                    if (tryDir(cand)) {
                        return cand;
                    }
                }
            }
        } catch (Throwable t) {
        }
        return null;
    }

    private static boolean tryDir(String base) {
        try {
            File f = new File(base);
            if (!f.isDirectory()) {
                return false;
            }
            File probe = new File(f, ".cp_dbg_write_test");
            FileOutputStream o = new FileOutputStream(probe, false);
            o.write(65);
            o.close();
            probe.delete();
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    private boolean init() {
        try {
            Object apm = de.vw.mib.asl.framework.internal.framework.ServiceManager.aslPropertyManager;
            if (apm instanceof de.vw.mib.datapool.ASLDatapool) {
                this.dp = (de.vw.mib.datapool.ASLDatapool) apm;
            } else if (apm != null) {
                Class c = apm.getClass();
                while (c != null && this.dp == null) {
                    Field[] fs = c.getDeclaredFields();
                    for (int k = 0; k < fs.length; k++) {
                        try {
                            fs[k].setAccessible(true);
                            Object v = fs[k].get(apm);
                            if (v instanceof de.vw.mib.datapool.ASLDatapool) {
                                this.dp = (de.vw.mib.datapool.ASLDatapool) v;
                                break;
                            }
                        } catch (Throwable t) {
                        }
                    }
                    c = c.getSuperclass();
                }
            }
            if (this.dp == null) {
                return false;
            }

            String base = findWritableUsbDir();
            if (base == null) {
                base = "/tsd/var";
            }
            outDir = base + (base.equals("/tsd/var") ? "/param_debug" : "/Diag/param_debug");
            File d = new File(outDir);
            if (!d.exists()) {
                d.mkdirs();
            }
            this.chgPath = outDir + "/dp_changes.log";
            this.snapPath = outDir + "/snapshots.log";

            String[] idParts = split(DpWatch.ID_STR, ',');
            String[] nmParts = split(DpWatch.NM_STR, '|');
            if (idParts.length != nmParts.length) {
                return false;
            }
            // Merge curated IDs + full automotive datapool ranges (deduplicated via Hashtable)
            Hashtable merged = new Hashtable();
            int maxAdd = idParts.length + 2000;
            int[] allIds = new int[maxAdd];
            String[] allNames = new String[maxAdd];
            int nn = 0;
            for (int i = 0; i < idParts.length; i++) {
                int idv = parseIntSafe(idParts[i], -1);
                if (idv < 0 || merged.get(new Integer(idv)) != null) continue;
                merged.put(new Integer(idv), new Integer(nn));
                allIds[nn] = idv;
                allNames[nn] = nmParts[i];
                nn++;
            }
            for (int idv = 10130; idv <= 10720; idv++) {
                if (merged.get(new Integer(idv)) != null) continue;
                merged.put(new Integer(idv), new Integer(nn));
                allIds[nn] = idv;
                allNames[nn] = "DP_" + String.valueOf(idv);
                nn++;
            }
            for (int idv = 1550; idv <= 1725; idv++) {
                if (merged.get(new Integer(idv)) != null) continue;
                merged.put(new Integer(idv), new Integer(nn));
                allIds[nn] = idv;
                allNames[nn] = "DP_" + String.valueOf(idv);
                nn++;
            }
            this.count = nn;
            this.ids = new int[count];
            this.names = new String[count];
            this.lastLogMs = new long[count];
            this.chgCnt = new int[count];
            this.lastVal = new String[count];
            for (int i = 0; i < count; i++) {
                ids[i] = allIds[i];
                names[i] = allNames[i];
                idToIdx.put(new Integer(ids[i]), new Integer(i));
                minInit(i);
            }

            // Open append streams (never truncate across HMI restarts; append with boot header!)
            this.chgFos = new FileOutputStream(this.chgPath, true);
            this.snapFos = new FileOutputStream(this.snapPath, true);

            StringBuffer hdr = new StringBuffer(131072);
            long t0 = System.currentTimeMillis();
            hdr.append("BOOT t=").append(t0).append(" ids=").append(count).append(" outDir=").append(outDir).append('\n');
            hdr.append("MAP_VERSION v1 id_count=").append(count).append('\n');
            for (int i = 0; i < count; i++) {
                hdr.append("MAP ").append(i).append(' ').append(ids[i]).append(' ').append(names[i]).append('\n');
            }
            String mapHdr = hdr.toString();
            this.chgFos.write(mapHdr.getBytes("UTF-8"));
            this.chgFos.flush();
            this.snapFos.write(("BOOT t=" + t0 + "\n" + mapHdr).getBytes("UTF-8"));
            this.snapFos.flush();

            int okReg = 0;
            for (int i = 0; i < count; i++) {
                try {
                    this.dp.registerObserver(ids[i], (de.vw.mib.datapool.ASLDatapoolObserver) this);
                    okReg++;
                } catch (Throwable t) {
                }
            }
            Diag.log("PARAM_DEBUG active on USB/dir " + outDir + " registered dp observers=" + okReg + "/" + count);
            pushEvent("PARAMLOGGER_INIT okObservers=" + okReg + "/" + count + " dir=" + outDir);
            return true;
        } catch (Throwable t) {
            Diag.log("ParamLogger init failed: " + String.valueOf(t));
            return false;
        }
    }

    private void minInit(int i) {
        lastLogMs[i] = 0L;
        chgCnt[i] = 0;
        lastVal[i] = readVal(ids[i]);
    }

    private static int parseIntSafe(String s, int def) {
        try {
            return Integer.parseInt(s.trim());
        } catch (Throwable t) {
            return def;
        }
    }

    private static String[] split(String s, char sep) {
        String[] tmp = new String[2048];
        int n = 0;
        int st = 0;
        while (st < s.length()) {
            int idx = s.indexOf(sep, st);
            String part = (idx < 0) ? s.substring(st) : s.substring(st, idx);
            if (n >= tmp.length) {
                String[] nt = new String[tmp.length * 2];
                for (int k = 0; k < tmp.length; k++) {
                    nt[k] = tmp[k];
                }
                tmp = nt;
            }
            tmp[n++] = part;
            if (idx < 0) {
                break;
            }
            st = idx + 1;
        }
        String[] r = new String[n];
        for (int i = 0; i < n; i++) {
            r[i] = tmp[i];
        }
        return r;
    }

    private int findIndex(int id) {
        Integer box = (Integer) idToIdx.get(new Integer(id));
        return box == null ? -1 : box.intValue();
    }

    public void datapoolValueChanged(int id) {
        try {
            int i = findIndex(id);
            if (i < 0) {
                return;
            }
            long now = System.currentTimeMillis();
            int cv = 0;
            try { cv = dp.getInteger(id, Integer.MIN_VALUE); } catch (Throwable t) {}
            synchronized (lock) {
                chgCnt[i]++;
            }
            if (now - lastLogMs[i] < PER_ID_MIN_MS) {
                return;
            }
            lastLogMs[i] = now;
            String val = readVal(id);
            synchronized (lock) {
                if (pending.length() < MAX_BUF_CHARS) {
                    pending.append(now).append(' ').append(ids[i]).append(' ')
                        .append(names[i]).append(' ').append(val).append('\n');
                } else {
                    droppedLines++;
                }
            }
        } catch (Throwable t) {
        }
    }

    private String readVal(int id) {
        String s = "?";
        try {
            int iv = dp.getInteger(id, Integer.MIN_VALUE);
            s = (iv == Integer.MIN_VALUE) ? "n" : String.valueOf(iv);
        } catch (Throwable t) {
            s = "n";
        }
        try {
            boolean bv = dp.getBoolean(id, false);
            s = s + "/" + (bv ? "1" : "0");
        } catch (Throwable t) {
            s = s + "/n";
        }
        return s;
    }

    private int readInt(int id, int def) {
        try {
            return dp.getInteger(id, def);
        } catch (Throwable t) {
            return def;
        }
    }

    private boolean readBool(int id, boolean def) {
        try {
            return dp.getBoolean(id, def);
        } catch (Throwable t) {
            return def;
        }
    }

    private void workerLoop() {
        while (true) {
            try {
                Thread.sleep(1000L);
            } catch (InterruptedException ie) {
            }
            try {
                flushOnce(System.currentTimeMillis());
            } catch (Throwable t) {
            }
        }
    }

    private void flushOnce(long now) throws Exception {
        String chunk = null;
        long dropped = 0L;
        synchronized (lock) {
            if (pending.length() > 0 || droppedLines > 0) {
                if (droppedLines > 0) {
                    pending.append(now).append(" DROPPED lines=").append(droppedLines).append('\n');
                    droppedLines = 0L;
                }
                chunk = pending.toString();
                pending.setLength(0);
            }
        }
        if (chunk != null) {
            rotateIfNeeded(chgPath, chgFos);
            // reopen only if rotated
            if (chgFos == null) {
                chgFos = new FileOutputStream(chgPath, true);
            }
            chgFos.write(chunk.getBytes("UTF-8"));
            chgFos.flush();
        }

        if (now - lastSnapMs >= 5000L) {
            lastSnapMs = now;
            writeSnapshot(now);
        }
    }

    private void rotateIfNeeded(String path, FileOutputStream fos) throws Exception {
        if (fos == null) {
            return;
        }
        File f = new File(path);
        if (!f.exists() || f.length() < FILE_MAX) {
            return;
        }
        fos.close();
        for (int k = MAX_ROT - 1; k >= 1; k--) {
            File a = new File(path + "." + k);
            File b = new File(path + "." + (k + 1));
            if (a.exists()) {
                if (b.exists()) {
                    b.delete();
                }
                a.renameTo(b);
            }
        }
        File f1 = new File(path + ".1");
        if (f1.exists()) {
            f1.delete();
        }
        f.renameTo(f1);
        if (path.equals(chgPath)) {
            chgFos = new FileOutputStream(chgPath, true);
        } else {
            snapFos = new FileOutputStream(snapPath, true);
        }
        chgFos.flush();
    }

    private void writeSnapshot(long now) throws Exception {
        StringBuffer b = new StringBuffer(131072);
        StringBuffer si = new StringBuffer(32768);
        StringBuffer sb = new StringBuffer(4096);
        for (int i = 0; i < count; i++) {
            int iv;
            boolean bv;
            try { iv = dp.getInteger(ids[i], Integer.MIN_VALUE); } catch (Throwable t) { iv = Integer.MIN_VALUE; }
            try { bv = dp.getBoolean(ids[i], false); } catch (Throwable t) { bv = false; }
            if (i > 0) {
                si.append(',');
                sb.append(',');
            }
            si.append(iv == Integer.MIN_VALUE ? "n" : String.valueOf(iv));
            sb.append(bv ? '1' : '0');
        }
        b.append("SNAP t=").append(now).append('\n');
        b.append("SI ").append(si.toString()).append('\n');
        b.append("SB ").append(sb.toString()).append('\n');

        int oilDp = readInt(10535, -99999);
        int oilV = readBool(10537, false) ? 1 : 0;
        int coolDp = readInt(10538, -99999);
        int coolV = readBool(10540, false) ? 1 : 0;
        String oilRaw = RawTemps.hasOil() ? String.valueOf(RawTemps.oilValue()) : "none";
        String coolRaw = RawTemps.hasCool() ? String.valueOf(RawTemps.coolValue()) : "none";
        ClusterConfig c = ClusterConfig.get();
        String l1 = c != null ? c.getLine(0) : "", l2 = c != null ? c.getLine(1) : "", l3 = c != null ? c.getLine(2) : "";
        b.append("KEY t=").append(now)
         .append(" page=").append(MpTrigger.currentPage + 1)
         .append(" rawOil=[").append(oilRaw).append("] rawCool=[").append(coolRaw).append(']')
         .append(" dp10535=").append(oilDp).append(" valid10537=").append(oilV)
         .append(" dp10538(cool)=").append(coolDp).append(" valid10540=").append(coolV)
         .append(" spd1595=").append(readInt(1595, -999))
         .append(" out1614=").append(readInt(1614, -999)).append(" outVal1677=").append(readBool(1677, false) ? 1 : 0)
         .append(" steer10444=").append(readInt(10444, -999))
         .append(" tank10135=").append(readInt(10135, -999))
         .append(" combTank10607=").append(readInt(10607, -999)).append(" combTankAvail10606=").append(readBool(10606, false) ? 1 : 0)
         .append(" range10849=").append(readInt(10849, -999)).append(" rangeAvail10850=").append(readBool(10850, false) ? 1 : 0)
         .append(" rangeBC=[").append(BCData.rangeText(false)).append("]")
         .append(" gear10420=").append(readInt(10420, -999)).append(" recGear10421=").append(readInt(10421, -999))
         .append(" boost10398=").append(readInt(10398, -999))
         .append(" wheelRaw=").append(VehicleStatesSub.getRawWheelAngle()).append(" rpmRaw=").append(VehicleStatesSub.getRawEngineRpm())
         .append(" lines=[").append(l1).append("|").append(l2).append("|").append(l3).append("]\n");

        rotateIfNeeded(snapPath, snapFos);
        if (snapFos == null) {
            snapFos = new FileOutputStream(snapPath, true);
        }
        snapFos.write(b.toString().getBytes("UTF-8"));
        snapFos.flush();
    }
}
