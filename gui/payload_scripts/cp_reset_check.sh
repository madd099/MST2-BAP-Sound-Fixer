#!/bin/ksh
# ClusterPatcher emergency hook. Added to /tsd/hmi/runHMI.sh as
#   ksh /tsd/etc/persistence/esd/scripts/cp_reset_check.sh &
# next to the toolbox's check_reset.sh (if that one exists).
#
# Recovery: empty file "reset" in the root of ANY inserted SD card or USB stick + reboot.
# Unlike the toolbox check_reset.sh (which scans only SD1/SD2 = /media/mp000..mp001), this
# one scans every /media/mp00* drive, so the "reset" file on the toolbox USB stick (USB2HSD
# installs, one-SD-slot Composition Media units) works too.
#
# On trigger it deletes "reset" (no reboot loop), restores /tsd/hmi/runHMI.sh from
# <drive>/backup/runHMI.sh or /tsd/hmi/runHMI.sh.bak, writes a log next to the reset file
# and reboots. Self-contained: no toolbox scripts required. Inert unless "reset" exists.

HMI_SH=/tsd/hmi/runHMI.sh
BU=/tsd/hmi/runHMI.sh.bak
WAIT_MAX=30

[ -f "$HMI_SH" ] || exit 0

# give the storage manager up to 30 s to mount SD/USB (off the critical boot path)
_w=0
while [ $_w -lt $WAIT_MAX ]; do
	_found=0
	for _m in /media/mp00*; do
		if [ -d "$_m" ]; then
			_found=1
			break
		fi
	done
	if [ "$_found" = "1" ]; then
		break
	fi
	sleep 1
	_w=$((_w + 1))
done

for _m in /media/mp00*; do
	[ -f "$_m/reset" ] || continue

	LOG="$_m/reset_cp.log"
	rm -f "$_m/reset"
	sync
	echo "$(date) cp reset hook fired, mount=$_m" >> "$LOG"

	if [ -f "$_m/backup/runHMI.sh" ]; then
		SRC="$_m/backup/runHMI.sh"
	elif [ -f "$BU" ]; then
		SRC="$BU"
	else
		echo "$(date) ERROR: no runHMI.sh backup found (neither $_m/backup/runHMI.sh nor $BU)" >> "$LOG"
		break
	fi

	echo "$(date) restoring $HMI_SH from $SRC" >> "$LOG"
	sync
	mount -t qnx6 -o remount,rw /dev/hd0t177 /
	cp -f "$SRC" "$HMI_SH" >> "$LOG" 2>&1
	chmod a+rx "$HMI_SH"
	sync
	mount -t qnx6 -o remount,ro /dev/hd0t177 /

	echo "$(date) rebooting" >> "$LOG"
	sync
	slay tsd.mibstd2.system.swdownload >/dev/null 2>&1
	/bin/shutdown
	break
done
exit 0
