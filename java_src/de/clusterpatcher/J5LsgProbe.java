package de.clusterpatcher;

import de.vw.mib.asl.framework.internal.framework.ServiceManager;
import de.vw.mib.genericevents.AbstractTarget;
import de.vw.mib.genericevents.EventGeneric;
import de.vw.mib.genericevents.GenericEvents;
import org.dsi.ifc.bap.DSIBAP;
import org.dsi.ifc.bap.DSIBAPListener;
import java.util.Hashtable;

/**
 * Read-only J5 LSG BAP-state probe via DSIBAP service (getBAPState), using its OWN Target so
 * responses come back only to our listener (no setNotification -> does not steal ASL BAP events).
 * Optional manual test key lsg_set_hmi="LSG:STATE" calls DSIBAP.setHMIState (off by default).
 * Java 1.3 source; never throws.
 */
public final class J5LsgProbe implements DSIBAPListener {
    private static J5LsgProbe inst = null;
    private static int failCount = 0;

    private DSIBAP bap;
    private ProbeTarget target;
    private long lastPollMs = 0L;
    private static long lastStartTryMs = 0L;
    private long lastHmiMs = 0L;
    private long lastSummaryMs = 0L;
    private String lastSetKey = "";
    private final Hashtable states = new Hashtable();      // lsg Integer -> "state" string
    private final Hashtable lastAckLog = new Hashtable();  // key "lsg:fct" -> ackType string
    private final Hashtable lastIndLog = new Hashtable();

    private static final int[] PROBE_LSGS = new int[] { 49, 50, 51, 52, 53, 54, 55, 56 };

    private static final class ProbeTarget extends AbstractTarget {
        ProbeTarget(GenericEvents g) {
            super(g);
            try { this.setTargetId(81990017); } catch (Throwable t) {}
        }
        public void gotEvent(EventGeneric e) throws Exception {
            // responses are delivered via addResponseListener, not raw events
        }
    }

    public static void tick(ClusterConfig cfg) {
        try {
            int want = cfg != null ? cfg.getLsgProbe() : 0;
            String setKey = cfg != null ? cfg.getLsgSetHmi() : "";
            if (setKey == null) setKey = "";
            if (want == 0 && setKey.length() == 0) {
                return;
            }
            long now = System.currentTimeMillis();
            if (inst == null) {
                if (now - lastStartTryMs < 3000L) {
                    return;
                }
                lastStartTryMs = now;
                if (failCount > 20) {
                    return;
                }
                J5LsgProbe p = new J5LsgProbe();
                if (!p.initDsi()) {
                    failCount++;
                    return;
                }
                inst = p;
                Diag.log("LSGProbe: DSIBAP connected OK (read-only probe active)");
            }
            inst.poll(now, want != 0, setKey);
        } catch (Throwable t) {
        }
    }

    private boolean initDsi() {
        try {
            GenericEvents ge = ServiceManager.eventMain;
            this.target = new ProbeTarget(ge);
            this.bap = (DSIBAP) ServiceManager.dsiServiceLocator.getService((de.vw.mib.genericevents.Target) this.target, (Class) DSIBAP.class);
            if (this.bap == null) {
                return false;
            }
            ServiceManager.dsiServiceLocator.addResponseListener((de.vw.mib.genericevents.Target) this.target, (Class) DSIBAPListener.class, (org.dsi.ifc.base.DSIListener) this);
            return true;
        } catch (Throwable t) {
            if (failCount < 3 || failCount % 10 == 0) {
                Diag.log("LSGProbe initDsi failed (count=" + failCount + "): " + String.valueOf(t));
            }
            return false;
        }
    }

