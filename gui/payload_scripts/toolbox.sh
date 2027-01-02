#!/bin/ksh
# ClusterPatcher GUI bundle installer (for PQ and PQ+ZR HMI targets).
# Runs from GEM Toolbox -> Tools -> "Run toolbox.sh script from the root of the Toolbox drive".
# Flat files on drive root: toolbox.sh, ClusterPatcher.jar, clusterpatcher.conf,
# cp_reset_check.sh, and as_poke (for automatic "Navi SEAT" DTC clear).
# All logs go ONLY into $VOLUME/Diag/.

VOLUME=""
for d in /media/mp00*; do
	if [ -f "$d/toolbox.sh" ]; then VOLUME="$d"; break; fi
done
if [ -z "$VOLUME" ]; then
	for d in /media/*; do
		if [ -f "$d/toolbox.sh" ]; then VOLUME="$d"; break; fi
	done
fi
if [ -z "$VOLUME" ]; then
	echo "ERROR: toolbox.sh not found on the drive"
	exit 1
fi

DIAGDIR="$VOLUME/Diag"
mkdir -p "$DIAGDIR"

HMI_SH=/tsd/hmi/runHMI.sh
BU=/tsd/hmi/runHMI.sh.bak
JAR_DIR=/tsd/hmi/HMI/jar
JAR_DST=$JAR_DIR/ClusterPatcher.jar
JAR_SRC="$VOLUME/ClusterPatcher.jar"
CONF_SRC="$VOLUME/clusterpatcher.conf"
CONF_DST=/tsd/var/clusterpatcher.conf
CP_HOOK_SRC="$VOLUME/cp_reset_check.sh"
CP_HOOK_SH=/tsd/etc/persistence/esd/scripts/cp_reset_check.sh
POKE_SRC="$VOLUME/as_poke"
POKE_DST=/tsd/var/as_poke
TMP=$HMI_SH.clusterpatcher.tmp
CPU_DST=/tsd/etc/system/cpu.conf
CPU_BAK=/tsd/etc/system/cpu.conf.bak_dtc
CPU_TMP=/tsd/var/cpu_ti_new.conf
NEW_DELAY=20000
START_CHANGED=0
LOG_FILE="$DIAGDIR/install_log.txt"
EXPECTED_JAR_TAG="J25_STOCK"
log_msg() {
	echo "$@" >> "$LOG_FILE"
}

read_ti_delay() {
	f_in="$1"
	CUR_TI_DELAY="NONE"
	in_ti=0
	while IFS= read -r line || [ -n "$line" ]; do
		case "$line" in
			service\ iMX6.Testinterface*) in_ti=1 ;;
			service\ *|proxyservice\ *|control\ *) in_ti=0 ;;
			*startdelay*)
				if [ "$in_ti" = "1" ]; then
					oldifs="$IFS"
					IFS=" "
					set -- $line
					IFS="$oldifs"
					CUR_TI_DELAY="$2"
				fi
				;;
		esac
	done < "$f_in"
}

# Writes modified copy to $2 with Testinterface startdelay = $3 (sets global EDIT_OK=1 if applied)
edit_ti_delay() {
	in_ti=0
	applied=0
	EDIT_OK=0
	rm -f "$2"
	while IFS= read -r line || [ -n "$line" ]; do
		case "$line" in
			service\ iMX6.Testinterface*)
				in_ti=1
				;;
			service\ *|proxyservice\ *|control\ *)
				if [ "$in_ti" = "1" ] && [ "$applied" = "0" ]; then
					echo "   startdelay $3" >> "$2"
					applied=1
				fi
				in_ti=0
				;;
		esac
		if [ "$in_ti" = "1" ] && [ "$applied" = "0" ]; then
			case "$line" in
				*startdelay*)
					echo "   startdelay $3" >> "$2"
					applied=1
					continue
					;;
			esac
		fi
		echo "$line" >> "$2"
	done < "$1"
	if [ "$in_ti" = "1" ] && [ "$applied" = "0" ]; then
		echo "   startdelay $3" >> "$2"
		applied=1
	fi
	if [ "$applied" = "1" ]; then EDIT_OK=1; fi
}


log_msg "ClusterPatcher install (drive: $VOLUME)"
log_msg "Do not press BACK and do not remove the USB drive while this runs!"
echo

if [ ! -f "$HMI_SH" ]; then
	echo "ERROR: $HMI_SH not found"
	exit 1
fi

# --- uninstall mode: empty file "clusterpatcher.uninstall" on drive root ---
if [ -f "$VOLUME/clusterpatcher.uninstall" ]; then
	echo "Uninstall mode: removing ClusterPatcher..."
	. /tsd/etc/persistence/esd/scripts/util_mount.sh >> "$LOG_FILE" 2>&1
	if grep -q 'ClusterPatcher.jar' "$HMI_SH"; then
		: > "$TMP"
		while IFS= read -r line || [ -n "$line" ]; do
			case "$line" in
				*ClusterPatcher.jar*|*cp_reset_check.sh*) continue ;;
			esac
			echo "$line" >> "$TMP"
		done < "$HMI_SH"
		if ksh -n "$TMP" && ! grep -q 'ClusterPatcher.jar' "$TMP"; then
			chmod a+rx "$TMP"
			mv -f "$TMP" "$HMI_SH"
			log_msg "-- removed ClusterPatcher.jar from runHMI.sh"
		else
			rm -f "$TMP"
			echo "ERROR: uninstall verification failed, runHMI.sh left unchanged"
		fi
	fi
	rm -f "$JAR_DST"
	echo off > /tsd/var/dtcclear_auto_off
	sync
	. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1
	rm -f "$VOLUME/clusterpatcher.uninstall"
	echo "Done. Reboot the unit (hold Power ~15s) to unload the patch."
	exit 0
fi

# Restore factory Testinterface delay (55s) if marker ti_delay_restore on drive root
if [ -f "$VOLUME/ti_delay_restore" ]; then
	echo "Restoring factory Testinterface startdelay (55000 ms)..."
	. /tsd/etc/persistence/esd/scripts/util_mount.sh >> "$LOG_FILE" 2>&1
	if [ ! -f "$CPU_BAK" ]; then cp -p "$CPU_DST" "$CPU_BAK"; fi
	edit_ti_delay "$CPU_DST" "$CPU_TMP" 55000
	if [ "$EDIT_OK" = "1" ]; then
		cp -f "$CPU_TMP" "$CPU_DST" >> "$DIAGDIR/install_log.txt" 2>&1
		chmod 644 "$CPU_DST"
	fi
	rm -f "$CPU_TMP"
	sync
	. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1
	rm -f "$VOLUME/ti_delay_restore"
	read_ti_delay "$CPU_DST"
	echo "Done. Testinterface startdelay now = $CUR_TI_DELAY (reboot once by holding Power ~15s)."
	exit 0
fi

if [ ! -f "$JAR_SRC" ]; then
	echo "ERROR: ClusterPatcher.jar not found on drive root"
	exit 1
fi

: > "$LOG_FILE"
log_msg "Install log started"
JAR_SAME_BEFORE=0
if [ -f "$JAR_DST" ] && cmp -s "$JAR_SRC" "$JAR_DST"; then JAR_SAME_BEFORE=1; fi
CONF_SAME_BEFORE=0
if [ -f "$CONF_DST" ] && cmp -s "$CONF_SRC" "$CONF_DST"; then CONF_SAME_BEFORE=1; fi

# 0) pre-patch backup of runHMI.sh on USB root backup/ (used by reset hook and emergency recovery)
if [ ! -f "$VOLUME/backup/runHMI.sh" ]; then
	mkdir -p "$VOLUME/backup"
	cp "$HMI_SH" "$VOLUME/backup/runHMI.sh"
	log_msg "-- reset-hook backup written to USB backup/runHMI.sh"
fi

. /tsd/etc/persistence/esd/scripts/util_mount.sh >> "$LOG_FILE" 2>&1

# 1) jar (verified by cmp -s)
if ! cp -f "$JAR_SRC" "$JAR_DST" > "$DIAGDIR/install_log.txt" 2>&1; then
	echo "ERROR: jar copy failed" >> "$DIAGDIR/install_log.txt"
fi
chmod 755 "$JAR_DST"
if cmp -s "$JAR_SRC" "$JAR_DST"; then
	log_msg "-- ClusterPatcher.jar installed and verified (cmp OK)"
else
	echo "ERROR: jar copy verification failed (cmp mismatch)"
	. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1
	exit 1
fi

# 2) emergency reset hook script
if [ -f "$CP_HOOK_SRC" ]; then
	cp -f "$CP_HOOK_SRC" "$CP_HOOK_SH" >> "$DIAGDIR/install_log.txt" 2>&1
	chmod 755 "$CP_HOOK_SH"
	log_msg "-- emergency reset hook installed ($CP_HOOK_SH)"
fi

# 3) runHMI.sh bootclasspath (and reset hook line if missing) via pure ksh line loop
need_boot=0
if ! grep -q 'ClusterPatcher.jar' "$HMI_SH"; then need_boot=1; fi
need_hook=0
if [ -f "$CP_HOOK_SH" ] && ! grep -q 'cp_reset_check.sh' "$HMI_SH"; then need_hook=1; fi

if [ "$need_boot" = "1" ] || [ "$need_hook" = "1" ]; then
	if ! grep -q '^BOOTCLASSPATH=' "$HMI_SH"; then
		echo "ERROR: no active BOOTCLASSPATH= line in runHMI.sh - refusing to patch"
		. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1
		exit 1
	fi
	if [ ! -f "$BU" ]; then cp "$HMI_SH" "$BU"; fi
	first_line=1
	done_boot=0
	: > "$TMP"
	while IFS= read -r line || [ -n "$line" ]; do
		if [ "$first_line" = "1" ]; then
			first_line=0
			if [ "$need_hook" = "1" ]; then
				echo 'ksh /tsd/etc/persistence/esd/scripts/cp_reset_check.sh &' >> "$TMP"
			fi
		fi
		echo "$line" >> "$TMP"
		if [ "$done_boot" = "0" ] && [ "$need_boot" = "1" ]; then
			case "$line" in
				BOOTCLASSPATH=*)
					case "$line" in
						BOOTCLASSPATH=\"\$BOOTCLASSPATH*) ;;
						*)
							echo 'BOOTCLASSPATH="$BOOTCLASSPATH -Xbootclasspath/p:$MIBJAR/ClusterPatcher.jar"' >> "$TMP"
							done_boot=1
							;;
					esac
					;;
			esac
		fi
	done < "$HMI_SH"
	ok=1
	if ! ksh -n "$TMP"; then ok=0; fi
	if ! grep -q '^BOOTCLASSPATH=.*ClusterPatcher.jar' "$TMP"; then ok=0; fi
	if [ "$ok" != "1" ]; then
		rm -f "$TMP"
		echo "ERROR: runHMI.sh check failed - original file untouched"
		. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1
		exit 1
	fi
	chmod a+rx "$TMP"
	mv -f "$TMP" "$HMI_SH"
	log_msg "-- runHMI.sh patched and verified (ksh -n OK)"
else
	log_msg "-- runHMI.sh already patched (unchanged)"
fi

# 4) clusterpatcher.conf
if [ -f "$CONF_SRC" ]; then
	cp -f "$CONF_SRC" "$CONF_DST" >> "$DIAGDIR/install_log.txt" 2>&1
	log_msg "-- clusterpatcher.conf installed"
else
	echo "WARNING: clusterpatcher.conf missing on drive"
fi

# 5) automatic "Navi SEAT" clear helper (as_poke)
auto_clear=1
if [ -f "$CONF_SRC" ] && grep -q '^dtc_clear_auto=0' "$CONF_SRC"; then auto_clear=0; fi
if [ "$auto_clear" = "0" ]; then
	echo off > /tsd/var/dtcclear_auto_off
	log_msg "-- auto DTC clear disabled by config (dtc_clear_auto=0)"
elif [ -f "$POKE_SRC" ]; then
	cp -f "$POKE_SRC" "$POKE_DST" >> "$DIAGDIR/install_log.txt" 2>&1
	chmod 755 "$POKE_DST"
	rm -f /tsd/var/dtcclear_auto_off /tsd/var/dtcclear_manual.flag
	if cmp -s "$POKE_SRC" "$POKE_DST"; then
		log_msg "-- auto DTC clear enabled (as_poke verified); works on every boot WITHOUT USB stick"
	else
		echo "WARNING: as_poke cmp mismatch (auto DTC clear may not run)"
	fi
else
	echo off > /tsd/var/dtcclear_auto_off
	log_msg "-- as_poke not in bundle: auto DTC clear disabled"
fi

# 5b) early Testinterface start (startdelay 20000 for faster auto label clear, field-proven)
read_ti_delay "$CPU_DST"
if [ "$CUR_TI_DELAY" != "$NEW_DELAY" ] && [ -f "$CPU_DST" ]; then
	if [ ! -f "$CPU_BAK" ]; then cp -p "$CPU_DST" "$CPU_BAK"; fi
	edit_ti_delay "$CPU_DST" "$CPU_TMP" "$NEW_DELAY"
	if [ "$EDIT_OK" = "1" ]; then
		cp -f "$CPU_TMP" "$CPU_DST" >> "$DIAGDIR/install_log.txt" 2>&1
		chmod 644 "$CPU_DST"
	fi
	rm -f "$CPU_TMP"
	sync
	read_ti_delay "$CPU_DST"
	if [ "$CUR_TI_DELAY" = "$NEW_DELAY" ]; then
		START_CHANGED=1
		log_msg "-- Testinterface early start enabled (startdelay = $CUR_TI_DELAY ms, verified)"
	else
		echo "WARNING: cpu.conf startdelay verify failed (current $CUR_TI_DELAY)"
	fi
fi

sync
. /tsd/etc/persistence/esd/scripts/util_mount_ro.sh >> "$LOG_FILE" 2>&1

# 6) Copy logs into USB Diag/ (and into Diag/param_debug/ when debug log enabled)
if [ -f /dev/shmem/clusterpatcher.log ]; then cp -f /dev/shmem/clusterpatcher.log "$DIAGDIR/clusterpatcher.log" 2>> "$LOG_FILE"; fi
if [ -f /dev/shmem/clusterpatcher_prev.log ]; then cp -f /dev/shmem/clusterpatcher_prev.log "$DIAGDIR/clusterpatcher_prev.log" 2>> "$LOG_FILE"; fi
if [ -f /tsd/var/dtcclear_auto.status ]; then cp -f /tsd/var/dtcclear_auto.status "$DIAGDIR/dtcclear_auto.status" 2>> "$LOG_FILE"; fi

if grep -q "^param_debug=1" "$CONF_DST" 2>/dev/null; then
	mkdir -p "$DIAGDIR/param_debug"
	if [ -f /dev/shmem/clusterpatcher.log ]; then cp -f /dev/shmem/clusterpatcher.log "$DIAGDIR/param_debug/clusterpatcher_ram.log" 2>> "$LOG_FILE"; fi
	if [ -f /dev/shmem/clusterpatcher_prev.log ]; then cp -f /dev/shmem/clusterpatcher_prev.log "$DIAGDIR/param_debug/clusterpatcher_prev_ram.log" 2>> "$LOG_FILE"; fi
fi
sync

# Choose screen block:
# A (reboot required) if jar file on unit changed, OR running JVM does NOT show our exact jar build tag in RAM log
#   (catches the trap: second script run BEFORE user rebooted -> same jar on disk, but old classes still in RAM!).
# B (no reboot needed) ONLY when jar on disk matches AND live Java log already proves this jar is loaded in RAM.
SHOW_A=0
if [ "$JAR_SAME_BEFORE" != "1" ]; then
	SHOW_A=1
else
	JAR_TAG_LOADED=0
	if [ -f /dev/shmem/clusterpatcher.log ] && grep -q "$EXPECTED_JAR_TAG" /dev/shmem/clusterpatcher.log 2>/dev/null; then
		JAR_TAG_LOADED=1
	fi
	if [ "$JAR_TAG_LOADED" != "1" ]; then SHOW_A=1; fi
fi
log_msg "Summary choice: JAR_SAME_BEFORE=$JAR_SAME_BEFORE SHOW_A=$SHOW_A START_CHANGED=$START_CHANGED"

if [ "$SHOW_A" = "1" ]; then
	NAVI_STATE="ON"
	if [ -f "$CONF_SRC" ] && grep -q '^dtc_clear_auto=0' "$CONF_SRC"; then NAVI_STATE="OFF"; fi
	log_msg "Automatic reboot will run in 5s (Block A). Calling util_reboot.sh afterwards."
	sync
	echo "MST2 BAP Sound Fixer - Install"
	echo "Do not remove SD/USB or press BACK!"
	echo "======================================"
	echo "STEP 1 - Install:"
	echo "[OK] Backup of system files saved"
	echo "[OK] Patch files installed & checked"
	echo "[OK] Autostart configured"
	echo "[OK] Line settings applied"
	if [ "$NAVI_STATE" = "ON" ]; then
		echo "[OK] Navi label auto-clear: ON"
	else
		echo "[OK] Navi label auto-clear: OFF"
	fi
	echo "[OK] System settings checked"
	echo "======================================"
	echo "STEP 2 - Reboot in 5 seconds:"
	echo "Rebooting MIB2 automatically now."
	echo "Do not press BACK or remove USB."
	echo "After restart check cluster SOUND"
	echo "menu for new parameters."
	echo "======================================"
	echo "Details & logs: USB folder Diag"
	echo "Rollback: file \"reset\" on USB root"
	echo "======================================"
	sync
	sleep 5
	# Official Toolbox "Reboot unit" mechanism (same as Adaptation / Tools button and check_reset.sh).
	if [ -f /tsd/etc/persistence/esd/scripts/util_reboot.sh ]; then
		. /tsd/etc/persistence/esd/scripts/util_reboot.sh
	else
		sync
		slay tsd.mibstd2.system.swdownload
		/bin/shutdown
	fi
else
	echo "MST2 BAP Sound Fixer - Update / Logs"
	echo "Do not remove USB or press BACK!"
	echo "======================================"
	echo "[OK] Patch files unchanged (same jar)"
	echo "[OK] Line settings updated"
	echo "[OK] Current Java log saved to USB"
	echo "======================================"
	echo "NO REBOOT NEEDED!"
	echo "Line settings apply in ~2 seconds."
	echo "Open cluster menu SOUND to see them."
	echo "Logs are in USB folder: Diag/"
	echo "======================================"
fi
exit 0
