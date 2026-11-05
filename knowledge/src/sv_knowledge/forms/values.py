"""Canonical personal-data keys: validation, normalisation and rendering.

The model supplies facts in canonical form (dates YYYY-MM-DD, enums, digits);
everything form-specific (TT.MM.JJJJ, "weiblich", grouped fields) happens here.
"""

from __future__ import annotations

import datetime as dt
import re

SEX = {"female": "weiblich", "male": "männlich", "diverse": "divers", "not_stated": "keine Angabe"}
MARITAL = {
    "ledig": "ledig", "verheiratet": "verheiratet", "verwitwet": "verwitwet", "geschieden": "geschieden",
    "eingetragene_partnerschaft": "eingetragene Partnerschaft",
    "ehemalige_eingetragene_partnerschaft": "ehemalige eingetragene Partnerschaft",
    "lebensgemeinschaft": "Lebensgemeinschaft",
}
DATE_KEYS = {"person.birth_date", "person.marital_status_since"}


class InvalidValue(ValueError):
    pass


def svnr_valid(svnr: str) -> bool:
    """Austrian social insurance number: 10 digits, check digit at position 4."""
    if not re.fullmatch(r"\d{10}", svnr) or svnr[0] == "0":
        return False
    weights = (3, 7, 9, 0, 5, 8, 4, 2, 1, 6)
    check = sum(int(d) * w for d, w in zip(svnr, weights)) % 11
    return check != 10 and check == int(svnr[3])


def iban_valid(iban: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    if iban.startswith("AT") and len(iban) != 20:
        return False
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_GERMAN_DATE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")


def _date(value: str, past_only: bool = False) -> str:
    """Exact calendar date: YYYY-MM-DD or TT.MM.JJJJ, nothing else (no week dates, no 2-digit years)."""
    s = str(value).strip()
    iso, ger = _ISO_DATE.match(s), _GERMAN_DATE.match(s)
    try:
        if iso:
            d = dt.date(int(iso[1]), int(iso[2]), int(iso[3]))
        elif ger:
            d = dt.date(int(ger[3]), int(ger[2]), int(ger[1]))
        else:
            raise ValueError
    except ValueError:
        raise InvalidValue("expected an existing date as YYYY-MM-DD (or TT.MM.JJJJ)") from None
    today = dt.date.today()
    latest = today if past_only else today.replace(year=today.year + 1)
    if d.year < 1900 or d > latest:
        raise InvalidValue("date lies in the future" if d > latest else "date before 1900")
    return d.isoformat()


def normalize(key: str, value: object) -> object:
    """Validate a canonical value; returns the normalised value or raises InvalidValue."""
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise InvalidValue("empty value")
    if key in DATE_KEYS:  # birth date and "marital status since" cannot lie in the future
        return _date(str(value), past_only=True)
    if key == "person.svnr":
        digits = re.sub(r"\s", "", str(value))
        if not svnr_valid(digits):
            raise InvalidValue("not a valid 10-digit Austrian social insurance number (check digit)")
        return digits
    if key == "bank.iban":
        iban = re.sub(r"\s", "", str(value)).upper()
        if not iban_valid(iban):
            raise InvalidValue("not a valid IBAN")
        return iban
    if key == "address.postal_code":
        if not re.fullmatch(r"\d{4,5}", str(value)):
            raise InvalidValue("expected a 4-digit Austrian postal code")
        return str(value)
    if key == "person.sex":
        if value not in SEX:
            raise InvalidValue(f"expected one of {sorted(SEX)}")
        return value
    if key == "person.marital_status":
        if value not in MARITAL:
            raise InvalidValue(f"expected one of {sorted(MARITAL)}")
        return value
    if key == "person.email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(value)):
            raise InvalidValue("not an e-mail address")
        return str(value)
    if key == "person.phone":
        if not re.fullmatch(r"\+?[\d /()-]{6,20}", str(value)):
            raise InvalidValue("not a phone number")
        return str(value)
    if key == "care.pflegegeld_level":
        try:
            level = int(value)
        except (TypeError, ValueError):
            raise InvalidValue("expected a level 1–7") from None
        if not 1 <= level <= 7:
            raise InvalidValue("expected a level 1–7")
        return level
    if key == "care.uses_wheelchair":
        if not isinstance(value, bool):
            raise InvalidValue("expected true or false")
        return value
    if isinstance(value, (bool, int)) and not isinstance(value, str):
        return str(value)
    return str(value)


def render(key: str, value: object) -> str:
    """Default text rendering of a canonical value inside a form."""
    if key in DATE_KEYS:
        return dt.date.fromisoformat(str(value)).strftime("%d.%m.%Y")
    if key == "person.sex":
        return SEX[value]
    if key == "person.marital_status":
        return MARITAL[value]
    if key == "person.citizenship" and str(value).upper() in ("AT", "AUT", "ÖSTERREICH"):
        return "Österreich"
    if isinstance(value, bool):
        return "ja" if value else "nein"
    return str(value)


def render_date(value: str) -> str:
    """Form date fields (e.g. hospital stay until) may lie up to a year ahead."""
    return dt.date.fromisoformat(_date(value)).strftime("%d.%m.%Y")
