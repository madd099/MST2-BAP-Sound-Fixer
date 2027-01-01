#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MST2 BAP Sound Fixer — сборка патча вывода параметров на приборку PQ.

Два чётких режима:
  - «PQ»        — приборка PQ со штатной PQ HMI (нативный стек mqbpq, обычные infotext_1..3);
  - «PQ+ZR HMI» — приборка PQ с головой на прошивке ZR (стек mqb ab2 -> wire_layout=pq,
                  тоже обычные текстовые строки infotext_1..3 на проводе, без типов pi/si/ti).

В GUI только PQ-подтверждённые параметры, выбор 1 или 3 строк, мокап обычных строк приборки PQ,
одна кнопка «Собрать патч» (собирает плоский zip: toolbox.sh, ClusterPatcher.jar, as_poke,
clusterpatcher.conf, cp_reset_check.sh). Авто-удаление «Навигация SEAT» включено по умолчанию
и работает в машине без флешки после установки.

Проверка без открытия окна:  ClusterPatcherGUI.exe --selftest
"""
import os
import time
import sys
import math
import webbrowser
import zipfile
import tempfile
import shutil
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
from maxidot_font import build_screen_cells, THIN, N_COLS, N_ROWS, RULE_ROWS
import cluster_icons as CI
import smooth_icons_data as _smooth_data
import base64
import io
from PIL import Image as _PILImage, ImageTk as _PILImageTk

APP_TITLE = "MST2 BAP Sound Fixer"

BUILD_HINT = "Распакуйте в корень флешки с тулбокс и запустите скрипт в Toolbox -> Tools -> Run toolbox.sh script from the root of the Toolbox drive"

# Чёткое разделение целей: (код режима, подпись, пояснение)
TARGET_MODES = [
    ("pq_zr", "PQ + ZR HMI - приборка PQ, юнит PQ+HMI от ZR",
     "Блок Composition Media на прошивке ZR, приборка PQ. Отправка идёт в формате обычных строк приборки PQ."),
    ("pq", "PQ - приборка PQ, юнит на стандартной прошивке PQ",
     "Блок на стандартной (штатной) прошивке PQ и приборка PQ. Нативный стек приборки PQ."),
]
TARGET_LABELS = [t[1] for t in TARGET_MODES]

# Только параметры, подтверждённые живыми данными на PQ-приборке на машине.
# «Масло» — наш параметр (DSICarKombi / сырые данные температуры масла), работает и ниже 50 °C
# (проверено на машине 6–36 °C при прогреве и 74 °C на прогретом моторе).
CUSTOM_LABEL = "Свой текст..."
SOURCES = [
    ("Температура масла", "oil"),
    ("Угол поворота руля", "steer"),
    ("Запас хода", "range"),
    ("Наружная температура", "out_temp"),
    ("Скорость автомобиля", "speed"),
    ("Обороты двигателя", "rpm"),
    ("Средний расход (с начала поездки)", "cons1"),
    ("Средний расход (долгосрочный)", "cons2"),
    ("Пробег поездки", "trip_dist"),
    ("Время поездки", "trip_time"),
    ("Сейчас играет", "stock"),
    ("Название трека", "title"),
    ("Исполнитель", "artist"),
    ("Исполнитель+трек", "track"),
    ("Пустая строка", "empty"),
    (CUSTOM_LABEL, "text:"),
]
SRC_LABELS = [s[0] for s in SOURCES]
LABEL_TO_TOKEN = dict((lbl, tok) for lbl, tok in SOURCES if tok != "text:")

LABEL_LANGS = [("Русские (ru)", "ru"), ("Латиницей (latin)", "latin")]

# Стандартные коды мультируля 12-кнопочного типа (Passat B6 рестайл и др.) — org.dsi.ifc.keypanel.Constants
WHEEL_KEYS = [
    ("Правая кнопка колеса руля / OK", 44),
    ("Стрелка вверх на руле", 38),
    ("Кнопка MENU на руле", 35),
    ("Стрелка вниз на руле", 39),
    ("Стрелка влево на руле", 37),
    ("Стрелка вправо на руле", 36),
    ("Громкость + на руле", 42),
    ("Громкость - на руле", 43),
    ("Кнопка тишины (MUTE) на руле", 57),
    ("Смена источника на руле", 45),
    ("Трубка / телефон на руле", 53),
    ("Голосовой вызов на руле", 50),
]
KEY_CHOICES = [w[0] for w in WHEEL_KEYS]

MP_MODES = [
    ("Долгое нажатие (рекомендуется)", "long"),
    ("Двойное нажатие", "double"),
    ("Короткое нажатие", "short"),
]
MP_MODE_LABELS = [m[0] for m in MP_MODES]


# ---------------- pure logic ----------------

def get_payload():
    """Reads bundled components from gui/payload (or PyInstaller _MEIPASS/payload)."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "payload"))
    candidates.append(os.path.join(here, "payload"))
    candidates.append(here)
    files = {}
    for name in ("toolbox.sh", "cp_reset_check.sh", "ClusterPatcher.jar", "as_poke"):
        data = None
        for c in candidates:
            p = os.path.join(c, name)
            if os.path.isfile(p):
                data = open(p, "rb").read()
                break
        if data is None and name.endswith(".jar"):
            alt = os.path.join(os.path.dirname(here), "build", name)
            if os.path.isfile(alt):
                data = open(alt, "rb").read()
        if data is None:
            raise FileNotFoundError("Не найден компонент патча: " + name)
        if name.endswith(".sh"):
            data = data.replace(b"\r\n", b"\n")
        files[name] = data
    return files


def clean_custom_text(t):
    return " ".join((t or "").replace("\r", " ").replace("\n", " ").split())[:80]


def token_for_label(label, custom_text=""):
    if label == CUSTOM_LABEL:
        ct = clean_custom_text(custom_text)
        return ("text:" + ct) if ct else "empty"
    if label not in LABEL_TO_TOKEN:
        raise ValueError("Неизвестный параметр в списке: %r" % (label,))
    return LABEL_TO_TOKEN[label]


def target_code_from_label(lbl):
    for code, text, _ in TARGET_MODES:
        if lbl == text or lbl == code:
            return code
    raise ValueError("Не выбран режим цели (PQ или PQ+ZR HMI): %r" % (lbl,))


def _line_tokens(labels, customs, n):
    out = []
    for i in range(n):
        ct = customs[i] if (customs is not None and i < len(customs)) else ""
        out.append(token_for_label(labels[i], ct))
    return out


def apply_icon_to_token(base_tok, icon_hex):
    hx = (icon_hex or "").strip().upper()
    if not hx:
        return base_tok
    if hx not in CI.BITMAPS:
        return base_tok
    return "ic:%s:%s" % (hx, base_tok)


def apply_icons_to_toks(toks, icons):
    out = []
    for i, t in enumerate(toks):
        hx = icons[i] if (icons is not None and i < len(icons)) else ""
        out.append(apply_icon_to_token(t, hx))
    return out


def icon_from_ic_token(tok):
    t = tok or ""
    if not t.lower().startswith("ic:"):
        return ""
    c2 = t.find(":", 3)
    if c2 <= 3:
        return ""
    hx = t[3:c2].upper()
    return hx if hx in CI.BITMAPS else ""


def generate_config(target_code, num_lines, src_labels, page2_src_labels=None,
                    auto_clear=True, mp_enable=True, mp_key=44, mp_mode="long",
                    labels_mode="ru", custom_texts=None, page2_custom_texts=None,
                    mp_pages=2, page3_src_labels=None, page3_custom_texts=None,
                    debug_log=False, line_icons=None, page2_line_icons=None, page3_line_icons=None):
    """Builds clean clusterpatcher.conf WITHOUT pi/si/ti, layout=, force_op, phone or autotest keys."""
    if target_code not in ("pq", "pq_zr"):
        raise ValueError("target_code должен быть 'pq' или 'pq_zr': %r" % (target_code,))
    if num_lines not in (1, 3):
        raise ValueError("Количество строк — только 1 или 3: %r" % (num_lines,))
    if labels_mode not in ("ru", "latin"):
        raise ValueError("labels_mode должен быть 'ru' или 'latin': %r" % (labels_mode,))
    if src_labels is None or len(src_labels) < num_lines:
        raise ValueError("Не заданы параметры строк")

    toks = apply_icons_to_toks(_line_tokens(src_labels, custom_texts, num_lines), line_icons)
    lines = ["# ClusterPatcher config"]
    lines.append("line1=" + toks[0])
    if num_lines == 3:
        lines.append("line2=" + toks[1])
        lines.append("line3=" + toks[2])
    else:
        lines.append("line2=empty")
        lines.append("line3=empty")
    lines.append("labels=" + labels_mode)
    if target_code == "pq_zr":
        lines.append("wire_layout=pq")

    if mp_enable:
        mcode = int(mp_key)
        if mcode < 0 or mcode > 65535:
            raise ValueError("Код кнопки вне допустимого диапазона (0..65535): %r" % (mp_key,))
        # Способ переключения фиксирован: только удержание ("long")
        if page2_src_labels is None:
            page2_src_labels = src_labels
        toks2 = apply_icons_to_toks(_line_tokens(page2_src_labels, page2_custom_texts, num_lines), page2_line_icons)
        lines.append("page2_line1=" + toks2[0])
        if num_lines == 3:
            lines.append("page2_line2=" + toks2[1])
            lines.append("page2_line3=" + toks2[2])
        else:
            lines.append("page2_line2=empty")
            lines.append("page2_line3=empty")
        npages = 3 if int(mp_pages) == 3 else 2
        lines.append("mp_enable=1")
        lines.append("mp_pages=%d" % npages)
        lines.append("mp_key=%d" % mcode)
        lines.append("mp_mode=long")  # всегда только удержание по требованию
        if npages == 3:
            p3_labels = page3_src_labels if (page3_src_labels is not None and len(page3_src_labels) >= num_lines) else page2_src_labels
            toks3 = apply_icons_to_toks(_line_tokens(p3_labels, page3_custom_texts, num_lines), page3_line_icons)
            lines.append("page3_line1=" + toks3[0])
            if num_lines == 3:
                lines.append("page3_line2=" + toks3[1])
                lines.append("page3_line3=" + toks3[2])
            else:
                lines.append("page3_line2=empty")
                lines.append("page3_line3=empty")
        # Field-proven on car: wheel MFW keys kb=4 (e.g. key 44) never reach Java keypanel,
        # they arrive via native Itr in /dev/slog (SlogKeyReader). Needed ONLY for multi-page.
        # Writes zero file logs when param_debug is off (ParamLogger self==null -> no-op).
        lines.append("slog_reader=1")

    if debug_log:
        # Opt-in full USB trace into Diag/param_debug/ (datapool traces + MPKEY events); default OFF.
        lines.append("param_debug=1")
    if not auto_clear:
        # Read by our toolbox.sh to create /tsd/var/dtcclear_auto_off; ignored by Java parser.
        lines.append("dtc_clear_auto=0")
    return "\n".join(lines) + "\n", toks


