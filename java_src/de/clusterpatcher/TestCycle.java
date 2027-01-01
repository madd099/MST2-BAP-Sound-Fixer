package de.clusterpatcher;

/**
 * Hands-free candidate cycler. Config key auto_test:
 *   (empty/off) -> disabled
 *   typetest    -> 10 steps x 10 s (100 s loop): tests which field/type lands on physical line 2
 *                  using self-identifying ASCII markers S<si> (secondary), T<ti> (tertiary),
 *                  Q<qi> (quaternary) and one step with ActiveSourceName = "SRC999".
 *   full        -> 8 steps loop (4x20s nav states + 4x15s layout types)
 *   nav1        -> only 4x20s nav steps loop
 *   layout      -> only 4x15s layout steps loop
 * Java 1.3 source; never throws.
 */
public final class TestCycle {
    public static boolean active = false;
    public static int ovNavOp = -1;
    public static int ovInfoState = -1;
    public static int ovSrcType = -1;
    public static int ovPi = -1;
    public static int ovSi = -1;
    public static int ovTi = -1;
    public static int ovQi = -1;
    public static boolean ovMarkers = false;
    public static String ovSourceName = null;

    private static String lastMode = "";
    private static long t0 = 0L;
    private static int lastStep = -1;
    private static int lastDispTotal = -1;

    private TestCycle() {
    }

    public static void tick(long now, ClusterConfig cfg) {
        try {
            String mode = cfg != null ? cfg.getAutoTest() : "";
            if (mode == null) mode = "";
            if (mode.equalsIgnoreCase("off")) mode = "";
            if (mode.length() == 0) {
                if (active) Diag.log("AUTOTEST stopped, back to normal config values");
                active = false;
                lastMode = "";
                lastStep = -1;
                lastDispTotal = -1;
                clearOv();
                return;
            }
            active = true;
            if (!mode.equals(lastMode)) {
                lastMode = mode;
                t0 = now;
                lastStep = -1;
                Diag.log("AUTOTEST start: mode=" + mode + " " + new java.util.Date(now).toString());
            }
            if (now < t0) t0 = now;
            long elapsed = now - t0;
            if (mode.equals("typetest")) {
                applyTypeStep((int) ((elapsed / 10000L) % 10L), now);
                return;
            }
            ovMarkers = false;
            ovSourceName = null;
            if (mode.equals("nav1")) {
                applyNavStep((int) ((elapsed / 20000L) % 4L), now, 4);
                return;
            }
            if (mode.equals("layout")) {
                applyLayoutStep((int) ((elapsed / 15000L) % 4L), now, 4);
                return;
            }
            long cyclePos = elapsed % 140000L;
            if (cyclePos < 80000L) {
                applyNavStep((int) (cyclePos / 20000L), now, 8);
            } else {
                applyLayoutStep((int) ((cyclePos - 80000L) / 15000L) + 4, now, 8);
            }
        } catch (Throwable t) {
        }
    }

    private static void applyTypeStep(int idx, long now) {
        int[] sis = new int[] { 0, 67, 68, 73, 74, 72, 1, 2, 73, 73 };
        int pi = (idx == 8) ? 68 : 72;
        int si = sis[idx];
        int ti = (idx == 8) ? 74 : 74;
        int qi = 73;
        int dispNum = idx + 1;
        if (dispNum != lastStep || lastDispTotal != 10) {
            lastStep = dispNum;
            lastDispTotal = 10;
            ovNavOp = -1; ovInfoState = -1; ovSrcType = -1;
            ovPi = pi; ovSi = si; ovTi = ti; ovQi = qi;
            ovMarkers = true;
            ovSourceName = (idx == 9) ? "text:SRC999" : null;
            Diag.log("TYPETEST STEP " + dispNum + "/10 (10s) @ " + new java.util.Date(now).toString()
                + ": pi/si/ti/qi=" + pi + "/" + si + "/" + ti + "/" + qi
                + " S=S" + si + " T=T" + ti + " Q=Q" + qi + (ovSourceName != null ? " ActiveSourceName=SRC999" : ""));
        }
    }

    private static void applyNavStep(int idx, long now, int total) {
        int dispNum = idx + 1;
        if (dispNum != lastStep || lastDispTotal != total) {
            lastStep = dispNum;
            lastDispTotal = total;
            ovPi = -1; ovSi = -1; ovTi = -1;
            String head = "AUTOTEST STEP " + dispNum + "/" + total + " @ " + new java.util.Date(now).toString() + ": ";
            if (idx == 0) {
                ovNavOp = 1; ovInfoState = -1; ovSrcType = -1;
                Diag.log(head + "nav_op_state=1 (Navi FSG OFF_STAND_BY)");
            } else if (idx == 1) {
                ovNavOp = 0; ovInfoState = -1; ovSrcType = -1;
                Diag.log(head + "nav_op_state=0 (Navi FSG NORMAL_OPERATION)");
            } else if (idx == 2) {
                ovNavOp = -1; ovInfoState = 0; ovSrcType = -1;
                Diag.log(head + "info_state=0 (InfoStates = NO_ERROR)");
            } else {
                ovNavOp = 1; ovInfoState = 0; ovSrcType = 1;
                Diag.log(head + "combo nav_op_state=1 + info_state=0 + sourceType=1");
            }
        }
    }

    private static void applyLayoutStep(int idx, long now, int total) {
        int local = idx >= 4 ? idx - 4 : idx;
        int dispNum = idx + 1;
        if (dispNum != lastStep || lastDispTotal != total) {
            lastStep = dispNum;
            lastDispTotal = total;
            ovNavOp = -1; ovInfoState = -1; ovSrcType = -1;
            String desc;
            if (local == 0) {
                ovPi = 68; ovSi = 73; ovTi = 74; desc = "68/73/74";
            } else if (local == 1) {
                ovPi = 72; ovSi = 73; ovTi = 74; desc = "72/73/74";
            } else if (local == 2) {
                ovPi = 72; ovSi = 72; ovTi = 72; desc = "72/72/72";
            } else {
                ovPi = 68; ovSi = 68; ovTi = 68; desc = "68/68/68";
            }
            Diag.log("AUTOTEST STEP " + dispNum + "/" + total + " @ " + new java.util.Date(now).toString() + ": pi/si/ti = " + desc);
        }
    }

    private static void clearOv() {
        ovNavOp = -1; ovInfoState = -1; ovSrcType = -1;
        ovPi = -1; ovSi = -1; ovTi = -1; ovQi = -1;
        ovMarkers = false; ovSourceName = null;
    }
}
