package de.clusterpatcher;

import de.vw.mib.asl.framework.api.dsiproxy.DSIProxy;
import de.vw.mib.asl.internal.impl.system.SystemServicesProvider;
import de.vw.mib.asl.internal.system.SystemServices;
import de.vw.mib.genericevents.AbstractTarget;
import de.vw.mib.genericevents.EventGeneric;
import de.vw.mib.genericevents.GenericEvents;
import org.dsi.ifc.radio.AMFMRadioText;
import org.dsi.ifc.radio.DSIAMFMTuner;
import org.dsi.ifc.radio.DSIAMFMTunerListener;
import org.dsi.ifc.radio.DSIUnifiedTuner;
import org.dsi.ifc.radio.DSIUnifiedTunerListener;
import org.dsi.ifc.radio.UnifiedRadioText;

/**
 * Passive direct RDS RadioText reader from J5 tuner stream (DSIAMFMTuner attr 6 + DSIUnifiedTuner attr 5).
 * Supplies full plain RadioText string shown on HMI radio screen when RadioText+ fields are empty.
 * Java 1.3 source / Java 1.4 runtime only.
 */
public final class RadioTextReader {
    private static volatile String lastRaw = "";
    private static volatile String lastArtist = "";
    private static volatile String lastTitle = "";
    private static volatile long lastRawMs = 0L;
    private static String lastLoggedSig = "";


    private static Object amFmSvcObj = null;
    private static Object uniSvcObj = null;
    private static long lastTryAmFmMs = 0L, lastGetAmFmMs = 0L, lastSubAmFmMs = 0L;
    private static long lastTryUniMs = 0L, lastGetUniMs = 0L, lastSubUniMs = 0L;
    private static int rearmCount = 0;

    private static final AmFmListener AMFM_L = new AmFmListener();
    private static final UniListener UNI_L = new UniListener();

    private static final class RtTarget extends AbstractTarget {
        RtTarget(GenericEvents g, int id) {
            super(g);
            try { this.setTargetId(id); } catch (Throwable t) {}
        }
        public void gotEvent(EventGeneric e) throws Exception {}
    }

    public static void tick() {
        try {
            long now = System.currentTimeMillis();
            if (!hasFresh(5000L)) {
                if (now - lastTryAmFmMs >= 5000L) {
                    lastTryAmFmMs = now;
                    ensureAmFm(now);
                    ensureUni(now);
                }
            } else {
                if (now - lastSubAmFmMs >= 60000L && amFmSvcObj != null) {
                    try {
                        ((DSIAMFMTuner) amFmSvcObj).setNotification(new int[] { 6, 11 }, (org.dsi.ifc.base.DSIListener) AMFM_L);
                        lastSubAmFmMs = now;
                    } catch (Throwable t) { amFmSvcObj = null; }
                }
            }
        } catch (Throwable t) {}
    }

    private static GenericEvents eventMain() {
        return de.vw.mib.asl.framework.internal.framework.ServiceManager.eventMain;
    }

    private static DSIProxy dsiProxy() {
        try {
            SystemServices ss = SystemServicesProvider.getSystemServices();
            return ss != null ? ss.getDsiProxy() : null;
        } catch (Throwable t) { return null; }
    }

    private static void ensureAmFm(long now) {
        try {
            DSIProxy proxy = dsiProxy();
            GenericEvents ge = eventMain();
            if (proxy == null || ge == null) return;
            if (amFmSvcObj == null || now - lastGetAmFmMs >= 30000L) {
                RtTarget tgt = new RtTarget(ge, 81990080);
                Object svc = proxy.getService((de.vw.mib.genericevents.Target) tgt, (Class) DSIAMFMTuner.class);
                if (svc == null) {
                    Diag.log("RDS_AMFM getService null (retry in 5s)");
                    return;
                }
                amFmSvcObj = svc;
                lastGetAmFmMs = now;
                proxy.addResponseListener((de.vw.mib.genericevents.Target) tgt, (Class) DSIAMFMTunerListener.class, (org.dsi.ifc.base.DSIListener) AMFM_L);
            }
            ((DSIAMFMTuner) amFmSvcObj).setNotification(new int[] { 6, 11 }, (org.dsi.ifc.base.DSIListener) AMFM_L);
            lastSubAmFmMs = now;
            rearmCount++;
            if (rearmCount <= 3 || rearmCount % 6 == 0) {
                Diag.log("RDS_AMFM setNotification {6,11} sent #" + rearmCount);
            }
        } catch (Throwable t) {
            Diag.log("RDS_AMFM sub err: " + String.valueOf(t));
            amFmSvcObj = null;
        }
    }

