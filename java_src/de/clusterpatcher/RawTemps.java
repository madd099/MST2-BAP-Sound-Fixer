package de.clusterpatcher;

import java.lang.reflect.Field;
import org.dsi.ifc.global.CarBCTemperature;

/**
 * ClusterPatcher raw BC temperature capture (passive).
 *
 * ASLCarBordComputerHsmTarget clamps oil temperature to 50..150 C and writes 10535
 * (valid flag 10537), coolant to 10538 (valid 10540). Each DSICarKombi oil/coolant callback
 * runs sequentially on one thread and starts by calling temperature.getTemperatureUnit().
 * Between one instance's getTemperatureUnit() and the next instance's getTemperatureUnit()
 * only the previous callback body executed — so comparing datapool snapshots before/after
 * tells us exactly which channel (oil vs coolant) the previous instance belonged to,
 * without touching any stock values.
 *
 * Java 1.3 source; never throws.
 */
public final class RawTemps {
    private static final int OIL_VAL = 10535, OIL_VALID = 10537;
    private static final int COOL_VAL = 10538, COOL_VALID = 10540;

    private static Object dataPool = null;
    private static boolean dpTried = false;

    private static CarBCTemperature pending = null;

    private static volatile boolean hasOil = false;
    private static volatile float oilVal = 0f;
    private static volatile int oilUnit = 0;
    private static volatile int oilState = 0;
    private static volatile long oilTime = 0L;

    private static volatile boolean hasCool = false;
    private static volatile float coolVal = 0f;
    private static volatile int coolUnit = 0;
    private static volatile int coolState = 0;
    private static volatile long coolTime = 0L;

    private static int lastResolvedKind = 0;      // 1 = oil, 2 = cool
    private static float lastOilRaw = -999f, lastCoolRaw = -999f;
    private static long lastLogMs = 0L;
    private static String lastLogSig = "";

    private RawTemps() {
    }

    public static synchronized boolean hasOil() {
        return hasOil && (System.currentTimeMillis() - oilTime) < 90000L;
    }

    public static synchronized float oilValue() {
        return oilVal;
    }

    public static synchronized boolean hasCool() {
        return hasCool && (System.currentTimeMillis() - coolTime) < 90000L;
    }

    public static synchronized float coolValue() {
        return coolVal;
    }

    public static void onUnitStart(CarBCTemperature cur) {
        try {
            if (cur == null) {
                return;
            }
            if (pending != null && pending != cur && !pending.cpDone) {
                finish(pending);
            }
            cur.bOilV = dpInt(OIL_VAL, -99999);
            cur.bCoolV = dpInt(COOL_VAL, -99999);
            cur.bOilValid = dpBool(OIL_VALID, false);
            cur.bCoolValid = dpBool(COOL_VALID, false);
            cur.cpRaw = cur.temperatureValue;
            cur.cpUnit = cur.temperatureUnit;
            cur.cpState = cur.state;
            cur.bCalledVal = false;
            cur.cpDone = false;
            pending = cur;
        } catch (Throwable t) {
        }
    }

    private static void finish(CarBCTemperature p) {
        p.cpDone = true;
        int aOilV = dpInt(OIL_VAL, -99999);
        int aCoolV = dpInt(COOL_VAL, -99999);
        boolean aOilValid = dpBool(OIL_VALID, false);
        boolean aCoolValid = dpBool(COOL_VALID, false);

        boolean oilValDiff = p.bOilV != aOilV;
        boolean coolValDiff = p.bCoolV != aCoolV;
        boolean oilFlDiff = p.bOilValid != aOilValid;
        boolean coolFlDiff = p.bCoolValid != aCoolValid;

        int kind = 0;
        if (oilValDiff && !coolValDiff) {
            kind = 1;
        } else if (coolValDiff && !oilValDiff) {
            kind = 2;
        } else if (oilFlDiff && !coolFlDiff) {
            kind = 1;
        } else if (coolFlDiff && !oilFlDiff) {
            kind = 2;
        }
        if (kind == 0) {
            // Repeated identical write — correlate with last resolved channel's raw value.
            if (lastResolvedKind == 1 && p.cpRaw > 0 && Math.abs(p.cpRaw - lastOilRaw) < 2.5f) {
                kind = 1;
            } else if (lastResolvedKind == 2 && Math.abs(p.cpRaw - lastCoolRaw) < 2.5f) {
                kind = 2;
            }
        }

        long now = System.currentTimeMillis();
        if (kind == 1) {
            oilVal = p.cpRaw;
            oilUnit = p.cpUnit;
            oilState = p.cpState;
            oilTime = now;
            hasOil = true;
            lastResolvedKind = 1;
            lastOilRaw = p.cpRaw;
        } else if (kind == 2) {
            coolVal = p.cpRaw;
            coolUnit = p.cpUnit;
            coolState = p.cpState;
            coolTime = now;
            hasCool = true;
            lastResolvedKind = 2;
            lastCoolRaw = p.cpRaw;
        }

        try {
            String sig = kind + ":" + p.cpState + ":" + ((int) (p.cpRaw * 2f)) + ":" + p.cpUnit;
            if (!sig.equals(lastLogSig) || now - lastLogMs > 8000L) {
                lastLogSig = sig;
                lastLogMs = now;
                String kName = kind == 1 ? "OIL" : (kind == 2 ? "COOL" : "?");
                de.clusterpatcher.Diag.log("TempRaw " + kName + " raw=" + p.cpRaw + " st=" + p.cpState + " u=" + p.cpUnit
                        + " callVal=" + p.bCalledVal + " dpOil=" + aOilV + "/" + aOilValid + " dpCool=" + aCoolV + "/" + aCoolValid);
            }
        } catch (Throwable t) {
        }
    }

    private static Object dataPool() {
        synchronized (RawTemps.class) {
            if (dpTried) {
                return dataPool;
            }
            dpTried = true;
            try {
                Object apm = de.vw.mib.asl.framework.internal.framework.ServiceManager.aslPropertyManager;
                if (apm == null) {
                    return null;
                }
                if (apm instanceof de.vw.mib.datapool.ASLDatapool) {
                    dataPool = apm;
                    return dataPool;
                }
                Class c = apm.getClass();
                while (c != null && dataPool == null) {
                    Field[] fs = c.getDeclaredFields();
                    for (int i = 0; i < fs.length; i++) {
                        try {
                            fs[i].setAccessible(true);
                            Object v = fs[i].get(apm);
                            if (v instanceof de.vw.mib.datapool.ASLDatapool) {
                                dataPool = v;
                                break;
                            }
                        } catch (Throwable t) {
                        }
                    }
                    c = c.getSuperclass();
                }
            } catch (Throwable t) {
                dataPool = null;
            }
            return dataPool;
        }
    }

    private static int dpInt(int id, int def) {
        try {
            Object dp = dataPool();
            if (dp != null) {
                return ((de.vw.mib.datapool.ASLDatapool) dp).getInteger(id, def);
            }
        } catch (Throwable t) {
        }
        return def;
    }

    private static boolean dpBool(int id, boolean def) {
        try {
            Object dp = dataPool();
            if (dp != null) {
                return ((de.vw.mib.datapool.ASLDatapool) dp).getBoolean(id, def);
            }
        } catch (Throwable t) {
        }
        return def;
    }
}
