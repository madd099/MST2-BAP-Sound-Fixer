Вывод живых параметров автомобиля (включая чтение сырых CAN-кадров напрямую из памяти M30) и штатных значков на центральный экран приборки **PQ (MaxiDOT)** из магнитолы **MIB2 Technisat/Preh** прямо в штатном меню **SOUND** через BAP. Установка с USB/SD через Toolbox.

Проверено в реальной машине: **SEAT Altea Freetrack 2012 (PQ35)** + **MIB2 Composition Media** (прошивка `MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`, 12-кнопочный мультируль).

![MST2 BAP Sound Fixer](https://raw.githubusercontent.com/madd099/MST2-BAP-Sound-Fixer/main/screenshots/01_main_window.png)

### Список изменений
- Параметры выбираются прямо в списке **галочками** — можно отметить **один или два параметра** сразу в одну строку приборки:
- Температура масла и температура масла из CAN;
- **Температура ОЖ** (из сырого CAN), **Наддув турбины** и **давление во впуске (абс.)**;
- **Напряжение бортсети** и **Нагрузка генератора (DFM)**;
- Угол поворота руля, запас хода, наружная температура, скорость автомобиля;
- Обороты двигателя (теперь с единицей «об/мин») и обороты из CAN;
- Средний расход (с начала поездки), средний расход (долгосрочный), пробег поездки и время поездки;
- Сейчас играет (чистая основная строка текущего источника), Название трека, Исполнитель, Исполнитель+трек;
- Момент на валу, мощность и поперечное ускорение G (если шлюз машины пересылает кадр 0x367);
- Пустая строка и «Свой текст...» (при выборе «Свой текст...» под строкой появляется поле ввода своей надписи — свой текст для каждого экрана и позиции хранится отдельно).

Под каждым параметром появилась строка настроек:
- **Значок** — ставит значок в начало строки. Кнопка выбора иконки стоит сразу рядом с этой галкой и активна, только когда галка стоит. Иконок 31 штука плюс вариант «Без значка».
- **Текст** и поля **Подп.1** / **Подп.2** — управляют подписью. Когда «Текст» снят, подставляется штатная подпись (например «ОЖ: » или «Ср: »). Когда «Текст» включен — берётся текст из «Подп.1»/«Подп.2», причём поле **может быть пустым**: тогда штатное название не подставляется и выводится только число.
- **Единицы измерения** (галочка справа в строке параметра, по умолчанию включена) — если снять, единицы не выводятся вовсе: вместо «ОЖ: 91 °C» получится «ОЖ: 91», а если и «Текст» включить с пустым «Подп.1» — просто «91». Снимает °C, км, км/ч, л/100, %, Нм, кВт, об/мин и т.д. Названия треков и станций при этом не трогаются.
- Для строки из двух параметров есть поле разделителя между ними (по умолчанию «/»), его тоже можно поменять.

Добавлена кнопка **«Загрузить конфиг...»** (справа от «Подписи параметров» в блоке 2). Можно подсунуть обратно старый файл *clusterpatcher.conf* или сразу целый готовый zip-архив патча (распаковывать не надо) — программа подтянет все строки, свои подписи, иконки, выбранные экраны и кнопку руля. Удобно поменять пару мелочей и сразу нажать «Собрать патч», не перенастраивая всё с нуля.
- **ОЖ, наддув и напряжение АКБ читаются напрямую из сырых CAN-кадров** в памяти контроллера M30 на J5 (через штатную `in32`, только чтение) — без ELM327 и CAN-мостов, с удержанием значения до 3 с против мерцания.
- **Умное радио и защита от дублей встроены по умолчанию (без галок)**: на радио при рекламе/пустом RDS строка `Название трека` показывает частоту (`102.4 МГц`), а `Исполнитель` пустеет (никаких `Relax FM / Relax FM`). На SD/USB «Сейчас играет» не дублирует «Название трека», если оба выбраны на одном экране (показывает альбом или пустую строку).
- **Мокап MaxiDOT повторяет реальную приборку** (проверено на фото): строки **центрируются по середине**, поле до **16 знаков**, длиннее 16 — штатное сокращение приборки **`14 + ..`** (не считается ошибкой); метка «обрежется» только при физическом выходе за ширину экрана.

### Основные функции и проверенная база
- До **3 страниц** по длинному нажатию клавиши руля (`mp_key=44` по умолчанию); **«Не исполн.»** при отсутствии источника; **RDS RadioText** на FM (`U+F85C` → `МГц`).
- Авто-сброс ошибок блока 5F через штатный `testinterface` один раз за загрузку (убирает заглушку «Навигация SEAT/VW/Skoda» на конвертированных юнитах без CarScanner).
- Чистый `toolbox.sh`: ASCII на экране GEM, Block A с авто-ребутом через 5 с при смене jar и Block B `NO REBOOT NEEDED!` при смене только конфига. Отладочный лог выключен по умолчанию.

### Установка (кратко)
1. Распакуйте **`mib-patch.zip`** в **корень USB-флешки с Toolbox** (или соберите свой zip в `MST2BAPSoundFixer.exe` кнопкой «Собрать патч»).
2. В магнитоле: **MIB STD2 Toolbox → Tools → Run toolbox.sh script**.
3. На экране **Install** не вынимайте флешку/SD и не жмите BACK — магнитола перезагрузится сама через 5 с.

> Инструмент проверен на одной конкретной связке: SEAT PQ35 + **MIB2 Composition Media** (`MST2_EU_SE_PQ_P0478T+ HMI от MST2_EU_SE_ZR_P0479T`) + приборка PQ. Состав доступных CAN-кадров зависит от мотора, ЭБУ и шлюза J533: недоступные в шине кадры показывают `--`. Работа на других юнитах/прошивках/не-PQ приборках не гарантируется — на свой риск.

<details>
<summary>SHA-256 для проверки</summary>

```text
4e351e0629ab8eb19c5e6b141663a5f790745de56e9d016433822bbe2155de0f  MST2BAPSoundFixer.exe
4a54d6cd50b191dc58658a9167290ed6704c33891801ecb70740d6c460321d01  mib-patch.zip
```

</details>

---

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
