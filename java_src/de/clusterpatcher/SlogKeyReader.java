package de.clusterpatcher;

import java.io.FileInputStream;

/**
 * Reader of QNX system log resource (/dev/slog) for native Itr itr.kbd key tuples.
 * Active ONLY when config slog_reader=1 (default 0; user GUI never emits it).
 *
 * v3 = field-proven v1 TUPLE MATCHER + non-overlapping stream consumption:
 * - v1 matcher is proven on car to match wheel keys kb=4 key=44 etc. Rules kept EXACTLY
 *   as v1: 5 tab-separated ints <tag> <uptime> <kb> <key> <st> with uptime > 100,
 *   kb in {1,3,4,5,8,13}, key in 1..150, st in {0,1,2,3,4,5,100,101}.
 *   (v2's invented tag in {10,12} check rejected 100% of real tuples -> matchedKeys=0,
 *   and v2's global monotonic uptime gate is also removed because mixed producer clocks
 *   in slogger can interleave out-of-order timestamps.)
 * - No more 160-char overlap tail replay (which caused bounce-back in v1): ONLY the
 *   unfinished segment AFTER the last '|' separator is carried to next chunk (max 64 chars);
 *   completed segments are scanned AT MOST ONCE.
 * - Startup grace 4s still protects against initial ring-buffer backlog replay.
 *
 * Java 1.3 source / Java 1.4 runtime only.
 */
public final class SlogKeyReader {
    private static boolean started = false;
    private static int wantFlag = 0;
    private static long readerStartMs = 0L;

    public static void tick(ClusterConfig cfg) {
        try {
            wantFlag = cfg != null ? cfg.getSlogReader() : 0;
            if (wantFlag != 1 || started) {
                return;
            }
            started = true;
            Thread th = new Thread() {
                public void run() {
                    try {
                        runLoop();
                    } catch (Throwable t) {
                    }
                }
            };
            th.setDaemon(true);
            th.setPriority(Thread.MIN_PRIORITY);
            readerStartMs = System.currentTimeMillis();
            th.start();
        } catch (Throwable t) {
        }
    }

    private static void runLoop() {
        byte[] chunk = new byte[4096];
        String carry = "";
        long totalBytes = 0L;
        long matched = 0L;
        boolean firstHexLogged = false;
        long lastStatMs = System.currentTimeMillis();
        FileInputStream in = null;
        try {
            in = new FileInputStream("/dev/slog");
            Diag.log("SLOG reader v3 opened /dev/slog OK (v1 matcher, no overlap replay)");
            if (ParamLoggerActive()) {
                ParamLogger.pushEvent("SLOG v3 opened /dev/slog OK");
            }
        } catch (Throwable t) {
            Diag.log("SLOG open /dev/slog failed: " + String.valueOf(t));
            if (ParamLoggerActive()) {
                ParamLogger.pushEvent("SLOG open FAIL " + String.valueOf(t));
            }
            return;
        }

        while (wantFlag == 1) {
            int n;
            try {
                n = in.read(chunk, 0, chunk.length);
            } catch (Throwable t) {
                if (ParamLoggerActive()) {
                    ParamLogger.pushEvent("SLOG read error " + String.valueOf(t));
                }
                try { Thread.sleep(1000L); } catch (InterruptedException ie) {}
                continue;
            }
            if (n <= 0) {
                try { Thread.sleep(20L); } catch (InterruptedException ie) {}
                continue;
            }
            totalBytes += n;

            if (!firstHexLogged && n >= 16) {
                firstHexLogged = true;
                String hx = hexPrefix(chunk, Math.min(n, 96));
                Diag.log("SLOG hex96=" + hx);
                if (ParamLoggerActive()) {
                    ParamLogger.pushEvent("SLOG_HEX " + hx);
                }
            }

            try {
                // Build string of digits+TAB only (others -> '|' boundary) from NEW bytes + small unfinished carry
                String s = bytesToScanString(chunk, n, carry);
                int lastBar = s.lastIndexOf('|');
                if (lastBar < 0) {
                    // still inside one unfinished numeric/tab segment
                    carry = s.length() > 64 ? s.substring(s.length() - 64) : s;
                } else {
                    String completePart = s.substring(0, lastBar);
                    carry = s.substring(lastBar + 1);
                    if (carry.length() > 64) {
                        carry = carry.substring(carry.length() - 64);
                    }
                    int st = 0;
                    while (st < completePart.length()) {
                        int bar = completePart.indexOf('|', st);
                        String seg = (bar < 0) ? completePart.substring(st) : completePart.substring(st, bar);
                        if (seg.indexOf('\t') >= 0) {
                            matched += scanSegment(seg, true);
                        }
                        if (bar < 0) break;
                        st = bar + 1;
                    }
                }
            } catch (Throwable t) {
            }

            long now = System.currentTimeMillis();
            if (now - lastStatMs >= 10000L) {
                lastStatMs = now;
                String msg = "SLOG_STAT bytes=" + totalBytes + " matchedKeys=" + matched;
                if (ParamLoggerActive()) {
                    ParamLogger.pushEvent(msg);
                }
            }
        }
        try { in.close(); } catch (Throwable t) {}
    }

