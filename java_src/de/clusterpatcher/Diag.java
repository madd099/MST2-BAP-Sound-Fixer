package de.clusterpatcher;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Minimal diagnostic log for the ClusterPatcher shadow: appends to
 * /dev/shmem/clusterpatcher.log (tmpfs, lost on reboot; readable while the unit runs).
 * Used to check that the shadow is loaded on the active BAP stack and which audio component /
 * data values it sees. Never throws; truncates itself above 64 KB. Java 1.3 source.
 */
public final class Diag {
    private static final String FILE = "/dev/shmem/clusterpatcher.log";
    private static final String PREV = "/dev/shmem/clusterpatcher_prev.log";
    private static final long MAX_SIZE = 307200L;

    private Diag() {
    }

    /** Printable representation: ASCII kept as-is, non-ASCII as hex codes (glyph codes). */
    public static String codes(String s) {
        if (s == null) {
            return "<null>";
        }
        StringBuffer b = new StringBuffer(s.length() + 8);
        for (int i = 0; i < s.length(); i++) {
            int c = s.charAt(i);
            if (c >= 32 && c < 127) {
                b.append((char) c);
            } else {
                String h = Integer.toHexString(c);
                b.append("\\u");
                for (int k = h.length(); k < 4; k++) {
                    b.append('0');
                }
                b.append(h);
            }
        }
        return b.toString();
    }

    public static void log(String s) {
        try {
            File f = new File(FILE);
            boolean rotated = false;
            if (f.exists() && f.length() > MAX_SIZE) {
                try {
                    File pf = new File(PREV);
                    if (pf.exists()) {
                        pf.delete();
                    }
                    rotated = f.renameTo(pf);
                } catch (Throwable t) {
                    rotated = false;
                }
            }
            FileOutputStream o = new FileOutputStream(f, !rotated);
            try {
                if (rotated) {
                    o.write("--- rotated: earlier part in /dev/shmem/clusterpatcher_prev.log ---\n".getBytes("UTF-8"));
                }
                o.write((s + "\n").getBytes("UTF-8"));
            } finally {
                try {
                    o.close();
                } catch (Throwable t) {
                }
            }
        } catch (Throwable t) {
        }
    }
}
