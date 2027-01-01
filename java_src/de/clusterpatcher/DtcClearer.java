package de.clusterpatcher;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;

/**
 * Automatic once-per-boot DTC clear on the unit itself via built-in TestInterface
 * TCP server (127.0.0.1:1234 on iMX6) -> UDS 14 FF FF FF -> removes cluster label
 * "Navigation SEAT" for the whole MIB runtime without CarScanner, without login
 * and without USB stick after jar installation.
 *
 * Field-proven sequence (v8):
 *   - temporarily override RW vtable slot 4 (checkPermission) pointer of
 *     CPasswordAuthenticationMgr (VA 0x2603c8, orig 0x1ad5e0) via /tsd/var/as_poke
 *     (which itself uses DCMD_PROC_STOP / write / verify / DCMD_PROC_RUN on /proc/<pid>/as)
 *     to point to existing `mov r0,#1; bx lr` stub 0x116324,
 *   - send Cmd=0x0700010f (empty payload L=7 -> UDS 14 FF FF FF) without login,
 *   - restore original vtable pointer immediately after reply (and in finally),
 *   - ret_code 0 (reply payload[0] == 0) = UDS exchange succeeded.
 *
 * Speed (v9 auto): instead of 15 s sleep between attempts, a background daemon thread
 * quietly polls TCP connect to 127.0.0.1:1234 every 100 ms WITHOUT any log/file writes
 * on Connection refused (so zero flash wear / log spam during startup). The instant
 * testinterface calls listen(), we connect within ~0.1 s of port availability and run
 * the clear sequence once. Up to 4 real sequence attempts (2 s apart) if first one
 * lands before M30 diagnosis path finishes starting.
 *
 * Opt-out: create file /tsd/var/dtcclear_auto_off (our toolbox.sh creates it when
 * marker `dtcclear_auto_off` is placed in USB root).
 * Manual re-run (no reboot): create file /tsd/var/dtcclear_manual.flag.
 *
 * Java 1.0-1.4 APIs ONLY (unit J9 is Java 1.4-era). Java 1.3 source only.
 */
public final class DtcClearer {
    private static final String STATUS_FILE = "/tsd/var/dtcclear_auto.status";
    private static final String LAST_FILE = "/tsd/var/dtcclear_last.txt";
    private static final String DISABLE_FILE = "/tsd/var/dtcclear_auto_off";
    private static final String MANUAL_FLAG = "/tsd/var/dtcclear_manual.flag";
    private static final String MANUAL_DONE = "/tsd/var/dtcclear_manual.done";
    private static final String POKE_BIN = "/tsd/var/as_poke";
    private static final String ORIG_FILE = "/tsd/var/as_orig.bin";

    private static final long T_CLASS_LOAD = System.currentTimeMillis();
    private static boolean autoStarted = false;
    private static boolean busy = false;
    private static long lastManualCheckMs = 0L;

    static {
        Diag.log("DtcClearer V9-AUTO class loaded (fast 100ms port probe, auto once per boot)");
    }

    private DtcClearer() {
    }

    public static void tick(long now) {
        try {
            // 1) Manual trigger support (every 1 s check, runs even after auto already done)
            if (!busy && now - lastManualCheckMs >= 1000L) {
                lastManualCheckMs = now;
                File mf = new File(MANUAL_FLAG);
                if (mf.exists()) {
                    consumeFile(mf, new File(MANUAL_DONE));
                    busy = true;
                    startWorker("MANUAL", STATUS_FILE);
                    return;
                }
            }

            // 2) Automatic once per HMI JVM lifetime (unless disabled by file)
            if (!autoStarted && !busy) {
                if (!new File(DISABLE_FILE).exists()) {
                    autoStarted = true;
                    busy = true;
                    startWorker("AUTO", STATUS_FILE);
                } else {
                    autoStarted = true;
                    Diag.log("AUTO CLEAR: disabled by " + DISABLE_FILE);
                }
            }
        } catch (Throwable t) {
            try {
                Diag.log("DtcClearer.tick error: " + String.valueOf(t));
            } catch (Throwable t2) {
            }
        }
    }

    private static void startWorker(final String tag, final String statusFile) {
        Thread th = new Thread() {
            public void run() {
                try {
                    runAutoWorker(tag, "127.0.0.1", 1234, statusFile);
                } catch (Throwable t) {
                    Diag.log("DtcClearer worker uncaught: " + String.valueOf(t));
                    appendLine(statusFile, tag + " worker error: " + String.valueOf(t), true);
                } finally {
                    busy = false;
                }
            }
        };
        th.setDaemon(true);
        th.start();
    }

