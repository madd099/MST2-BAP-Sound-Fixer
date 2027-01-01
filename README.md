# MST2 BAP Sound Fixer

Вывод живых параметров автомобиля и штатных значков на центральный экран приборки **PQ (MaxiDOT)** из магнитолы **MIB2** (Composition Media) прямо в штатном меню **SOUND** через BAP. Установка с USB-флешки через Toolbox — без консоли/SSH и внешних CAN-адаптеров.

Проверено в реальной машине: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (прошивка `MST2_EU_SE_ZR_P0479T`, приборка PQ, 12-кнопочный мультируль).

[English section below](#english).

---

## Скриншоты / Screenshots

| Главное окно (Экран 1 с значками) | Выбор значка (31 + «Без значка») |
|---|---|
| ![Главное окно](screenshots/01_main_window.png) | ![Пикер значков](screenshots/02_icon_picker.png) |

| Экран 2 (нота на треке) | «Без значка» — текстовые подписи |
|---|---|
| ![Экран 2 с иконками](screenshots/03_page2_icons_track_note.png) | ![Без значка](screenshots/04_bez_znachka_text_labels.png) |

| Мокап крупно | Настройки строк и значков |
|---|---|
| ![Мокап](screenshots/05_mockup_closeup.png) | ![Настройки строк](screenshots/06_settings_section_closeup.png) |

---

## Русский

### Возможности
- Живые параметры в строках экрана Sound: масло, запас хода, наружная температура, скорость, руль, обороты, средний расход (`Ср: 14.5 л/100`), пробег и время поездки, «Сейчас играет» / трек и исполнитель с радио (RDS).
- **Штатные значки приборки в строках** (`F7EA` расход, `F7E9` заправка, `F7F1` снежинка и др.): значок заменяет подпись, кнопка «Без значка» возвращает обычную подпись.
- В GUI **пикер из 31 значка**, гладкие фото-значки и **гладкий мокап** со шрифтом `Bahnschrift` (один файл Windows exe, русский интерфейс).
- До **3 страниц** по длинному нажатию клавиши руля (`mp_key=44` по умолчанию).
- **«Не исполн.»** при вынутом источнике; **RDS RadioText** на FM; авто-сброс ошибок блока 5F один раз за загрузку (убирает заглушку «Навигация SEAT» без CarScanner).
- Чистый установщик `toolbox.sh`: ASCII на экране GEM, Block A с авто-ребутом через 5 с при смене jar и Block B `NO REBOOT NEEDED!` при смене только настроек. Отладочный лог (`param_debug`) выключен по умолчанию.

### Установка (кратко)
1. Распакуйте **`mib-patch.zip`** из папки `release/` (или zip, собранный в `MST2BAPSoundFixer.exe` кнопкой «Собрать патч») в **корень USB-флешки с Toolbox**.
2. В магнитоле: **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. При экране **Install** не вынимайте флешку/SD и не жмите BACK — магнитола перезагрузится сама через 5 с.

Полные описания релиза: `release/RELEASE_DESCRIPTION.md` (RU), `release/RELEASE_DESCRIPTION_EN.md` (EN), `release/RELEASE_DESCRIPTION_RU_EN.md` (RU+EN). Контрольные суммы — `release/SHA256SUMS.txt`.

> Инструмент проверен на одной конкретной связке (SEAT PQ35 + MIB2 Composition Media `MST2_EU_SE_ZR_P0479T` + приборка PQ). Для других магнитол, прошивок или не-PQ приборок работа не гарантируется — на свой риск.

---

## English

### Features
- Live vehicle parameters and factory cluster icons in the **SOUND** menu lines on a **PQ (MaxiDOT)** cluster from an **MIB2** head unit (Composition Media) via BAP — installed from USB through Toolbox without SSH or CAN bridges.
- Factory icons replacing label prefixes with a per-line **31-icon picker** and **«Без значка» ("No icon")** fallback to standard labels. Smooth photo-derived icons in chips, picker and preview, plus a smooth `Bahnschrift` MaxiDOT mockup.
- Field-proven compact consumption format, "Не исполн." ("Not playing") on source removal, FM **RDS RadioText**, up to **3 pages** on a long steering-wheel key press (`mp_key=44`), and once-per-boot **5F DTC clearing** (removes the "Навигация SEAT" label without CarScanner).
- Clean `toolbox.sh` installer: pure ASCII GEM screen, Block A auto-reboot after 5 s on jar change and Block B `NO REBOOT NEEDED!` for config-only updates. Debug logging (`param_debug`) is off by default.
- `MST2BAPSoundFixer.exe` is in Russian (click «Собрать патч» to build a patch zip).

Release notes: `release/RELEASE_DESCRIPTION_EN.md` (English), `release/RELEASE_DESCRIPTION.md` (Russian), `release/RELEASE_DESCRIPTION_RU_EN.md` (both). Checksums: `release/SHA256SUMS.txt`.
