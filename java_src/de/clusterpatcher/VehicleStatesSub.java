package de.clusterpatcher;

import de.vw.mib.asl.framework.api.dsiproxy.DSIProxy;
import de.vw.mib.asl.internal.impl.system.SystemServicesProvider;
import de.vw.mib.asl.internal.system.SystemServices;
import de.vw.mib.genericevents.AbstractTarget;
import de.vw.mib.genericevents.EventGeneric;
import de.vw.mib.genericevents.GenericEvents;
import org.dsi.ifc.carvehiclestates.DSICarVehicleStates;
import org.dsi.ifc.carvehiclestates.DSICarVehicleStatesListener;
import org.dsi.ifc.carvehiclestates.DynamicVehicleInfoHighFrequent;
import org.dsi.ifc.carvehiclestates.DynamicVehicleInfoMidFrequent;
import org.dsi.ifc.carvehiclestates.SemiStaticVehicleData;

/**
 * Passive subscriber on DSICarVehicleStates (default instance via DSIProxy) reading raw
 * DynamicVehicleInfoHighFrequent.wheelAngle and engineSpeed (proven live on PQ35; other fields
 * in HighFrequent and MidFrequent were measured constant placeholders on PQ35).
 *
 * v2 resilient re-subscription (fixes RPM showing '--' on some cold boots):
 * - Never latches connected=true forever and never gives up after 40 tries.
 * - A setNotification RPC sent before J5 backend service is up is silently dropped by DSI
 *   without throwing -> therefore re-send setNotification every 5s whenever raw stream is
 *   not fresh (<3s since last callback), re-acquiring service proxy every 30s in that case.
 * - Even while stream is healthy, send keepalive setNotification every 60s to survive J5
 *   service restarts; if data stalls, 5s stale re-arm loop takes over immediately.
 * - Single listener & Target instances reused -> no listener pile-up on re-arms.
 *
 * Java 1.3 source / Java 1.4 runtime only. Never throws.
 */
public final class VehicleStatesSub implements DSICarVehicleStatesListener {
    private static volatile int rawWheelAngle = 0;
    private static volatile long lastHighMs = 0L;
    private static volatile boolean hasHigh = false;
    private static volatile int rawEngineRpm = 0;

    private static DSICarVehicleStates vsService = null;
    private static long lastTryMs = 0L;
    private static long lastGetServiceMs = 0L;
    private static long lastSubCallMs = 0L;
    private static int rearmCount = 0;
    private static long lastRearmLogMs = 0L;
    private static boolean wasStale = false;

    private static long lastSteerDiagMs = 0L;
    private static int lastSteerDiagDeg = -99999;

    private static long lastHfLogMs = 0L;
    private static String lastHfStr = "";

    private static final VehicleStatesSub LISTENER = new VehicleStatesSub();
    private static VsTarget subTarget = null;

    private static final class VsTarget extends AbstractTarget {
        VsTarget(GenericEvents g) {
            super(g);
            try { this.setTargetId(81990070); } catch (Throwable t) {}
        }
        public void gotEvent(EventGeneric e) throws Exception {
        }
    }

    public static void tick() {
        try {
            long now = System.currentTimeMillis();
            if (!hasRecentRaw(3000L)) {
                // Stream stale / not yet flowing: retry every 5s (no attempt cap)
                if (now - lastTryMs < 5000L) {
                    return;
                }
                lastTryMs = now;
                ensureSubscription(now, false);
            } else {
                // Healthy stream: lightweight keepalive setNotification once per 60s
                if (now - lastSubCallMs >= 60000L) {
                    keepalive(now);
                }
                if (wasStale) {
                    wasStale = false;
                    Diag.log("VehicleStatesSub raw stream healthy again (re-arm worked, rearmCount=" + rearmCount + ")");
                }
            }
        } catch (Throwable t) {
        }
    }

    private static void keepalive(long now) {
        try {
            DSICarVehicleStates vs = vsService;
            if (vs != null) {
                vs.setNotification(new int[] { 14 }, (org.dsi.ifc.base.DSIListener) LISTENER);
                lastSubCallMs = now;
            }
        } catch (Throwable t) {
            vsService = null; // force fresh getService on next stale pass
        }
    }