    /**
     * Quiet fast port-readiness loop: tries TCP connect every pollMs, NO file/Diag writes
     * on refused. Returns connected Socket as soon as port listens (or null on timeout).
     * Writes at most one status line every 15 s of waiting (for progress visibility).
     */
    static Socket waitForPortOpen(String host, int port, String statusFile, long maxWaitMs, long pollMs) {
        long t0 = System.currentTimeMillis();
        long nextProgressMs = t0 + 15000L;
        int refusedCount = 0;
        while (System.currentTimeMillis() - t0 < maxWaitMs) {
            try {
                Socket s = new Socket(host, port);
                long waited = System.currentTimeMillis() - t0;
                appendLine(statusFile, "PORT 1234 OPEN: connected after waitMs=" + waited
                    + " refusedProbes=" + refusedCount + " (elapsed since class load "
                    + (System.currentTimeMillis() - T_CLASS_LOAD) + " ms)", true);
                return s;
            } catch (Throwable t) {
                refusedCount++;
                long now = System.currentTimeMillis();
                if (now >= nextProgressMs) {
                    appendLine(statusFile, "still waiting for port 1234... waitMs=" + (now - t0)
                        + " (refused probes=" + refusedCount + ")", true);
                    nextProgressMs = now + 15000L;
                }
                try {
                    Thread.sleep(pollMs);
                } catch (InterruptedException ie) {
                    return null;
                }
            }
        }
        return null;
    }

    private static void runAutoWorker(String tag, String host, int port, String statusFile) {
        appendLine(statusFile, "=== " + tag + " worker start (poll 100ms, silent on refused) ===", false);
        Diag.log("AUTO CLEAR (" + tag + "): fast port probe started");

        // Connect fast to port 1234 (quiet loop), then run sequence (up to 4 real attempts if needed)
        for (int attempt = 1; attempt <= 4; attempt++) {
            Socket s = waitForPortOpen(host, port, statusFile, attempt == 1 ? 300000L : 60000L, 100L);
            if (s == null) {
                appendLine(statusFile, "port 1234 did not open within timeout on attempt " + attempt, true);
                return;
            }
            boolean ok = false;
            try {
                ok = runClearSequenceOnSocket(s, tag, attempt, statusFile);
            } catch (Throwable t) {
                appendLine(statusFile, "attempt " + attempt + " exception: " + String.valueOf(t), true);
            } finally {
                try {
                    s.close();
                } catch (Throwable t) {
                }
            }
            if (ok) {
                appendLine(statusFile, tag + " CLEAR SUCCESS DONE (ret_code=0), worker stopping", true);
                writeSmallFile(LAST_FILE, "last clear OK, HMI elapsed ms=" + (System.currentTimeMillis() - T_CLASS_LOAD) + "\n");
                return;
            }
            if (attempt < 4) {
                appendLine(statusFile, "attempt " + attempt + " did not return ret_code=0; retry in 2s...", true);
                try {
                    Thread.sleep(2000L);
                } catch (InterruptedException ie) {
                    return;
                }
            }
        }
        appendLine(statusFile, tag + " worker finished without ret_code=0 (see lines above)", true);
    }

    private static void consumeFile(File f, File done) {
        try {
            if (done.exists()) {
                done.delete();
            }
            if (!f.renameTo(done)) {
                f.delete();
            }
        } catch (Throwable t) {
            try {
                f.delete();
            } catch (Throwable t2) {
            }
        }
    }

    private static void appendLine(String statusFile, String line, boolean append) {
        if (statusFile != null) {
            FileOutputStream o = null;
            try {
                o = new FileOutputStream(statusFile, append);
                o.write((line + "\n").getBytes("US-ASCII"));
            } catch (Throwable t) {
            } finally {
                try {
                    if (o != null) {
                        o.close();
                    }
                } catch (Throwable t) {
                }
            }
        }
        Diag.log("DTCCLEAR " + line);
    }

    private static void writeSmallFile(String path, String text) {
        FileOutputStream o = null;
        try {
            o = new FileOutputStream(path, false);
            o.write(text.getBytes("US-ASCII"));
        } catch (Throwable t) {
        } finally {
            try {
                if (o != null) {
                    o.close();
                }
            } catch (Throwable t) {
            }
        }
    }

