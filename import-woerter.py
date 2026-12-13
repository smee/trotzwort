
#!/usr/bin/env python3
"""Importiert zielwoerter.txt und eingaben.txt in trotzwort.html.

zielwoerter.txt: mögliche Zielwörter, ein Wort pro Zeile.
eingaben.txt:    alle erlaubten Eingaben, ein Wort pro Zeile.
                 Ein führendes "+" befördert das Wort zusätzlich zum Zielwort.

Beide Listen werden vor der Prüfung getrimmt, kleingeschrieben und
transliteriert (ä→ae, ö→oe, ü→ue, ß→ss). Übernommen wird nur, was danach
exakt fünf Buchstaben a-z enthält. Leere Zeilen und "#"-Kommentare werden
ignoriert.
"""
import argparse
import base64
import re
import sys
from pathlib import Path

ALPHABET = "abcdefghijklmnopqrstuvwxyzäöüß"
WORD_RE = re.compile(r"^[a-z]{5}$")


def decode_words(b64: str) -> list[str]:
    data = base64.b64decode(b64)
    bit = 0

    def read(n: int) -> int:
        nonlocal bit
        value = 0
        for _ in range(n):
            value = (value << 1) | ((data[bit >> 3] >> (7 - (bit & 7))) & 1)
            bit += 1
        return value

    count = read(16)
    words = []
    previous = ""
    for _ in range(count):
        prefix = read(3)
        word = previous[:prefix]
        for _ in range(prefix, 5):
            word += ALPHABET[read(5)]
        words.append(word)
        previous = word
    return words


def encode_words(words: list[str]) -> str:
    words = sorted(set(words))
    bits = []

    def put(value: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(len(words), 16)
    previous = ""
    for word in words:
        prefix = 0
        while prefix < 5 and prefix < len(previous) and previous[prefix] == word[prefix]:
            prefix += 1
        put(prefix, 3)
        for char in word[prefix:]:
            put(ALPHABET.index(char), 5)
        previous = word

    out = bytearray()
    for i in range(0, len(bits), 8):
        chunk = bits[i:i + 8]
        byte = 0
        for value in chunk:
            byte = (byte << 1) | value
        out.append(byte << (8 - len(chunk)))
    return base64.b64encode(bytes(out)).decode("ascii")


def normalize(line: str) -> str | None:
    word = line.strip().lower()
    word = word.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return word if WORD_RE.fullmatch(word) else None


def read_list(path: Path, allow_plus: bool):
    words = set()
    promoted = set()
    rejected = []
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        marked = False
        if line.startswith("+"):
            marked = True
            line = line[1:].strip()
            if not line or line.startswith("#"):
                continue
        word = normalize(line)
        if word is None:
            rejected.append((path.name, number, raw))
            continue
        words.add(word)
        if allow_plus and marked:
            promoted.add(word)
    return words, promoted, rejected


def main() -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, default=here / "trotzwort.html")
    parser.add_argument("--ziel", type=Path, default=here / "zielwoerter.txt")
    parser.add_argument("--eingaben", type=Path, default=here / "eingaben.txt")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    target_words, _, target_rejected = read_list(args.ziel, allow_plus=False)
    input_words, promoted, input_rejected = read_list(args.eingaben, allow_plus=True)

    targets = target_words | promoted
    allowed = input_words | targets

    if not targets:
        print("FEHLER: Keine gültigen Zielwörter gefunden; nichts importiert.", file=sys.stderr)
        return 1
    if not allowed:
        print("FEHLER: Keine gültigen Eingabewörter gefunden; nichts importiert.", file=sys.stderr)
        return 1

    html = args.html.read_text(encoding="utf-8")
    all_match = re.search(r'const ALL_WORDS_B64 = "([^"]*)";', html)
    cand_match = re.search(r'const CANDIDATE_WORDS_B64 = "([^"]*)";', html)
    if not all_match or not cand_match:
        print("FEHLER: Wortlisten-Konstanten nicht gefunden.", file=sys.stderr)
        return 1

    old_all = set(decode_words(all_match.group(1)))
    old_targets = set(decode_words(cand_match.group(1)))

    all_b64 = encode_words(allowed)
    target_b64 = encode_words(targets)
    html = html[:all_match.start(1)] + all_b64 + html[all_match.end(1):]
    cand_match = re.search(r'const CANDIDATE_WORDS_B64 = "([^"]*)";', html)
    html = html[:cand_match.start(1)] + target_b64 + html[cand_match.end(1):]

    print(f"Zielwörter: {len(targets)} (vorher {len(old_targets)})")
    print(f"Eingabewörter: {len(input_words)} (davon {len(promoted)} mit '+')")
    print(f"Erlaubte Eingaben gesamt: {len(allowed)} (vorher {len(old_all)})")
    if promoted - target_words:
        print(f"Durch '+' zusätzlich als Zielwort: {len(promoted - target_words)}")
    missing_inputs = targets - input_words
    if missing_inputs:
        print(f"Zielwörter, die nicht in eingaben.txt standen: {len(missing_inputs)} (automatisch ergänzt)")
    rejected = target_rejected + input_rejected
    if rejected:
        print(f"Übersprungen: {len(rejected)} Zeile(n) ohne exakt 5 Buchstaben a-z")
        for name, number, line in rejected[:10]:
            print(f"  {name}, Zeile {number}: {line[:80]!r}")
        if len(rejected) > 10:
            print("  ...")

    if args.dry_run:
        print("Dry-Run: Datei nicht geschrieben.")
        return 0

    args.html.write_text(html, encoding="utf-8")
    print(f"Geschrieben: {args.html} ({len(html.encode('utf-8'))} Bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
