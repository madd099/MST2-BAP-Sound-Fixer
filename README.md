# MST2 BAP Sound Fixer

Вывод живых параметров автомобиля и штатных значков на центральный экран приборки **PQ (MaxiDOT)** из магнитолы **MIB2 Technisat/Preh** прямо в штатном меню **SOUND** через BAP. Установка с USB/SD через Toolbox.

Проверено в реальной машине: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (прошивка `MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`, 12-кнопочный мультируль).

[English section below](#english).

---

## Скриншоты / Screenshots

![Главное окно](screenshots/01_main_window.png) 

---

## Русский

### Возможности

- Живые параметры в строках экрана Sound: масло, ОЖ, наддув, напряжение АКБ, запас хода, наружная температура, скорость, руль, обороты (`об/мин`), средний расход, пробег и время поездки, «Сейчас играет» / трек и исполнитель с радио (RDS).
- **ОЖ, наддув и напряжение АКБ из сырых CAN-кадров** напрямую из памяти M30 на J5 (`in32`, только чтение) — без ELM327 и CAN-мостов, с удержанием значения до 3 с против мерцания. Также добавлены DFM генератора (`%`), масло и обороты из CAN, а по формулам SportPage2 — момент, мощность и поперечное G из `0x367` (где шлюз J533 пересылает этот кадр; иначе `--`).
- **Параметры выбираются галочками прямо в списке** — один или два параметра в одну строку (при одном параметре «Подп.2» скрыто), со своими подписями и разделителем. В списке: масло и масло CAN, ОЖ, наддув и абс. давление впуска, АКБ и DFM, руль/запас/температура наружная/скорость, обороты (`об/мин`) и обороты CAN, 4 BC-параметра поездки/расхода, музыка/радио, момент/мощность/G, пустая строка и «Свой текст...».
- **Отдельные галки `Значок`, `Текст` и `Единицы измерения`**: кнопка значка рядом с галкой (активна только при `Значок`, 31 иконка + «Без значка»); при включённом `Текст` поле `Подп.1`/`Подп.2` может быть пустым (без штатного названия, только число), при снятом — штатная подпись; галка единиц снимает `°C`, `%`, `км` и т.д., не трогая названия треков.
- **Загрузка своего конфига кнопкой «Загрузить конфиг...»**: читает старый `clusterpatcher.conf` или целый zip патча и подтягивает все строки, подписи, иконки и страницы. Мокап MaxiDOT повторяет реальную приборку: строки по центру, до 16 знаков и штатное сокращение длинных строк до «14 + ..» (плюс метка «обрежется» только при физическом переполнении).
- **Умное радио и защита от дублей по умолчанию (без галок)**: на радио при рекламе/пустом RDS в названии выводится частота вместо повтора станции; на SD/USB «Сейчас играет» не дублирует «Название трека», если оба на одном экране. До **3 страниц** по длинному нажатию кнопки руля (`mp_key=44`); «Не исполн.» при вынутом источнике; **RDS RadioText**; авто-сброс ошибок блока 5F один раз за загрузку (убирает «Навигация SEAT/VW/Skoda» на конвертированных юнитах).

### Установка (кратко)
1. Распакуйте **`mib-patch.zip`** из папки `release/` (или zip, собранный в `MST2BAPSoundFixer.exe` кнопкой «Собрать патч») в **корень USB-флешки с Toolbox**.
2. В магнитоле: **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. При экране **Install** не вынимайте флешку/SD и не жмите BACK — магнитола перезагрузится сама через 5 с.

Полные описания релиза: `release/RELEASE_DESCRIPTION.md` (RU), `release/RELEASE_DESCRIPTION_EN.md` (EN), `release/RELEASE_DESCRIPTION_RU_EN.md` (RU+EN). Контрольные суммы — `release/SHA256SUMS.txt`.

> Инструмент проверен на одной конкретной связке (SEAT PQ35 + **MIB2 Composition Media** (прошивка `MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`).
> Для других магнитол, прошивок или не-PQ приборок работа не гарантируется — на свой риск.

---

## English

### Features

- Live parameters in SOUND menu lines: oil, coolant, boost, battery voltage, range, outside temperature, speed, steering, RPM (with unit), consumption, trip distance/time, and radio "Сейчас играет" / title / artist (RDS).
- **Coolant, boost and battery voltage from raw CAN frames** read directly from M30 RAM on J5 (`in32`, read-only) — no ELM327 or CAN bridges, 3 s anti-flicker holdover. Also alternator DFM load, CAN oil and CAN RPM, plus torque, estimated power and lateral G from `0x367` (when J533 routes it, `--` otherwise).
- **Checkbox dropdown for 1 or 2 parameters per line** (hides `Подп.2` when only 1 chosen), custom labels and separator. Separate **`Значок` / `Текст` / `Единицы измерения`** toggles (icon button enabled only with `Значок`; empty custom label allowed without default name; units can be hidden). 31 factory icons picker ("Без значка" supported).
- **"Загрузить конфиг..." (Load config)** button loads an older `.conf` or built patch `.zip` and restores all settings. MaxiDOT mockup matches the real cluster (photo-verified): **centered lines**, up to **16 chars**, native **`14 + ..`** shortening. Built-in **smart radio and duplicate protection** by default (no toggles): radio title falls back to frequency during ads, SD/USB "Сейчас играет" avoids repeating track title when `title` is on the same page.
- Up to **3 pages** on a long wheel button press (`mp_key=44`); **«Не исполн.»** ("Not playing") on source removal; FM **RDS RadioText**; once-per-boot **5F DTC clearing** via stock `testinterface` (removes "Навигация SEAT/VW/Skoda" placeholder on converted units without CarScanner). `MST2BAPSoundFixer.exe` GUI is in Russian.

Release notes: `release/RELEASE_DESCRIPTION_EN.md` (English), `release/RELEASE_DESCRIPTION.md` (Russian), `release/RELEASE_DESCRIPTION_RU_EN.md` (both). Checksums: `release/SHA256SUMS.txt`.
