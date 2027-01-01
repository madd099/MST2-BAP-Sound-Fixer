package de.clusterpatcher;

import java.lang.reflect.Field;
import de.vw.mib.asl.internal.list.impl.GenericASLList;
import de.vw.mib.asl.internal.car.bordcomputer.transformer.CarBCMenuValueHolder;

/**
 * ClusterPatcher readers for BC menu values stored in HMI ASL lists by
 * ASLCarBordComputerHsmTarget:
 *   list 10136 = BCMenu1 (short term)   list 10137 = BCMenu2 (long term)   list 10138 = BCMenu3 (cycle)
 *   non-BI item indices (from handleBCTermGeneral / handleCarBCConsumption):
 *     0 = distance (value + valueDecimal/10, itemUnit 0=km, 1=mi)
 *     1 = time (itemUnit 2)
 *     2 = average speed (value + valueDecimal/10, itemUnit 3=km/h, 4=mph)
 *     3 = average consumption (value + valueDecimal/10, itemUnit 5=l/100km, 6=km/l, 7=mpgUS, 8=mpgUK, 9=l/h)
 *     4 = current range 1 (int value, itemUnit 0=km, 1=mi)
 * Valid booleans for consumption: 10830 (menu1), 10831 (menu2), 10832 (menu3).
 * Java 1.3 source; never throws.
 */
public final class BCData {
    private static long lastLogMs = 0L;
    private static String lastLogSig = "";

    private BCData() {
    }

    public static final class Item {
        public int value = -1;
        public int dec = 0;
        public int unit = -1;
        public boolean found = false;
        public boolean valid = true;
    }

    private static Item readItem(int listId, int index, int validProp) {
        Item it = new Item();
        try {
            GenericASLList list = generated.de.vw.mib.asl.internal.ListManager.getGenericASLList(listId);
            if (list == null) {
                return it;
            }
            Object obj = null;
            try {
                obj = list.getRowItemCacheOnly(index);
            } catch (Throwable t) {
            }
            if (obj == null) {
                try {
                    obj = list.getRowItem(index);
                } catch (Throwable t) {
                }
            }
            if (obj == null) {
                return it;
            }
            if (obj instanceof CarBCMenuValueHolder) {
                CarBCMenuValueHolder h = (CarBCMenuValueHolder) obj;
                it.value = h.value;
                it.dec = h.valueDecimal;
                it.unit = h.itemUnit;
                it.found = true;
            } else {
                Integer v = (Integer) fieldVal(obj, "value");
                if (v != null) {
                    it.value = v.intValue();
                    Integer d = (Integer) fieldVal(obj, "valueDecimal");
                    it.dec = d != null ? d.intValue() : 0;
                    Integer u = (Integer) fieldVal(obj, "itemUnit");
                    it.unit = u != null ? u.intValue() : -1;
                    it.found = true;
                }
            }
            if (validProp > 0) {
                Object dp = dataPool();
                if (dp != null) {
                    it.valid = ((de.vw.mib.datapool.ASLDatapool) dp).getBoolean(validProp, true);
                }
            }
        } catch (Throwable t) {
        }
        return it;
    }

    private static Object fieldVal(Object o, String name) {
        try {
            Class c = o.getClass();
            while (c != null) {
                try {
                    Field f = c.getDeclaredField(name);
                    f.setAccessible(true);
                    return f.get(o);
                } catch (NoSuchFieldException e) {
                    c = c.getSuperclass();
                }
            }
        } catch (Throwable t) {
        }
        return null;
    }

    private static Object dataPool() {
        try {
            Object apm = de.vw.mib.asl.framework.internal.framework.ServiceManager.aslPropertyManager;
            if (apm == null) {
                return null;
            }
            if (apm instanceof de.vw.mib.datapool.ASLDatapool) {
                return apm;
            }
            Class c = apm.getClass();
            while (c != null) {
                Field[] fs = c.getDeclaredFields();
                for (int i = 0; i < fs.length; i++) {
                    try {
                        fs[i].setAccessible(true);
                        Object v = fs[i].get(apm);
                        if (v instanceof de.vw.mib.datapool.ASLDatapool) {
                            return v;
                        }
                    } catch (Throwable t) {
                    }
                }
                c = c.getSuperclass();
            }
        } catch (Throwable t) {
        }
        return null;
    }

    public static String rangeText() {
        return rangeText(false);
    }

    public static String rangeText(boolean latin) {
        Item it = readItem(10136, 4, 0);
        logSnapshot("range", it, 0, true);
        int val = it.found ? it.value : -1;
        if (val < 0) {
            try {
                Object dp = dataPool();
                if (dp != null && ((de.vw.mib.datapool.ASLDatapool) dp).getBoolean(10850, false)) {
                    val = ((de.vw.mib.datapool.ASLDatapool) dp).getInteger(10849, -1);
                    it.unit = 0;
                }
            } catch (Throwable t) {
            }
        }
        if (val < 0) {
            return (latin ? "Range: " : "Запас: ") + "--";
        }
        return (latin ? "Range: " : "Запас: ") + val + distSuffix(it.unit, latin);
    }

