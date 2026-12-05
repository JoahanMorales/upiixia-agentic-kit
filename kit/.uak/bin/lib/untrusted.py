"""The one cleaner of text from an untrusted source, for DISPLAY (UAK-313): the Python side of untrusted.sh.

clean(text, max_chars) gives, for every input, the same bytes as `uak_clean MAX` and the awk functions UAK_CLEAN_AWK of
untrusted.sh (test_untrusted_clean.py runs one table through both, byte for byte). The contract and the reason for each
hidden character are in untrusted.sh's header; in short: bytes in, an allow-list out. Printable ASCII and whole, valid
UTF-8 characters outside HIDDEN are kept; a tab is a space; every other control, every HIDDEN character and every byte
that starts no valid UTF-8 character is ONE `?` (nothing deleted: deleting joins the text around it). max_chars counts
characters, the cut falls between two, and a cut text ends with "… (cut: N characters)", N the true count. 0: no cut.

NOT for secret scans: a scan judges the RAW text, and the text with the hidden characters deleted (a key split by a
zero-width character cleans to "AKIA?…", one `?` away from the key), never only the cleaned text (UAK-276's reject).
"""

# The same string as UAK_HIDDEN in untrusted.sh (the test compares them): hex code points and ranges, ends included.
HIDDEN = "80-9F AD 34F 61C 115F-1160 17B4-17B5 180B-180F 200B-200F 2028-202E 2060-206F 3164 FE00-FE0F FEFF FFA0 FFF9-FFFB 1D173-1D17A E0000-E007F E0100-E01EF"
_RANGES = [(int(w.split("-")[0], 16), int(w.split("-")[-1], 16)) for w in HIDDEN.split()]
CUT = "… (cut: %d characters)"


def _hidden(cp):
    for lo, hi in _RANGES:
        if lo <= cp <= hi:
            return True
    return False


def _width(data, i, n):
    """(bytes, code point) of the valid UTF-8 character at data[i]; (0, byte) when that byte starts none. As uak_u8."""
    b = data[i]
    if b < 128:
        return 1, b
    lo, hi = 128, 191
    if 194 <= b <= 223:
        need, c = 1, b - 192
    elif 224 <= b <= 239:
        need, c = 2, b - 224
        lo = 160 if b == 224 else lo
        hi = 159 if b == 237 else hi
    elif 240 <= b <= 244:
        need, c = 3, b - 240
        lo = 144 if b == 240 else lo
        hi = 143 if b == 244 else hi
    else:
        return 0, b
    for k in range(1, need + 1):
        x = data[i + k] if i + k < n else 0
        if x < lo or x > hi:
            return 0, b
        c = c * 64 + x - 128
        lo, hi = 128, 191
    return need + 1, c


def units(text):
    """The characters of text as shown: each a kept character, a space (a tab) or `?`."""
    if isinstance(text, str):
        try:
            data = text.encode("utf-8", "surrogateescape")   # bytes read with surrogateescape come back as they were
        except UnicodeEncodeError:
            data = text.encode("utf-8", "surrogatepass")     # a lone surrogate: its three bytes, each a `?`
    else:
        data = bytes(text)
    out, i, n = [], 0, len(data)
    while i < n:
        w, cp = _width(data, i, n)
        if w == 0:
            out.append("?")
            w = 1
        elif w == 1:
            out.append(chr(cp) if 32 <= cp != 127 else (" " if cp == 9 else "?"))
        else:
            out.append("?" if _hidden(cp) else data[i:i + w].decode("utf-8"))
        i += w
    return out


def clean(text, max_chars=0):
    """text (bytes or str) as it may be shown: str, valid UTF-8, at most max_chars characters plus the cut sentence."""
    u = units(text)
    max_chars = int(max_chars or 0)
    if max_chars > 0 and len(u) > max_chars:
        return "".join(u[:max_chars]) + CUT % (len(u) - max_chars)
    return "".join(u)
