package de.clusterpatcher;

import java.io.BufferedReader;
import java.io.InputStreamReader;

/**
 * CanReader — clean production reader of raw ICAN CAN frames held in M30 CAN RX message objects.
 * Field-proven on user PQ35 CCZB (J17/J18):
 *   0x35B at 0x80534F04 byte 3: coolant C = raw*0.75 - 48 (verified r=0.9999 vs climb, Cl:61.5C on cluster)
 *   0x555 at 0x80535DA0 byte 4: abs intake bar = raw*0.02; byte 2: baro pressure = raw/128 bar (125/128 = 0.9766 bar);
 *                                relative boost bar = b4*0.02 - b2/128 (verified idle ~0.00, max 0.88 bar on drive)
 *   0x571 at 0x80535744 byte 0: battery V = raw*0.05 + 5 (verified 14.1-14.2 V live)
 *
 * Reads one tight 12 KB span (0x80534000..0x80537000 = 3072 words) per ~500 ms via ONE in32 process on J5.
 * Strict per-object validation (vtable range, ID at +0x40, DLC match 1..8, mirror A==B at +0x47 vs +0x80).
 * Anti-flicker holdover: per-object independent timestamp — a single torn/timed-out read NEVER clears flags;
 * value is kept until >3000 ms old (i.e. 6+ consecutive failed cycles needed for "--" to appear).
 * NO USB/disk writes from this class (status only via Diag.log RAM ring once per 60 s).
 * Java 1.3 source / class 47.0. Never throws to caller.
 */
public final class CanReader {
    private static final int SPAN_START = 0x80534000;
    private static final int SPAN_WORDS = 3072; // end 0x80537000 — covers 35B, 571, 555 objects

    private static final int OFF_35B = (0x80534F04 - SPAN_START) / 4;
    private static final int OFF_555 = (0x80535DA0 - SPAN_START) / 4;
    private static final int OFF_571 = (0x80535744 - SPAN_START) / 4;
    private static final int OFF_367 = (0x805341CC - SPAN_START) / 4;
    private static final long HOLD_MS = 3000L;

    private static volatile boolean started = false;
    private static volatile long ok35Ms = 0L, ok555Ms = 0L, ok571Ms = 0L;
    private static volatile float coolC = 0.0f, mapBar = 0.0f, boostRelBar = 0.0f, voltV = 0.0f;
    private static volatile long okDfmMs = 0L, okOilCanMs = 0L, okRpmCanMs = 0L, okLatGMs = 0L, okTorqueMs = 0L;
    private static volatile float dfmPctV = 0.0f, oilCanCV = 0.0f, rpmCanFV = 0.0f, latGV = 0.0f, torqueNmV = 0.0f;

    private static int readCycles = 0;
    private static int tornSkips = 0;
    private static volatile long lastHbDiagMs = 0L;

    private CanReader() {
    }

    public static void tick() {
        try {
            synchronized (CanReader.class) {
                if (started) return;
                started = true;
            }
            Thread th = new Thread(new Runnable() {
                public void run() {
                    worker();
                }
            });
            th.setDaemon(true);
            th.setName("CanReader");
            try { th.setPriority(Thread.MIN_PRIORITY); } catch (Throwable t) {}
            th.start();
            Diag.log("CANREAD CanReader started (J19_CANPARAMS)");
        } catch (Throwable t) {}
    }

    private static void worker() {
        try { Thread.sleep(6000L); } catch (Throwable t) {}
        int failCycles = 0;
        while (true) {
            long c0 = System.currentTimeMillis();
            int[] sw = readWords(SPAN_START, SPAN_WORDS, 5000L);
            if (sw != null) {
                processSpan(sw, c0);
                failCycles = 0;
            } else {
                failCycles++;
            }
            long now = System.currentTimeMillis();
            if (now - lastHbDiagMs >= 60000L) {
                lastHbDiagMs = now;
                Diag.log("CANREAD hb cycles=" + readCycles + " tornSkips=" + tornSkips
                    + " coolOk=" + hasCoolant() + " (" + fmt1(coolC) + ") voltOk=" + hasVolt()
                    + " (" + fmt1(voltV) + ") boostOk=" + hasBoost() + " (" + fmt2(boostRelBar) + ")");
            }
            long spent = now - c0;
            long pause = 500L - spent;
            if (pause < 200L) pause = 200L;
            if (failCycles > 4) pause = 10000L;
            try { Thread.sleep(pause); } catch (Throwable t) {}
        }
    }

