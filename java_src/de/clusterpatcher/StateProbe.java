package de.clusterpatcher;

/**
 * Periodic one-line snapshot of datapool values that BAP AudioSD / NavSD / System
 * functions read, so that a short clusterpatcher.log window always contains the
 * state values (even if the log file wrapped). Never throws; Java 1.3 source.
 */
public final class StateProbe {
    private static boolean _buildTagLogged = false;
    private static long lastHbMs = 0L;
    private static String lastHbSig = "";

    private StateProbe() {
    }

    public static void logConfig(ClusterConfig cfg) {
        try {
            if (cfg == null) {
                return;
            }
            Diag.log("CFG: line1=[" + cfg.getLine(0) + "] line2=[" + cfg.getLine(1) + "] line3=[" + cfg.getLine(2) + "] line4=[" + cfg.getLine4()
                + "] pi/si/ti=" + cfg.getPiType() + "/" + cfg.getSiType() + "/" + cfg.getTiType()
                + " labels=" + cfg.getLabelsMode() + " forceOp=" + cfg.getForceOpState()
                + " infoState=" + cfg.getInfoState() + " navOp=" + cfg.getNavOpState()
                + " srcType=" + cfg.getForceSourceType() + " srcRef=" + cfg.getForceSourceRef()
                + " autoTest=" + cfg.getAutoTest());
        } catch (Throwable t) {
        }
    }

    public static void heartbeat(Object ctx) {
        if (!_buildTagLogged) { _buildTagLogged = true; try { Diag.log("CP_BUILD_TAG=J25_STOCK"); } catch (Throwable t) {} }
        try {
            long now = System.currentTimeMillis();
            ClusterConfig _cfg = ClusterConfig.get();
            TestCycle.tick(now, _cfg);
            DpWatch.tick(_cfg != null && _cfg.getDpWatch() != 0);
            J5LsgProbe.tick(_cfg);
            MpTrigger.tick(_cfg);
            ParamLogger.tick(_cfg);
            SlogKeyReader.tick(_cfg);
            VehicleStatesSub.tick();
            CanReader.tick();
            RadioTextReader.tick();
            DtcClearer.tick(now);
            if (now - lastHbMs < 3000L) {
                return;
            }
            ClusterLines.Pool p = new ClusterLines.Pool(ctx);
            int sysOn = p.getInt(1632, -1);
            int cp = p.getInt(1652, -1);
            int navDom = p.getInt(1676, -1);
            int aComp = p.getInt(1470, -1);
            int clampS = p.getBool(1685, false) ? 1 : 0;
            int navA = p.getInt(733, -1);
            int navB = p.getInt(735, -1);
            String sig = "sysOn=" + sysOn + " cp=" + cp + " navDom=" + navDom + " aComp=" + aComp
                + " clampS=" + clampS + " v733=" + navA + " v735=" + navB;
            if (!sig.equals(lastHbSig) || now - lastHbMs >= 10000L) {
                lastHbMs = now;
                lastHbSig = sig;
                Diag.log("HB " + sig);
            } else {
                lastHbMs = now;
            }
        } catch (Throwable t) {
        }
    }
}