    private static void ensureUni(long now) {
        try {
            DSIProxy proxy = dsiProxy();
            GenericEvents ge = eventMain();
            if (proxy == null || ge == null) return;
            if (uniSvcObj == null || now - lastGetUniMs >= 30000L) {
                RtTarget tgt = new RtTarget(ge, 81990081);
                Object svc = proxy.getService((de.vw.mib.genericevents.Target) tgt, (Class) DSIUnifiedTuner.class);
                if (svc == null) {
                    uniSvcObj = null;
                    return;
                }
                uniSvcObj = svc;
                lastGetUniMs = now;
                proxy.addResponseListener((de.vw.mib.genericevents.Target) tgt, (Class) DSIUnifiedTunerListener.class, (org.dsi.ifc.base.DSIListener) UNI_L);
            }
            ((DSIUnifiedTuner) uniSvcObj).setNotification(new int[] { 5, 6 }, (org.dsi.ifc.base.DSIListener) UNI_L);
            lastSubUniMs = now;
        } catch (Throwable t) {
            uniSvcObj = null;
        }
    }

    public static synchronized void recordText(String rawText, long nowMs) {
        try {
            String clean = ClusterLines.cleanPqText(rawText);
            lastRaw = clean;
            lastRawMs = nowMs;
            int sep = clean.indexOf(" - ");
            if (sep > 0 && sep + 3 < clean.length()) {
                lastArtist = clean.substring(0, sep).trim();
                lastTitle = clean.substring(sep + 3).trim();
            } else {
                lastArtist = "";
                lastTitle = clean;
            }
            String sig = clean + "|" + lastArtist;
            if (!sig.equals(lastLoggedSig)) {
                lastLoggedSig = sig;
                Diag.log("RDS_TEXT raw=[" + clean + "] artist=[" + lastArtist + "] title=[" + lastTitle + "]");
                ParamLogger.pushEvent("RDS_RT raw=[" + clean + "]");
            }
        } catch (Throwable t) {}
    }

    public static boolean hasFresh(long maxAgeMs) {
        String r = lastRaw;
        if (r == null || r.length() == 0) return false;
        long age = System.currentTimeMillis() - lastRawMs;
        return age >= 0L && age <= maxAgeMs;
    }

    public static String getRaw() { return lastRaw; }
    public static String getArtist() { return lastArtist; }
    public static String getTitle() { return lastTitle; }

    public static void resetForTest() {
        lastRaw = ""; lastArtist = ""; lastTitle = ""; lastRawMs = 0L; lastLoggedSig = "";
    }