def write_bundle_zip(zip_path, config_text):
    payload = get_payload()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("toolbox.sh", payload["toolbox.sh"])
        z.writestr("cp_reset_check.sh", payload["cp_reset_check.sh"])
        z.writestr("clusterpatcher.conf", config_text.encode("utf-8"))
        z.writestr("ClusterPatcher.jar", payload["ClusterPatcher.jar"])
        z.writestr("as_poke", payload["as_poke"])


# ---------------- GUI ----------------

class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1180x800")
        root.minsize(1080, 740)

        self.target_var = tk.StringVar(value=TARGET_MODES[0][1])
        self.num_lines = tk.IntVar(value=3)
        self.page_src_vars = {
            1: [tk.StringVar(value="Температура масла"),
                tk.StringVar(value="Угол поворота руля"),
                tk.StringVar(value="Запас хода")],
            2: [tk.StringVar(value="Наружная температура"),
                tk.StringVar(value="Скорость автомобиля"),
                tk.StringVar(value="Угол поворота руля")],
            3: [tk.StringVar(value="Наружная температура"),
                tk.StringVar(value="Средний расход (с начала поездки)"),
                tk.StringVar(value="Обороты двигателя")],
        }
        self.custom_text_vars = {}
        for pg in (1, 2, 3):
            for li in range(3):
                self.custom_text_vars[(pg, li)] = tk.StringVar(value="Мой текст")
        self.labels_lang_var = tk.StringVar(value=LABEL_LANGS[0][0])
        self.src_vars = self.page_src_vars[1]
        self.auto_clear_var = tk.BooleanVar(value=True)
        self.dbg_log_var = tk.BooleanVar(value=False)
        self.mp_enable_var = tk.BooleanVar(value=True)
        self.mp_pages_var = tk.IntVar(value=2)
        self.edit_page_var = tk.IntVar(value=1)
        self.key_choice_var = tk.StringVar(value=WHEEL_KEYS[0][0])
        self.mp_key_code_var = tk.IntVar(value=WHEEL_KEYS[0][1])
        self.mp_mode_var = tk.StringVar(value=MP_MODES[0][0])

        self.page_icons = {1: ["", "", ""], 2: ["", "", ""], 3: ["", "", ""]}
        self._last_synced_tokens = {1: ["", "", ""], 2: ["", "", ""], 3: ["", "", ""]}
        for _pg in (1, 2, 3):
            for _i in range(3):
                try:
                    _t0 = token_for_label(self.page_src_vars[_pg][_i].get(), "")
                except Exception:
                    _t0 = "empty"
                self._last_synced_tokens[_pg][_i] = _t0
                self.page_icons[_pg][_i] = CI.DEFAULT_ICON_BY_TOKEN.get(_t0, "")
        self._icon_photos = {}
        self._preview_job = None
        self._smooth_icon_photos = {}
        self._smooth_font_cache = {}

        self._build_ui()
        self.on_change()
        self.root.after(60, self.refresh_preview)

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)

        left = ttk.Frame(main, width=625)
        left.pack_propagate(False)
        left.pack(side="left", fill="both", expand=False, padx=(0, 12))
        right = ttk.Frame(main)
        right.pack(side="left", fill="both", expand=True)

        # --- BOTTOM FIRST so bottom controls never get pushed off screen ---
        bot_left = ttk.Frame(left)
        bot_left.pack(side="bottom", fill="x", pady=(6, 0))
        style = ttk.Style(self.root)
        style.configure("Build.TButton", font=("Segoe UI", 11, "bold"), padding=(10, 10))
        self.build_btn = ttk.Button(bot_left, text="Собрать патч",
                                    style="Build.TButton", command=self.on_build_patch)
        self.build_btn.pack(fill="x")
        ttk.Label(bot_left, text="Программа создаст zip-архив патча — его нужно будет распаковать в корень USB-флешки с Toolbox.",
                  wraplength=560, justify="left", foreground="#444444").pack(anchor="w", pady=(5, 0))

        self.info_var = tk.StringVar()
        # No text label under mockup by user request (only canvas mockup + clean styled author link below)

        self.drive2_url = "https://www.drive2.ru/l/751722082210949825"
        link_row = ttk.Frame(right)
        link_row.pack(side="bottom", fill="x", pady=(2, 4))
        self.drive2_chip = tk.Frame(link_row, bg="#eaf3fb", highlightthickness=1,
                                    highlightbackground="#9ec9eb", cursor="hand2")
        self.drive2_chip.pack(side="right")
        self.drive2_link = tk.Label(self.drive2_chip, text="Статья на drive2",
                                    bg="#eaf3fb", fg="#0b6cad", font=("Segoe UI", 9, "bold"),
                                    cursor="hand2", padx=12, pady=5)
        self.drive2_link.pack()
        for _w in (self.drive2_chip, self.drive2_link):
            _w.bind("<Button-1>", self.open_drive2_link)
            _w.bind("<Enter>", self._drive2_enter)
            _w.bind("<Leave>", self._drive2_leave)


        # --- Right column top content: mockup title + canvas ---
        self.mock_label = ttk.Label(right, text="MaxiDOT",
                                    font=("Segoe UI", 10, "bold"))
        self.mock_label.pack(anchor="w", fill="x")
        self.canvas = tk.Canvas(right, bg="#efefef", highlightthickness=1,
                                highlightbackground="#b8b8b8", height=430)
        self.canvas.pack(fill="both", expand=True, pady=(4, 2))
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # --- Left column top content: 3 clean groups ---
        f_target = ttk.LabelFrame(left, text="1. Что патчим (тип системы и приборки)")
        f_target.pack(fill="x", pady=(0, 8))
        for code, label, desc in TARGET_MODES:
            rb = ttk.Radiobutton(f_target, text=label, value=label,
                                 variable=self.target_var, command=self.on_change)
            rb.pack(anchor="w", padx=8, pady=(5 if code == TARGET_MODES[0][0] else 2, 0))
        self.target_desc = ttk.Label(f_target, text="", wraplength=445, justify="left",
                                     foreground="#333333")
        self.target_desc.pack(anchor="w", padx=24, pady=(3, 7))

        f_n = ttk.LabelFrame(left, text="2. Количество строк на центральном экране")
        f_n.pack(fill="x", pady=(0, 8))
        r_n = ttk.Frame(f_n)
        r_n.pack(anchor="w", padx=8, pady=6)
        self.rb_one = ttk.Radiobutton(r_n, text="Одна строка", variable=self.num_lines,
                                      value=1, command=self.on_change)
        self.rb_one.pack(side="left", padx=(0, 18))
        self.rb_three = ttk.Radiobutton(r_n, text="Три строки", variable=self.num_lines,
                                        value=3, command=self.on_change)
        self.rb_three.pack(side="left")
        r_ll = ttk.Frame(f_n)
        r_ll.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Label(r_ll, text="Подписи параметров:").pack(side="left")
        self.labels_cb = ttk.Combobox(r_ll, textvariable=self.labels_lang_var,
                                      values=[l[0] for l in LABEL_LANGS], state="readonly", width=20)
        self.labels_cb.pack(side="left", padx=(8, 0))
        self.labels_cb.bind("<<ComboboxSelected>>", lambda e: self.on_change())

        f_p = ttk.LabelFrame(left, text="3. Параметры для строк")
        f_p.pack(fill="x", pady=(0, 8))

        # Multi-page checkbox & its settings — FIRST item inside section 3 (packed deterministically in _layout_section3)
        self.chk_mp = ttk.Checkbutton(
            f_p, text="Многостраничный режим (2 или 3 экрана с переключением клавишами руля).",
            variable=self.mp_enable_var, command=self.on_mp_toggle)

        self.mp_opts = ttk.Frame(f_p)
        r_k1 = ttk.Frame(self.mp_opts)
        r_k1.pack(fill="x", padx=8, pady=2)
        ttk.Label(r_k1, text="Кнопка руля:").pack(side="left")
        self.key_cb = ttk.Combobox(r_k1, textvariable=self.key_choice_var,
                                   values=KEY_CHOICES, state="readonly", width=34)
        self.key_cb.pack(side="left", fill="x", expand=True)
        self.key_cb.bind("<<ComboboxSelected>>", self.on_key_choice)

        r_np = ttk.Frame(self.mp_opts)
        r_np.pack(fill="x", padx=8, pady=(3, 2))
        ttk.Label(r_np, text="Количество экранов:").pack(side="left")
        self.rb_np2 = ttk.Radiobutton(r_np, text="2", value=2, variable=self.mp_pages_var,
                                     command=self.on_mp_pages_change)
        self.rb_np2.pack(side="left", padx=(0, 14))
        self.rb_np3 = ttk.Radiobutton(r_np, text="3", value=3, variable=self.mp_pages_var,
                                     command=self.on_mp_pages_change)
        self.rb_np3.pack(side="left")

        self.page_bar = ttk.Frame(f_p)
        ttk.Label(self.page_bar, text="Настраиваем:").pack(side="left")
        ttk.Radiobutton(self.page_bar, text="Экран 1", value=1, variable=self.edit_page_var,
                        command=self.on_page_switch).pack(side="left", padx=(8, 4))
        ttk.Radiobutton(self.page_bar, text="Экран 2", value=2, variable=self.edit_page_var,
                        command=self.on_page_switch).pack(side="left", padx=(0, 4))
        self.rb_page3 = ttk.Radiobutton(self.page_bar, text="Экран 3", value=3, variable=self.edit_page_var,
                                       command=self.on_page_switch)
        self.rb_page3.pack(side="left")

        self.line_rows = []
        self.src_boxes = []
        names = ["Строка 1:", "Строка 2:", "Строка 3:"]
        self.custom_entries = []
        for i in range(3):
            row = ttk.Frame(f_p)
            row.pack(fill="x", padx=6, pady=4)
            ce = ttk.Entry(row, textvariable=self.custom_text_vars[(1, i)])
            ce.bind("<KeyRelease>", lambda e: self.refresh_preview())
            r_top = ttk.Frame(row)
            r_top.pack(side="top", fill="x")
            ttk.Label(r_top, text=names[i], width=9).pack(side="left")
            if not hasattr(self, "icon_chips"):
                self.icon_chips = []
            chip = tk.Label(r_top, bg="#eef4fa", fg="#556677", highlightthickness=1,
                            highlightbackground="#8fa8c4", cursor="hand2", padx=4, pady=2)
            chip.pack(side="left", padx=(2, 2))
            chip.bind("<Button-1>", lambda e, idx=i: self.open_icon_picker(idx))
            chip.bind("<Enter>", lambda e, c=chip: c.configure(bg="#dcebf9"))
            chip.bind("<Leave>", lambda e, c=chip: c.configure(bg="#eef4fa"))
            self.icon_chips.append(chip)
            cb = ttk.Combobox(r_top, textvariable=self.src_vars[i],
                              values=SRC_LABELS, state="readonly", width=38)
            cb.pack(side="left", fill="x", expand=True, padx=(4, 0))
            cb.bind("<<ComboboxSelected>>", lambda e: self.on_change())
            self.line_rows.append(row)
            self.src_boxes.append(cb)
            self.custom_entries.append(ce)

        # Section 4: Дополнительно (авто-удаление заглушки + опциональный отладочный лог)
        f_extra = ttk.LabelFrame(left, text="4. Дополнительно")
        f_extra.pack(fill="x", pady=(2, 6))
        self.chk_auto = ttk.Checkbutton(
            f_extra, text='Автоматически убирать заглушку "Навигация ***"',
            variable=self.auto_clear_var)
        self.chk_auto.pack(anchor="w", padx=8, pady=(5, 2))
        self.chk_dbg_log = ttk.Checkbutton(
            f_extra, text="Писать лог отладки",
            variable=self.dbg_log_var, command=self.on_change)
        self.chk_dbg_log.pack(anchor="w", padx=8, pady=(2, 4))

        self.f_extra = f_extra
        self.page_bar_frame = f_p
        self._layout_section3()

    def current_target_code(self):
        return target_code_from_label(self.target_var.get())

    def on_key_choice(self, event=None):
        lbl = self.key_choice_var.get()
        for text, code in WHEEL_KEYS:
            if text == lbl:
                self.mp_key_code_var.set(code)
                break
        self.refresh_preview()

    def open_drive2_link(self, event=None):
        try:
            webbrowser.open_new(self.drive2_url)
        except Exception:
            pass

    def _drive2_enter(self, event=None):
        try:
            self.drive2_chip.configure(bg="#d4e9fb")
            self.drive2_link.configure(bg="#d4e9fb", fg="#004f80")
        except Exception:
            pass

    def _drive2_leave(self, event=None):
        try:
            self.drive2_chip.configure(bg="#eaf3fb")
            self.drive2_link.configure(bg="#eaf3fb", fg="#0b6cad")
        except Exception:
            pass

    def _photo_for_icon(self, hex_code, scale=1, size_px=None):
        # Smooth antialiased icon cutouts from user photos (alpha channel from smoothed grayscale PNG).
        hx = (hex_code or "").upper()
        target = int(size_px) if size_px is not None else max(8, int(round(22 * scale)))
        key = (hx, target)
        if key in self._icon_photos:
            return self._icon_photos[key]
        b64 = _smooth_data.PHOTO_ICON_PNGS.get(hx)
        if not b64:
            return None
        raw_png = base64.b64decode(b64)
        mask = _PILImage.open(io.BytesIO(raw_png)).convert("L")
        resample = getattr(_PILImage, "Resampling", _PILImage).LANCZOS
        mask = mask.resize((target, target), resample)
        rgba = _PILImage.new("RGBA", (target, target), (20, 44, 70, 255))
        rgba.putalpha(mask)
        ph = _PILImageTk.PhotoImage(rgba, master=self.root)
        self._icon_photos[key] = ph
        return ph

    def _sync_icons_with_params(self):
        for pg in (1, 2, 3):
            for i in range(3):
                try:
                    tok = token_for_label(self.page_src_vars[pg][i].get(), self.custom_text_vars[(pg, i)].get())
                except Exception:
                    tok = "empty"
                if self._last_synced_tokens[pg][i] != tok:
                    self.page_icons[pg][i] = CI.DEFAULT_ICON_BY_TOKEN.get(tok, "")
                    self._last_synced_tokens[pg][i] = tok

    def _refresh_icon_chips(self):
        if not hasattr(self, "icon_chips"):
            return
        pg = self._current_edit_pg()
        for i in range(3):
            hx = self.page_icons[pg][i]
            chip = self.icon_chips[i]
            if hx and hx in CI.BITMAPS:
                ph = self._photo_for_icon(hx, size_px=22)
                chip.configure(image=ph, text="")
                chip._img_ref = ph
            else:
                chip.configure(image="", text="нет", fg="#5b6b7c")

    def on_icon_picked(self, line_idx, hex_code):
        pg = self._current_edit_pg()
        if 0 <= line_idx < 3:
            hx = (hex_code or "").upper()
            self.page_icons[pg][line_idx] = hx if hx in CI.BITMAPS else ""
        self._refresh_icon_chips()
        self.on_change()

    def open_icon_picker(self, line_idx):
        win = tk.Toplevel(self.root)
        win.title("Значок приборки — строка %d" % (line_idx + 1))
        win.configure(bg="#f4f6fa")
        win.transient(self.root)
        pg = self._current_edit_pg()
        cur_hx = self.page_icons[pg][line_idx]
        photos = []
        cards = []

        def choose(hx_val):
            self.on_icon_picked(line_idx, hx_val)
            try:
                win.destroy()
            except Exception:
                pass

        # First card: no icon
        c0 = tk.Frame(win, bg="#ffffff", highlightthickness=2,
                      highlightbackground="#4c9e4c" if not cur_hx else "#c8d2dc")
        c0.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        l0 = tk.Label(c0, text="Без\nзначка", bg="#ffffff", width=10, height=3, cursor="hand2")
        l0.pack(padx=6, pady=4)
        for w in (c0, l0):
            w.bind("<Button-1>", lambda e, w_in=win: choose("") if w_in.winfo_exists() else None)

        for idx, hx in enumerate(CI.CODE_ORDER):
            nm = CI.NAMES[hx]
            card_idx = idx + 1
            col = card_idx % 6
            row = card_idx // 6
            is_sel = (cur_hx == hx)
            card = tk.Frame(win, bg="#ffffff", highlightthickness=2,
                            highlightbackground="#4c9e4c" if is_sel else "#c8d2dc")
            card.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
            ph = self._photo_for_icon(hx, size_px=34)
            photos.append(ph)
            li = tk.Label(card, image=ph, bg="#ffffff", cursor="hand2")
            li.image = ph
            li.pack(padx=10, pady=(6, 1))
            ln = tk.Label(card, text=nm, bg="#ffffff", fg="#1b2c40", font=("Segoe UI", 8), cursor="hand2")
            ln.pack(padx=4, pady=(0, 4))
            for w in (card, li, ln):
                w.bind("<Button-1>", lambda e, h_val=hx, w_in=win: choose(h_val) if w_in.winfo_exists() else None)
        win._photos_ref = photos
        return win

    def _layout_section3(self):
        for w in (self.chk_mp, self.mp_opts, self.page_bar):
            if w.winfo_manager():
                w.pack_forget()
        first_line = self.line_rows[0]
        self.chk_mp.pack(fill="x", padx=4, pady=(4, 2), before=first_line)
        if self.mp_enable_var.get():
            self.mp_opts.pack(fill="x", before=first_line)
            self.page_bar.pack(fill="x", padx=6, pady=(3, 2), before=first_line)
        self._update_page3_radio_state()

    def _update_page3_radio_state(self):
        st = "normal" if (self.mp_enable_var.get() and int(self.mp_pages_var.get()) == 3) else "disabled"
        try:
            self.rb_page3.configure(state=st)
        except Exception:
            pass

    def _current_edit_pg(self):
        cap = int(self.mp_pages_var.get()) if self.mp_enable_var.get() else 1
        pg = self._safe_int(self.edit_page_var.get(), 1)
        if pg < 1 or pg > cap or pg > 3:
            pg = 1
            self.edit_page_var.set(1)
        return pg

    def _active_page_count(self):
        if not self.mp_enable_var.get():
            return 1
        return 3 if int(self.mp_pages_var.get()) == 3 else 2

    def on_mp_toggle(self):
        if not self.mp_enable_var.get():
            self.edit_page_var.set(1)
        self._layout_section3()
        self.on_page_switch()

    def on_mp_pages_change(self):
        if int(self.mp_pages_var.get()) == 2 and int(self.edit_page_var.get()) == 3:
            self.edit_page_var.set(1)
        self._update_page3_radio_state()
        self.on_page_switch()

    def labels_mode(self):
        return "latin" if self.labels_lang_var.get().startswith("Латиницей") else "ru"

    def _sync_line_widgets(self):
        pg = self._current_edit_pg()
        n = self.num_lines.get()
        for i in range(3):
            ce = self.custom_entries[i]
            ce.configure(textvariable=self.custom_text_vars[(pg, i)])
            show_ce = (i < n) and (self.src_vars[i].get() == CUSTOM_LABEL)
            if show_ce:
                if not ce.winfo_ismapped():
                    ce.pack(side="bottom", fill="x", pady=(2, 0))
            else:
                ce.pack_forget()

    def on_page_switch(self):
        pg = self._current_edit_pg()
        self.src_vars = self.page_src_vars[pg]
        for i, cb in enumerate(self.src_boxes):
            cb.configure(textvariable=self.src_vars[i])
        self._update_page3_radio_state()
        self._sync_icons_with_params()
        self._sync_line_widgets()
        self._refresh_icon_chips()
        self.refresh_preview()

    def mp_mode_code(self):
        return "long"

    def get_config_and_tokens(self):
        n = self.num_lines.get()
        lbls1 = [v.get() for v in self.page_src_vars[1][:n]]
        lbls2 = [v.get() for v in self.page_src_vars[2][:n]]
        lbls3 = [v.get() for v in self.page_src_vars[3][:n]]
        mkey = 44
        for _t, _c in WHEEL_KEYS:
            if _t == self.key_choice_var.get():
                mkey = _c
                self.mp_key_code_var.set(_c)
                break
        ct1 = [self.custom_text_vars[(1, i)].get() for i in range(n)]
        ct2 = [self.custom_text_vars[(2, i)].get() for i in range(n)]
        ct3 = [self.custom_text_vars[(3, i)].get() for i in range(n)]
        lm = self.labels_mode()
        mp_on = bool(self.mp_enable_var.get())
        cfg, _toks1 = generate_config(
            self.current_target_code(), n, lbls1,
            page2_src_labels=lbls2, auto_clear=bool(self.auto_clear_var.get()),
            mp_enable=mp_on, mp_key=mkey, mp_mode="long",
            labels_mode=lm, custom_texts=ct1, page2_custom_texts=ct2,
            mp_pages=int(self.mp_pages_var.get()), page3_src_labels=lbls3, page3_custom_texts=ct3,
            debug_log=bool(self.dbg_log_var.get()),
            line_icons=self.page_icons[1][:n], page2_line_icons=self.page_icons[2][:n],
            page3_line_icons=self.page_icons[3][:n])
        pg = self._current_edit_pg()
        cur_labels = [v.get() for v in self.page_src_vars[pg][:n]]
        cur_toks = apply_icons_to_toks(_line_tokens(cur_labels, [self.custom_text_vars[(pg, i)].get() for i in range(n)], n), self.page_icons[pg][:n])
        return cfg, cur_toks

    @staticmethod
    def _safe_int(v, default):
        try:
            return int(float(v))
        except Exception:
            return default

    def _value_text(self, token):
        latin = (self.labels_mode() == "latin")
        if (token or "").lower().startswith("ic:"):
            c2 = token.find(":", 3)
            if c2 > 3:
                base = token[c2 + 1:]
                return CI.strip_label_prefix(self._value_text(base))
        if token.startswith("text:"):
            return token[5:]
        if token == "oil":
            return "Oil: 36 °C" if latin else "Масло: 36 °C"
        if token == "steer":
            return "Wheel: 22°" if latin else "Руль: 22°"
        if token == "range":
            return "Range: 270 km" if latin else "Запас: 270 км"
        if token == "out_temp":
            return "Out: 1.0 °C" if latin else "Снаружи: 1.0 °C"
        if token == "speed":
            return "Spd: 68 km/h" if latin else "Скор: 68 км/ч"
        if token == "cons1":
            return "Avg: 7.4 l/100" if latin else "Ср: 7.4 л/100"
        if token == "cons2":
            return "Avg: 7.4 l/100" if latin else "Ср: 7.4 л/100"
        if token == "trip_dist":
            return "Trip: 12.3 km" if latin else "Пробег: 12.3 км"
        if token == "trip_time":
            return "Time: 1h 5m" if latin else "Время: 1 ч 5 мин"
        if token == "rpm":
            return "RPM: 817" if latin else "Обороты: 817"
        if token == "stock" or token == "radio":
            return "FM 102.4"
        if token in ("title", "rds_title"):
            return "Track title"
        if token in ("artist", "rds_artist"):
            return "Artist"
        if token == "track":
            return "Artist - Track"
        if token == "empty":
            return ""
        return token

    def on_change(self):
        self._layout_section3()
        self._current_edit_pg()
        # Line rows 2 & 3 visibility follows strictly 1 or 3 lines
        n = self.num_lines.get()
        for i, row in enumerate(self.line_rows):
            if i == 0 or n == 3:
                if not row.winfo_manager():
                    row.pack(fill="x", padx=6, pady=4)
            else:
                row.pack_forget()
        self._sync_line_widgets()
        desc = ""
        for code, _lbl, d in TARGET_MODES:
            if code == self.target_var.get():
                desc = d
                break
        self.target_desc.configure(text=desc)
        self._sync_icons_with_params()
        self._refresh_icon_chips()
        self.refresh_preview()

    def _out_digits_str(self):
        try:
            v = float(self.out_var.get())
        except Exception:
            v = 1.0
        tenths = int(round(v * 10))
        sign = "-" if tenths < 0 else ""
        tenths = abs(tenths)
        return "%s%d.%d" % (sign, tenths // 10, tenths % 10)

    def _on_canvas_configure(self, event=None):
        if self._preview_job is not None:
            try:
                self.root.after_cancel(self._preview_job)
            except Exception:
                pass
            self._preview_job = None
        self._preview_job = self.root.after(25, self._fire_scheduled_preview)

    def _fire_scheduled_preview(self):
        self._preview_job = None
        self.refresh_preview()

    def refresh_preview(self):
        if not hasattr(self, "canvas"):
            return
        try:
            cfg, tokens = self.get_config_and_tokens()
        except Exception as e:
            self.info_var.set(str(e))
            return

        c = self.canvas
        if c.winfo_width() < 50 or c.winfo_height() < 50:
            return  # canvas not laid out yet -> wait for real <Configure> size, never draw tiny preview
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()

        line_texts = [self._value_text(t) for t in tokens]
        icon_hexes = [icon_from_ic_token(t) for t in tokens]
        self._draw_smooth_preview(c, w, h, line_texts, icon_hexes)
        self.info_var.set("")

    # ---------------- Smooth-font MaxiDOT preview ----------------
    def _smooth_font_family(self, preferred):
        if not hasattr(self, "_families_cache"):
            try:
                self._families_cache = set(tkfont.families(self.root))
            except Exception:
                self._families_cache = set()
        if preferred in self._families_cache:
            return preferred
        for fb in ("Arial Narrow", "Roboto Condensed", "Segoe UI", "Tahoma"):
            if fb in self._families_cache:
                return fb
        return "TkDefaultFont"

    def _smooth_font(self, kind, size_px):
        size_px = max(9, int(round(size_px)))
        key = (kind, size_px)
        if key in self._smooth_font_cache:
            return self._smooth_font_cache[key]
        if kind == "bold":
            fam = self._smooth_font_family("Bahnschrift SemiBold Condensed")
            wt = "normal" if "SemiBold" in fam else "bold"
        else:
            fam = self._smooth_font_family("Bahnschrift SemiCondensed")
            wt = "normal"
        f = tkfont.Font(root=self.root, family=fam, size=-size_px, weight=wt)
        self._smooth_font_cache[key] = f
        return f

    def _smooth_font_for_cap(self, kind, target_cap_px):
        # Tk exposes -ascent metric; for these fonts capital height is ~0.82*ascent. Calibrate linearly:
        base_px = max(10, int(round(target_cap_px * 1.30)))
        f = self._smooth_font(kind, base_px)
        asc = f.metrics("ascent") or (base_px * 0.95)
        if asc > 0:
            adj_px = int(round(base_px * float(target_cap_px) / (0.82 * float(asc))))
            f = self._smooth_font(kind, adj_px)
        return f

    def _smooth_icon_photo(self, hex_code, size_px):
        hx = (hex_code or "").upper()
        size_px = max(8, int(round(size_px)))
        key = (hx, size_px)
        if key in self._smooth_icon_photos:
            return self._smooth_icon_photos[key]
        b64 = _smooth_data.PHOTO_ICON_PNGS.get(hx)
        if b64:
            # Real photo-extracted & smoothed grayscale icon, high-quality LANCZOS resize to target pixel size:
            raw_png = base64.b64decode(b64)
            im = _PILImage.open(io.BytesIO(raw_png)).convert("L")
            resample = getattr(_PILImage, "Resampling", _PILImage).LANCZOS
            im = im.resize((size_px, size_px), resample)
            ph = _PILImageTk.PhotoImage(_PILImage.merge("RGB", (im, im, im)), master=self.root)
            self._smooth_icon_photos[key] = ph
            return ph
        # Fallback for unknown codes (area-filtered bitmap if ever missing from photo set):
        bm = CI.BITMAPS.get(hx, ())
        if not bm:
            return None
        w0 = max(len(r) for r in bm)
        h0 = len(bm)
        im = _PILImage.new("L", (w0, h0), 0)
        px_map = im.load()
        for yy, rs in enumerate(bm):
            for xx, ch in enumerate(rs):
                if ch == "#":
                    px_map[xx, yy] = 245
        im = im.resize((size_px, size_px), getattr(_PILImage, "Resampling", _PILImage).LANCZOS)
        ph = _PILImageTk.PhotoImage(_PILImage.merge("RGB", (im, im, im)), master=self.root)
        self._smooth_icon_photos[key] = ph
        return ph

    def _draw_smooth_preview(self, c, w, h, line_texts, icon_hexes):
        # Outer LCD frame shares proportions with the classic mockup frame
        pitch = min((w - 24.0) / N_COLS, (h - 20.0) / N_ROWS)
        lcd_w = N_COLS * pitch
        lcd_h = N_ROWS * pitch
        ox = (w - lcd_w) / 2.0
        oy = (h - lcd_h) / 2.0

        c.create_rectangle(ox - 5, oy - 5, ox + lcd_w + 5, oy + lcd_h + 5,
                           fill="#0d0d0d", outline="#2a2a2a", width=2, tags="bezel")
        c.create_rectangle(ox, oy, ox + lcd_w, oy + lcd_h,
                           fill="#000000", outline="", tags="lcd_bg")
        # Three divider rules (tagged lcd_rule like dot mode, continuous bars)
        _c_dummy, rules = build_screen_cells([], line_icons=None)
        for r, c0, c1 in rules:
            x0 = ox + c0 * pitch
            x1 = ox + (c1 + 1) * pitch
            y0 = oy + r * pitch + pitch * 0.18
            c.create_rectangle(x0, y0, x1, y0 + max(1.6, pitch * 0.72),
                               fill="#f0f2ee", outline="", tags="lcd_rule")

        fg = "#f5f6f5"
        rule1_r, rule2_r, rule3_r = RULE_ROWS
        x_left = ox + 11.0 * pitch
        x_right = ox + 89.5 * pitch

        # Header: clock left, gear P right (centered above rule 1)
        f_clk = self._smooth_font_for_cap("bold", 9.2 * pitch)
        y_clk = oy + 11.5 * pitch
        c.create_text(x_left, y_clk, anchor="w", text="11:13", fill=fg, font=f_clk, tags="smooth_clock")
        c.create_text(x_right, y_clk, anchor="e", text="P", fill=fg, font=f_clk, tags="smooth_gear")

        # Three custom lines centered evenly between rule 1 and rule 2
        band_c = (rule1_r + rule2_r) / 2.0
        line_spacing_rows = 16.5
        centers_r = (band_c - line_spacing_rows, band_c, band_c + line_spacing_rows)
        line_spacing_px = line_spacing_rows * pitch
        avail_w = x_right - x_left

        # Compute icon slot width and fit a single consistent body font size for all 3 lines
        target_cap = line_spacing_px * 0.46
        f_body = self._smooth_font_for_cap("body", target_cap)
        for _ in range(6):
            asc_px = f_body.metrics("ascent") or target_cap
            icon_px = asc_px * 0.88
            icon_slot = icon_px + asc_px * 0.30
            max_need = 0.0
            for idx_l, txt in enumerate(line_texts[:3]):
                need = f_body.measure(txt)
                if idx_l < len(icon_hexes) and icon_hexes[idx_l]:
                    need += icon_slot
                if need > max_need:
                    max_need = need
            if max_need <= avail_w or asc_px < 12:
                break
            f_body = self._smooth_font_for_cap("body", asc_px * 0.82 * (avail_w / max_need) * 0.96)

        asc_px = f_body.metrics("ascent") or target_cap
        icon_px = asc_px * 0.88
        icon_slot = icon_px + asc_px * 0.30

        for idx_l, txt in enumerate(line_texts[:3]):
            yc = oy + centers_r[idx_l] * pitch
            hx = icon_hexes[idx_l] if idx_l < len(icon_hexes) else ""
            tx = x_left
            if hx:
                ph = self._smooth_icon_photo(hx, icon_px)
                if ph is not None:
                    c.create_image(x_left, yc, anchor="w", image=ph, tags="smooth_icon")
                    tx = x_left + icon_slot
            if txt:
                kind_tag = "smooth_line_icon" if tx > x_left else "smooth_line_plain"
                c.create_text(tx, yc, anchor="w", text=txt, fill=fg, font=f_body,
                              tags=("smooth_line", kind_tag))

        # Middle band: small snowflake icon left of centered temperature `out_digits °C`
        try:
            out_digits = self._out_digits_str()
        except Exception:
            out_digits = "1.0"
        f_tmp = self._smooth_font_for_cap("bold", 6.8 * pitch)
        y_tmp = oy + ((rule2_r + rule3_r) / 2.0) * pitch
        tmp_txt = out_digits + " °C"
        tw_tmp = f_tmp.measure(tmp_txt)
        ice_sz = max(16.0, 6.2 * pitch)
        gap_tmp = max(8.0, 2.4 * pitch)
        group_w = ice_sz + gap_tmp + tw_tmp
        gx0 = (ox + lcd_w * 0.52) - group_w / 2.0
        ph_ice = self._smooth_icon_photo("F7F1", ice_sz)
        if ph_ice is not None:
            c.create_image(gx0, y_tmp, anchor="w", image=ph_ice, tags="smooth_temp_icon")
        c.create_text(gx0 + ice_sz + gap_tmp, y_tmp, anchor="w", text=tmp_txt, fill=fg, font=f_tmp, tags="smooth_temp")

        # Bottom band below rule 3: KM (left) + trip (right) micro labels, then bold odometer & trip numbers
        f_micro = self._smooth_font_for_cap("body", 3.6 * pitch)
        f_odo = self._smooth_font_for_cap("bold", 7.4 * pitch)
        y_micro = oy + 119.8 * pitch
        y_odo = oy + 131.0 * pitch
        c.create_text(x_left, y_micro, anchor="w", text="KM", fill=fg, font=f_micro, tags="smooth_micro")
        c.create_text(x_right, y_micro, anchor="e", text="trip", fill=fg, font=f_micro, tags="smooth_micro")
        c.create_text(x_left, y_odo, anchor="w", text="137392", fill=fg, font=f_odo, tags="smooth_odo")
        c.create_text(x_right, y_odo, anchor="e", text="179.6", fill=fg, font=f_odo, tags="smooth_tripnum")

    # ---------------- single build action ----------------

    def on_build_patch(self):
        try:
            cfg, _ = self.get_config_and_tokens()
        except Exception as e:
            messagebox.showerror("Ошибка настроек", str(e), parent=self.root)
            return
        p = filedialog.asksaveasfilename(
            parent=self.root,
            title="Сохранить патч для флешки",
            defaultextension=".zip",
            initialfile="mib-patch.zip",
            filetypes=[("ZIP архив", "*.zip")],
        )
        if not p:
            return
        try:
            write_bundle_zip(p, cfg)
        except Exception as e:
            messagebox.showerror("Ошибка сборки патча", str(e), parent=self.root)
            return
        self.info_var.set(BUILD_HINT)
        messagebox.showinfo("Патч собран", BUILD_HINT, parent=self.root)


# ---------------- selftest ----------------

def self_test_btn_mapped(root, btn):
    return bool(btn.winfo_ismapped()) and (btn.winfo_rooty() + btn.winfo_height() <= root.winfo_rooty() + root.winfo_height())


def _walk_widgets(w):
    yield w
    for ch in w.winfo_children():
        for sub in _walk_widgets(ch):
            yield sub


def selftest():
    assert BUILD_HINT == "Распакуйте в корень флешки с тулбокс и запустите скрипт в Toolbox -> Tools -> Run toolbox.sh script from the root of the Toolbox drive"
    # Exact sources composition requested by user
    assert "Температура масла" in LABEL_TO_TOKEN and LABEL_TO_TOKEN["Температура масла"] == "oil"
    assert CUSTOM_LABEL in SRC_LABELS and "oil50" not in LABEL_TO_TOKEN.values()
    assert LABEL_TO_TOKEN.get("Сейчас играет") == "stock" and LABEL_TO_TOKEN.get("Исполнитель+трек") == "track"
    assert LABEL_TO_TOKEN.get("Название трека") == "title" and LABEL_TO_TOKEN.get("Исполнитель") == "artist"
    for tok_needed in ("stock", "track", "title", "artist", "steer", "range", "out_temp", "speed", "rpm", "cons1", "cons2", "trip_dist", "trip_time"):
        assert tok_needed in LABEL_TO_TOKEN.values(), ("missing source token", tok_needed)
    for hidden_tok in ("rds_title", "rds_artist", "radio"):
        assert hidden_tok not in LABEL_TO_TOKEN.values(), ("token should be hidden from GUI dropdown", hidden_tok)
    # Wheel keys list: no head-unit buttons, no numeric codes in descriptions
    assert all(code not in (13, 16, 78) for _t, code in WHEEL_KEYS), WHEEL_KEYS
    assert all("код" not in t.lower() and "KEY_" not in t for t, _c in WHEEL_KEYS), WHEEL_KEYS
    # Fixed long gesture always even if caller passes another mode
    cfg_force_long, _ = generate_config("pq_zr", 3, SRC_LABELS[:3], mp_enable=True, mp_key=44, mp_mode="short")
    assert "mp_mode=long" in cfg_force_long and "mp_key=44" in cfg_force_long, cfg_force_long

    forbidden_keys = ("pi_type", "si_type", "ti_type", "layout", "force_op_state",
                      "phone_enable", "auto_test", "dp_watch")

    for target in ("pq", "pq_zr"):
        for n in (1, 3):
            for lm in ("ru", "latin"):
                lbls = [SRC_LABELS[0], SRC_LABELS[1], SRC_LABELS[2]][:n]
                cfg, toks = generate_config(target, n, lbls, labels_mode=lm)
                assert ("labels=" + lm) in cfg and ("wire_layout=pq" in cfg) == (target == "pq_zr"), cfg
                keys_only = set(l.split("=", 1)[0] for l in cfg.splitlines() if "=" in l)
                for fk in forbidden_keys:
                    assert fk not in keys_only, (fk, cfg)
                if n == 1:
                    assert "line1=oil" in cfg and "line2=empty" in cfg and "line3=empty" in cfg, cfg
                else:
                    assert "line1=oil" in cfg and "line2=steer" in cfg and "line3=range" in cfg, cfg

    # User GUI configs must NEVER enable debug loggers (clean production logging)
    for mp_on in (False, True):
        for ac in (True, False):
            for lm in ("ru", "latin"):
                ucfg, _ = generate_config("pq_zr", 3, SRC_LABELS[:3], auto_clear=ac, mp_enable=mp_on,
                                          labels_mode=lm)
                for dk in ("param_debug", "dp_watch", "mp_log_keys", "lsg_probe"):
                    assert dk not in ucfg, ("debug key leaked into default clean GUI config", dk, ucfg)
                # slog_reader allowed ONLY when multi-page checkbox explicitly enabled by user
                assert ("slog_reader=1" in ucfg) == mp_on, ("slog_reader policy mismatch", mp_on, ucfg)
    # Opt-in debug log checkbox adds ONLY param_debug=1 (never mp_log_keys)
    udbg, _ = generate_config("pq_zr", 3, SRC_LABELS[:3], debug_log=True)
    assert "param_debug=1" in udbg and "mp_log_keys" not in udbg, udbg

    # Stock/media and custom text config rendering
    cfg_media, toks_m = generate_config("pq_zr", 3, ["Сейчас играет",
                                                     "Исполнитель+трек",
                                                     CUSTOM_LABEL], custom_texts=["", "", "Привет\nмир!"])
    assert "line1=stock" in cfg_media and "line2=track" in cfg_media and "line3=text:Привет мир!" in cfg_media, cfg_media
    cfg_empty_ct, _ = generate_config("pq_zr", 1, [CUSTOM_LABEL], custom_texts=["   "])
    assert "line1=empty" in cfg_empty_ct

    # Invalid inputs rejected strictly
    for bad_args in (("pq", 2, SRC_LABELS), ("mqb", 3, SRC_LABELS),
                     ("pq", 3, ["Масло штатное (от 50 °C)", SRC_LABELS[1], SRC_LABELS[2]])):
        raised = False
        try:
            generate_config(*bad_args)
        except ValueError:
            raised = True
        assert raised, "Expected ValueError for %r" % (bad_args,)

    # Bundle zip checks
    tmp = tempfile.mkdtemp(prefix="cp_gui_v4_test_")
    zp = os.path.join(tmp, "mib-patch.zip")
    cfg0, _ = generate_config("pq_zr", 3, SRC_LABELS[:3], auto_clear=True)
    write_bundle_zip(zp, cfg0)
    with zipfile.ZipFile(zp) as z:
        assert sorted(z.namelist()) == sorted(
            ["toolbox.sh", "cp_reset_check.sh", "clusterpatcher.conf", "ClusterPatcher.jar", "as_poke"])
        assert b"\r" not in z.read("toolbox.sh")
        import re as _re
        assert not _re.search(rb"\$\((?!\()", z.read("toolbox.sh"))
        assert b"edit_ti_delay" in z.read("toolbox.sh") and b"ti_delay_restore" in z.read("toolbox.sh")
        jar_bytes = z.read("ClusterPatcher.jar")
        import io
        jz = zipfile.ZipFile(io.BytesIO(jar_bytes))
        for cls_name in ("de/clusterpatcher/MpTrigger.class", "de/clusterpatcher/DtcClearer.class",
                         "de/vw/mib/bap/mqbpq/audiosd/functions/CurrentStationInfo.class",
                         "de/vw/mib/bap/mqbab2/audiosd/functions/CurrentStationInfo.class"):
            assert cls_name in jz.namelist(), cls_name
        assert "de/vw/mib/asl/internal/system/keypanel/lock/KeyLockServiceImpl.class" in jz.namelist()
        poke = z.read("as_poke")
        import hashlib as _hl
        assert poke[:4] == b"\x7fELF" and len(poke) == 2099552, len(poke)
        assert _hl.sha256(poke).hexdigest() == "ed1d09889a99373a9c6e25b840d5b4f8d228615107da3f68217050accf8fd4cd"
        assert _hl.sha256(z.read("cp_reset_check.sh")).hexdigest() == "754ac48af1685cc3dd0e8998fcbb65b925d957b96b0ef0fe14e0f7946b105171"
        assert b"J13_ICONS" in z.read("toolbox.sh")

    # GUI widget structure
    root = tk.Tk()
    root.geometry("1080x800+10+10")
    root.deiconify()
    app = App(root)
    assert app.rb_one.cget("text") == "Одна строка" and int(app.rb_one.cget("value")) == 1
    assert app.rb_three.cget("text") == "Три строки" and int(app.rb_three.cget("value")) == 3
    assert app.rb_three.instate(["selected"])
    assert app.root.title() == "MST2 BAP Sound Fixer", app.root.title()

    # Static mockup: no mockup test-value spinboxes or frames at all
    all_w = list(_walk_widgets(root))
    lf_texts = [w.cget("text") for w in all_w if isinstance(w, ttk.LabelFrame)]
    assert "Значения для мокапа" not in lf_texts, lf_texts
    assert not hasattr(app, "oil_var") and not hasattr(app, "_spin"), "mockup test value controls must be removed"
    assert app.mock_label.cget("text") == "MaxiDOT", app.mock_label.cget("text")

    # Multi-page & exact labels from v3 still intact
    assert TARGET_MODES[0][1] == "PQ + ZR HMI - приборка PQ, юнит PQ+HMI от ZR", TARGET_MODES[0][1]
    assert TARGET_MODES[1][1] == "PQ - приборка PQ, юнит на стандартной прошивке PQ", TARGET_MODES[1][1]
    assert app.chk_auto.cget("text") == 'Автоматически убирать заглушку "Навигация ***"', app.chk_auto.cget("text")
    assert "4. Дополнительно" in lf_texts
    assert "3. Параметры для строк" in lf_texts and "3. Параметры для строк (подтверждены на PQ)" not in lf_texts, lf_texts
    assert app.chk_mp.cget("text") == "Многостраничный режим (2 или 3 экрана с переключением клавишами руля).", app.chk_mp.cget("text")
    root.update()
    assert app.mp_enable_var.get() is True and app.page_bar.winfo_ismapped(), "multi-page must be enabled and expanded by default"
    # No manual code spinbox, no gesture selector, no text about logs
    assert not [w for w in all_w if isinstance(w, ttk.Spinbox)], "no spinboxes allowed in user GUI"
    for w in all_w:
        try:
            txt = str(w.cget("text"))
        except Exception:
            txt = ""
        assert "пишутся в лог" not in txt and "Способ:" not in txt and txt != "Код:", ("forbidden UI text present", txt)

    for mode_lbl in TARGET_LABELS:
        app.target_var.set(mode_lbl)
        for n in (1, 3):
            app.num_lines.set(n)
            app.on_change()
            root.update()
            cfg_gui, _ = app.get_config_and_tokens()
            assert ("wire_layout=pq" in cfg_gui) == (app.current_target_code() == "pq_zr")
            if app.mp_enable_var.get():
                assert "mp_key=44" in cfg_gui and "mp_mode=long" in cfg_gui, cfg_gui
            for cb in app.src_boxes:
                assert list(cb.cget("values")) == SRC_LABELS

    # Custom text visibility & independence per page, preview matches custom text
    app.mp_enable_var.set(True)
    app.on_mp_toggle()
    app.page_src_vars[1][2].set(CUSTOM_LABEL)
    app.custom_text_vars[(1, 2)].set("Altea 2012")
    app.page_src_vars[2][0].set(CUSTOM_LABEL)
    app.custom_text_vars[(2, 0)].set("Экран два!")
    app.edit_page_var.set(1)
    app.on_page_switch()
    root.update()
    assert app.custom_entries[2].winfo_ismapped(), "custom entry 3 must be visible on page 1"
    assert not app.custom_entries[0].winfo_ismapped(), "custom entry 1 must stay hidden on page 1"
    cfg_c1, toks_c1 = app.get_config_and_tokens()
    assert "line3=text:Altea 2012" in cfg_c1 and toks_c1[2] == "text:Altea 2012", cfg_c1

    app.edit_page_var.set(2)
    app.on_page_switch()
    root.update()
    assert app.custom_entries[0].winfo_ismapped(), "custom entry 1 must be visible on page 2"
    cfg_c2, toks_c2 = app.get_config_and_tokens()
    assert "page2_line1=text:Экран два!" in cfg_c2 and toks_c2[0] == "text:Экран два!", cfg_c2

    # --- Batch-4 checks: mp checkbox & settings first item inside section 3; section 4 clean ---
    assert app.chk_mp.master.cget("text") == "3. Параметры для строк"
    assert app.chk_mp.master is app.page_bar.master, "page_bar must live in same section 3 as mp checkbox"
    assert app.chk_auto.master.cget("text") == "4. Дополнительно"
    f_extra_checks = [w for w in app.f_extra.winfo_children() if isinstance(w, ttk.Checkbutton)]
    assert f_extra_checks == [app.chk_auto, app.chk_dbg_log], "section 4 must have auto-clear + opt-in debug log checkboxes"
    assert app.chk_dbg_log.cget("text") == "Писать лог отладки" and app.dbg_log_var.get() is False
    cfg_nodebug0, _ = app.get_config_and_tokens()
    assert "param_debug" not in cfg_nodebug0
    app.dbg_log_var.set(True)
    cfg_dbg1, _ = app.get_config_and_tokens()
    assert "param_debug=1" in cfg_dbg1 and "mp_log_keys" not in cfg_dbg1, cfg_dbg1
    app.dbg_log_var.set(False)
    cfg_nodebug1, _ = app.get_config_and_tokens()
    assert "param_debug" not in cfg_nodebug1
    assert not app.info_var.get(), "no mockup info text under MaxiDOT"
    app.mp_enable_var.set(True)
    app.mp_pages_var.set(2)
    app.on_mp_toggle()
    root.update()
    y_mp = app.chk_mp.winfo_rooty()
    y_opts = app.mp_opts.winfo_rooty()
    y_bar = app.page_bar.winfo_rooty()
    y_row0 = app.line_rows[0].winfo_rooty()
    assert y_mp < y_opts < y_bar < y_row0, ("section 3 order must be checkbox -> settings -> page bar -> lines", y_mp, y_opts, y_bar, y_row0)
    # Multi-page checkbox text must never be clipped horizontally (also checked under DPI-aware exe selftest)
    assert app.chk_mp.winfo_width() + 2 >= app.chk_mp.winfo_reqwidth(), ("chk_mp text clipped", app.chk_mp.winfo_width(), app.chk_mp.winfo_reqwidth())
    # Label text must never be horizontally clipped by fixed width or overflow parent frame
    import tkinter.font as _tkfont
    _style = ttk.Style(root)
    _tf = _tkfont.Font(font=_style.lookup("TLabel", "font") or "TkDefaultFont")
    for _parent in (app.page_bar_frame, app.f_extra):
        _pright = _parent.winfo_rootx() + _parent.winfo_width()
        for lw in _walk_widgets(_parent):
            if isinstance(lw, ttk.Label) and lw.winfo_ismapped():
                _txt = str(lw.cget("text"))
                if not _txt or int(lw.cget("wraplength") or 0) > 0:
                    continue
                _tw = _tf.measure(_txt)
                assert _tw + 4 <= lw.winfo_width(), ("label text clipped by fixed width", _txt, _tw, lw.winfo_width())
                assert lw.winfo_rootx() + lw.winfo_width() <= _pright + 2, ("label overflows section frame", _txt)
            elif isinstance(lw, ttk.Checkbutton) and lw.winfo_ismapped():
                _ct = str(lw.cget("text"))
                if _ct:
                    _reqw = lw.winfo_reqwidth()
                    assert lw.winfo_width() + 2 >= _reqw and _reqw + 12 <= _parent.winfo_width(), ("checkbutton text clipped", _ct, _reqw, lw.winfo_width(), _parent.winfo_width())
    cfg_def_mp, _ = app.get_config_and_tokens()
    assert "mp_pages=2" in cfg_def_mp and "page3_line" not in cfg_def_mp and app.rb_page3.instate(["disabled"])

    # --- Screen count 3 enables Экран 3, writes page3 lines, cycles config; count 2 resets to page 1 ---
    app.mp_pages_var.set(3)
    app.on_mp_pages_change()
    root.update()
    assert not app.rb_page3.instate(["disabled"]), "Экран 3 must be enabled when count=3"
    app.edit_page_var.set(3)
    app.on_page_switch()
    app.page_src_vars[3][0].set(CUSTOM_LABEL)
    app.custom_text_vars[(3, 0)].set("Третий экран!")
    app.on_change()
    cfg3, toks3 = app.get_config_and_tokens()
    assert "mp_pages=3" in cfg3 and "page3_line1=text:Третий экран!" in cfg3 and toks3[0] == "text:Третий экран!", cfg3

    # Reduce count 3 -> 2 while editing page 3: auto back to page 1 and drop page3 lines
    app.mp_pages_var.set(2)
    app.on_mp_pages_change()
    cfg2_after, _ = app.get_config_and_tokens()
    assert app.edit_page_var.get() == 1 and "mp_pages=2" in cfg2_after and "page3_line" not in cfg2_after, cfg2_after
    assert app.rb_page3.instate(["disabled"])

    # Uncheck multi-page -> single effective screen, no mp_enable/slog_reader in clean config, settings hidden
    app.mp_enable_var.set(False)
    app.on_mp_toggle()
    root.update()
    cfg_single, _ = app.get_config_and_tokens()
    assert app._active_page_count() == 1 and "mp_enable" not in cfg_single and "slog_reader" not in cfg_single, cfg_single
    assert not app.mp_opts.winfo_ismapped() and not app.page_bar.winfo_ismapped()
    app.mp_enable_var.set(True)
    app.mp_pages_var.set(2)
    app.on_mp_toggle()

    # Styled Drive2 chip link present at bottom right with exact text and URL
    assert app.drive2_link.cget("text") == "Статья на drive2", app.drive2_link.cget("text")
    assert app.drive2_chip.winfo_ismapped(), "Drive2 link chip must be visible at startup"
    opened_urls = []
    orig_open_new = webbrowser.open_new
    try:
        webbrowser.open_new = lambda u: opened_urls.append(u)
        app.drive2_chip.event_generate("<Button-1>")
        root.update()
        app.open_drive2_link(None)
    finally:
        webbrowser.open_new = orig_open_new
    assert opened_urls and opened_urls[-1] == "https://www.drive2.ru/l/751722082210949825", opened_urls

    # Latin labels mode switches config and preview to Latin labels
    app.labels_lang_var.set(LABEL_LANGS[1][0])
    app.on_change()
    cfg_lat, _ = app.get_config_and_tokens()
    assert "labels=latin" in cfg_lat and "labels=ru" not in cfg_lat
    assert app._value_text("oil") == "Oil: 36 °C" and app._value_text("speed") == "Spd: 68 km/h"
    assert app._value_text("range") == "Range: 270 km" and app._value_text("steer") == "Wheel: 22°"

    # Glyph coverage: every possible built-in preview text (RU & LAT) and custom text renders with real glyphs
    for lm_lbl in [l[0] for l in LABEL_LANGS]:
        app.labels_lang_var.set(lm_lbl)
        for s_lbl in SRC_LABELS:
            t_str = app._value_text(token_for_label(s_lbl, "Привет мир ABC-123!"))
            for ch in t_str:
                assert ch in THIN, ("missing THIN glyph", ch, t_str, lm_lbl)
    for tok_x in ("stock", "title", "artist", "track"):
        t_str = app._value_text(tok_x)
        for ch in t_str:
            assert ch in THIN, ("missing glyph for media preview", ch, t_str)

    # MaxiDOT canvas invariants + geometry non-clipping with heavy custom-text setup
    app.num_lines.set(3)
    app.page_src_vars[2][1].set(CUSTOM_LABEL)
    app.page_src_vars[2][2].set(CUSTOM_LABEL)
    app.on_change()
    root.update()
    items = app.canvas.find_all()
    assert set(app.canvas.type(i) for i in items).issubset({"rectangle", "text", "image"})
    assert "text" in set(app.canvas.type(i) for i in items)
    assert len(app.canvas.find_withtag("lcd_rule")) == 3
    assert not hasattr(app, "preview_style_combo"), "style switcher combobox must be removed"
    m_cells, m_rules = build_screen_cells(["Масло: 36 °C", "Руль: 22°", "Запас: 270 км"])
    rule_rows = set(r for r, _c0, _c1 in m_rules)
    assert not any(r in rule_rows for _c, r in m_cells)
    assert all(0 <= c < N_COLS and 0 <= r < N_ROWS for c, r in m_cells)

    all_w2 = list(_walk_widgets(root))
    buttons = [w for w in all_w2 if isinstance(w, (ttk.Button, tk.Button))]
    notebooks = [w for w in all_w2 if isinstance(w, ttk.Notebook)]
    assert len(buttons) == 1 and buttons[0].cget("text") == "Собрать патч", [b.cget("text") for b in buttons]
    assert len(notebooks) == 0
    root.geometry("1040x790+10+10")
    root.update()
    rx, ry, rw, rh = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
    assert buttons[0].winfo_rooty() + buttons[0].winfo_height() <= ry + rh - 2, "button clipped bottom"
    assert buttons[0].winfo_rootx() + buttons[0].winfo_width() <= rx + rw, "button clipped right"
    assert app.canvas.winfo_rootx() + app.canvas.winfo_width() <= rx + rw - 4, "canvas clipped right"
    assert not app.info_label.winfo_ismapped() if hasattr(app, "info_label") else True
    assert app.drive2_chip.winfo_rooty() + app.drive2_chip.winfo_height() <= ry + rh - 1, "Drive2 chip clipped bottom"
    assert app.drive2_chip.winfo_rootx() + app.drive2_chip.winfo_width() <= rx + rw - 2, "Drive2 chip clipped right"
    assert app.drive2_chip.winfo_rootx() > rx + rw // 2 and app.drive2_chip.winfo_rooty() > ry + rh // 2, "Drive2 chip must be in bottom-right quadrant"

    # Simulate clicking «Собрать патч»
    infos = []
    out_zip = os.path.join(tmp, "clicked_mib-patch.zip")
    orig_ask = filedialog.asksaveasfilename
    orig_info = messagebox.showinfo
    try:
        filedialog.asksaveasfilename = lambda **kw: out_zip
        messagebox.showinfo = lambda title, msg, **kw: infos.append((title, msg))
        buttons[0].invoke()
    finally:
        filedialog.asksaveasfilename = orig_ask
        messagebox.showinfo = orig_info
    assert os.path.isfile(out_zip), "Button did not create zip"
    assert len(infos) == 1 and infos[0][1] == BUILD_HINT, infos

    # --- Field-proven PQ cluster icon selector & preview tests ---
    assert CI.DEFAULT_ICON_BY_TOKEN["range"] == "F7E9" and CI.DEFAULT_ICON_BY_TOKEN["cons2"] == "F7EA"
    # Pure generate_config default (without icons) still emits exact plain tokens
    cfg_plain_chk, _ = generate_config("pq_zr", 3, ["Средний расход (долгосрочный)", "Запас хода", "Скорость автомобиля"])
    assert "line1=cons2" in cfg_plain_chk and "line2=range" in cfg_plain_chk and "ic:" not in cfg_plain_chk
    cfg_ic_chk, t_ic = generate_config("pq_zr", 2 if False else 3, ["Средний расход (долгосрочный)", "Запас хода", "Скорость автомобиля"],
                                       line_icons=["F7EA", "F7E9", ""])
    assert "line1=ic:F7EA:cons2" in cfg_ic_chk and "line2=ic:F7E9:range" in cfg_ic_chk and "line3=speed" in cfg_ic_chk, cfg_ic_chk
    assert t_ic[0] == "ic:F7EA:cons2" and t_ic[1] == "ic:F7E9:range"

    # Fresh app default state: page1 line3 = Запас хода gets default pump icon F7E9
    root.geometry("1040x790+10+10")
    app.mp_enable_var.set(True)
    app.mp_pages_var.set(3)
    app.on_mp_toggle()
    app.labels_lang_var.set(LABEL_LANGS[0][0])
    app.page_src_vars[1][0].set("Средний расход (долгосрочный)")
    app.page_src_vars[1][2].set("Запас хода")
    app.on_page_switch()
    app.on_change()
    root.update()
    # Changing param label via set() auto-resets icon to cons2 default F7EA on sync
    assert app.page_icons[1][0] == "F7EA", app.page_icons[1][0]
    cfg_gi, toks_gi = app.get_config_and_tokens()
    assert toks_gi[0] == "ic:F7EA:cons2" and "line1=ic:F7EA:cons2" in cfg_gi, cfg_gi
    assert toks_gi[2] == "ic:F7E9:range", toks_gi
    # Preview value text for icon token strips "Ср: " label
    vt_body = app._value_text("ic:F7EA:cons2")
    assert "Ср" not in vt_body and "7.4" in vt_body, vt_body
    # Chip for line 0 shows real icon bitmap (non-empty image), manual icon change via picker selection works
    assert str(app.icon_chips[0].cget("image")) != "", "icon chip image must be set when icon selected"
    win_pk = app.open_icon_picker(0)
    root.update()
    assert win_pk.winfo_exists()
    _pk_im_labels = [w for w in _walk_widgets(win_pk) if isinstance(w, tk.Label) and str(w.cget("image"))]
    assert len(_pk_im_labels) >= 31, ("picker cards must all show smooth icon images", len(_pk_im_labels))
    assert all(app._photo_for_icon(hx, size_px=34).width() == 34 for hx in CI.CODE_ORDER)
    app.on_icon_picked(0, "F7FE")
    win_pk.destroy()
    root.update()
    cfg_bt, toks_bt = app.get_config_and_tokens()
    assert toks_bt[0] == "ic:F7FE:cons2" and app.page_icons[1][0] == "F7FE"
    # Remove icon -> back to plain cons2 with Ср: label restored
    app.on_icon_picked(0, "")
    cfg_noic, toks_noic = app.get_config_and_tokens()
    assert toks_noic[0] == "cons2" and app._value_text("cons2") == "Ср: 7.4 л/100", (toks_noic, app._value_text("cons2"))
    # Build with icon active again and verify smooth preview canvas invariants
    app.on_icon_picked(0, "F7EA")
    root.update()

    # Smooth-font preview (only style) invariants + photo-smoothed icons everywhere
    assert all(hx in _smooth_data.PHOTO_ICON_PNGS for hx in CI.CODE_ORDER), "missing photo-smoothed icon data"
    _test_icon_ph = app._smooth_icon_photo("F7EA", 36)
    assert _test_icon_ph is not None and int(_test_icon_ph.width()) == 36, _test_icon_ph
    assert not any(isinstance(w, ttk.Combobox) and tuple(w.cget("values")) == ("Гладкий шрифт", "Точечный")
                   for w in _walk_widgets(root)), "no style switcher combobox allowed"
    root.update()
    s_items = app.canvas.find_all()
    s_types = set(app.canvas.type(i) for i in s_items)
    assert s_types.issubset({"rectangle", "text", "image"}) and "text" in s_types, s_types
    assert len(app.canvas.find_withtag("lcd_rule")) == 3
    assert app.mock_label.cget("text") == "MaxiDOT"
    _toks_sm = app.get_config_and_tokens()[1][:3]
    _exp_sm = [app._value_text(t) for t in _toks_sm]
    _line_items_sm = sorted(app.canvas.find_withtag("smooth_line"),
                            key=lambda it: app.canvas.coords(it)[1])
    _got_sm = [app.canvas.itemcget(it, "text") for it in _line_items_sm]
    _exp_nonempty = [s for s in _exp_sm if s]
    assert _got_sm == _exp_nonempty, (_got_sm, _exp_nonempty)
    # Icon images and plain text left edges must align at x_left (icon never further left)
    _bg_b = app.canvas.bbox("lcd_bg")
    _pitch_sm = (_bg_b[2] - _bg_b[0]) / N_COLS
    _expected_xl = _bg_b[0] + 11.0 * _pitch_sm
    for it in app.canvas.find_withtag("smooth_icon"):
        assert abs(app.canvas.coords(it)[0] - _expected_xl) < 1.5, (app.canvas.coords(it)[0], _expected_xl)
    for it in app.canvas.find_withtag("smooth_line_plain"):
        assert abs(app.canvas.coords(it)[0] - _expected_xl) < 1.5, (app.canvas.coords(it)[0], _expected_xl)
    for it in app.canvas.find_withtag("smooth_line_icon"):
        assert app.canvas.coords(it)[0] > _expected_xl + 5

    root.destroy()
    shutil.rmtree(tmp, ignore_errors=True)
    # First-open preview size check in a brand-new fresh root: after one root.update() mockup must be large and centered
    r_fresh = tk.Tk()
    r_fresh.geometry("1080x800+10+10")
    r_fresh.update()
    app_f = G_fresh = None
    import importlib as _il
    # Construct App directly from module globals
    app_f = App(r_fresh)
    r_fresh.update()
    # Smooth first-open preview must be large & non-tiny right after layout
    _sf_first = app_f.canvas.bbox("smooth_line")
    _sbg_first = app_f.canvas.bbox("lcd_bg")
    _scw = app_f.canvas.winfo_width()
    _sch = app_f.canvas.winfo_height()
    assert _sf_first is not None and _sbg_first is not None
    assert (_sbg_first[2] - _sbg_first[0]) > _scw * 0.55 and (_sbg_first[3] - _sbg_first[1]) > _sch * 0.85, (_sbg_first, _scw, _sch)
    assert (_sf_first[2] - _sf_first[0]) > _scw * 0.35 and (_sf_first[3] - _sf_first[1]) > _sch * 0.30, (_sf_first, _scw, _sch)
    r_fresh.geometry("1200x880+5+5")
    r_fresh.update()
    app_f.canvas.event_generate("<Configure>")
    r_fresh.update()
    time.sleep(0.05)
    r_fresh.update()
    _sf_after = app_f.canvas.bbox("smooth_line")
    assert _sf_after and (_sf_after[2] - _sf_after[0]) >= (_sf_first[2] - _sf_first[0]), (_sf_first, _sf_after)
    assert len(app_f.canvas.find_withtag("lcd_rule")) == 3
    r_fresh.destroy()

    print("SELFTEST OK")


def get_payload_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        root = tk.Tk()
        app = App(root)
        app.root.mainloop()