    private static String runHelper(String[] cmd) {
        Process p = null;
        try {
            p = Runtime.getRuntime().exec(cmd);
            byte[] out = readAll(p.getInputStream());
            String os = new String(out, 0, out.length, "US-ASCII");
            int rc = p.waitFor();
            return "rc=" + rc + " out=[" + os.replace('\n', ' ').replace('\r', ' ') + "]";
        } catch (Throwable t) {
            return "EXEC_ERROR " + String.valueOf(t);
        } finally {
            if (p != null) {
                try {
                    if (p.getInputStream() != null) {
                        p.getInputStream().close();
                    }
                } catch (Throwable t) {
                }
                try {
                    if (p.getOutputStream() != null) {
                        p.getOutputStream().close();
                    }
                } catch (Throwable t) {
                }
            }
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] tmp = new byte[1024];
        int n;
        while ((n = in.read(tmp, 0, tmp.length)) >= 0) {
            b.write(tmp, 0, n);
        }
        return b.toByteArray();
    }

    private static String findTestInterfacePid() {
        String[] bins = { "/bin/pidin", "pidin", "/usr/bin/pidin" };
        for (int i = 0; i < bins.length; i++) {
            try {
                Process p = Runtime.getRuntime().exec(new String[] { bins[i], "ar" });
                byte[] out = readAll(p.getInputStream());
                p.waitFor();
                String s = new String(out, 0, out.length, "US-ASCII");
                int start = 0;
                while (start < s.length()) {
                    int end = s.indexOf('\n', start);
                    if (end < 0) {
                        end = s.length();
                    }
                    String line = s.substring(start, end);
                    start = end + 1;
                    if (line.indexOf("testinterface") < 0 || line.indexOf("pidin") >= 0) {
                        continue;
                    }
                    int k = 0;
                    while (k < line.length() && line.charAt(k) <= ' ') {
                        k++;
                    }
                    int j = k;
                    while (j < line.length() && line.charAt(j) > ' ') {
                        j++;
                    }
                    if (j > k) {
                        String tok = line.substring(k, j);
                        boolean digits = true;
                        for (int q = 0; q < tok.length(); q++) {
                            char ch = tok.charAt(q);
                            if (ch < '0' || ch > '9') {
                                digits = false;
                                break;
                            }
                        }
                        if (digits && tok.length() > 0) {
                            return tok;
                        }
                    }
                }
            } catch (Throwable t) {
            }
        }
        return null;
    }

    private static String restoreAuth(String pid) {
        if (pid == null) {
            return "no pid for restore";
        }
        String r = runHelper(new String[] { POKE_BIN, "r", pid });
        Diag.log("DTCCLEAR restoreAuth pid=" + pid + " -> " + r);
        return r;
    }

    private static String hex(byte[] b, int off, int len) {
        StringBuffer sb = new StringBuffer(len * 2 + 1);
        char[] hc = "0123456789ABCDEF".toCharArray();
        for (int i = 0; i < len; i++) {
            int v = b[off + i] & 0xFF;
            sb.append(hc[v >> 4]).append(hc[v & 15]).append(' ');
        }
        return sb.toString().trim();
    }

    private static int le32(byte[] b, int off) {
        return (b[off] & 0xFF)
            | ((b[off + 1] & 0xFF) << 8)
            | ((b[off + 2] & 0xFF) << 16)
            | ((b[off + 3] & 0xFF) << 24);
    }

    private static int le16(byte[] b, int off) {
        return (b[off] & 0xFF) | ((b[off + 1] & 0xFF) << 8);
    }

    private static byte[] buildFrame(int tid, int flags, int cmd, byte[] payload) {
        int plen = payload == null ? 0 : payload.length;
        int L = 7 + plen;
        byte[] f = new byte[4 + L];
        f[0] = (byte) (L & 0xFF);
        f[1] = (byte) ((L >> 8) & 0xFF);
        f[2] = (byte) ((L >> 16) & 0xFF);
        f[3] = (byte) ((L >> 24) & 0xFF);
        f[4] = (byte) (tid & 0xFF);
        f[5] = (byte) ((tid >> 8) & 0xFF);
        f[6] = (byte) (flags & 0xFF);
        f[7] = (byte) (cmd & 0xFF);
        f[8] = (byte) ((cmd >> 8) & 0xFF);
        f[9] = (byte) ((cmd >> 16) & 0xFF);
        f[10] = (byte) ((cmd >> 24) & 0xFF);
        for (int i = 0; i < plen; i++) {
            f[11 + i] = payload[i];
        }
        return f;
    }

    private static byte[] readPacket(InputStream in) throws IOException {
        byte[] h = new byte[4];
        readFully(in, h, 0, 4);
        int L = le32(h, 0);
        if (L < 7 || L > 65536) {
            throw new IOException("invalid L=" + L + " hdr=" + hex(h, 0, 4));
        }
        byte[] body = new byte[L];
        readFully(in, body, 0, L);
        byte[] full = new byte[4 + L];
        for (int i = 0; i < 4; i++) {
            full[i] = h[i];
        }
        for (int i = 0; i < L; i++) {
            full[4 + i] = body[i];
        }
        return full;
    }