    private static boolean ParamLoggerActive() {
        return wantFlag == 1;
    }

    private static String bytesToScanString(byte[] b, int n, String prevCarry) {
        StringBuffer sb = new StringBuffer(prevCarry.length() + n + 16);
        sb.append(prevCarry);
        for (int i = 0; i < n; i++) {
            int v = b[i] & 0xFF;
            if (v == 9) {
                sb.append('\t');
            } else if (v >= '0' && v <= '9') {
                sb.append((char) v);
            } else {
                sb.append('|');
            }
        }
        return sb.toString();
    }

    /**
     * EXACT v1 tuple scanner (field-proven to match wheel kb=4 key=44 on car).
     * When deliver=false, purely counts matches (used by unit tests on extracted jar classes).
     */
    public static long scanSegment(String seg, boolean deliver) {
        long cnt = 0L;
        int st = 0;
        while (st < seg.length()) {
            long[] nums = new long[5];
            int p = st;
            boolean ok = true;
            for (int k = 0; k < 5; k++) {
                int vstart = p;
                while (p < seg.length() && seg.charAt(p) >= '0' && seg.charAt(p) <= '9') {
                    p++;
                }
                if (p == vstart) { ok = false; break; }
                String ts = seg.substring(vstart, p);
                try { nums[k] = Long.parseLong(ts); } catch (Throwable th) { ok = false; break; }
                if (k < 4) {
                    if (p >= seg.length() || seg.charAt(p) != '\t') { ok = false; break; }
                    p++;
                }
            }
            if (ok) {
                int kb = (int) nums[2];
                int key = (int) nums[3];
                int stt = (int) nums[4];
                boolean validKb = (kb == 1 || kb == 3 || kb == 4 || kb == 8 || kb == 13 || kb == 5);
                boolean validSt = (stt == 0 || stt == 1 || stt == 2 || stt == 3 || stt == 4 || stt == 5 || stt == 100 || stt == 101);
                if (validKb && key >= 1 && key <= 150 && validSt && nums[1] > 100L) {
                    cnt++;
                    if (deliver) {
                        long nowMs = System.currentTimeMillis();
                        if (nowMs - readerStartMs >= 4000L) {
                            try {
                                MpTrigger.onKeyStateSrc("slog", kb, key, stt, nowMs);
                            } catch (Throwable t) {}
                        }
                    }
                    st = p;
                    continue;
                }
            }
            st++;
        }
        return cnt;
    }

    public static void setReaderStartMsForTest(long ms) {
        readerStartMs = ms;
    }

    private static String hexPrefix(byte[] b, int n) {
        StringBuffer sb = new StringBuffer(n * 2);
        char[] hc = "0123456789ABCDEF".toCharArray();
        for (int i = 0; i < n; i++) {
            int v = b[i] & 0xFF;
            sb.append(hc[v >> 4]).append(hc[v & 15]);
        }
        return sb.toString();
    }
}