    private void poll(long now, boolean doRead, String setKey) {
        try {
            if (setKey.length() > 0 && !setKey.equals(lastSetKey)) {
                lastSetKey = setKey;
                lastHmiMs = 0L; // apply immediately
                Diag.log("LSGProbe config lsg_set_hmi changed to " + setKey);
            }
            if (setKey.length() > 0 && now - lastHmiMs > 3000L) {
                lastHmiMs = now;
                int colon = setKey.indexOf(':');
                if (colon > 0) {
                    try {
                        int lsg = Integer.parseInt(setKey.substring(0, colon).trim());
                        int st = Integer.parseInt(setKey.substring(colon + 1).trim());
                        this.bap.setHMIState(lsg, st);
                        Diag.log("LSGProbe called setHMIState(" + lsg + ", " + st + ")");
                    } catch (Throwable t) {
                    }
                }
            }
            if (!doRead) {
                return;
            }
            if (now - lastPollMs > 5000L) {
                lastPollMs = now;
                for (int i = 0; i < PROBE_LSGS.length; i++) {
                    try {
                        this.bap.getBAPState(PROBE_LSGS[i]);
                    } catch (Throwable t) {
                    }
                }
            }
            if (now - lastSummaryMs > 15000L) {
                lastSummaryMs = now;
                StringBuffer sb = new StringBuffer(200);
                sb.append("LSGProbe summary:");
                for (int i = 0; i < PROBE_LSGS.length; i++) {
                    Object v = states.get(new Integer(PROBE_LSGS[i]));
                    sb.append(' ').append(PROBE_LSGS[i]).append('=').append(v != null ? v.toString() : "?");
                }
                Diag.log(sb.toString());
            }
        } catch (Throwable t) {
        }
    }

    public void bapStateStatus(int n, int n2) {
        try {
            String val = String.valueOf(n2);
            Object prev = states.get(new Integer(n));
            states.put(new Integer(n), val);
            if (prev == null || !val.equals(prev.toString())) {
                Diag.log("LSGProbe bapStateStatus lsg=" + n + " state=" + n2 + (prev != null ? " (was " + prev + ")" : ""));
            }
        } catch (Throwable t) {
        }
    }

    public void acknowledge(int n, int n2, int n3) {
        try {
            String key = n + ":" + n2;
            String v = String.valueOf(n3);
            Object prev = lastAckLog.get(key);
            if (prev == null || !v.equals(prev.toString())) {
                lastAckLog.put(key, v);
                Diag.log("LSGProbe ack lsg=" + n + " fct=" + n2 + " type=" + n3);
            }
        } catch (Throwable t) {
        }
    }

    public void indication(int n, int n2, int n3, int n4, int n5) {
        try {
            String key = "I" + n + ":" + n2 + ":" + n4 + ":" + n5;
            Object prev = lastIndLog.get(key);
            if (prev == null || !prev.equals(new Integer(n3))) {
                lastIndLog.put(key, new Integer(n3));
                Diag.log("LSGProbe ind lsg=" + n + " fct=" + n2 + " a=" + n3 + " type=" + n4 + " d=" + n5);
            }
        } catch (Throwable t) {
        }
    }

    public void indicationVoid(int n, int n2, int n3) {
        try {
            String key = "IV" + n + ":" + n2;
            Object prev = lastIndLog.get(key);
            if (prev == null || !prev.equals(new Integer(n3))) {
                lastIndLog.put(key, new Integer(n3));
                Diag.log("LSGProbe indVoid lsg=" + n + " fct=" + n2 + " a=" + n3);
            }
        } catch (Throwable t) {
        }
    }

    public void indicationByteSequence(int n, int n2, int n3, byte[] byArray) {
    }

    public void asyncException(int n, String s, int n2) {
        try {
            Diag.log("LSGProbe asyncException lsg=" + n + " msg=" + s + " code=" + n2);
        } catch (Throwable t) {
        }
    }

    public void indicationError(int n, int n2, int n3) {
        try {
            Diag.log("LSGProbe indError lsg=" + n + " fct=" + n2 + " err=" + n3);
        } catch (Throwable t) {
        }
    }
}
