from __future__ import annotations

import os
import re
import stat
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_BYTES = 1024 * 1024
MAX_CHARS = 1024 * 1024

# Physical keys in standard US QWERTY and Windows-style Russian ЙЦУКЕН.
# Each row represents the same physical keys, including Shift states.
EN_ROWS = (
    "`1234567890-=",
    "qwertyuiop[]\\",
    "asdfghjkl;'",
    "zxcvbnm,./",
    "~!@#$%^&*()_+",
    "QWERTYUIOP{}|",
    'ASDFGHJKL:"',
    "ZXCVBNM<>?",
)
RU_ROWS = (
    "ё1234567890-=",
    "йцукенгшщзхъ\\",
    "фывапролджэ",
    "ячсмитьбю.",
    'Ё!"№;%:?*()_+',
    "ЙЦУКЕНГШЩЗХЪ/",
    "ФЫВАПРОЛДЖЭ",
    "ЯЧСМИТЬБЮ,",
)

EN_KEYS = "".join(EN_ROWS)
RU_KEYS = "".join(RU_ROWS)
if any(len(source) != len(target) for source, target in zip(EN_ROWS, RU_ROWS)):
    raise RuntimeError("Layout rows do not match.")
if len(set(EN_KEYS)) != len(EN_KEYS) or len(set(RU_KEYS)) != len(RU_KEYS):
    raise RuntimeError("Layout states must be one-to-one.")

TRANSLATIONS = {
    "en-ru": str.maketrans(EN_KEYS, RU_KEYS),
    "ru-en": str.maketrans(RU_KEYS, EN_KEYS),
}

# Small built-in heuristic vocabulary; not a spellchecker or language model.
KNOWN_EN = set("hello hi hey world good morning evening night thank thanks you yes no please sorry how what where when why"
               " are is was am this that the a an and or to in on for from with it of my your i we they test text work"
               " computer keyboard file open save help today tomorrow love bye see not can will should need want".split())
KNOWN_RU = set("привет здравствуйте пока мир доброе утро вечер ночи спасибо пожалуйста да нет как что где когда почему"
               " это тот та так и или в на для от с из по к я мы вы ты они он она мой твой ваш текст тест работа компьютер"
               " клавиатура файл открыть сохранить помощь сегодня завтра люблю не могу надо будет хочу приветствую".split())

@dataclass
class Hint:
    direction: str | None
    message: str
    source_hits: int = 0
    converted_hits: int = 0

@dataclass
class Preview:
    original: str
    en_ru: str
    ru_en: str
    hint: Hint | None = None

    def as_dict(self):
        return asdict(self)


def check_length(text: str):
    if not isinstance(text, str):
        raise ValueError("Text must be a Unicode string.")
    if len(text) > MAX_CHARS:
        raise ValueError("Text exceeds the supported character limit (1 Mi characters).")


def convert(text: str, direction: str) -> str:
    check_length(text)
    if direction not in TRANSLATIONS:
        raise ValueError("Direction must be en-ru or ru-en.")
    return text.translate(TRANSLATIONS[direction])


def counts(text: str, language: str):
    pattern, vocabulary = (r"[A-Za-z]+", KNOWN_EN) if language == "en" else (r"[А-Яа-яЁё]+", KNOWN_RU)
    words = re.findall(pattern, text)
    return sum(word.casefold() in vocabulary for word in words), len(words)


def suggest(text: str, en_ru=None, ru_en=None) -> Hint:
    check_length(text)
    # Bound heuristic work separately; full conversion remains deterministic.
    sample = text[:8192]
    en_ru = convert(sample, "en-ru") if en_ru is None else en_ru[:8192]
    ru_en = convert(sample, "ru-en") if ru_en is None else ru_en[:8192]
    latin = len(re.findall(r"[A-Za-z]", sample))
    cyrillic = len(re.findall(r"[А-Яа-яЁё]", sample))
    total = latin + cyrillic
    if total < 3 or max(latin, cyrillic) / total < 0.8:
        return Hint(None, "Uncertain: too little single-script text for a useful hint.")
    if latin >= cyrillic:
        source_hits, source_words = counts(sample, "en")
        target_hits, target_words = counts(en_ru, "ru")
        direction = "en-ru"
    else:
        source_hits, source_words = counts(sample, "ru")
        target_hits, target_words = counts(ru_en, "en")
        direction = "ru-en"
    source_fraction = source_hits / max(1, source_words)
    target_fraction = target_hits / max(1, target_words)
    if target_hits > source_hits and target_fraction >= 0.4 and target_fraction >= source_fraction + 0.25:
        label = "EN → RU" if direction == "en-ru" else "RU → EN"
        return Hint(direction, f"Uncertain hint: {label} has more matches in a small built-in vocabulary. Review before copying.",
                    source_hits, target_hits)
    return Hint(None, "Uncertain: no clearly better direction from the limited local vocabulary.", source_hits, target_hits)


def preview(text: str, with_hint=False):
    first = convert(text, "en-ru")
    second = convert(text, "ru-en")
    return Preview(text, first, second, suggest(text, first, second) if with_hint else None)


def read_local(path: Path):
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("Network/UNC paths are not supported.")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Select an existing regular local text file, not a link.")
    if info.st_size > MAX_BYTES:
        raise ValueError("Text file exceeds the 1 MiB byte limit.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        with os.fdopen(fd, "rb") as stream:
            fd = None
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Not a regular text file.")
            raw = stream.read(MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("Text file changed while being read.")
    finally:
        if fd is not None:
            os.close(fd)
    if len(raw) > MAX_BYTES:
        raise ValueError("Text file exceeds the 1 MiB byte limit.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Input file is not valid UTF-8.") from None


def write_new(path: Path, text: str):
    check_length(text)
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("Network/UNC paths are not supported.")
    # Explicit, new UTF-8 file; no newline conversion or overwrite.
    encoded = text.encode("utf-8")
    with path.open("xb") as stream:
        stream.write(encoded)
