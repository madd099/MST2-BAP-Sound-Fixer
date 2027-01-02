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
    ("Температура ОЖ", "coolant"),
    ("Наддув турбины", "boost"),
    ("Напряжение бортсети", "volt"),
    ("Давление во впуске (абс.)", "map"),
    ("Сейчас играет", "stock"),
    ("Название трека", "title"),
    ("Исполнитель", "artist"),
    ("Исполнитель+трек", "track"),
    ("Пустая строка", "empty"),
    (CUSTOM_LABEL, "text:"),
    ("Нагрузка генератора (DFM)", "dfm"),
    ("Мощность двигателя (CAN)", "power"),
    ("Момент на валу (CAN)", "torque"),
    ("Поперечное ускорение G (CAN)", "latg"),
    ("Температура масла из CAN", "oilcan"),
    ("Обороты двигателя из CAN", "rpmcan"),
]
SRC_LABELS = [s[0] for s in SOURCES]
LABEL_TO_TOKEN = dict((lbl, tok) for lbl, tok in SOURCES if tok != "text:")
TOKEN_TO_LABEL = dict((tok, lbl) for lbl, tok in SOURCES if tok != "text:")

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


def _u8_hex(s):
    return (s or "").encode("utf-8").hex()


def _unhex_u8(h):
    try:
        if len(h) % 2 != 0 or any(ch not in "0123456789abcdefABCDEF" for ch in h):
            return ""
        return bytes.fromhex(h).decode("utf-8")
    except Exception:
        return ""


def _lit_tok(s):
    return "t:" + _u8_hex(s)


def _val_tok(tok):
    return "v:" + _u8_hex(tok)


def _split_hex_pair(tok, prefix):
    """Parses '<prefix><hex1>:<hex2>' (no prefix char check on hex content beyond hex chars)."""
    if not tok or not tok.startswith(prefix):
        return None
    rest = tok[len(prefix):]
    c2 = rest.find(":")
    if c2 < 0:
        return None
    return rest[:c2], rest[c2 + 1:]


UNIT_SUFFIXES = (" л/100", " l/100", " км/ч", " km/h", " °C", " км", " km", " бар", " bar",
                 " В", " V", " мин", " min", "°C", "°", " об/мин", " rpm", " %", " Нм", " Nm",
                 " кВт", " kW", " g")


def maxidot_display_text(txt):
    """Native PQ MaxiDOT string field (photo-proven 2027-01-02 on IMG_8755/IMG_8758):
    up to 16 chars; strings longer than 16 are shortened by cluster to first 14 + '..'."""
    if not txt:
        return ""
    return txt[:14] + ".." if len(txt) > 16 else txt


def strip_units_suffix(s):
    """Exact mirror of Java ClusterLines.stripUnitsSuffix: strips trailing unit only after a digit."""
    if not s:
        return ""
    for u in UNIT_SUFFIXES:
        if len(s) > len(u) and s.endswith(u) and s[len(s) - len(u) - 1] in "0123456789":
            return s[:len(s) - len(u)]
    return s


def _is_simple_part_token(tok):
    """Plain parameter tokens safe inside m: separated by '|' (never contain '|' or spaces)."""
    return bool(tok) and not tok.startswith("text:") and all(
        ch in "abcdefghijklmnopqrstuvwxyz0123456789_:" for ch in tok)


def _u_val_tok(tok):
    return "u:" + _u8_hex(tok)


def _w_tok(tok):
    return "w:" + _u8_hex(tok)


def compose_selected_line_token(base_toks, icon_hex="", show_icon=False, show_text=False,
                                lbl1="", lbl2="", sep="/", units=True):
    """Builds a 1-or-2-parameter line token (J22_UNITS).

    Semantics requested by user:
      - show_text (Текст checkbox) ON  -> label comes from Подп.k (lbl1/lbl2), which MAY be empty:
                                         empty lbl_k = NO default name substituted (bare value);
      - show_text OFF (Текст снят)     -> uses parameter's default label (ОЖ:, Ср:, ...), lbl_k ignored;
      - units (Единицы измерения) ON   -> units kept; OFF -> units stripped in both modes;
      - show_icon (Значок)             -> prepends icon glyph on line.
    Classic tokens preserved on simple fast paths.
    """
    toks = [t for t in (base_toks or []) if t][:2]
    if not toks:
        toks = ["empty"]
    icon_hex = (icon_hex or "").upper()
    show_icon_eff = bool(show_icon and icon_hex in CI.BITMAPS)
    show_text = bool(show_text)
    units = bool(units)
    lbl1 = lbl1 or ""
    lbl2 = lbl2 or ""
    sep = sep if sep is not None else "/"

    # Fast paths: exact classic tokens
    if len(toks) == 1 and lbl1 == "":
        if not show_icon_eff and not show_text and units:
            return toks[0]
        if show_icon_eff and show_text and units:
            return apply_icon_to_token(toks[0], icon_hex)

    parts = []
    for k, tok in enumerate(toks):
        if k == 1 and sep != "":
            parts.append(_lit_tok(sep))
        if not show_text:
            # Текст OFF -> штатная подпись
            if units:
                if _is_simple_part_token(tok):
                    parts.append(tok)
                else:
                    parts.append(_val_tok(tok))
            else:
                parts.append(_w_tok(tok))
        else:
            # Текст ON -> свой текст подписи из Подп.k (может быть пустым -> голое значение)
            lbl_k = lbl1 if k == 0 else lbl2
            if lbl_k != "":
                parts.append(_lit_tok(lbl_k))
            parts.append(_val_tok(tok) if units else _u_val_tok(tok))

    body_tok = parts[0] if len(parts) == 1 else ("m:" + "|".join(parts))
    if show_icon_eff:
        # Java renders both i: and s: as iconChar + " " + body; tag encodes mode for inverse parser
        return ("s:" if show_text else "i:") + icon_hex + ":" + _u8_hex(body_tok)
    return body_tok


def parse_composed_line_token(tok):
    """Inverse of compose_selected_line_token (selftest round-trip verification)."""
    out = {"tokens": ["stock"], "base_tok": "stock", "second_tok": "",
           "icon_hex": "", "show_icon": False, "show_text": False, "units": True, "icon_full": False,
           "lbl1": "", "lbl2": "", "sep": "/"}
    if not tok:
        return out

    body = tok
    default_show_text = False
    if tok.lower().startswith("ic:"):
        c2 = tok.find(":", 3)
        if c2 > 3:
            hx = tok[3:c2].upper()
            out["icon_hex"] = hx if hx in CI.BITMAPS else ""
            out["show_icon"] = bool(out["icon_hex"])
            out["show_text"] = True
            out["units"] = True
            inner = tok[c2 + 1:]
            out["tokens"] = [inner]
            out["base_tok"] = inner
            return out

    if tok.startswith(("i:", "s:")):
        hp = _split_hex_pair(tok, tok[:2])
        if hp:
            hx, bhex = hp
            out["icon_hex"] = hx.upper()
            out["show_icon"] = True
            default_show_text = tok.startswith("s:")
            body = _unhex_u8(bhex)
            if not body.startswith("m:"):
                sub = parse_composed_line_token(body)
                sub["icon_hex"] = out["icon_hex"]
                sub["show_icon"] = True
                sub["icon_full"] = bool(sub["show_icon"] and sub["show_text"])
                return sub
    elif tok.startswith("w:"):
        out["tokens"] = [_unhex_u8(tok[2:])]
        out["base_tok"] = out["tokens"][0]
        out["show_text"] = False
        out["units"] = False
        return out
    elif tok.startswith("u:"):
        out["tokens"] = [_unhex_u8(tok[2:])]
        out["base_tok"] = out["tokens"][0]
        out["show_text"] = True
        out["units"] = False
        return out
    elif tok.startswith("v:"):
        out["tokens"] = [_unhex_u8(tok[2:])]
        out["base_tok"] = out["tokens"][0]
        out["show_text"] = True
        out["units"] = True
        return out
    elif not tok.startswith("m:"):
        out["tokens"] = [tok]
        out["base_tok"] = tok
        out["show_text"] = False
        out["units"] = True
        return out

    # body is m:... (possibly from i:/s: icon wrapper or bare)
    parts = body[2:].split("|")
    vpos = [i for i, p in enumerate(parts) if not p.startswith("t:")]
    vp = vpos[:2]
    tokens, modes = [], []
    for vi in vp:
        p = parts[vi]
        if p.startswith("w:"):
            tokens.append(_unhex_u8(p[2:])); modes.append((False, False))
        elif p.startswith("u:"):
            tokens.append(_unhex_u8(p[2:])); modes.append((True, False))
        elif p.startswith("v:"):
            tokens.append(_unhex_u8(p[2:])); modes.append((True, True))
        else:
            tokens.append(p); modes.append((False, True))

    lbl1 = _unhex_u8(parts[vp[0] - 1][2:]) if (vp and vp[0] >= 1 and parts[vp[0] - 1].startswith("t:")) else ""
    lbl2, sep = "", out["sep"]
    if len(vp) >= 2:
        bet = parts[vp[0] + 1:vp[1]]
        if len(bet) == 1:
            sep = _unhex_u8(bet[0][2:])
            lbl2 = ""
        elif len(bet) >= 2:
            sep = _unhex_u8(bet[0][2:])
            lbl2 = _unhex_u8(bet[1][2:])
        else:
            sep = ""

    out["tokens"] = tokens or ["empty"]
    out["base_tok"] = out["tokens"][0]
    out["second_tok"] = out["tokens"][1] if len(out["tokens"]) > 1 else ""
    out["lbl1"] = lbl1
    out["lbl2"] = lbl2
    if len(out["tokens"]) >= 2:
        out["sep"] = sep
    if vp:
        _, p_units = modes[0]
        # custom label or bare value part -> show_text True; default-label value part + no custom label -> False
        is_bare_part = parts[vp[0]].startswith(("u:", "v:"))
        out["show_text"] = True if (lbl1 != "" or is_bare_part) else False
        out["units"] = p_units
    out["icon_full"] = bool(out["show_icon"] and out["show_text"])
    return out

def _parse_kv_int(v, default):
    try:
        n = int(str(v).strip())
        return n
    except Exception:
        return default