    public static String tripDistText(boolean latin) {
        Item it = readItem(10136, 0, 0);
        logSnapshot("trip_dist", it, 0, true);
        return formatTripDist(it, latin);
    }

    public static String tripTimeText(boolean latin) {
        Item it = readItem(10136, 1, 0);
        logSnapshot("trip_time", it, 0, false);
        return formatTripTime(it, latin);
    }

    /** Distance holder: value = integer part, dec = tenths digit, unit 0=km/1=mi (per stock handleBCTermGeneral). */
    static String formatTripDist(Item it, boolean latin) {
        String label = latin ? "Trip: " : "Пробег: ";
        if (it == null || !it.found || it.value < 0) {
            return label + "--";
        }
        return label + num1(it.value, it.dec) + distSuffix(it.unit, latin);
    }

    /** Time holder from stock: value = CarBCTime.timeValue (minutes), valueDecimal = -1, itemUnit = 2. */
    static String formatTripTime(Item it, boolean latin) {
        String label = latin ? "Time: " : "Время: ";
        if (it == null || !it.found || it.value < 0 || it.value > 100000) {
            return label + "--";
        }
        long mins = (long) it.value;
        long h = mins / 60L;
        long m = mins % 60L;
        if (latin) {
            if (h > 0L) return label + h + "h " + m + "m";
            return label + m + " min";
        }
        if (h > 0L) return label + h + " ч " + m + " мин";
        return label + m + " мин";
    }

    public static String consText(boolean second) {
        return consText(second, false);
    }

    public static String consText(boolean second, boolean latin) {
        int listId = second ? 10137 : 10136;
        int validProp = second ? 10831 : 10830;
        Item it = readItem(listId, 3, validProp);
        logSnapshot(second ? "cons2" : "cons1", it, validProp, false);
        String label = latin ? "Avg: " : "Ср: ";
        if (!it.found || !it.valid || it.value < 0) {
            return label + "--";
        }
        return label + num1(it.value, it.dec) + consUnitSuffix(it.unit, latin);
    }

    public static String speedText(boolean second) {
        return speedText(second, false);
    }

    public static String speedText(boolean second, boolean latin) {
        int listId = second ? 10137 : 10136;
        Item it = readItem(listId, 2, 0);
        logSnapshot(second ? "speed2" : "speed1", it, 0, false);
        String label = latin ? (second ? "V2: " : "V: ") : (second ? "Скор2: " : "Скор: ");
        if (!it.found || it.value < 0 || it.value > 999) {
            return label + "--";
        }
        int rounded = it.value + (it.dec >= 5 ? 1 : 0);
        return label + rounded + (it.unit == 4 ? " mph" : (latin ? " km/h" : " км/ч"));
    }

    private static String num1(int v, int d) {
        if (d < 0 || d > 9) {
            return String.valueOf(v);
        }
        return v + "." + d;
    }

    private static String distSuffix(int unit, boolean latin) {
        if (unit == 1) {
            return " mi";
        }
        return latin ? " km" : " км";
    }

    /** Compact consumption unit suffix so line fits PQ Sound width: unit 5 l/100km -> short liter unit (" л" / " l"). */
    static String consUnitSuffix(int unit, boolean latin) {
        if (unit == 5) {
            return latin ? " l/100" : " \u043b/100";
        }
        return consSuffix(unit, latin);
    }

    private static String consSuffix(int unit, boolean latin) {
        if (latin) {
            switch (unit) {
                case 5: return " l/100km";
                case 6: return " km/l";
                case 9: return " l/h";
                default: break;
            }
        }
        switch (unit) {
            case 5:
                return " л/100км";
            case 6:
                return " км/л";
            case 7:
                return " mpgUS";
            case 8:
                return " mpgUK";
            case 9:
                return " л/ч";
            default:
                return "";
        }
    }

    private static void logSnapshot(String tag, Item it, int validProp, boolean isInt) {
        try {
            long now = System.currentTimeMillis();
            if (now - lastLogMs < 4000L && tag.equals(lastTagLog)) {
                return;
            }
            String sig = tag + ":" + it.found + ":" + it.value + ":" + it.dec + ":" + it.unit + ":" + it.valid;
            lastLogMs = now;
            lastTagLog = tag;
            de.clusterpatcher.Diag.log("BCList " + tag + " found=" + it.found + " value=" + it.value + "." + it.dec + " unit=" + it.unit + " valid=" + it.valid);
        } catch (Throwable t) {
        }
    }

    private static String lastTagLog = "";
}
