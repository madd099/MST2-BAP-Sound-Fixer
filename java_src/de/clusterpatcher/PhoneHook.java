package de.clusterpatcher;

import java.util.Hashtable;

/**
 * Shared helper for telephone BAP shadows (fallback cluster screen "Phone" / "Telefon"
 * when AudioSD Sound menu is covered by the cluster's "Навигация SEAT" placeholder).
 * Default phone_enable=0: shadows only log stock values on change and never touch statuses.
 * With phone_enable=1: phone_line1..4 tokens (same syntax as line1..3) are placed into:
 *   phone_line1 -> ActiveUser.userName (both BT and CarPlay variants)
 *   phone_line2 -> NetworkProvider.networkProviderName (networkProviderState=1)
 *   phone_line3 -> NetworkProvider.serviceProviderName (serviceProviderState=1)
 *   phone_line4 -> CallInfo.pbName0 (telNumber0 cleared)
 * Java 1.3 source; never throws.
 */
public final class PhoneHook {
    private static final Hashtable lastLogs = new Hashtable();
    private static final ClusterLines.Media NO_MEDIA = new ClusterLines.Media("", "", "", 0);

    private PhoneHook() {
    }

    public static boolean enabled() {
        try {
            ClusterConfig cfg = ClusterConfig.get();
            return cfg != null && cfg.getPhoneEnable() != 0;
        } catch (Throwable t) {
            return false;
        }
    }

    public static boolean timerNeeded() {
        try {
            ClusterConfig cfg = ClusterConfig.get();
            return enabled() || (cfg != null && cfg.getPhoneOpState() >= 0);
        } catch (Throwable t) {
            return false;
        }
    }

    public static String render(int slot, Object delegateObj) {
        try {
            ClusterConfig cfg = ClusterConfig.get();
            String tok = cfg != null ? cfg.getPhoneLine(slot) : "stock";
            if (tok == null || tok.equalsIgnoreCase("stock")) {
                return null;
            }
            ClusterLines.Pool pool = new ClusterLines.Pool(delegateObj);
            int comp = pool.getInt(1470, 1);
            String s = ClusterLines.render(tok, pool, NO_MEDIA, comp);
            if (s == null) {
                return null;
            }
            int max = (slot == 1 || slot == 2) ? 38 : 48;
            if (s.length() > max) {
                s = s.substring(0, max);
            }
            return s;
        } catch (Throwable t) {
            return null;
        }
    }

    public static boolean noCall(Object phoneService, Object carPlayService) {
        try {
            if (phoneService != null) {
                int cnt = ((de.vw.mib.bap.mqbab2.common.api.phone.PhoneService) phoneService).getCurrentPhoneCallCount();
                if (cnt > 0) {
                    return false;
                }
            }
            if (carPlayService != null) {
                java.util.Iterator it = ((de.vw.mib.bap.mqbab2.common.api.carplay.CarPlayService) carPlayService).getCarPlayCalls();
                if (it != null && it.hasNext()) {
                    return false;
                }
            }
            return true;
        } catch (Throwable t) {
            return true;
        }
    }

    public static int phoneOpState() {
        try {
            ClusterConfig cfg = ClusterConfig.get();
            return cfg != null ? cfg.getPhoneOpState() : -1;
        } catch (Throwable t) {
            return -1;
        }
    }

    public static void logStock(String tag, String value) {
        try {
            Object prev = lastLogs.get(tag);
            if (prev == null || !prev.equals(value)) {
                lastLogs.put(tag, value);
                Diag.log("Tel " + tag + ": [" + Diag.codes(value) + "]");
            }
        } catch (Throwable t) {
        }
    }

    public static void logOverride(String tag, String value) {
        try {
            Diag.log("Tel " + tag + " sent OVR: [" + Diag.codes(value) + "]");
        } catch (Throwable t) {
        }
    }
}
