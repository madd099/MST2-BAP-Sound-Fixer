**MST2 BAP Sound Fixer** outputs live vehicle parameters and factory cluster icons to the central screen of a **PQ (MaxiDOT)** cluster from an **MIB2 Technisat/Preh** head unit, directly in the factory **SOUND** menu via BAP. Installs from USB/SD via Toolbox.

Tested in a real car: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (firmware `MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`, 12-button multi-function steering wheel).

![MST2 BAP Sound Fixer](https://raw.githubusercontent.com/madd099/MST2-BAP-Sound-Fixer/main/screenshots/01_main_window.png)

### Features
- Live parameters in the SOUND menu lines: oil temperature, range, outside temperature, vehicle speed, steering wheel angle, engine RPM, average consumption, trip distance and trip time, "Сейчас играет" / track and artist from radio (RDS).
- **Factory cluster icons in parameter lines** (`F7EA` consumption, `F7E9` fuel pump, `F7F1` snowflake, etc.): the icon replaces the label prefix; clicking **«Без значка» ("No icon")** restores the text label.
- Up to **3 pages** switched by a long press of a steering wheel button (`mp_key=44` by default).
- **«Не исполн.» ("Not playing")** when the audio source is removed; **FM RDS RadioText**; automatic 5F fault-code clearing once per boot (removes the "Навигация SEAT/VW/Skoda" placeholder on converted units — **needed so the sound menu works on converted units (PQ conversions or ZR HMI on a PQ unit)**).

### Installation (quick start)
1. Extract **`mib-patch.zip`** from the `release/` folder (or a zip built in `MST2BAPSoundFixer.exe` via «Собрать патч») into the **root directory of a Toolbox USB/SD card**.
2. In the head unit open **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. On the **Install** screen do not remove the USB/SD card and do not press BACK — the unit reboots by itself after 5 seconds.

> **Note:** tested on one specific combination (SEAT PQ35 + **MIB2 Composition Media**, firmware `MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`).
> Operation with other head units, firmware versions or non-PQ clusters is not guaranteed — use at your own risk.

> `MST2BAPSoundFixer.exe` GUI is in Russian (click «Собрать патч» to build a patch zip).

<details>
<summary>SHA-256 checksums</summary>

```text
18e90d308ef5234b7ea86a49ee7dacb740f2ab136141bed07e510f8878776f88  MST2BAPSoundFixer.exe
2684d3bbdf5097c5dc0dc5cea7709ea608f8a6a64852271eb4026082a46ef769  mib-patch.zip
```

</details>
