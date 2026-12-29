"""Spells numbers out in Tamil, because the Tamil speech model only reads letters."""
import re

_UNITS = ["பூஜ்யம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது",
          "பத்து", "பதினொன்று", "பன்னிரண்டு", "பதிமூன்று", "பதினான்கு", "பதினைந்து", "பதினாறு",
          "பதினேழு", "பதினெட்டு", "பத்தொன்பது"]
_TENS = {2: ("இருபது", "இருபத்தி"), 3: ("முப்பது", "முப்பத்தி"), 4: ("நாற்பது", "நாற்பத்தி"),
         5: ("ஐம்பது", "ஐம்பத்தி"), 6: ("அறுபது", "அறுபத்தி"), 7: ("எழுபது", "எழுபத்தி"),
         8: ("எண்பது", "எண்பத்தி"), 9: ("தொண்ணூறு", "தொண்ணூற்றி")}
_HUNDREDS = {1: ("நூறு", "நூற்றி"), 2: ("இருநூறு", "இருநூற்றி"), 3: ("முந்நூறு", "முந்நூற்றி"),
             4: ("நானூறு", "நானூற்றி"), 5: ("ஐநூறு", "ஐநூற்றி"), 6: ("அறுநூறு", "அறுநூற்றி"),
             7: ("எழுநூறு", "எழுநூற்றி"), 8: ("எண்ணூறு", "எண்ணூற்றி"),
             9: ("தொள்ளாயிரம்", "தொள்ளாயிரத்தி")}


def number(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    for size, table in ((100, _HUNDREDS), (10, _TENS)):
        if size <= n < size * 10:
            q, r = divmod(n, size)
            return table[q][0] if not r else f"{table[q][1]} {number(r)}"
    for size, full, joined in ((10_000_000, "கோடி", "கோடியே"), (100_000, "லட்சம்", "லட்சத்தி"),
                               (1000, "ஆயிரம்", "ஆயிரத்தி")):
        if n >= size:
            q, r = divmod(n, size)
            head = "" if q == 1 and size == 1000 else ("ஒரு " if q == 1 else number(q) + " ")
            return head + (full if not r else f"{joined} {number(r)}")
    raise AssertionError


def spell_numbers(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"(\d+)\.(\d+)", lambda m: number(int(m[1])) + " புள்ளி " + " ".join(_UNITS[int(d)] for d in m[2]), text)
    text = re.sub(r"\d+", lambda m: number(int(m[0])), text)
    return text.replace("%", " சதவீதம்")
