"""Файл данных каталога: сборка, подпись, чтение.

Раскладка: «SCD1» · текст, сжатый gzip · подпись ECDSA P-256 / SHA-256 (DER) · длина подписи, 1 байт. Подписано всё до подписи.

Текст — строки. Первая: {"format":1,"serial":<секунды сборки>}. Дальше по строке на часть: имя, пробел, JSON.

    franchises   [[номер, день, номер, день, …], …]   номер TMDB, у сериала — со знаком минус; день выхода от 1970-01-01, -1 — неизвестен
    titles       {"genres": [жанры TMDB], "movies": [tconst, номер TMDB, маска жанров, год, …], "series": […]}
    lists        {"имя списка": [номера TMDB]}
    collections  [{"id", "from", "until", "place", "title", "items": [номера], "replacesSeasonal"}]

Части, которой нет, приложение берёт из своей сборки.
"""
import gzip
import json
import subprocess
import tempfile

MAGIC = b"SCD1"
FORMAT = 1
NAMES = ("franchises", "titles", "lists", "collections")
MAX_BYTES = 1024 * 1024
MAX_TEXT_BYTES = 8 * 1024 * 1024


class BadFile(Exception):
    pass


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def seal(parts, serial, private_key):
    lines = [compact({"format": FORMAT, "serial": serial})]
    lines += [f"{name} {compact(parts[name])}" for name in NAMES if parts.get(name) is not None]
    text = "\n".join(lines).encode()
    # mtime=0: одно содержимое — одни и те же байты.
    body = MAGIC + gzip.compress(text, 9, mtime=0)
    sign = subprocess.run(["openssl", "dgst", "-sha256", "-sign", private_key], input=body, stdout=subprocess.PIPE, check=True).stdout
    sealed = body + sign + bytes([len(sign)])
    if len(sealed) > MAX_BYTES or len(text) > MAX_TEXT_BYTES:
        raise BadFile(f"файл {len(sealed)} Б, развёрнутый {len(text)} Б — больше, чем возьмёт приложение")
    return sealed


def open_file(sealed, public_key):
    """(номер, части). Чужой, испорченный, незнакомый — BadFile."""
    if len(sealed) < len(MAGIC) + 2 or len(sealed) > MAX_BYTES or sealed[:4] != MAGIC:
        raise BadFile("не файл каталога")
    signed = len(sealed) - 1 - sealed[-1]
    if signed <= len(MAGIC):
        raise BadFile("файл обрезан")
    with tempfile.NamedTemporaryFile() as sign:
        sign.write(sealed[signed:-1])
        sign.flush()
        check = subprocess.run(["openssl", "dgst", "-sha256", "-verify", public_key, "-signature", sign.name],
                               input=sealed[:signed], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if check.returncode:
        raise BadFile("подпись не сходится")
    lines = gzip.decompress(sealed[len(MAGIC):signed]).decode().split("\n")
    head = json.loads(lines[0])
    if head.get("format") != FORMAT:
        raise BadFile(f"незнакомый формат: {head.get('format')}")
    parts = {}
    for line in lines[1:]:
        name, _, body = line.partition(" ")
        parts[name] = json.loads(body)
    return head["serial"], parts
