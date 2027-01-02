**MST2 BAP Sound Fixer** outputs live vehicle parameters (including raw CAN frames read directly from M30 RAM) and factory cluster icons to a **PQ (MaxiDOT)** cluster's **SOUND** menu from an **MIB2 Technisat/Preh** head unit via BAP. Installs from USB/SD via Toolbox.

Tested in a real car: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (`MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`, 12-button multi-function steering wheel).

![MST2 BAP Sound Fixer](https://raw.githubusercontent.com/madd099/MST2-BAP-Sound-Fixer/main/screenshots/01_main_window.png)

### Changelog / What's new in this release
- **Parameters are selected via checkboxes directly in the dropdown** — tick **one or two parameters** for a single cluster line (`Подп.2` is completely hidden when only one is selected).
- Full parameter list:
  - Oil temperature and oil temperature from CAN;
  - **Coolant temperature** (raw CAN), **turbo boost** and **intake pressure (absolute)**;
  - **Battery voltage** and **alternator load (DFM, %)**;
  - Steering wheel angle, range, outside temperature, vehicle speed;
  - Engine RPM (now with `об/мин` / `rpm` unit) and RPM from CAN;
  - Average consumption (start of trip), average consumption (long-term), trip distance and trip time;
  - «Сейчас играет» (current source main line), track title, artist, artist+track;
  - Torque, estimated power and lateral G (when the car's gateway forwards CAN frame `0x367`);
  - Empty line and custom text `Свой текст...` (selecting it shows a dedicated custom text field per line/page).
- **Per-parameter options sub-row**:
  - **Значок (Icon)** — places a factory cluster icon at the line start. Its icon-picker button sits right next to the checkbox and is enabled **only** when the checkbox is checked; 31 icons plus "Без значка" (no icon).
  - **Текст (Label text)** and **Подп.1 / Подп.2** fields — control the label. With `Текст` off the default label is used; with `Текст` on the text comes from `Подп.1`/`Подп.2` and the field **may be empty** (empty = value only, no default name inserted).
  - **Единицы измерения (Units)** checkbox (right side of the parameter row, on by default) — unchecking it hides units completely (`ОЖ: 91` or bare `91`); strips `°C`, `km`, `km/h`, `l/100`, `%`, `Nm`, `kW`, RPM unit and more without touching track/station names.
  - Custom **separator field** between two parameters on a line (default `/`).
- **"Загрузить конфиг..." (Load config) button** (right of label language in section 2) — loads an older `clusterpatcher.conf` or a whole built patch `.zip` (no extraction needed), restoring all lines, custom labels, icons, pages and wheel key. Handy for small tweaks and «Собрать патч».
- **Raw CAN reading from M30 RAM on J5** (`in32`, read-only): coolant, boost and battery voltage without ELM327 or external bridges, with 3 s anti-flicker holdover.
- **Built-in smart radio & duplicate protection (no toggles needed)**: on radio during ads with empty RDS, the title line shows frequency instead of repeating station names (`Relax FM / Relax FM` avoided). On SD/USB, when «Сейчас играет» and «Название трека» are on the same screen, «Сейчас играет» shows album (or blank) instead of repeating the track title.
- **Mockup matches real MaxiDOT photos**: lines are **centered**, field length up to **16 chars**, strings longer than 16 are natively shortened to **`14 + ..`** (not flagged as error); «обрежется» only for physical pixel overflow.

### Proven base features
- Up to **3 pages** on long steering wheel button press (`mp_key=44`); **«Не исполн.»** ("Not playing") when source missing; FM **RDS RadioText** (`U+F85C` → `МГц`).
- Once-per-boot **5F DTC clearing** via stock `testinterface` (removes "Навигация SEAT/VW/Skoda" placeholder on converted units without CarScanner).
- Clean `toolbox.sh` installer (ASCII GEM screen, Block A auto-reboot after 5 s on jar change, Block B `NO REBOOT NEEDED!` for config-only updates; debug logging off by default).

### Installation (quick start)
1. Extract **`mib-patch.zip`** into the **root directory of a Toolbox USB/SD card** (or build a zip in `MST2BAPSoundFixer.exe` via «Собрать патч»).
2. In the head unit open **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. On the **Install** screen do not remove USB/SD and do not press BACK — the unit reboots itself after 5 seconds.

> **Note:** tested on SEAT PQ35 + MIB2 Composition Media (`MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`) with a PQ cluster. Raw CAN availability depends on the car's ECU and J533 gateway routing (`--` when absent). GUI interface is in Russian. Use on other setups is at your own risk.

<details>
<summary>SHA-256 checksums</summary>

```text
4e351e0629ab8eb19c5e6b141663a5f790745de56e9d016433822bbe2155de0f  MST2BAPSoundFixer.exe
4a54d6cd50b191dc58658a9167290ed6704c33891801ecb70740d6c460321d01  mib-patch.zip
```

</details>
