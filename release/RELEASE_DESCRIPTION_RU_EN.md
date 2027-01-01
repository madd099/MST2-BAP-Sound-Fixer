**MST2 BAP Sound Fixer** — вывод живых параметров автомобиля и штатных значков на центральный экран приборки **PQ (MaxiDOT)** из магнитолы **MIB2** (Composition Media), прямо в штатном меню **SOUND** через BAP. Устанавливается с USB-флешки через Toolbox без консоли/SSH и внешних CAN-адаптеров.

Проверено в реальной машине: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (прошивка `MST2_EU_SE_ZR_P0479T`, приборка PQ, 12-кнопочный мультируль).

### Что нового в этом релизе
- **Штатные значки приборки в строках параметров**: иконка вместо длинной подписи (например значок расхода вместо «Ср:» — сразу значок и `14.5 л/100`). Выбор значка в GUI, кнопка «Без значка» возвращает обычный текст (`Ср: 14.5 л/100`, `Запас: ...`, `Снаружи: ...`).
- **Плавные иконки везде в программе**: значки вырезаны с реальных приборных экранов и сглажены — на мокапе, на кнопках-чипах и в окне выбора из 31 значка.
- **Гладкий мокап MaxiDOT** со шрифтом приборного стиля.
- Проверенное на машине ядро: `Ср: 14.5 л/100`, «Не исполн.» при вынутом источнике, RDS-текст на радио, название станции + частота, до 3 страниц по длинному нажатию клавиши руля (по умолчанию `44`), авто-удаление заглушки «Навигация SEAT» без CarScanner.

### Файлы релиза (Assets)
- **`MST2BAPSoundFixer.exe`** — готовая программа Windows (один файл, ничего рядом не нужно). Настройте строки и значки и нажмите «Собрать патч».
- **`mib-patch.zip`** — готовый патч с чистым конфигом по умолчанию (отладочное логирование выключено).
- **`SHA256SUMS.txt`** — контрольные суммы файлов.

### Как установить
1. Распакуйте **`mib-patch.zip`** (или zip, собранный в программе) в **корень USB-флешки с Toolbox** — чтобы `toolbox.sh` лежал прямо в корне, а не в подпапке.
2. Вставьте флешку в магнитолу и запустите **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. При установке/смене версии патча появится экран **Install** с автоматической перезагрузкой через 5 с: **не вынимайте флешку/SD и не нажимайте BACK** до перезагрузки. При повторном запуске для смены только настроек строк программа выдаёт **`NO REBOOT NEEDED!`** — настройки применяются за ~2 с без перезагрузки.

> SmartScreen при первом запуске `.exe`: нажмите «Подробнее» → «Выполнить в любом случае».
> **Внимание:** инструмент проверен на одной конкретной связке (SEAT PQ35 + MIB2 Comp Media с указанной прошивкой и приборкой PQ). Для других магнитол, прошивок или не-PQ приборок работа не гарантируется — используйте на свой риск. Логи пишутся только в папку `Diag/` на флешке.

<details>
<summary>SHA-256 для проверки</summary>

```text
18e90d308ef5234b7ea86a49ee7dacb740f2ab136141bed07e510f8878776f88  MST2BAPSoundFixer.exe
2684d3bbdf5097c5dc0dc5cea7709ea608f8a6a64852271eb4026082a46ef769  mib-patch.zip
```

</details>

---

**MST2 BAP Sound Fixer** displays live vehicle parameters and factory instrument-cluster icons on a **PQ (MaxiDOT)** cluster from an **MIB2** head unit (Composition Media) directly inside the factory **SOUND** menu via BAP. It installs from a USB stick through Toolbox — no console/SSH or external CAN bridge required.

Field-tested in a real car: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (firmware `MST2_EU_SE_ZR_P0479T`, PQ cluster, 12-button multi-function steering wheel).

### What's new in this release
- **Factory cluster icons in parameter lines**: an icon replaces the long label prefix (for example a consumption icon instead of the average-consumption label — icon + value directly). Choose icons in the GUI; **«Без значка» ("No icon")** restores the normal text labels (`Ср: 14.5 л/100` / `Avg: ... l/100`, `Запас:`/`Range:`, `Снаружи:`/`Out:`).
- **Smooth icons everywhere in the GUI**: icons were cropped from real cluster display photos and gently smoothed — shown on the mockup, on the line icon chips and in the 31-icon picker dialog.
- **Smooth MaxiDOT mockup** rendered with an instrument-style condensed font.
- Field-proven core on the car: compact consumption format, "Не исполн." ("Not playing") when the audio source is removed, plain RDS RadioText on FM radio, station name + frequency on radio, up to 3 pages switched by a long press of a steering-wheel key (default key code `44`), automatic clearing of the "Навигация SEAT" placeholder without CarScanner.

### Release files (Assets)
- **`MST2BAPSoundFixer.exe`** — self-contained Windows application (single file, no companion files required). **Note: the GUI interface is in Russian.** Configure your lines and icons, then click **«Собрать патч» ("Build patch")**.
- **`mib-patch.zip`** — ready-to-flash patch with a clean default configuration (debug logging is off by default).
- **`SHA256SUMS.txt`** — SHA-256 checksums of `exe` and `zip`.

### Installation
1. Extract **`mib-patch.zip`** (or the zip built in the GUI) into the **root directory of your Toolbox USB stick** — `toolbox.sh` must sit directly in the root, not inside a subfolder.
2. Insert the stick into the car and open **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. On a fresh install or jar update an **Install** screen appears with automatic reboot in 5 seconds: **do not remove the USB/SD stick and do not press BACK** until the unit restarts. Re-running the script to change only line settings prints **`NO REBOOT NEEDED!`** — settings are applied live in ~2 seconds without rebooting.

> Windows SmartScreen on first `.exe` launch: click **«Подробнее» ("More info") → «Выполнить в любом случае» ("Run anyway")**.
> **Disclaimer:** tested on one specific setup (SEAT PQ35 + MIB2 Composition Media with the stated firmware and a PQ cluster). Operation on other head units, firmware versions or non-PQ clusters is not guaranteed — use at your own risk. Logs are written only to the `Diag/` folder on the USB stick.

<details>
<summary>SHA-256 checksums</summary>

```text
18e90d308ef5234b7ea86a49ee7dacb740f2ab136141bed07e510f8878776f88  MST2BAPSoundFixer.exe
2684d3bbdf5097c5dc0dc5cea7709ea608f8a6a64852271eb4026082a46ef769  mib-patch.zip
```

</details>