    private static void readFully(InputStream in, byte[] b, int off, int len) throws IOException {
        int done = 0;
        while (done < len) {
            int r = in.read(b, off + done, len - done);
            if (r < 0) {
                throw new IOException("EOF after " + done + " of " + len + " bytes");
            }
            done += r;
        }
    }

    private static String describe(byte[] pkt) {
        int L = le32(pkt, 0);
        int tid = le16(pkt, 4);
        int flags = pkt[6] & 0xFF;
        int cmd = le32(pkt, 7);
        int plen = L - 7;
        String ps = plen <= 40
            ? hex(pkt, 11, plen)
            : (hex(pkt, 11, 40) + " ...(" + plen + "B)");
        return "L=" + L + " tid=" + tid + " flags=0x" + Integer.toHexString(flags)
            + " cmd=0x" + Integer.toHexString(cmd) + " payload(" + plen + ")=[" + ps + "]";
    }

    /** Executes proven RW vtable patch -> clear (no login) -> restore on already-connected socket. */
    private static boolean runClearSequenceOnSocket(Socket s, String tag, int attemptNum, String statusFile) {
        String patchedPid = null;
        try {
            s.setTcpNoDelay(true);
            s.setSoTimeout(10000);
            OutputStream out = s.getOutputStream();
            InputStream in = s.getInputStream();

            // 1) Echo check on connected socket (sanity that CSession handles messages)
            byte[] echo = buildFrame(0x11, 0x03, 7, new byte[] { 0x5A, 0x33, (byte) 0xC3 });
            out.write(echo);
            out.flush();
            byte[] r1 = readPacket(in);
            if (le32(r1, 7) != 7) {
                appendLine(statusFile, tag + " a" + attemptNum + " echo unexpected cmd, abort attempt", true);
                return false;
            }

            // 2) Patch RW vtable slot 4 pointer
            if (!new File(POKE_BIN).exists()) {
                appendLine(statusFile, "ERROR: as_poke missing at " + POKE_BIN, true);
                return false;
            }
            String pid = findTestInterfacePid();
            if (pid == null) {
                appendLine(statusFile, tag + " a" + attemptNum + " pid not found yet, retry attempt", true);
                return false;
            }
            FileOutputStream cr = null;
            try {
                cr = new FileOutputStream(ORIG_FILE);
            } finally {
                try {
                    if (cr != null) {
                        cr.close();
                    }
                } catch (Throwable t) {
                }
            }
            String pr = runHelper(new String[] { POKE_BIN, "p", pid });
            appendLine(statusFile, tag + " a" + attemptNum + " patch: " + pr, true);
            if (pr.indexOf("rc=0") < 0 || pr.indexOf("PATCH_OK") < 0) {
                return false;
            }
            patchedPid = pid;

            // 3) Clear DTCs directly (no login)
            s.setSoTimeout(45000);
            byte[] clr = buildFrame(0x13, 0x03, 0x0700010f, new byte[0]);
            byte[] r3 = null;
            Throwable clrErr = null;
            try {
                out.write(clr);
                out.flush();
                r3 = readPacket(in);
            } catch (Throwable t) {
                clrErr = t;
            } finally {
                String rr = restoreAuth(patchedPid);
                appendLine(statusFile, tag + " a" + attemptNum + " restore: " + rr, true);
                patchedPid = null;
            }
            if (clrErr != null) {
                appendLine(statusFile, tag + " a" + attemptNum + " clear read failed after restore: "
                    + String.valueOf(clrErr), true);
                return false;
            }

            int clen = le32(r3, 0) - 7;
            int retCode = clen >= 1 ? (r3[11] & 0xFF) : -1;
            int statusByte = clen >= 2 ? (r3[12] & 0xFF) : -1;
            long elapsedHmi = System.currentTimeMillis() - T_CLASS_LOAD;
            appendLine(statusFile, tag + " a" + attemptNum + " clear reply: " + describe(r3), true);
            appendLine(statusFile, tag + " a" + attemptNum + " RESULT ret_code=" + retCode
                + " status_byte=" + statusByte + " hmi_elapsed_ms=" + elapsedHmi
                + (retCode == 0 ? " (SUCCESS)" : " (CHECK)"), true);
            return retCode == 0;
        } catch (Throwable t) {
            appendLine(statusFile, tag + " a" + attemptNum + " error: " + String.valueOf(t), true);
            return false;
        } finally {
            if (patchedPid != null) {
                String rr = restoreAuth(patchedPid);
                appendLine(statusFile, "safety restore: " + rr, true);
            }
        }
    }
}