    private static final class AmFmListener implements DSIAMFMTunerListener {
        public void updateRadioText(AMFMRadioText o, int n) { if (o != null) recordText(o.text, System.currentTimeMillis()); }
        public void updateRadioTextPlus(int[] a, String[] texts, int n) {
            try {
                if (texts == null || texts.length == 0) return;
                StringBuffer sb = new StringBuffer();
                for (int i = 0; i < texts.length; i++) {
                    if (texts[i] != null && texts[i].length() > 0) {
                        if (sb.length() > 0) sb.append(" - ");
                        sb.append(texts[i]);
                    }
                }
                if (sb.length() > 0) {
                    String s = sb.toString();
                    // Only fill if plain RadioText not already fresher/same
                    if (lastRaw.length() == 0 || System.currentTimeMillis() - lastRawMs > 5000L) {
                        recordText(s, System.currentTimeMillis());
                    }
                    Diag.log("RDS_PLUS strs=[" + s + "] count=" + texts.length);
                }
            } catch (Throwable t) {}
        }
    public void updateStationList(org.dsi.ifc.radio.Station[] p0, int p1) {}
    public void updateStationListMW(org.dsi.ifc.radio.Station[] p0, int p1) {}
    public void updateStationListLW(org.dsi.ifc.radio.Station[] p0, int p1) {}
    public void updateWavebandInfoList(org.dsi.ifc.radio.WavebandInfo[] p0, int p1) {}
    public void updateAFSwitchStatus(boolean p0, int p1) {}
    public void updateREGSwitchStatus(int p0, int p1) {}
    public void updateLinkingUsageStatus(int p0, int p1) {}
    public void updateDetectedDevice(int p0, int p1) {}
    public void tuneFrequencyStepsStatus(int p0) {}
    public void selectStationStatus(int p0) {}
    public void seekStationStatus(int p0) {}
    public void updateSelectedStation(org.dsi.ifc.radio.Station p0, int p1) {}
    public void updateSelectedStationHD(org.dsi.ifc.radio.Station p0, int p1, int p2) {}
    public void prepareTuningStatus(int p0) {}
    public void selectFrequencyStatus(int p0) {}
    public void setAMBandRangeStatus(int p0) {}
    public void forceFMUpdateStatus(int p0) {}
    public void updatePiIgnoreSwitchStatus(boolean p0, int p1) {}
    public void forceAMUpdateStatus(int p0) {}
    public void updateRDSIgnoreSwitchStatus(boolean p0, int p1) {}
    public void updateMESwitchStatus(boolean p0, int p1) {}
    public void updateHdStatus(int p0, int p1) {}
    public void updateHdMode(int p0, int p1) {}
    public void updateHdStationInfo(org.dsi.ifc.radio.HdStationInfo p0, int p1) {}
    public void updateAvailability(int p0, int p1) {}
    public void updateElectronicSerialCode(java.lang.String p0, int p1) {}
    public void updateProfileState(int p0, int p1, int p2) {}
    public void profileChanged(int p0, int p1) {}
    public void profileCopied(int p0, int p1, int p2) {}
    public void profileReset(int p0, int p1) {}
    public void profileResetAll(int p0) {}
    public void asyncException(int a0, String a1, int a2) {}
    }

    private static final class UniListener implements DSIUnifiedTunerListener {
        public void updateRadioText(UnifiedRadioText o, int n) { if (o != null) recordText(o.radioText, System.currentTimeMillis()); }
        public void updateEnhancedRadioText(UnifiedRadioText o, int n) { if (o != null && o.radioText != null && o.radioText.length() > 0) recordText(o.radioText, System.currentTimeMillis()); }
    public void selectStationStatus(int p0) {}
    public void updateAudioStatus(int p0, int p1) {}
    public void updateDetectedDevice(int p0, int p1) {}
    public void updateSelectedStation(org.dsi.ifc.radio.UnifiedStation p0, int p1) {}
    public void updateStationList(org.dsi.ifc.radio.UnifiedStation[] p0, int p1) {}
    public void updateRadioTextPlus(org.dsi.ifc.radio.UnifiedRadioTextPlus p0, int p1) {}
    public void updateEnhancedRadioTextPlus(org.dsi.ifc.radio.UnifiedRadioTextPlus p0, int p1) {}
    public void updateSlideShowInfo(org.dsi.ifc.radio.DABSlideShowInfo p0, int p1) {}
    public void listMode(int p0) {}
    public void stationFollowingMode(int p0) {}
    public void updateSoftLinkSwitchStatus(int p0, int p1) {}
    public void updateRegModeStatus(int p0, int p1) {}
    public void updateDeviceUsageStatus(int p0, int p1) {}
    public void updateProfileState(int p0, int p1, int p2) {}
    public void profileChanged(int p0, int p1) {}
    public void profileCopied(int p0, int p1, int p2) {}
    public void profileReset(int p0, int p1) {}
    public void profileResetAll(int p0) {}
    public void asyncException(int a0, String a1, int a2) {}
    }
}