    private static void ensureSubscription(long now, boolean forceServiceRefresh) {
        try {
            GenericEvents ge = de.vw.mib.asl.framework.internal.framework.ServiceManager.eventMain;
            if (ge == null) return;
            SystemServices ss = SystemServicesProvider.getSystemServices();
            if (ss == null) return;
            DSIProxy proxy = ss.getDsiProxy();
            if (proxy == null) return;
            if (subTarget == null) {
                subTarget = new VsTarget(ge);
            }
            boolean needProxy = (vsService == null || now - lastGetServiceMs >= 30000L || forceServiceRefresh);
            if (needProxy) {
                Object svcObj = proxy.getService((de.vw.mib.genericevents.Target) subTarget, (Class) DSICarVehicleStates.class);
                if (svcObj == null) {
                    Diag.log("VS getService returned null (J5 DSICarVehicleStates not up yet) — will retry in 5s");
                    return;
                }
                vsService = (DSICarVehicleStates) svcObj;
                lastGetServiceMs = now;
                proxy.addResponseListener((de.vw.mib.genericevents.Target) subTarget, (Class) DSICarVehicleStatesListener.class, (org.dsi.ifc.base.DSIListener) LISTENER);
            }
            DSICarVehicleStates vs = vsService;
            vs.setNotification(new int[] { 14 }, (org.dsi.ifc.base.DSIListener) LISTENER);
            lastSubCallMs = now;
            rearmCount++;

            if (!wasStale && rearmCount > 1) {
                wasStale = true;
            }
            if (now - lastRearmLogMs >= 15000L || rearmCount <= 2) {
                lastRearmLogMs = now;
                Diag.log("VS setNotification(14) sent #" + rearmCount + " hasData=" + hasHigh + " (5s retry until stream flows)");
            }
            if (rearmCount == 1) {
                ParamLogger.pushEvent("VS_SUB_FIRST setNotification sent");
            }
        } catch (Throwable t) {
            Diag.log("VS ensureSubscription err: " + String.valueOf(t));
            vsService = null;
        }
    }

    public static boolean hasRecentRaw(long maxAgeMs) {
        if (!hasHigh) {
            return false;
        }
        long age = System.currentTimeMillis() - lastHighMs;
        return age >= 0L && age <= maxAgeMs;
    }

    public static int getRawWheelAngle() {
        return rawWheelAngle;
    }

    public static int computeSteerDegrees(int raw, int scaleX1000) {
        long v = ((long) raw * (long) scaleX1000);
        if (v >= 0L) {
            return (int) ((v + 500L) / 1000L);
        } else {
            return (int) ((v - 500L) / 1000L);
        }
    }

    public static int getRawEngineRpm() {
        return rawEngineRpm;
    }

    public static void recordHigh(DynamicVehicleInfoHighFrequent o) {
        rawWheelAngle = o.wheelAngle;
        rawEngineRpm = o.engineSpeed;
        lastHighMs = System.currentTimeMillis();
        hasHigh = true;
    }

    public void updateDynamicVehicleInfoHighFrequent(DynamicVehicleInfoHighFrequent o, int n) {
        try {
            if (o == null) return;
            recordHigh(o);
            long nw = System.currentTimeMillis();
            int sc = 1000;
            try { ClusterConfig c = ClusterConfig.get(); if (c != null) sc = c.getSteerScaleX1000(); } catch (Throwable th) {}
            int dg = computeSteerDegrees(rawWheelAngle, sc);
            if (nw - lastSteerDiagMs >= 2500L || (dg != lastSteerDiagDeg && nw - lastSteerDiagMs >= 1200L)) {
                lastSteerDiagMs = nw;
                lastSteerDiagDeg = dg;
                Diag.log("STEER raw=" + rawWheelAngle + " deg=" + dg + " valid=" + n + " rpmRaw=" + rawEngineRpm);
            }
            if (paramDebugOn()) {
                String s = o.toString();
                if (!s.equals(lastHfStr) && (nw - lastHfLogMs >= 250L)) {
                    lastHfStr = s;
                    lastHfLogMs = nw;
                    ParamLogger.pushEvent("HVF n=" + n + " " + s);
                }
            }
        } catch (Throwable t) {}
    }

    public void updateDynamicVehicleInfoMidFrequent(DynamicVehicleInfoMidFrequent o, int n) {}

    public void updateSemiStaticVehicleData(SemiStaticVehicleData o, int n) {}

    private static boolean paramDebugOn() {
        try {
            ClusterConfig c = ClusterConfig.get();
            return c != null && c.getParamDebug() != 0;
        } catch (Throwable t) {
            return false;
        }
    }

    public void updateOilLevelViewOption(org.dsi.ifc.global.CarViewOption a, int b) {}
    public void updateOilLevelData(org.dsi.ifc.carvehiclestates.OilLevelData a, int b) {}
    public void updateVINViewOption(org.dsi.ifc.global.CarViewOption a, int b) {}
    public void updateVINData(String a, int b) {}
    public void updateKeyViewOption(org.dsi.ifc.global.CarViewOption a, int b) {}
    public void updateKeyData(org.dsi.ifc.carvehiclestates.KeyData a, int b) {}
    public void updateDrvSchoolSystem(boolean a, int b) {}
    public void updateVehicleInfoViewOptions(org.dsi.ifc.carvehiclestates.VehicleInfoViewOptions a, int b) {}
    public void updateDynamicVehicleInfoHighFrequentViewOptions(org.dsi.ifc.carvehiclestates.DynamicVehicleInfoHighFrequentViewOptions a, int b) {}
    public void updateDynamicVehicleInfoMidFrequentViewOptions(org.dsi.ifc.carvehiclestates.DynamicVehicleInfoMidFrequentViewOptions a, int b) {}
    public void updateSemiStaticVehicleDataViewOptions(org.dsi.ifc.carvehiclestates.SemiStaticDataViewOptions a, int b) {}
    public void updateDynamicVehicleInfoSCR(org.dsi.ifc.carvehiclestates.DynamicVehicleInfoSCR a, int b) {}
    public void asyncException(int a, String s, int b) {}
}