    // Package-visible for unit tests (pure function of span + timestamp; never throws)
    static void processSpan(int[] sw, long now) {
        try {
            readCycles++;
            // 0x35B coolant
            if (objValid(sw, OFF_35B, 0x35B)) {
                float c = byteB(sw, OFF_35B, 3) * 0.75f - 48.0f;
                if (c > -35.0f && c < 135.0f) { coolC = c; ok35Ms = now; }
            } else tornSkips++;
            // 0x555 map + relative boost (byte 2 = baro /128 bar, byte 4 = abs /50 bar)
            if (objValid(sw, OFF_555, 0x555)) {
                float absB = byteB(sw, OFF_555, 4) * 0.02f;
                float baroB = byteB(sw, OFF_555, 2) / 128.0f;
                if (baroB < 0.7f || baroB > 1.2f) baroB = 1.013f; // fallback standard sea level
                float relB = absB - baroB;
                if (absB >= 0.2f && absB <= 2.5f && relB >= -1.2f && relB <= 2.5f) {
                    mapBar = absB; boostRelBar = relB; ok555Ms = now;
                }
            } else tornSkips++;
            // 0x571 battery voltage
            if (objValid(sw, OFF_571, 0x571)) {
                float v = byteB(sw, OFF_571, 0) * 0.05f + 5.0f;
                if (v >= 5.0f && v <= 20.0f) { voltV = v; ok571Ms = now; }
            } else tornSkips++;
            // Additional parameters from author's CAN table (same objects/spans — no extra in32 processes):
            // 0x35B bytes 1-2 u16le x0.25 RPM (verified ratio 1.000 vs VehicleStatesSub on CCZB), byte 5 ref torque x10 Nm
            if (objValid(sw, OFF_35B, 0x35B)) {
                int ru16 = byteB(sw, OFF_35B, 1) | (byteB(sw, OFF_35B, 2) << 8);
                float rcan = ru16 * 0.25f;
                if (rcan >= 0.0f && rcan <= 9000.0f) { rpmCanFV = rcan; okRpmCanMs = now; }
            }
            // 0x555 byte 1 DFM generator load x0.4 % (255 = n/a, <=100 % valid); byte 7 oil temp - 60 C
            if (objValid(sw, OFF_555, 0x555)) {
                int b1 = byteB(sw, OFF_555, 1);
                float dp = b1 * 0.4f;
                if (b1 != 255 && dp >= 0.0f && dp <= 100.0f) { dfmPctV = dp; okDfmMs = now; }
                int b7 = byteB(sw, OFF_555, 7);
                if (b7 != 255 && b7 >= 30 && b7 <= 210) { oilCanCV = (float)b7 - 60.0f; okOilCanMs = now; }
            }
            // 0x367 mGW_ANT_1: byte 4 lateral G (x0.01 - 1.27 g), byte 3 torque (b3 - 24) x 0.39% x refNm (author verified).
            // Require non-zero reception tick (+0x38 word idx 14) so never-received zero/DLC=0 objects never look alive.
            if (objValid(sw, OFF_367, 0x367) && sw[OFF_367 + 14] != 0) {
                int b4 = byteB(sw, OFF_367, 4);
                float lg = b4 * 0.01f - 1.27f;
                if (b4 != 255 && lg >= -1.5f && lg <= 1.5f) { latGV = lg; okLatGMs = now; }
                int b3 = byteB(sw, OFF_367, 3);
                float refNm = 200.0f;
                if (objValid(sw, OFF_35B, 0x35B)) {
                    int b5 = byteB(sw, OFF_35B, 5);
                    if (b5 >= 5 && b5 <= 60) refNm = b5 * 10.0f;
                }
                float tq = ((float)b3 - 24.0f) * 0.0039f * refNm;
                if (b3 != 255 && tq >= -150.0f && tq <= 800.0f) { torqueNmV = tq; okTorqueMs = now; }
            }
        } catch (Throwable t) {}
    }

    private static boolean objValid(int[] sw, int wOff, int expId) {
        if (wOff < 0 || wOff + 35 >= sw.length) return false;
        long vt = sw[wOff] & 0xFFFFFFFFL;
        if (vt < 0x80000000L || vt >= 0x81000000L) return false;
        if (sw[wOff + 16] != expId) return false;
        int dlc1 = byteA(sw, wOff, 0x46);
        int dlc2 = byteA(sw, wOff, 0x7F);
        if (dlc1 < 1 || dlc1 > 8 || dlc2 != dlc1) return false;
        for (int j = 0; j < 8; j++) {
            if (byteB(sw, wOff, j) != byteA(sw, wOff, 0x47 + j)) return false; // torn mirror -> reject object this cycle
        }
        return true;
    }

    private static int byteA(int[] sw, int wOff, int objByteOff) {
        int byteIdx = wOff * 4 + objByteOff;
        int wi = byteIdx >> 2;
        if (wi < 0 || wi >= sw.length) return 0;
        return (sw[wi] >>> ((byteIdx & 3) * 8)) & 0xFF;
    }

    private static int byteB(int[] sw, int wOff, int dataIdx) {
        return byteA(sw, wOff, 0x80 + dataIdx);
    }

    public static boolean hasCoolant() {
        long ok = ok35Ms;
        return ok > 0L && (System.currentTimeMillis() - ok) <= HOLD_MS && (System.currentTimeMillis() - ok) >= 0L;
    }

    public static boolean hasBoost() {
        long ok = ok555Ms;
        return ok > 0L && (System.currentTimeMillis() - ok) <= HOLD_MS && (System.currentTimeMillis() - ok) >= 0L;
    }

    public static boolean hasMap() {
        return hasBoost();
    }

    public static boolean hasVolt() {
        long ok = ok571Ms;
        return ok > 0L && (System.currentTimeMillis() - ok) <= HOLD_MS && (System.currentTimeMillis() - ok) >= 0L;
    }

