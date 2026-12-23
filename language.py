import re
from discovery import ROOT

ENGLISH = dict(line.split("|", 1) for line in (ROOT / "english.txt").read_text(
    encoding="utf-8").splitlines() if "|" in line)
PATTERN = re.compile("|".join(re.escape(k) for k in sorted(ENGLISH, key=len, reverse=True)))


def translate(text):
    return PATTERN.sub(lambda m: ENGLISH[m[0]], text)
