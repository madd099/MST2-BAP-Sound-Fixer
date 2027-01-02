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
- **ОЖ, наддув и напряжение АКБ из сырых CAN-кадров** напрямую из памяти M30 на J5 (`in32`, только чтение) — без ELM327 и CAN-мостов. Также добавлены DFM генератора (`%`), масло и обороты из CAN, момент, мощность и поперечное G из `0x367` (где шлюз J533 пересылает этот кадр; иначе `--`).
- **Параметры выбираются галочками прямо в списке** — один или два параметра в одну строку (при одном параметре «Подп.2» скрыто), со своими подписями и разделителем. В списке: масло и масло CAN, ОЖ, наддув и абс. давление впуска, АКБ и DFM, руль/запас/температура наружная/скорость, обороты (`об/мин`) и обороты CAN, 4 BC-параметра поездки/расхода, музыка/радио, момент/мощность/G, пустая строка и «Свой текст...».
- **Отдельные галки `Значок`, `Текст` и `Единицы измерения`**: кнопка значка рядом с галкой (активна только при `Значок`, 31 иконка + «Без значка»); при включённом `Текст` поле `Подп.1`/`Подп.2` может быть пустым (без штатного названия, только число), при снятом — штатная подпись; галка единиц снимает `°C`, `%`, `км` и т.д., не трогая названия треков.
- **Загрузка своего конфига кнопкой «Загрузить конфиг...»**: читает старый `clusterpatcher.conf` или целый zip патча и подтягивает все строки, подписи, иконки и страницы. 
- **Умное радио**: на радио при рекламе/пустом RDS в названии выводится частота вместо повтора станции; на SD/USB «Сейчас играет» не дублирует «Название трека», если оба на одном экране. До **3 страниц** по длинному нажатию кнопки руля (`mp_key=44`); «Не исполн.» при вынутом источнике; **RDS RadioText**; авто-сброс ошибок блока 5F один раз за загрузку (убирает «Навигация SEAT/VW/Skoda» на конвертированных юнитах).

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

- Live parameters in SOUND menu lines: oil, coolant, turbo boost, battery voltage, range, outside temperature, speed, steering angle, RPM (`об/мин`), average consumption, trip distance and trip time, plus "Сейчас играет" / radio track and artist (RDS).
- **Coolant, turbo boost and battery voltage from raw CAN frames** read directly from M30 RAM on J5 (`in32`, read-only) — no ELM327 and no CAN bridges. Also added alternator DFM load (`%`), oil and RPM from CAN, plus torque, power and lateral G from `0x367` (where the J533 gateway forwards this frame; otherwise `--`).
- **Parameters are selected via checkboxes right in the dropdown** — one or two parameters per line («Подп.2» is hidden when only one is selected), with custom labels and a separator. The list includes: oil and CAN oil, coolant, boost and absolute intake pressure, battery voltage and DFM, steering/range/outside temp/speed, RPM (`об/мин`) and CAN RPM, 4 trip/consumption BC parameters, music/radio, torque/power/lateral G, empty line and custom text «Свой текст...».
- **Separate `Значок` (Icon), `Текст` (Text) and `Единицы измерения` (Units) checkboxes**: icon button next to the checkbox (active only when `Значок` is checked, 31 icons + «Без значка»); with `Текст` enabled the `Подп.1`/`Подп.2` field may be empty (no default label, value only), with `Текст` off — the default label; the units checkbox removes `°C`, `%`, `km` etc. without touching track names.
- **Load your own config via «Загрузить конфиг...»**: reads an existing `clusterpatcher.conf` or a whole patch zip and restores all lines, labels, icons and pages.
- **Smart radio**: on radio during ads or empty RDS the title line shows frequency instead of repeating the station name; on SD/USB «Сейчас играет» does not duplicate «Название трека» when both are on the same screen. Up to **3 pages** on long steering wheel button press (`mp_key=44`); «Не исполн.» when source is missing; **RDS RadioText**; automatic 5F fault-code clearing once per boot (removes the «Навигация SEAT/VW/Skoda» label on converted units).

Release notes: `release/RELEASE_DESCRIPTION_EN.md` (English), `release/RELEASE_DESCRIPTION.md` (Russian), `release/RELEASE_DESCRIPTION_RU_EN.md` (both). Checksums: `release/SHA256SUMS.txt`.