    public static int coolantRounded() { return Math.round(coolC); }
    public static float boostRel() { return boostRelBar; }
    public static float mapAbs() { return mapBar; }
    public static float volt() { return voltV; }

    private static boolean freshNow(long ts) {
        long d = System.currentTimeMillis() - ts;
        return ts > 0L && d >= 0L && d <= HOLD_MS;
    }

    public static boolean hasDfm() { return freshNow(okDfmMs); }
    public static float dfmPct() { return dfmPctV; }
    public static boolean hasOilCan() { return freshNow(okOilCanMs); }
    public static float oilCanC() { return oilCanCV; }
    public static boolean hasRpmCan() { return freshNow(okRpmCanMs); }
    public static int rpmCanRounded() { return Math.round(rpmCanFV); }
    public static float rpmCanRaw() { return rpmCanFV; }
    public static boolean hasLatG() { return freshNow(okLatGMs); }
    public static float latG() { return latGV; }
    public static boolean hasTorque() { return freshNow(okTorqueMs); }
    public static float torqueNm() { return torqueNmV; }
    public static boolean hasPower() { return hasTorque() && hasRpmCan(); }
    public static float powerKw() { return torqueNmV * rpmCanFV / 9549.0f; }

    // Fixed-decimal ASCII formatters (Java 1.3 safe)
    public static String fmt1(float v) {
        int neg = v < 0.0f ? -1 : 1;
        int scaled = Math.round(Math.abs(v) * 10.0f);
        String s = String.valueOf(scaled / 10) + "." + String.valueOf(scaled % 10);
        return neg < 0 ? "-" + s : s;
    }

    public static String fmt2(float v) {
        int neg = v < 0.0f ? -1 : 1;
        int scaled = Math.round(Math.abs(v) * 100.0f);
        int frac = scaled % 100;
        String fs = frac < 10 ? ("0" + String.valueOf(frac)) : String.valueOf(frac);
        String s = String.valueOf(scaled / 100) + "." + fs;
        return neg < 0 ? "-" + s : s;
    }

    // ---- Timed readWords via on -f J5 /bin/in32 (notifyAll on completion) ----
    private static final class ReadJob {
        int startAddr;
        int count;
        int[] words;
        boolean[] seen;
        int filled = 0;
        volatile boolean done = false;
        volatile Process proc = null;
    }

    private static void finishJob(ReadJob job) {
        synchronized (job) {
            job.done = true;
            job.notifyAll();
        }
    }

    private static int[] readWords(int startAddr, int count, long timeoutMs) {
        final ReadJob job = new ReadJob();
        job.startAddr = startAddr;
        job.count = count;
        job.words = new int[count];
        job.seen = new boolean[count];
        Thread rt = new Thread(new Runnable() {
            public void run() {
                BufferedReader br = null;
                Process p = null;
                try {
                    String hexStart = "0x" + Long.toHexString(job.startAddr & 0xFFFFFFFFL);
                    String cmd = "exec /bin/on -f J5 /bin/in32 " + hexStart + " " + String.valueOf(job.count) + " 2>/dev/null";
                    p = Runtime.getRuntime().exec(new String[] { "/bin/sh", "-c", cmd });
                    job.proc = p;
                    br = new BufferedReader(new InputStreamReader(p.getInputStream()));
                    String line;
                    while ((line = br.readLine()) != null) parseLineInto(line, job);
                    finishJob(job);
                } catch (Throwable t) {
                    finishJob(job);
                } finally {
                    if (br != null) { try { br.close(); } catch (Throwable t) {} }
                    try { if (p != null) p.destroy(); } catch (Throwable t) {}
                }
            }
        });
        rt.setDaemon(true);
        try { rt.setPriority(Thread.MIN_PRIORITY); } catch (Throwable t) {}
        long deadline = System.currentTimeMillis() + timeoutMs;
        rt.start();
        synchronized (job) {
            try {
                while (!job.done) {
                    long rem = deadline - System.currentTimeMillis();
                    if (rem <= 0L) break;
                    job.wait(rem);
                }
            } catch (InterruptedException ie) {}
        }
        synchronized (job) {
            if (!job.done || job.filled < job.count) {
                try { if (job.proc != null) job.proc.destroy(); } catch (Throwable t) {}
                return null;
            }
        }
        return job.words;
    }

    private static void parseLineInto(String line, ReadJob job) {
        try {
            if (line == null || line.length() < 10) return;
            int ci = line.indexOf(':');
            if (ci < 0) return;
            String as = line.substring(0, ci).trim();
            String vs = line.substring(ci + 1).trim();
            if (as.length() == 0 || vs.length() == 0) return;
            long a = Long.parseLong(as, 16);
            long v = Long.parseLong(vs, 16);
            int idx = (int) ((a - (job.startAddr & 0xFFFFFFFFL)) / 4L);
            if (idx >= 0 && idx < job.count) {
                if (!job.seen[idx]) { job.seen[idx] = true; job.filled++; }
                job.words[idx] = (int) v;
            }
        } catch (Throwable t) {}
    }
}