def parse_cluster_conf(text):
    """Parses clusterpatcher.conf into a structured plan (no App state touched -> transactional)."""
    if text is None:
        raise ValueError("Пустой текст конфига")
    if text.startswith("\ufeff"):
        text = text[1:]
    kv = {}
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        kv[k.strip().lower()] = v.strip()
    if not any(k in kv for k in ("line1", "line2", "line3")):
        raise ValueError("В файле не найдены строки line1..line3 — это не clusterpatcher.conf")
    target_code = "pq_zr" if kv.get("wire_layout", "").lower() == "pq" else "pq"
    num_lines = 1 if (kv.get("line2", "empty") == "empty" and kv.get("line3", "empty") == "empty") else 3
    labels_mode = "latin" if kv.get("labels", "ru").lower().startswith("lat") else "ru"
    mkey = _parse_kv_int(kv.get("mp_key", 44), 44)
    if mkey < 0 or mkey > 65535:
        mkey = 44
    mp_pages = 3 if kv.get("mp_pages", "2") == "3" else 2

    p1 = [kv.get("line1", "stock"), kv.get("line2", "empty"), kv.get("line3", "empty")]
    p2 = [kv.get("page2_line1", p1[0]), kv.get("page2_line2", p1[1]), kv.get("page2_line3", p1[2])]
    p3 = [kv.get("page3_line1", p2[0]), kv.get("page3_line2", p2[1]), kv.get("page3_line3", p2[2])]
    for pg_lines in (p1, p2, p3):
        for j in range(3):
            if not pg_lines[j]:
                raise ValueError("Пустое значение токена в конфиге")
    return {
        "target_code": target_code,
        "num_lines": num_lines,
        "labels_mode": labels_mode,
        "auto_clear": kv.get("dtc_clear_auto", "1") != "0",
        "debug_log": kv.get("param_debug", "0") == "1",
        "mp_enable": kv.get("mp_enable", "0") == "1",
        "mp_pages": mp_pages,
        "mp_key": mkey,
        "page_toks": {1: p1, 2: p2, 3: p3},
    }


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
        root.geometry("1200x860")
        root.minsize(1120, 840)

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
        self._last_synced_tokens = {1: [None, None, None], 2: [None, None, None], 3: [None, None, None]}
        for _pg in (1, 2, 3):
            for _i in range(3):
                self.page_icons[_pg][_i] = CI.DEFAULT_ICON_BY_TOKEN.get(
                    token_for_label(self.page_src_vars[_pg][_i].get(), ""), "")

        # New 1..2 checkbox-selected parameters model per line
        self.page_sel_labels = {(pg, i): [self.page_src_vars[pg][i].get()]
                                for pg in (1, 2, 3) for i in range(3)}
        self.lbl1_vars = {(pg, i): tk.StringVar(value="") for pg in (1, 2, 3) for i in range(3)}
        self.lbl2_vars = {(pg, i): tk.StringVar(value="") for pg in (1, 2, 3) for i in range(3)}
        self.sep_vars = {(pg, i): tk.StringVar(value="/") for pg in (1, 2, 3) for i in range(3)}
        self.icon_on_vars = {}
        self.text_on_vars = {}
        self.units_vars = {}
        for _pg in (1, 2, 3):
            for _i in range(3):
                _ion = self.page_icons[_pg][_i] in CI.BITMAPS
                self.icon_on_vars[(_pg, _i)] = tk.BooleanVar(value=_ion)
                # Default icon lines -> bare value with icon (Текст ON + empty Подп.1); plain lines -> default label (Текст OFF)
                self.text_on_vars[(_pg, _i)] = tk.BooleanVar(value=_ion)
                self.units_vars[(_pg, _i)] = tk.BooleanVar(value=True)
                self._last_synced_tokens[_pg][_i] = self._line_base_tokens(_pg, _i)
        self._extra_tok_labels = {}
        self.multi_disp_vars = [tk.StringVar(value=self.page_sel_labels[(1, i)][0]) for i in range(3)]
        self.line_warn_vars = [tk.StringVar(value="") for i in range(3)]
        self._param_popup = None
        self._param_popup_line = None
        self._reconciling = False
        self._preview_vis_texts = []
        self._preview_overflow_flags = [False, False, False]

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
        self.load_cfg_chip = tk.Label(r_ll, text="Загрузить конфиг...", bg="#eaf3fb", fg="#0b6cad",
                                      font=("Segoe UI", 9, "bold"), cursor="hand2",
                                      padx=8, pady=1, highlightthickness=1, highlightbackground="#9ec9eb")
        self.load_cfg_chip.pack(side="right")
        self.load_cfg_chip.bind("<Button-1>", self.on_load_config_click)
        self.load_cfg_chip.bind("<Enter>", lambda e: self.load_cfg_chip.configure(bg="#dcebf9"))
        self.load_cfg_chip.bind("<Leave>", lambda e: self.load_cfg_chip.configure(bg="#eaf3fb"))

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
        self.src_boxes = []  # dropdown trigger frames (backward-compatible name)
        self.dd_frames = []
        self.icon_chips = []
        self.custom_entries = []
        self.lbl1_entries = []
        self.lbl2_entries = []
        self.lbl1_labels = []
        self.lbl2_labels = []
        self.sep_entries = []
        self.icon_on_checks = []
        self.text_on_checks = []
        self.units_checks = []
        self.line_warn_labels = []
        self.subopt_frames = []
        self._dd_all_trigger_widgets = set()
        names = ["Строка 1:", "Строка 2:", "Строка 3:"]
        for i in range(3):
            row = ttk.Frame(f_p)
            row.pack(fill="x", padx=6, pady=(3, 3))
            ce = ttk.Entry(row, textvariable=self.custom_text_vars[(1, i)])
            ce.bind("<KeyRelease>", lambda e: self.refresh_preview())
            r_top = ttk.Frame(row)
            r_top.pack(side="top", fill="x")
            ttk.Label(r_top, text=names[i], width=9).pack(side="left")

            # Units checkbox at far right of top row; red warning just left of it; both packed BEFORE dropdown
            units_chk = ttk.Checkbutton(r_top, text="Единицы измерения", variable=self.units_vars[(1, i)],
                                        command=self.on_line_opt_change)
            units_chk.pack(side="right", padx=(2, 0))
            self.units_checks.append(units_chk)
            warn_lbl = tk.Label(r_top, textvariable=self.line_warn_vars[i], fg="#c62828",
                                font=("Segoe UI", 8), anchor="e")
            warn_lbl.pack(side="right", padx=(4, 2))

            # Multi-select dropdown (checkboxes inside popup): readonly-looking box + arrow
            dd = tk.Frame(r_top, bg="#ffffff", highlightthickness=1,
                          highlightbackground="#8a9bac", cursor="hand2")
            dd.pack(side="left", fill="x", expand=True, padx=(4, 0))
            dd_lbl = tk.Label(dd, textvariable=self.multi_disp_vars[i], bg="#ffffff",
                              fg="#111111", anchor="w", justify="left", padx=5,
                              font=("Segoe UI", 9), cursor="hand2")
            dd_lbl.pack(side="left", fill="x", expand=True, pady=2)
            dd_arr = tk.Label(dd, text="▾", bg="#ffffff", fg="#334455",
                              padx=5, font=("Segoe UI", 9, "bold"), cursor="hand2")
            dd_arr.pack(side="right")
            for _w in (dd, dd_lbl, dd_arr):
                _w.bind("<Button-1>", lambda e, idx=i: self.toggle_param_menu(idx))
                self._dd_all_trigger_widgets.add(_w)
            self._dd_all_trigger_widgets.add(dd)
            self.dd_frames.append(dd)
            self.src_boxes.append(dd)
            self.line_warn_labels.append(warn_lbl)

            # Sub-row: [Значок] [icon-pick chip] [Текст] Подп.1 ... (icon chip IS the button bound to Значок)
            r_opt = ttk.Frame(row)
            r_opt.pack(side="top", fill="x", pady=(2, 0))
            chk_icon = ttk.Checkbutton(r_opt, text="Значок", variable=self.icon_on_vars[(1, i)],
                                       command=self.on_line_opt_change)
            chk_icon.pack(side="left", padx=(2, 3))
            chip = tk.Label(r_opt, bg="#e6eaee", fg="#8b96a2", text="нет", highlightthickness=1,
                            highlightbackground="#c5cdd6", cursor="arrow", padx=3, pady=1)
            chip.pack(side="left", padx=(0, 5))
            chip.bind("<Button-1>", lambda e, idx=i: self._on_chip_click(idx))
            chip.bind("<Enter>", lambda e, c=chip, ii=i: self._chip_hover(c, ii, True))
            chip.bind("<Leave>", lambda e, c=chip, ii=i: self._chip_hover(c, ii, False))
            self.icon_chips.append(chip)
            chk_text = ttk.Checkbutton(r_opt, text="Текст", variable=self.text_on_vars[(1, i)],
                                       command=self.on_line_opt_change)
            chk_text.pack(side="left", padx=(0, 5))
            lbl_l1 = ttk.Label(r_opt, text="Подп.1:")
            lbl_l1.pack(side="left", padx=(0, 3))
            e_l1 = ttk.Entry(r_opt, width=6, textvariable=self.lbl1_vars[(1, i)])
            e_l1.pack(side="left", padx=(0, 5))
            e_l1.bind("<KeyRelease>", lambda e: self.refresh_preview())
            e_sep = ttk.Entry(r_opt, width=3, textvariable=self.sep_vars[(1, i)])
            e_sep.pack(side="left", padx=(0, 4))
            e_sep.bind("<KeyRelease>", lambda e: self.refresh_preview())
            lbl_l2 = ttk.Label(r_opt, text="Подп.2:")
            lbl_l2.pack(side="left", padx=(0, 3))
            e_l2 = ttk.Entry(r_opt, width=6, textvariable=self.lbl2_vars[(1, i)])
            e_l2.pack(side="left", padx=(0, 4))
            e_l2.bind("<KeyRelease>", lambda e: self.refresh_preview())

            self.lbl1_entries.append(e_l1)
            self.lbl2_entries.append(e_l2)
            self.lbl1_labels.append(lbl_l1)
            self.lbl2_labels.append(lbl_l2)
            self.sep_entries.append(e_sep)
            self.icon_on_checks.append(chk_icon)
            self.text_on_checks.append(chk_text)
            self.subopt_frames.append((r_opt,))

            self.line_rows.append(row)
            self.custom_entries.append(ce)

        # Global click handler (root bindtag) closes open checkbox popup on outside click
        self.root.bind("<Button-1>", self._global_click_check, add="+")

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

    def _selected_labels(self, pg, i):
        lbls = self.page_sel_labels.get((pg, i)) or [self.page_src_vars[pg][i].get()]
        return list(lbls)[:2]

    def _line_base_tokens(self, pg, i):
        lbls = self._selected_labels(pg, i)
        out = []
        for l in lbls:
            try:
                if l in self._extra_tok_labels:
                    out.append(self._extra_tok_labels[l])
                else:
                    out.append(token_for_label(l, self.custom_text_vars[(pg, i)].get()))
            except Exception:
                out.append("empty")
        return tuple(out or ["empty"])

    def _default_icon_for_tokens(self, toks):
        for t in toks:
            hx = CI.DEFAULT_ICON_BY_TOKEN.get(t, "")
            if hx in CI.BITMAPS:
                return hx
        return ""

    def _apply_selection_data(self, pg, line_idx, labels):
        uniq = set(labels or [])
        ordered = ([l for l in SRC_LABELS if l in uniq] + [l for l in (labels or []) if l not in SRC_LABELS and l in uniq])[:2]
        if not ordered:
            ordered = [self.page_src_vars[pg][line_idx].get()]
        self.page_sel_labels[(pg, line_idx)] = ordered
        self.page_src_vars[pg][line_idx].set(ordered[0])
        toks = self._line_base_tokens(pg, line_idx)
        d_icon = self._default_icon_for_tokens(toks)
        self.page_icons[pg][line_idx] = d_icon
        self.icon_on_vars[(pg, line_idx)].set(bool(d_icon))
        self.text_on_vars[(pg, line_idx)].set(bool(d_icon))
        self._last_synced_tokens[pg][line_idx] = toks

    def set_line_params(self, pg, line_idx, labels):
        """Programmatic/test setter for 1 or 2 selected parameter labels on a page line."""
        self._apply_selection_data(pg, line_idx, labels)
        self._after_selection_ui(pg, line_idx)

    def _reconcile_external_src_vars(self):
        """Supports legacy external page_src_vars[pg][i].set(...) without recursive preview."""
        if self._reconciling:
            return
        self._reconciling = True
        try:
            for pg in (1, 2, 3):
                for i in range(3):
                    pv = self.page_src_vars[pg][i].get()
                    if pv != self._selected_labels(pg, i)[0]:
                        self._apply_selection_data(pg, i, [pv])
        finally:
            self._reconciling = False

    def _after_selection_ui(self, pg, line_idx):
        if pg == self._current_edit_pg():
            self._sync_line_widgets()
        self._refresh_icon_chips()
        self.refresh_preview()

    def on_line_opt_change(self):
        pg = self._current_edit_pg()
        for i in range(3):
            if self.icon_on_vars[(pg, i)].get() and self.page_icons[pg][i] not in CI.BITMAPS:
                d_icon = self._default_icon_for_tokens(self._line_base_tokens(pg, i)) or "F7EA"
                self.page_icons[pg][i] = d_icon
        self._sync_line_widgets()
        self._refresh_icon_chips()
        self.refresh_preview()

    def _on_chip_click(self, line_idx):
        """Icon-pick button is active ONLY when the Значок checkbox is ticked."""
        pg = self._current_edit_pg()
        if not self.icon_on_vars[(pg, line_idx)].get():
            return None
        return self.open_icon_picker(line_idx)

    def _chip_hover(self, chip, line_idx, entering):
        pg = self._current_edit_pg()
        if not self.icon_on_vars[(pg, line_idx)].get():
            chip.configure(bg="#e6eaee")
            return
        chip.configure(bg="#dcebf9" if entering else "#eef4fa")

    # ---------------- Checkbox multi-select dropdown popup ----------------

    def _close_param_menu(self):
        win = self._param_popup
        self._param_popup = None
        self._param_popup_line = None
        if win is not None:
            try:
                if win.winfo_exists():
                    win.destroy()
            except Exception:
                pass

    def _global_click_check(self, event):
        try:
            win = self._param_popup
            if win is None or not win.winfo_exists():
                return
            target = self.root.winfo_containing(event.x_root, event.y_root)
            w = target
            while w is not None:
                if w == win or w in self._dd_all_trigger_widgets:
                    return
                w = getattr(w, "master", None)
        except Exception:
            return
        self._close_param_menu()

    def toggle_param_menu(self, line_idx):
        if (self._param_popup is not None and self._param_popup_line == line_idx
                and self._param_popup.winfo_exists()):
            self._close_param_menu()
        else:
            self.open_param_menu(line_idx)

    def open_param_menu(self, line_idx):
        self._close_param_menu()
        self.root.update_idletasks()
        pg = self._current_edit_pg()
        win = tk.Toplevel(self.root)
        win.title("Параметры строки %d" % (line_idx + 1))
        win.overrideredirect(True)
        win.configure(bg="#6b7a8c", highlightthickness=1, highlightbackground="#6b7a8c")
        inner = tk.Frame(win, bg="#f8fafc", padx=8, pady=6)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        tk.Label(inner, text="Параметры строки %d — выберите 1 или 2:" % (line_idx + 1),
                 bg="#f8fafc", fg="#1b2c40", anchor="w", font=("Segoe UI", 9, "bold")).pack(fill="x", pady=(0, 4))

        grid_f = tk.Frame(inner, bg="#f8fafc")
        grid_f.pack(fill="both", expand=True)
        cur_labels = self._selected_labels(pg, line_idx)
        hint_var = tk.StringVar(value="Выбрано: %d из 2 (клик по галочке — сразу применяется)" % len(cur_labels))
        vars_map = {}
        cbs = []
        menu_labels = list(SRC_LABELS) + [l for l in sorted(self._extra_tok_labels.keys()) if l not in SRC_LABELS]
        nrows = (len(menu_labels) + 1) // 2
        for idx, lbl in enumerate(menu_labels):
            var = tk.BooleanVar(master=win, value=(lbl in cur_labels))
            vars_map[lbl] = var
            # ttk.Checkbutton command fires AFTER native variable toggle (mouse, space, invoke) — no timer race
            cb = ttk.Checkbutton(grid_f, text=lbl, variable=var,
                                 command=lambda l=lbl, v=var: self._apply_menu_checkbox(pg, line_idx, l, v, hint_var))
            cb.grid(row=(idx % nrows), column=(idx // nrows), sticky="w", padx=(2, 14), pady=1)
            cbs.append(cb)

        hint_lbl = tk.Label(inner, textvariable=hint_var, bg="#f8fafc", fg="#555555",
                            anchor="w", font=("Segoe UI", 8))
        hint_lbl.pack(fill="x", pady=(4, 3))

        bot = tk.Frame(inner, bg="#f8fafc")
        bot.pack(fill="x")
        close_lbl = tk.Label(bot, text="Готово", bg="#dcebf9", fg="#0b4f8a",
                             padx=12, pady=3, cursor="hand2", font=("Segoe UI", 9, "bold"))
        close_lbl.pack(side="right")
        close_lbl.bind("<Button-1>", lambda e: self._close_param_menu())
        win.bind("<Escape>", lambda e: self._close_param_menu())

        win._hint_var = hint_var
        win._pg = pg
        win._line_idx = line_idx
        self._param_popup = win
        self._param_popup_line = line_idx
        win.update_idletasks()

        trig = self.dd_frames[line_idx]
        tx = trig.winfo_rootx()
        ty = trig.winfo_rooty() + trig.winfo_height() + 2
        pw = win.winfo_reqwidth()
        ph = win.winfo_reqheight()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        if tx + pw > sw - 8:
            tx = max(8, sw - pw - 8)
        if ty + ph > sh - 36:
            ty = max(8, trig.winfo_rooty() - ph - 2)
        win.geometry("%dx%d+%d+%d" % (pw, ph, tx, ty))
        win.lift()
        return win

    def _apply_menu_checkbox(self, pg, line_idx, lbl, var, hint_var):
        try:
            if self._param_popup is None or not self._param_popup.winfo_exists():
                return
        except Exception:
            return
        cur = self._selected_labels(pg, line_idx)
        val = bool(var.get())
        changed = False
        if val and lbl not in cur:
            if len(cur) >= 2:
                var.set(False)
                hint_var.set("Можно выбрать максимум 2 параметра (снимите лишний)")
                return
            self._apply_selection_data(pg, line_idx, cur + [lbl])
            changed = True
        elif not val and lbl in cur:
            if len(cur) <= 1:
                var.set(True)
                hint_var.set("Нужен хотя бы 1 параметр (или выберите «Пустая строка»)")
                return
            self._apply_selection_data(pg, line_idx, [l for l in cur if l != lbl])
            changed = True
        if changed:
            hint_var.set("Выбрано: %d из 2" % len(self._selected_labels(pg, line_idx)))
            self._after_selection_ui(pg, line_idx)

    def _sync_icons_with_params(self):
        for pg in (1, 2, 3):
            for i in range(3):
                toks = self._line_base_tokens(pg, i)
                if self._last_synced_tokens[pg][i] != toks:
                    d_icon = self._default_icon_for_tokens(toks)
                    self.page_icons[pg][i] = d_icon
                    self.icon_on_vars[(pg, i)].set(bool(d_icon))
                    self.text_on_vars[(pg, i)].set(bool(d_icon))
                    self._last_synced_tokens[pg][i] = toks

    def _refresh_icon_chips(self):
        if not hasattr(self, "icon_chips"):
            return
        pg = self._current_edit_pg()
        for i in range(3):
            hx = self.page_icons[pg][i]
            enabled = bool(self.icon_on_vars[(pg, i)].get())
            chip = self.icon_chips[i]
            if enabled and hx in CI.BITMAPS:
                ph = self._photo_for_icon(hx, size_px=22)
                chip.configure(image=ph, text="", bg="#eef4fa", fg="#556677",
                               highlightbackground="#8fa8c4", cursor="hand2")
                chip._img_ref = ph
            else:
                # Icon not enabled (or none chosen): button is inactive and looks disabled
                chip.configure(image="", text="нет", bg="#e6eaee", fg="#8b96a2",
                               highlightbackground="#c5cdd6", cursor="arrow")
                chip._img_ref = None

    def on_icon_picked(self, line_idx, hex_code):
        pg = self._current_edit_pg()
        if 0 <= line_idx < 3:
            hx = (hex_code or "").upper()
            hx_ok = hx if hx in CI.BITMAPS else ""
            self.page_icons[pg][line_idx] = hx_ok
            self.icon_on_vars[(pg, line_idx)].set(bool(hx_ok))
            # Icon chosen -> default bare value (Текст ON + empty Подп.1 unless user set custom label);
            # Без значка -> штатная подпись (Текст OFF)
            self.text_on_vars[(pg, line_idx)].set(True if hx_ok else False)
        self._sync_line_widgets()
        self._refresh_icon_chips()
        self.on_change()

    def open_icon_picker(self, line_idx):
        win = tk.Toplevel(self.root)
        win.title("Значок приборки — строка %d" % (line_idx + 1))
        win.configure(bg="#f4f6fa")
        win.transient(self.root)
        pg = self._current_edit_pg()
        cur_hx = self.page_icons[pg][line_idx] if self.icon_on_vars[(pg, line_idx)].get() else ""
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
        self._close_param_menu()
        if not self.mp_enable_var.get():
            self.edit_page_var.set(1)
        self._layout_section3()
        self.on_page_switch()

    def on_mp_pages_change(self):
        self._close_param_menu()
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
            sel_lbls = self._selected_labels(pg, i)
            show_ce = (i < n) and (CUSTOM_LABEL in sel_lbls)
            if show_ce:
                if not ce.winfo_manager():
                    ce.pack(side="bottom", fill="x", pady=(2, 0))
            else:
                ce.pack_forget()
            if hasattr(self, "lbl1_entries"):
                e_l1 = self.lbl1_entries[i]
                e_l2 = self.lbl2_entries[i]
                e_sep = self.sep_entries[i]
                lbl_l2 = self.lbl2_labels[i]
                e_l1.configure(textvariable=self.lbl1_vars[(pg, i)])
                e_l2.configure(textvariable=self.lbl2_vars[(pg, i)])
                e_sep.configure(textvariable=self.sep_vars[(pg, i)])
                self.icon_on_checks[i].configure(variable=self.icon_on_vars[(pg, i)])
                self.text_on_checks[i].configure(variable=self.text_on_vars[(pg, i)])
                self.units_checks[i].configure(variable=self.units_vars[(pg, i)])
                self.multi_disp_vars[i].set(" + ".join(sel_lbls))

                # Show Подп.2 + separator ONLY when exactly 2 params selected; deterministic pack order
                has_two = len(sel_lbls) >= 2
                lbl_l1 = self.lbl1_labels[i]
                chk_i = self.icon_on_checks[i]
                chk_t = self.text_on_checks[i]
                chip_w = self.icon_chips[i]
                want_pack = ([(chk_i, {"side": "left", "padx": (2, 3)}),
                              (chip_w, {"side": "left", "padx": (0, 5)}),
                              (chk_t, {"side": "left", "padx": (0, 5)}),
                              (lbl_l1, {"side": "left", "padx": (0, 3)}),
                              (e_l1, {"side": "left", "padx": (0, 5)})]
                             + ([(e_sep, {"side": "left", "padx": (0, 4)}),
                                 (lbl_l2, {"side": "left", "padx": (0, 3)}),
                                 (e_l2, {"side": "left", "padx": (0, 4)})] if has_two else []))
                want_set = set(w for w, _kw in want_pack)
                all_opt = (chk_i, chip_w, chk_t, lbl_l1, e_l1, e_sep, lbl_l2, e_l2)
                for w in all_opt:
                    if w not in want_set and w.winfo_manager():
                        w.pack_forget()
                for w in all_opt:
                    if w.winfo_manager():
                        w.pack_forget()
                for w, kw in want_pack:
                    w.pack(**kw)

                st_txt = "normal" if self.text_on_vars[(pg, i)].get() else "disabled"
                e_l1.configure(state=st_txt)
                e_l2.configure(state=st_txt)

    def on_page_switch(self):
        self._close_param_menu()
        pg = self._current_edit_pg()
        self.src_vars = self.page_src_vars[pg]
        self._reconcile_external_src_vars()
        self._update_page3_radio_state()
        self._sync_icons_with_params()
        self._sync_line_widgets()
        self._refresh_icon_chips()
        self.refresh_preview()

    def mp_mode_code(self):
        return "long"

    def get_config_and_tokens(self):
        self._reconcile_external_src_vars()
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
        # Override line keys in generated cfg with our composed tokens (defaults produce exact classic tokens)
        cur_pg = self._current_edit_pg()
        page_toks = {pg_i: [self._line_token_for(pg_i, i) for i in range(n)] for pg_i in (1, 2, 3)}
        repl = {}
        for i in range(n):
            repl["line%d" % (i + 1)] = page_toks[1][i]
            if mp_on:
                repl["page2_line%d" % (i + 1)] = page_toks[2][i]
                if int(self.mp_pages_var.get()) == 3:
                    repl["page3_line%d" % (i + 1)] = page_toks[3][i]
        out_cfg_lines = []
        for ln in cfg.splitlines():
            if "=" in ln:
                k, _v = ln.split("=", 1)
                if k in repl:
                    out_cfg_lines.append(k + "=" + repl[k])
                    continue
            out_cfg_lines.append(ln)
        cfg = "\n".join(out_cfg_lines) + "\n"
        cur_toks = page_toks[cur_pg]
        return cfg, cur_toks

    def _tokens_to_labels(self, pg, i, parsed_tok):
        lbls, extra_map = [], {}
        raw_list = list(parsed_tok.get("tokens") or ["empty"])[:2]
        for rt in raw_list:
            if rt.startswith("text:"):
                lbls.append(CUSTOM_LABEL)
            elif rt in TOKEN_TO_LABEL:
                lbls.append(TOKEN_TO_LABEL[rt])
            else:
                synth = "Токен: " + rt
                lbls.append(synth)
                extra_map[synth] = rt
        return lbls, extra_map

    def load_conf_text_into_gui(self, text):
        """Transactional load: parses and maps everything first, then mutates App state."""
        plan = parse_cluster_conf(text)
        # Build per-page application tuples in local structures first (may raise on bad input)
        apply_rows = []
        new_extras = {}
        for pg in (1, 2, 3):
            row_specs = []
            for i in range(3):
                rtok = plan["page_toks"][pg][i]
                pr = parse_composed_line_token(rtok)
                lbls, emap = self._tokens_to_labels(pg, i, pr)
                new_extras.update(emap)
                ct = None
                for rt in pr["tokens"]:
                    if rt.startswith("text:"):
                        ct = rt[5:]
                        break
                row_specs.append((i, pr, lbls, ct))
            apply_rows.append((pg, row_specs))

        # Commit phase
        self._extra_tok_labels.update(new_extras)
        for pg, row_specs in apply_rows:
            for i, pr, lbls, ct in row_specs:
                self._apply_selection_data(pg, i, lbls)
                if ct is not None:
                    self.custom_text_vars[(pg, i)].set(ct)
                hx = pr.get("icon_hex", "")
                self.page_icons[pg][i] = hx if hx in CI.BITMAPS else ""
                self.icon_on_vars[(pg, i)].set(bool(pr.get("show_icon")) and self.page_icons[pg][i] in CI.BITMAPS)
                self.text_on_vars[(pg, i)].set(bool(pr.get("show_text")))
                self.units_vars[(pg, i)].set(bool(pr.get("units", True)))
                self.lbl1_vars[(pg, i)].set(pr.get("lbl1", ""))
                self.lbl2_vars[(pg, i)].set(pr.get("lbl2", ""))
                if len(self._selected_labels(pg, i)) >= 2 and pr.get("sep") is not None:
                    self.sep_vars[(pg, i)].set(pr.get("sep"))
                self._last_synced_tokens[pg][i] = self._line_base_tokens(pg, i)

        for code, label, _d in TARGET_MODES:
            if code == plan["target_code"]:
                self.target_var.set(label)
                break
        self.num_lines.set(plan["num_lines"])
        self.labels_lang_var.set(LABEL_LANGS[1][0] if plan["labels_mode"] == "latin" else LABEL_LANGS[0][0])
        self.auto_clear_var.set(bool(plan["auto_clear"]))
        self.dbg_log_var.set(bool(plan["debug_log"]))
        self.mp_enable_var.set(bool(plan["mp_enable"]))
        self.mp_pages_var.set(int(plan["mp_pages"]))
        self.edit_page_var.set(1)
        self.src_vars = self.page_src_vars[1]
        for t_lbl, code in WHEEL_KEYS:
            if code == plan["mp_key"]:
                self.key_choice_var.set(t_lbl)
                self.mp_key_code_var.set(code)
                break
        self._layout_section3()
        self.on_page_switch()
        self.on_change()
        self.refresh_preview()
        return True

    def on_load_config_click(self, event=None):
        p = filedialog.askopenfilename(
            parent=self.root, title="Загрузить свой конфиг или zip патча",
            filetypes=[("Конфиг или патч ZIP", "*.conf *.zip"), ("Все файлы", "*.*")])
        if not p:
            return None
        try:
            if os.path.getsize(p) > 50 * 1024 * 1024:
                raise ValueError("Файл слишком большой")
            if p.lower().endswith(".zip"):
                with zipfile.ZipFile(p, "r") as z:
                    cand = []
                    for n in z.namelist():
                        parts = n.replace("\\", "/").split("/")
                        if any(seg == ".." for seg in parts):
                            continue
                        if parts[-1].lower() == "clusterpatcher.conf":
                            cand.append((n, z.getinfo(n).file_size))
                    if not cand:
                        raise ValueError("В zip-архиве не найден clusterpatcher.conf")
                    cand.sort(key=lambda x: ("/" in x[0].replace("\\", "/").strip("/")),)
                    raw = z.read(cand[0][0])
            else:
                raw = open(p, "rb").read()
            if len(raw) > 256 * 1024:
                raise ValueError("Конфиг слишком большой")
            txt = raw.decode("utf-8-sig", errors="replace")
            self.load_conf_text_into_gui(txt)
            messagebox.showinfo(APP_TITLE, "Конфиг загружен в окно программы:\n" + os.path.basename(p))
            return True
        except Exception as e:
            messagebox.showerror(APP_TITLE, "Не удалось загрузить конфиг:\n" + str(e))
            return False

    def _line_token_for(self, pg, i):
        toks = list(self._line_base_tokens(pg, i))
        hx = self.page_icons[pg][i] if pg in self.page_icons else ""
        show_ic = bool(self.icon_on_vars[(pg, i)].get())
        show_tx = bool(self.text_on_vars[(pg, i)].get())
        lbl1 = self.lbl1_vars[(pg, i)].get()
        lbl2 = self.lbl2_vars[(pg, i)].get() if len(toks) >= 2 else ""
        sep = self.sep_vars[(pg, i)].get()
        units = bool(self.units_vars[(pg, i)].get())
        return compose_selected_line_token(toks, hx, show_icon=show_ic, show_text=show_tx,
                                           lbl1=lbl1, lbl2=lbl2, sep=sep, units=units)

    @staticmethod
    def _safe_int(v, default):
        try:
            return int(float(v))
        except Exception:
            return default

    def _value_text(self, token, _depth=0):
        if _depth > 16:
            return ""
        latin = (self.labels_mode() == "latin")
        if token:
            if token.startswith("m:"):
                return "".join(self._value_text(p, _depth + 1) for p in token[2:].split("|"))
            if token.startswith("t:"):
                return _unhex_u8(token[2:])
            if token.startswith("v:"):
                return CI.strip_label_prefix(self._value_text(_unhex_u8(token[2:]), _depth + 1))
            if token.startswith("u:"):
                return strip_units_suffix(CI.strip_label_prefix(self._value_text(_unhex_u8(token[2:]), _depth + 1)))
            if token.startswith("w:"):
                return strip_units_suffix(self._value_text(_unhex_u8(token[2:]), _depth + 1))
            if token.startswith("a:"):
                pr = _split_hex_pair(token, "a:")
                if pr:
                    return (self._value_text(_unhex_u8(pr[0]), _depth + 1) +
                            self._value_text(_unhex_u8(pr[1]), _depth + 1))
                return ""
            if token.startswith(("i:", "s:")):
                hp = _split_hex_pair(token, token[:2])
                if hp:
                    hx_s = hp[0]
                    code = int(hx_s, 16) if hx_s else 0
                    return chr(code) + " " + self._value_text(_unhex_u8(hp[1]), _depth + 1)
                return ""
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
            return "RPM: 817 rpm" if latin else "Обороты: 817 об/мин"
        if token == "rpmcan":
            return "RPM: 817 rpm" if latin else "Обороты: 817 об/мин"
        if token == "dfm":
            return "Gen: 44 %" if latin else "Ген: 44 %"
        if token == "torque":
            return "Torq: 128 Nm" if latin else "Мом: 128 Нм"
        if token == "power":
            return "Pow: 42.5 kW" if latin else "Мощ: 42.5 кВт"
        if token == "latg":
            return "Lat: 0.25 g" if latin else "Бок: 0.25 g"
        if token == "oilcan":
            return "Oil: 74 °C" if latin else "Масло: 74 °C"
        if token == "coolant":
            return "Cool: 91 °C" if latin else "ОЖ: 91 °C"
        if token == "boost":
            return "Boost: 0.88 bar" if latin else "Надд: 0.88 бар"
        if token == "volt":
            return "Bat: 14.2 V" if latin else "АКБ: 14.2 В"
        if token == "map":
            return "MAP: 0.98 bar" if latin else "Давл: 0.98 бар"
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
        self._reconcile_external_src_vars()
        self._layout_section3()
        self._current_edit_pg()
        # Line rows 2 & 3 visibility follows strictly 1 or 3 lines
        n = self.num_lines.get()
        for i, row in enumerate(self.line_rows):
            if i == 0 or n == 3:
                if not row.winfo_manager():
                    row.pack(fill="x", padx=6, pady=(3, 3))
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

        line_texts = []
        icon_hexes = []
        for t in tokens:
            if t and t.startswith(("i:", "s:")):
                hp = _split_hex_pair(t, t[:2])
                if hp:
                    hx_up = hp[0].upper()
                    icon_hexes.append(hx_up if hx_up in CI.BITMAPS else "")
                    line_texts.append(self._value_text(_unhex_u8(hp[1])))
                    continue
            line_texts.append(self._value_text(t))
            icon_hexes.append(icon_from_ic_token(t))
        self._draw_smooth_preview(c, w, h, line_texts, icon_hexes)
        flags = list(self._preview_overflow_flags) + [False, False, False]
        n_act = self.num_lines.get()
        for i in range(3):
            self.line_warn_vars[i].set("обрежется" if (flags[i] and (i == 0 or n_act == 3)) else "")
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

    def _fit_line_prefix(self, txt, has_icon, f_body, icon_slot_px, x_left_px, x_right_px):
        """Longest prefix of txt that physically fits the line's pixel budget at fixed font size."""
        avail_px = max(8.0, (x_right_px - x_left_px) - (icon_slot_px if has_icon else 0.0))
        if not txt:
            return "", False
        if f_body.measure(txt) <= avail_px:
            return txt, False
        lo, hi, best = 0, len(txt), 0
        while lo <= hi:
            mid = (lo + hi) // 2
            if f_body.measure(txt[:mid]) <= avail_px:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        return txt[:best], True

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

        # Three custom lines CENTERED horizontally (field-proven on car photos IMG_8755/IMG_8758).
        band_c = (rule1_r + rule2_r) / 2.0
        line_spacing_rows = 17.5
        centers_r = (band_c - line_spacing_rows, band_c, band_c + line_spacing_rows)

        # FIXED font size calibrated to photo: 16-char "Bury Me A G (f.." spans ~86% of 96-dot LCD (~83 dots).
        # Native MaxiDOT field allows up to 16 chars and itself cuts >16 to first 14 + ".." (NOT an error).
        f_body = self._smooth_font("body", int(round(14.0 * pitch)))
        asc_px = f_body.metrics("ascent") or (14.0 * pitch)
        icon_px = asc_px * 0.68
        icon_slot = icon_px + asc_px * 0.20

        center_x = ox + (N_COLS / 2.0) * pitch
        half_w = 45.5 * pitch  # max group span 91 dots centered -> ~2.5-dot margins at LCD sides

        vis_texts = []
        overflow_flags = []
        for idx_l in range(3):
            txt = line_texts[idx_l] if idx_l < len(line_texts) else ""
            hx = icon_hexes[idx_l] if idx_l < len(icon_hexes) else ""
            ph = self._smooth_icon_photo(hx, int(round(icon_px))) if hx else None
            icon_ok = ph is not None

            native_txt = maxidot_display_text(txt)
            vis_txt, pixel_cut = self._fit_line_prefix(native_txt, icon_ok, f_body, icon_slot,
                                                       center_x - half_w, center_x + half_w)
            vis_texts.append(vis_txt)
            # Flag only physical pixel overflow AFTER native 14+".." shortening (native ".." itself is normal).
            overflow_flags.append(bool(pixel_cut))

            yc = oy + centers_r[idx_l] * pitch
            tw_px = f_body.measure(vis_txt) if vis_txt else 0.0
            group_w = (icon_slot if icon_ok else 0.0) + tw_px
            x0 = center_x - group_w / 2.0

            if icon_ok:
                c.create_image(x0, yc, anchor="w", image=ph, tags="smooth_icon")
            if vis_txt:
                kind_tag = "smooth_line_icon" if icon_ok else "smooth_line_plain"
                c.create_text(x0 + (icon_slot if icon_ok else 0.0), yc, anchor="w", text=vis_txt, fill=fg, font=f_body,
                              tags=("smooth_line", kind_tag))
            if pixel_cut:
                bw = max(2.0, pitch * 0.75)
                xr = center_x + half_w
                c.create_rectangle(xr - bw, yc - asc_px * 0.40, xr, yc + asc_px * 0.40,
                                   fill="#ffb020", outline="", tags="overflow_marker")

        self._preview_vis_texts = vis_texts
        self._preview_overflow_flags = overflow_flags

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
        assert b"J25_STOCK" in z.read("toolbox.sh")
        assert "de/clusterpatcher/CanReader.class" in jz.namelist()
        assert b"CP_BUILD_TAG=J25_STOCK" in jz.read("de/clusterpatcher/StateProbe.class")

    # GUI widget structure
    root = tk.Tk()
    root.geometry("1200x860+10+10")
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
                assert cb in app.dd_frames and isinstance(cb, tk.Frame)
    # Dropdown popup contains real checkbuttons for all sources (and no second-param combobox)
    app.edit_page_var.set(1)
    app.on_page_switch()
    win_sel = app.open_param_menu(0)
    root.update()
    cb_texts = [w.cget("text") for w in win_sel.winfo_children()[0].winfo_children()[0].winfo_children() if isinstance(w, ttk.Checkbutton)]
    if not cb_texts:
        # walk all descendants for robustness against frame nesting
        cb_texts = [w.cget("text") for w in _walk_widgets(win_sel) if isinstance(w, ttk.Checkbutton)]
    assert set(cb_texts) == set(SRC_LABELS) and len(cb_texts) == len(SRC_LABELS), cb_texts
    app._close_param_menu()
    root.update()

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
    assert app._value_text("coolant") == "Cool: 91 °C" and app._value_text("coolant") != "ОЖ: 91 °C"
    _saved_lm = app.labels_lang_var.get()
    app.labels_lang_var.set(LABEL_LANGS[0][0])
    assert app._value_text("coolant") == "ОЖ: 91 °C" and app._value_text("volt") == "АКБ: 14.2 В"
    assert app._value_text("ic:F7FA:volt") == "14.2 В", app._value_text("ic:F7FA:volt")
    app.labels_lang_var.set(_saved_lm)
    assert app.labels_lang_var.get() == _saved_lm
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
    _line_items_sm = sorted(app.canvas.find_withtag("smooth_line"),
                            key=lambda it: app.canvas.coords(it)[1])
    _got_sm = [app.canvas.itemcget(it, "text") for it in _line_items_sm]
    _exp_nonempty = [s for s in app._preview_vis_texts if s]
    assert _got_sm == _exp_nonempty, (_got_sm, _exp_nonempty)
    # Fixed font size across all drawn lines (preview must NOT shrink font to fit long text)
    _fonts_sm = set(str(app.canvas.itemcget(it, "font")) for it in _line_items_sm)
    assert len(_fonts_sm) == 1, ("preview font must be fixed size", _fonts_sm)
    # Plain lines are CENTERED on LCD center; lines never overlap vertically
    _bg_b = app.canvas.bbox("lcd_bg")
    _pitch_sm = (_bg_b[2] - _bg_b[0]) / N_COLS
    _cx_lcd = (_bg_b[0] + _bg_b[2]) / 2.0
    for it in app.canvas.find_withtag("smooth_line_plain"):
        b = app.canvas.bbox(it)
        assert abs((b[0] + b[2]) / 2.0 - _cx_lcd) < _pitch_sm * 2.5, ("plain line not centered", (b[0]+b[2])/2.0, _cx_lcd)
    _sbbs = sorted([app.canvas.bbox(it) for it in app.canvas.find_withtag("smooth_line")], key=lambda b: b[1])
    for _a, _b in zip(_sbbs, _sbbs[1:]):
        assert _a[3] <= _b[1] + 1, ("preview lines vertically overlap", _sbbs)

    # --- J22 icon-button tied to Значок checkbox, custom/empty Подп. text semantics, Единицы измерения ---
    # 1) Pure compose/parse round-trip matrix across Значок / Текст / Единицы combinations
    for toks_p, hx, sic, stx, l1, l2, sp, un in [
        (["oil"], "", False, False, "", "", "/", True),
        (["coolant"], "", False, True, "", "", "/", True),
        (["coolant"], "F7F1", True, True, "", "", "/", True),
        (["coolant"], "F7F1", True, False, "", "", "/", True),
        (["coolant"], "", False, True, "", "", "/", False),
        (["coolant"], "", False, False, "", "", "/", False),
        (["cons2"], "F7EA", True, True, "", "", "/", True),
        (["oil", "coolant"], "", False, True, "М:", "ОЖ:", "/", True),
        (["oil", "coolant"], "", False, True, "М:", "ОЖ:", "/", False),
        (["oil", "coolant"], "", False, False, "", "", " / ", True),
        (["oil", "coolant"], "", False, False, "", "", " | ", False),
        (["oil", "coolant"], "F7E9", True, True, "", "ОЖ:", " / ", True),
        (["volt", "cons2"], "F7E9", True, False, "", "", "/", False),
    ]:
        tok_c = compose_selected_line_token(toks_p, hx, show_icon=sic, show_text=stx,
                                            lbl1=l1, lbl2=l2, sep=sp, units=un)
        parsed_c = parse_composed_line_token(tok_c)
        assert parsed_c["tokens"] == toks_p, (toks_p, tok_c, parsed_c)
        assert parsed_c["icon_hex"] == (hx if (sic and hx in CI.BITMAPS) else ""), (tok_c, parsed_c)
        assert parsed_c["show_icon"] == (sic and hx in CI.BITMAPS), (sic, hx, parsed_c)
        assert parsed_c["show_text"] == stx, (stx, tok_c, parsed_c)
        assert parsed_c["units"] == un, (un, tok_c, parsed_c)
        assert parsed_c["lbl1"] == l1, (l1, tok_c, parsed_c)
        if len(toks_p) >= 2:
            assert parsed_c["second_tok"] == toks_p[1], (toks_p, parsed_c)
            assert parsed_c["lbl2"] == l2 and parsed_c["sep"] == sp, (l2, sp, parsed_c)
        if tok_c.startswith("m:"):
            assert all(len(p) > 2 for p in tok_c[2:].split("|")), tok_c

    assert compose_selected_line_token(["cons2"], "F7EA", show_icon=True, show_text=True, units=True) == "ic:F7EA:cons2"
    assert compose_selected_line_token(["cons2"], "", show_icon=False, show_text=False, units=True) == "cons2"
    assert CI.DEFAULT_ICON_BY_TOKEN.get("volt", "") == "", "Battery icon must not be default for volt"

    # 2) Popup checkbuttons: toggle 1..2 params, max 2 and min 1 enforced, Подп.2 fully hidden when <2
    app.edit_page_var.set(1)
    app.mp_pages_var.set(3)
    app.mp_enable_var.set(True)
    app.num_lines.set(3)
    app.on_mp_pages_change()
    app.set_line_params(1, 0, ["Температура масла"])
    app.lbl1_vars[(1, 0)].set("")
    root.update()

    def is_shown(w):
        return bool(w.winfo_manager()) and bool(w.winfo_ismapped())

    assert not is_shown(app.lbl2_entries[0]) and app.lbl2_entries[0].winfo_manager() == ""
    assert app.lbl2_labels[0].winfo_manager() == "" and app.sep_entries[0].winfo_manager() == ""
    # Icon-pick button sits INSIDE sub-row right after Значок checkbox and BEFORE Текст
    assert app.icon_chips[0].master is app.subopt_frames[0][0], "icon chip must live in sub-row, not top row"
    assert app.icon_on_checks[0].cget("text") == "Значок" and app.text_on_checks[0].cget("text") == "Текст"
    x_ic = app.icon_on_checks[0].winfo_rootx()
    x_chip = app.icon_chips[0].winfo_rootx()
    x_tx = app.text_on_checks[0].winfo_rootx()
    x_l1 = app.lbl1_labels[0].winfo_rootx()
    assert x_ic < x_chip < x_tx < x_l1, (x_ic, x_chip, x_tx, x_l1)
    r_opt_children_txt = [w.cget("text") for w in app.subopt_frames[0][0].winfo_children()
                          if isinstance(w, ttk.Checkbutton)]
    assert r_opt_children_txt == ["Значок", "Текст"], r_opt_children_txt

    # Icon button inactive while Значок unchecked: no bitmap, arrow cursor, click does NOT open picker
    app.icon_on_vars[(1, 0)].set(False)
    app.on_line_opt_change()
    root.update()
    assert app.icon_chips[0].cget("cursor") == "arrow" and app.icon_chips[0].cget("text") == "нет"
    assert str(app.icon_chips[0].cget("image")) == ""
    assert app._on_chip_click(0) is None
    app.icon_chips[0].event_generate("<Button-1>", x=3, y=3)
    root.update()
    pk_open = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)
               and str(w.title()).startswith("Значок приборки")]
    assert not pk_open, "picker must NOT open when Значок checkbox is off"

    # Tick Значок via real Checkbutton invoke -> icon auto-chosen, button becomes active with real bitmap
    app.icon_on_checks[0].invoke()
    root.update()
    assert app.icon_on_vars[(1, 0)].get() is True and app.page_icons[1][0] in CI.BITMAPS
    assert app.icon_chips[0].cget("cursor") == "hand2" and str(app.icon_chips[0].cget("image")) != ""
    win_pk2 = app._on_chip_click(0)
    assert win_pk2 is not None and win_pk2.winfo_exists(), "icon button must open picker when Значок ON"
    win_pk2.destroy()
    # Untick Значок again -> inactive immediately
    app.icon_on_checks[0].invoke()
    root.update()
    assert app.icon_on_vars[(1, 0)].get() is False and app.icon_chips[0].cget("cursor") == "arrow"

    # Checkbox dropdown popup selection rules still intact
    win_p = app.open_param_menu(0)
    root.update()
    cb_by_lbl = {w.cget("text"): w for w in _walk_widgets(win_p) if isinstance(w, ttk.Checkbutton)}
    cb_by_lbl["Температура ОЖ"].invoke(); root.update()
    assert app._selected_labels(1, 0) == ["Температура масла", "Температура ОЖ"]
    assert is_shown(app.lbl2_entries[0]) and is_shown(app.lbl2_labels[0])
    assert app.lbl2_labels[0].winfo_rootx() > app.lbl1_labels[0].winfo_rootx()
    cb_by_lbl["Скорость автомобиля"].invoke(); root.update()
    assert app._selected_labels(1, 0) == ["Температура масла", "Температура ОЖ"], "3rd param must be blocked"
    assert not win_p.tk.globalgetvar(cb_by_lbl["Скорость автомобиля"].cget("variable"))
    cb_by_lbl["Температура масла"].invoke(); root.update()
    assert app.lbl2_entries[0].winfo_manager() == "" and app.lbl2_labels[0].winfo_manager() == ""
    cb_by_lbl["Температура ОЖ"].invoke(); root.update()
    assert app._selected_labels(1, 0) == ["Температура ОЖ"] and win_p.tk.globalgetvar(cb_by_lbl["Температура ОЖ"].cget("variable"))
    app._close_param_menu()

    # 3) Текст checkbox semantics: ON -> custom Подп.k label (empty allowed, NO default label); OFF -> default label
    app.set_line_params(1, 0, ["Температура ОЖ"])
    app.lbl1_vars[(1, 0)].set("")
    app.icon_on_vars[(1, 0)].set(False)
    app.text_on_vars[(1, 0)].set(False)
    app.units_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    root.update()
    _, tk_def = app.get_config_and_tokens()
    assert tk_def[0] == "coolant" and app._value_text(tk_def[0]) == "ОЖ: 91 °C", (tk_def[0], app._value_text(tk_def[0]))
    assert str(app.lbl1_entries[0].cget("state")) == "disabled", "Подп.1 disabled when Текст OFF (default label used)"

    # Текст ON + Подп.1 empty -> NO default name substituted, bare value with units
    app.text_on_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    _, tk_cust_empty = app.get_config_and_tokens()
    assert app._value_text(tk_cust_empty[0]) == "91 °C", ("empty custom label must not insert ОЖ:", app._value_text(tk_cust_empty[0]))
    assert str(app.lbl1_entries[0].cget("state")) == "normal"

    # Текст ON + custom label -> custom label + value
    app.lbl1_vars[(1, 0)].set("Т: ")
    app.refresh_preview()
    _, tk_cust = app.get_config_and_tokens()
    assert app._value_text(tk_cust[0]) == "Т: 91 °C", app._value_text(tk_cust[0])

    # Значок ON + Текст OFF -> icon + DEFAULT label (ОЖ: 91 °C), Значок ON + Текст ON + empty Подп.1 -> ic: icon+bare value
    app.lbl1_vars[(1, 0)].set("")
    app.text_on_vars[(1, 0)].set(False)
    app.icon_on_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    _, tk_ic_def = app.get_config_and_tokens()
    assert tk_ic_def[0].startswith("i:"), tk_ic_def[0]
    body_ic_def = _unhex_u8(_split_hex_pair(tk_ic_def[0], "i:")[1])
    assert app._value_text(body_ic_def) == "ОЖ: 91 °C", app._value_text(body_ic_def)

    # 4) Единицы измерения checkbox ON by default, OFF strips units in all modes
    assert app.units_checks[0].cget("text") == "Единицы измерения"
    assert app.units_vars[(1, 0)].get() is True  # still True from earlier default unless changed
    app.units_vars[(1, 0)].set(False)
    # icon ON + Текст OFF -> ОЖ: 91 without °C
    app.text_on_vars[(1, 0)].set(False)
    app.on_line_opt_change()
    _, tk_u_off_def = app.get_config_and_tokens()
    body_u_def = _unhex_u8(_split_hex_pair(tk_u_off_def[0], "i:")[1])
    assert app._value_text(body_u_def) == "ОЖ: 91", app._value_text(body_u_def)
    # Текст ON + empty Подп.1 + no units + Значок OFF -> just 91
    app.icon_on_vars[(1, 0)].set(False)
    app.text_on_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    _, tk_u_off_bare = app.get_config_and_tokens()
    assert app._value_text(tk_u_off_bare[0]) == "91", app._value_text(tk_u_off_bare[0])
    # Units toggle persists across parameter change; check volt & cons2 unitless formatting
    app.set_line_params(1, 0, ["Напряжение бортсети"])
    assert app.units_vars[(1, 0)].get() is False, "units checkbox choice must persist on param change"
    app.text_on_vars[(1, 0)].set(False); app.icon_on_vars[(1, 0)].set(False); app.on_line_opt_change()
    assert app._value_text(app.get_config_and_tokens()[1][0]) == "АКБ: 14.2"
    app.text_on_vars[(1, 0)].set(True); app.lbl1_vars[(1, 0)].set(""); app.on_line_opt_change()
    assert app._value_text(app.get_config_and_tokens()[1][0]) == "14.2"
    app.set_line_params(1, 0, ["Средний расход (долгосрочный)"])
    app.icon_on_vars[(1, 0)].set(False); app.text_on_vars[(1, 0)].set(False); app.on_line_opt_change()
    assert app._value_text(app.get_config_and_tokens()[1][0]) == "Ср: 7.4"
    app.units_vars[(1, 0)].set(True)

    # Preview canvas: icon ON + Текст OFF draws icon bitmap and clean text without PUA in text items
    app.set_line_params(1, 0, ["Температура ОЖ"])
    app.icon_on_vars[(1, 0)].set(True)
    app.text_on_vars[(1, 0)].set(False)
    app.units_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    root.update()
    _s_texts = [app.canvas.itemcget(it, "text") for it in app.canvas.find_withtag("smooth_line")]
    assert all(chr(0xF7F1) not in st and chr(0xF7E9) not in st and chr(0xF7EA) not in st for st in _s_texts), _s_texts
    assert len(app.canvas.find_withtag("smooth_icon")) >= 1

    # 5) MaxiDOT width budget & overflow indicator + no overlap of warn label and units checkbox
    app.set_line_params(1, 0, ["Напряжение бортсети"])
    app.text_on_vars[(1, 0)].set(False)
    app.icon_on_vars[(1, 0)].set(False)
    app.on_line_opt_change()
    root.update()
    assert app._preview_overflow_flags[0] is False and app.line_warn_vars[0].get() == ""
    n_markers_short = len(app.canvas.find_withtag("overflow_marker"))

    # Field-proven native truncation exactness (photo 1: 17-char -> "A 38 °C | М 54.."; photo 2 -> "Bury Me A G (f..")
    assert maxidot_display_text("A 38 °C | М 54 °C") == "A 38 °C | М 54.."
    assert maxidot_display_text("Bury Me A G (feat. Thug Life)") == "Bury Me A G (f.."
    assert maxidot_display_text("Ср: 14.5 л/100") == "Ср: 14.5 л/100"
    assert len(maxidot_display_text("A 38 °C | М 54 °C")) == 16

    # Load exact user stick conf -> lines 1/2 tokens round-trip byte-identical and preview matches photo layout
    stick_conf = (
        "# ClusterPatcher config\n"
        "line1=m:t:4120|v:6f696c|t:207c20|t:d09c20|v:636f6f6c616e74\n"
        "line2=v:7370656564\n"
        "line3=stock\n"
        "labels=ru\nwire_layout=pq\n"
        "page2_line1=m:t:52504d3a20|v:72706d\n"
        "page2_line2=m:t:547572626f3a20|v:626f6f7374\n"
        "page2_line3=volt\n"
        "mp_enable=1\nmp_pages=3\nmp_key=44\nmp_mode=long\n"
        "page3_line1=stock\npage3_line2=title\npage3_line3=artist\n"
        "slog_reader=1\n"
    )
    app.load_conf_text_into_gui(stick_conf)
    app.edit_page_var.set(1); app.on_page_switch()
    root.update()
    t_st1 = app._line_token_for(1, 0)
    t_st2 = app._line_token_for(1, 1)
    assert t_st1 == "m:t:4120|v:6f696c|t:207c20|t:d09c20|v:636f6f6c616e74", ("stick line1 changed", t_st1)
    assert t_st2 == "v:7370656564", ("stick line2 changed", t_st2)
    s_l1_full = app._value_text(t_st1)
    s_l1_cut = app._preview_vis_texts[0]
    assert len(s_l1_full) > 16 and s_l1_cut == s_l1_full[:14] + ".." and len(s_l1_cut) == 16 and s_l1_cut.endswith(".."), (s_l1_full, s_l1_cut)
    assert app._preview_overflow_flags[0] is False and app.line_warn_vars[0].get() == "", "normal native 14+.. line must NOT raise обрежется warning"
    # Drawn line 1 text on canvas equals shortened string and is centered horizontally
    _l_items = sorted(app.canvas.find_withtag("smooth_line"), key=lambda it: app.canvas.coords(it)[1])
    assert app.canvas.itemcget(_l_items[0], "text") == s_l1_cut
    _b0 = app.canvas.bbox(_l_items[0])
    _bg_b0 = app.canvas.bbox("lcd_bg")
    _cx0 = (_bg_b0[0] + _bg_b0[2]) / 2.0
    _p0 = (_bg_b0[2] - _bg_b0[0]) / N_COLS
    assert abs((_b0[0] + _b0[2]) / 2.0 - _cx0) < _p0 * 2.5, ("photo line 1 not centered in preview", _b0, _cx0)

    # Pixel overflow warning still works when even 16-char (14+'..') string is physically wider than LCD band
    n_markers_short = len(app.canvas.find_withtag("overflow_marker"))
    app.set_line_params(1, 0, ["Температура масла"])
    app.lbl1_vars[(1, 0)].set("М" * 30)
    app.text_on_vars[(1, 0)].set(True); app.icon_on_vars[(1, 0)].set(False); app.units_vars[(1, 0)].set(True)
    app.on_line_opt_change()
    root.update()
    assert app._preview_overflow_flags[0] is True and app.line_warn_vars[0].get() == "обрежется", (app._preview_vis_texts, app._preview_overflow_flags)
    assert app.line_warn_labels[0].winfo_width() + 2 >= app.line_warn_labels[0].winfo_reqwidth()
    assert app.line_warn_labels[0].winfo_rootx() + app.line_warn_labels[0].winfo_width() <= app.units_checks[0].winfo_rootx() + 2
    assert app.units_checks[0].winfo_width() + 2 >= app.units_checks[0].winfo_reqwidth(), "units checkbox text clipped"
    assert len(app.canvas.find_withtag("overflow_marker")) > n_markers_short
    # Every mapped child of r_top (incl units checkbox & warn label & dropdown) stays inside row bounds
    row_r0 = app.line_rows[0].winfo_rootx() + app.line_rows[0].winfo_width()
    for ch in app.units_checks[0].master.winfo_children():
        if ch.winfo_ismapped():
            assert ch.winfo_rootx() + ch.winfo_width() <= row_r0 + 2, ("r_top widget overflows row width", ch.winfo_class())

    # Stress config over 3 pages x 3 lines of 2-param tokens stays well under Java MAX_FILE_BYTES (8192)
    app.set_line_params(1, 1, ["Температура масла", "Температура ОЖ"])
    app.set_line_params(1, 2, ["Запас хода", "Скорость автомобиля"])
    app.set_line_params(2, 0, ["Наддув турбины", "Напряжение бортсети"])
    app.set_line_params(2, 1, ["Пробег поездки", "Время поездки"])
    app.set_line_params(3, 0, ["Обороты двигателя", "Угол поворота руля"])
    app.text_on_vars[(1, 1)].set(True)
    app.lbl1_vars[(1, 1)].set("Масло двигателя: ")
    app.lbl2_vars[(1, 1)].set("Температура ОЖ: ")
    cfg_stress, _ = app.get_config_and_tokens()
    assert len(cfg_stress.encode("utf-8")) < 8000

    # Restore clean page 1 defaults
    app.set_line_params(1, 0, ["Температура масла"])
    app.lbl1_vars[(1, 0)].set("")
    app.lbl2_vars[(1, 0)].set("")
    app.units_vars[(1, 0)].set(True)
    app.on_icon_picked(0, "")
    app.on_change()
    root.update()

    # Layout non-overlap & non-clipping of new sub-row widgets and section 4 vs bottom bar
    for i in range(3):
        for lw in app.subopt_frames[i]:
            assert lw.winfo_ismapped() or (i > 0 and app.num_lines.get() == 1), "subopt frame should be mapped for active lines"
            for ch in lw.winfo_children():
                if isinstance(ch, ttk.Label) and ch.winfo_ismapped():
                    assert ch.winfo_width() + 2 >= ch.winfo_reqwidth(), ("label clipped in subrow", ch.cget("text"), ch.winfo_width(), ch.winfo_reqwidth())
        # subrow children must stay inside row horizontal bounds
        row_r = app.line_rows[i].winfo_rootx() + app.line_rows[i].winfo_width()
        for fr in app.subopt_frames[i]:
            for ch in fr.winfo_children():
                if ch.winfo_ismapped():
                    assert ch.winfo_rootx() + ch.winfo_width() <= row_r + 2, ("subrow widget overflows row width", ch.winfo_class(), ch.winfo_rootx() + ch.winfo_width(), row_r)
    # Section 4 must not be vertically clipped or pushed under bottom bar (bot_left = build_btn.master)
    bot_left = app.build_btn.master
    f4_bottom = app.f_extra.winfo_y() + app.f_extra.winfo_height()
    assert app.f_extra.winfo_height() >= app.f_extra.winfo_reqheight() - 1, ("section 4 vertically clipped", app.f_extra.winfo_height(), app.f_extra.winfo_reqheight())
    assert f4_bottom <= bot_left.winfo_y() - 2, ("section 4 overlaps bottom bar", f4_bottom, bot_left.winfo_y(), root.winfo_geometry())

    # --- J23 tests: RPM об/мин unit, new CAN params, smart radio checkbox, config load round-trip ---
    assert LABEL_TO_TOKEN.get("Нагрузка генератора (DFM)") == "dfm"
    assert LABEL_TO_TOKEN.get("Мощность двигателя (CAN)") == "power"
    assert LABEL_TO_TOKEN.get("Момент на валу (CAN)") == "torque"
    assert LABEL_TO_TOKEN.get("Поперечное ускорение G (CAN)") == "latg"
    assert LABEL_TO_TOKEN.get("Температура масла из CAN") == "oilcan"
    assert LABEL_TO_TOKEN.get("Обороты двигателя из CAN") == "rpmcan"
    assert "об/мин" in app._value_text("rpm")
    app.labels_lang_var.set(LABEL_LANGS[0][0])
    assert app._value_text("rpm") == "Обороты: 817 об/мин", app._value_text("rpm")
    assert app._value_text("w:" + _u8_hex("rpm")) == "Обороты: 817", app._value_text("w:" + _u8_hex("rpm"))
    assert app._value_text("u:" + _u8_hex("rpm")) == "817", app._value_text("u:" + _u8_hex("rpm"))
    assert app._value_text("w:" + _u8_hex("dfm")) == "Ген: 44"
    assert app._value_text("u:" + _u8_hex("power")) == "42.5"
    assert app._value_text("u:" + _u8_hex("torque")) == "128"
    assert app._value_text("u:" + _u8_hex("latg")) == "0.25"
    app.labels_lang_var.set(LABEL_LANGS[1][0])
    assert app._value_text("rpm") == "RPM: 817 rpm" and app._value_text("u:" + _u8_hex("rpm")) == "817"
    app.labels_lang_var.set(LABEL_LANGS[0][0])
    # Default icon-free default check on 'Текст' for custom labels with new tokens
    for nt in ("dfm", "power", "torque", "latg", "oilcan", "rpmcan"):
        assert CI.DEFAULT_ICON_BY_TOKEN.get(nt, "") == ""

    # Smart radio is ALWAYS-ON built-in default on radio: NO checkbox in GUI, NO smart_radio key in conf
    assert not hasattr(app, "chk_smart_radio") and not hasattr(app, "smart_radio_var"), "smart radio checkbox must be removed"
    assert app.rb_three.cget("text") == "Три строки"
    _cfg_sm_def, _ = app.get_config_and_tokens()
    assert "smart_radio" not in _cfg_sm_def, _cfg_sm_def

    # Load-config chip non-clipped & single-Button invariant still true
    assert app.load_cfg_chip.cget("text") == "Загрузить конфиг..."
    root.update()
    assert app.load_cfg_chip.winfo_width() + 2 >= app.load_cfg_chip.winfo_reqwidth()
    rll_box = app.load_cfg_chip.master
    assert app.load_cfg_chip.winfo_rootx() + app.load_cfg_chip.winfo_width() <= rll_box.winfo_rootx() + rll_box.winfo_width() + 2

    # Rich varied configuration in main app, then load into BRAND-NEW App via .conf AND via .zip
    app.mp_enable_var.set(True)
    app.mp_pages_var.set(3)
    app.num_lines.set(3)
    app.on_mp_pages_change()
    app.target_var.set(TARGET_MODES[0][1])  # pq_zr -> wire_layout=pq
    app.labels_lang_var.set(LABEL_LANGS[0][0])
    app.auto_clear_var.set(False)
    app.dbg_log_var.set(False)
    app.key_choice_var.set(WHEEL_KEYS[3][0])  # arrow down key 39

    app.set_line_params(1, 0, ["Температура масла", "Температура ОЖ"])
    app.icon_on_vars[(1, 0)].set(True); app.page_icons[1][0] = "F7E9"
    app.text_on_vars[(1, 0)].set(True)
    app.units_vars[(1, 0)].set(False)
    app.lbl1_vars[(1, 0)].set("М:"); app.lbl2_vars[(1, 0)].set("ОЖ:")
    app.sep_vars[(1, 0)].set("/")

    app.set_line_params(1, 1, ["Обороты двигателя"])
    app.icon_on_vars[(1, 1)].set(False); app.text_on_vars[(1, 1)].set(False); app.units_vars[(1, 1)].set(True)

    app.set_line_params(1, 2, ["Нагрузка генератора (DFM)"])
    app.icon_on_vars[(1, 2)].set(True); app.page_icons[1][2] = "F7EA"
    app.text_on_vars[(1, 2)].set(True); app.units_vars[(1, 2)].set(True)
    app.lbl1_vars[(1, 2)].set("Г:")

    app.set_line_params(2, 0, ["Исполнитель+трек"])
    app.icon_on_vars[(2, 0)].set(False); app.text_on_vars[(2, 0)].set(False)

    app.set_line_params(2, 1, ["Момент на валу (CAN)", "Мощность двигателя (CAN)"])
    app.icon_on_vars[(2, 1)].set(True); app.page_icons[2][1] = "F7F1"
    app.text_on_vars[(2, 1)].set(False); app.units_vars[(2, 1)].set(False)
    app.sep_vars[(2, 1)].set(" / ")

    app.set_line_params(2, 2, ["Поперечное ускорение G (CAN)"])
    app.icon_on_vars[(2, 2)].set(False); app.text_on_vars[(2, 2)].set(True); app.units_vars[(2, 2)].set(True)
    app.lbl1_vars[(2, 2)].set("")

    app.set_line_params(3, 0, [CUSTOM_LABEL])
    app.custom_text_vars[(3, 0)].set("Altea 2012")
    app.icon_on_vars[(3, 0)].set(False); app.text_on_vars[(3, 0)].set(False)

    app.set_line_params(3, 1, ["Температура масла из CAN"])
    app.icon_on_vars[(3, 1)].set(False); app.text_on_vars[(3, 1)].set(True); app.units_vars[(3, 1)].set(True)
    app.lbl1_vars[(3, 1)].set("МаслCAN: ")

    app.set_line_params(3, 2, ["Обороты двигателя из CAN"])
    app.icon_on_vars[(3, 2)].set(False); app.text_on_vars[(3, 2)].set(False); app.units_vars[(3, 2)].set(False)

    app.edit_page_var.set(1)
    app.on_page_switch()
    cfg_saved, toks_saved = app.get_config_and_tokens()
    assert "smart_radio" not in cfg_saved and "wire_layout=pq" in cfg_saved and "dtc_clear_auto=0" in cfg_saved
    assert "mp_key=39" in cfg_saved and "mp_pages=3" in cfg_saved

    conf_file = os.path.join(tmp, "saved_user.conf")
    open(conf_file, "wb").write(cfg_saved.encode("utf-8"))
    zip_file = os.path.join(tmp, "saved_patch.zip")
    write_bundle_zip(zip_file, cfg_saved)

    # Load .conf into fresh App via on_load_config_click (mock dialog & messageboxes)
    r2 = tk.Tk()
    r2.geometry("1200x860+30+30")
    app2 = App(r2)
    r2.update()
    saved_ask = filedialog.askopenfilename
    saved_info = messagebox.showinfo
    saved_err = messagebox.showerror
    infos2, errs2 = [], []
    try:
        filedialog.askopenfilename = lambda **kw: conf_file
        messagebox.showinfo = lambda t, m, **kw: infos2.append(m)
        messagebox.showerror = lambda t, m, **kw: errs2.append(m)
        res_load = app2.on_load_config_click()
    finally:
        filedialog.askopenfilename = saved_ask
        messagebox.showinfo = saved_info
        messagebox.showerror = saved_err
    r2.update()
    assert res_load is True and not errs2 and len(infos2) == 1, (res_load, errs2)
    cfg_l2, toks_l2 = app2.get_config_and_tokens()
    kv_s = dict(ln.split("=", 1) for ln in cfg_saved.splitlines() if "=" in ln)
    kv_l = dict(ln.split("=", 1) for ln in cfg_l2.splitlines() if "=" in ln)
    for lk in ("line1", "line2", "line3", "page2_line1", "page2_line2", "page2_line3",
               "page3_line1", "page3_line2", "page3_line3", "mp_key", "mp_pages", "mp_enable",
               "labels", "wire_layout", "dtc_clear_auto"):
        assert kv_l.get(lk) == kv_s.get(lk), ("round-trip line key mismatch", lk, kv_s.get(lk), kv_l.get(lk))
    # Check per-line UI option states restored exactly
    assert app2.lbl1_vars[(1, 0)].get() == "М:" and app2.lbl2_vars[(1, 0)].get() == "ОЖ:"
    assert app2.units_vars[(1, 0)].get() is False and app2.units_vars[(1, 1)].get() is True
    assert app2.text_on_vars[(2, 1)].get() is False and app2.units_vars[(2, 1)].get() is False
    assert app2.page_icons[2][1] == "F7F1" and app2.icon_on_vars[(2, 1)].get() is True
    assert app2.custom_text_vars[(3, 0)].get() == "Altea 2012"
    assert app2.key_choice_var.get() == WHEEL_KEYS[3][0] and app2.target_var.get() == TARGET_MODES[0][1]
    assert app2.auto_clear_var.get() is False

    # Load .zip into another fresh App -> identical lines too
    r3 = tk.Tk()
    r3.geometry("1200x860+40+40")
    app3 = App(r3)
    r3.update()
    try:
        filedialog.askopenfilename = lambda **kw: zip_file
        messagebox.showinfo = lambda t, m, **kw: None
        messagebox.showerror = lambda t, m, **kw: errs2.append(m)
        res_zip = app3.on_load_config_click()
    finally:
        filedialog.askopenfilename = saved_ask
        messagebox.showinfo = saved_info
        messagebox.showerror = saved_err
    assert res_zip is True and not errs2, (res_zip, errs2)
    cfg_l3, _ = app3.get_config_and_tokens()
    for lk in ("line1", "line2", "line3", "page2_line1", "page2_line2", "page2_line3", "page3_line1", "page3_line2", "page3_line3"):
        lkey = [ln for ln in cfg_l3.splitlines() if ln.startswith(lk + "=")][0].split("=", 1)[1]
        assert lkey == kv_s[lk], ("zip round-trip mismatch", lk, lkey, kv_s[lk])

    # Transactional failure: garbage conf must NOT change app2 settings
    bad_file = os.path.join(tmp, "bad.conf")
    open(bad_file, "wb").write(b"hello\nfoo=bar\n")
    before_bad = app2.get_config_and_tokens()[0]
    try:
        filedialog.askopenfilename = lambda **kw: bad_file
        messagebox.showerror = lambda t, m, **kw: errs2.append(m)
        messagebox.showinfo = lambda t, m, **kw: None
        res_bad = app2.on_load_config_click()
    finally:
        filedialog.askopenfilename = saved_ask
        messagebox.showinfo = saved_info
        messagebox.showerror = saved_err
    after_bad = app2.get_config_and_tokens()[0]
    assert res_bad is False and before_bad == after_bad and errs2, "bad config must not mutate GUI"

    # Unknown token from hand-made conf survives losslessly + pq target without wire_layout
    unk_file = os.path.join(tmp, "unk.conf")
    open(unk_file, "wb").write(b"line1=my_custom_can_tok\nline2=empty\nline3=empty\nlabels=latin\nmp_enable=0\n")
    app2.load_conf_text_into_gui(open(unk_file, "r", encoding="utf-8").read())
    assert app2.current_target_code() == "pq" and app2.num_lines.get() == 1
    assert app2._line_token_for(1, 0) == "my_custom_can_tok", app2._line_token_for(1, 0)

    # pq target round-trip (no wire_layout in conf) + smart_radio OFF round-trip
    app3.target_var.set(TARGET_MODES[1][1])  # plain pq
    app3.num_lines.set(1)
    app3.on_change()
    cfg_pq, _ = app3.get_config_and_tokens()
    assert "wire_layout" not in cfg_pq and "smart_radio" not in cfg_pq
    app2.load_conf_text_into_gui(cfg_pq)
    cfg_pq_back, _ = app2.get_config_and_tokens()
    assert "wire_layout" not in cfg_pq_back and "smart_radio" not in cfg_pq_back and app2.num_lines.get() == 1 and app2.current_target_code() == "pq"

    r2.destroy()
    r3.destroy()
    root.update()

    # Restore main app clean-ish state so later fresh-root checks unaffected
    app.auto_clear_var.set(True)
    app.labels_lang_var.set(LABEL_LANGS[0][0])

    root.destroy()
    shutil.rmtree(tmp, ignore_errors=True)
    # First-open preview size check in a brand-new fresh root: after one root.update() mockup must be large and centered
    r_fresh = tk.Tk()
    r_fresh.geometry("1200x860+10+10")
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
