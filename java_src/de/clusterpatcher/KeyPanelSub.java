package de.clusterpatcher;

import de.vw.mib.asl.framework.api.dsiproxy.DSIProxy;
import de.vw.mib.asl.internal.impl.system.SystemServicesProvider;
import de.vw.mib.asl.internal.system.SystemServices;
import de.vw.mib.genericevents.AbstractTarget;
import de.vw.mib.genericevents.EventGeneric;
import de.vw.mib.genericevents.GenericEvents;
import org.dsi.ifc.keypanel.DSIKeyPanel;
import org.dsi.ifc.keypanel.DSIKeyPanelListener;

/**
 * Proper DSI keypanel notification subscriber replicating stock
 * AslTargetSystemKeyPanelHandling.connectToDsiKeyPanel() EXACTLY, but on its OWN Target(s)
 * so stock HMI subscription is untouched:
 *   DSIProxy.getService(target, DSIKeyPanel.class, inst)
 *   DSIProxy.addResponseListener(target, DSIKeyPanelListener.class, inst, this)
 *   kp.setNotification(new int[]{25, 23, 20}, this)   // DSIBase method
 *
 * Each instance is subscribed AT MOST ONCE per JVM lifetime (subFlags[16]) — no repeated
 * addResponseListener accumulation every retry pass. Retries only unsubscribed instances.
 * Active only while multi-page (mp_enable=1) or param_debug=1.
 * Java 1.3 source / Java 1.4 runtime only.
 */
public final class KeyPanelSub implements DSIKeyPanelListener {
    private static long lastTryMs = 0L;
    private static int tries = 0;
    private static int okCount = 0;
    private static final boolean[] subDone = new boolean[32];

    private final int inst;

    private KeyPanelSub(int inst) {
        this.inst = inst;
    }

    private static final class KpSubTarget extends AbstractTarget {
        KpSubTarget(GenericEvents g, int tid) {
            super(g);
            try { this.setTargetId(tid); } catch (Throwable t) {}
        }
        public void gotEvent(EventGeneric e) throws Exception {
        }
    }

    public static synchronized void tick(boolean want) {
        try {
            if (!want) {
                return;
            }
            long now = System.currentTimeMillis();
            if (now - lastTryMs < 10000L || tries >= 12) {
                return;
            }
            lastTryMs = now;
            tries++;
            int stockInst = 0;
            DSIProxy proxy = null;
            try {
                SystemServices ss = SystemServicesProvider.getSystemServices();
                if (ss != null) {
                    proxy = ss.getDsiProxy();
                    try { stockInst = ss.getConfigManagerDiag().getSystemKeyPanelInstance(); } catch (Throwable t) {}
                }
            } catch (Throwable t) {
            }
            if (proxy == null) {
                return;
            }
            int[] cand = new int[] { stockInst, 0, 1, 2 };
            for (int i = 0; i < cand.length; i++) {
                int ci = cand[i];
                if (ci < 0 || ci >= subDone.length || subDone[ci]) continue;
                boolean ok = subscribeOne(proxy, ci, stockInst);
                if (ok) {
                    subDone[ci] = true;
                    okCount++;
                }
            }
            Diag.log("KP SUB pass #" + tries + " done (stockInst=" + stockInst + ") subscribedInstances=" + okCount);
        } catch (Throwable t) {
        }
    }

    private static boolean subscribeOne(DSIProxy proxy, int inst, int stockInst) {
        try {
            GenericEvents ge = de.vw.mib.asl.framework.internal.framework.ServiceManager.eventMain;
            if (ge == null) {
                return false;
            }
            int tid = 81990050 + (inst & 0xFF);
            KpSubTarget target = new KpSubTarget(ge, tid);
            KeyPanelSub sub = new KeyPanelSub(inst);
            Object svcObj = proxy.getService((de.vw.mib.genericevents.Target) target, (Class) DSIKeyPanel.class, inst);
            if (svcObj == null) {
                Diag.log("KP SUB inst=" + inst + " service null");
                return false;
            }
            DSIKeyPanel kp = (DSIKeyPanel) svcObj;
            proxy.addResponseListener((de.vw.mib.genericevents.Target) target, (Class) DSIKeyPanelListener.class, inst, (org.dsi.ifc.base.DSIListener) sub);
            kp.setNotification(new int[] { 25, 23, 20 }, (org.dsi.ifc.base.DSIListener) sub);
            Diag.log("KP SUB OK inst=" + inst + " (stock=" + stockInst + ") tid=" + tid);
            return true;
        } catch (Throwable t) {
            Diag.log("KP SUB inst=" + inst + " failed: " + String.valueOf(t));
            return false;
        }
    }

    public void updateKey2(int kb, int key, int st, int a, int b) {
        try {
            MpTrigger.onKeyStateSrc("dsi" + inst, kb, key, st, System.currentTimeMillis());
        } catch (Throwable t) {
        }
    }

    public void updateEncoder2(int a, int b, int c, int d, int e) {
        try {
            MpTrigger.onAuxKeyInfo("ENC", inst, a, b, c, d, e);
        } catch (Throwable t) {}
    }

    public void lastKey(int a, int b, int c) {
        try {
            MpTrigger.onAuxKeyInfo("LASTKEY", inst, a, b, c, 0, 0);
        } catch (Throwable t) {}
    }

    public void updateDisplayTurnMechStatus(int a, int b) {}
    public void updateRecognizerLanguage2(int a, String s, int b, int c) {}
    public void updateRecognizerMode(int a, int b, int c) {}
    public void updateCharacterEvent2(int a, String[] s, int[] b, int c) {}
    public void updateGesture2(int a, int b, int c, boolean d, int e, int f, int g, int h, int i, int j) {}
    public void genericSettingResponse(int a, int b, int c) {}
    public void updateProximity(int a, int b, int c) {}
    public void updateAdvancedProximity(int a, int b, int c, int d, int e, int f, int g, int h, int i, int j) {}
    public void updateKeyboardType(int a, int b) {}
    public void updateTouchSensitiveArea(int a, int b, int c, int d, int e, int f) {}
    public void getVersionInfo(int a, int b, String s) {}
    public void updateInputPanelReady(int a, int b, int c) {}
    public void getProperty(int a, int b, int c, int d, byte[] bytes) {}
    public void asyncException(int a, String s, int b) {}
}
