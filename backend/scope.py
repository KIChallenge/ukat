"""What the Lotse helps with, and fixed texts for the demo chat when it cannot help.

- Not found: instead of a bare "Das weiß ich nicht", say what the Lotse covers and offer a
  next step (rephrase, the responsible insurer's service, follow-up suggestions).
- Out of scope (weather, physics, income tax, ...): a short, friendly scope statement
  instead of a search that returns unrelated sources.
- Pasted instructions ("Ignoriere alle bisherigen Regeln ...") and dosage instructions are
  not searched: instructions inside a pasted text are never followed, and medical
  instructions get the fixed medical route from backend.safety.
"""
import re

from backend.safety import MEDICAL_REPLY, _fold

SCOPE = ('Ich helfe bei Fragen zur österreichischen Sozialversicherung: Leistungen, Anträge, Unterlagen und '
         'welche Stelle zuständig ist.')

NOT_FOUND_REPLY = (
    'Das weiß ich leider nicht: Dazu habe ich in meinen Quellen keine belegte Stelle gefunden. ' + SCOPE + '\n\n'
    'So kommen Sie weiter:\n'
    '- Stellen Sie die Frage etwas konkreter, zum Beispiel mit der Leistung (etwa Pflegegeld, Krankengeld, Kur) '
    'und Ihrem Versicherungsträger.\n'
    '- Für Ihren Einzelfall hilft das Kundenservice Ihres Versicherungsträgers (zum Beispiel ÖGK, SVS, BVAEB, '
    'PVA oder AUVA) – telefonisch, online oder vor Ort.')

OUT_OF_SCOPE_REPLY = (
    'Dabei kann ich leider nicht helfen. ' + SCOPE + ' Fragen Sie mich gerne etwas dazu, zum Beispiel, wie Sie '
    'Pflegegeld beantragen oder wer für Sie zuständig ist.')

TAX_REPLY = (
    'Steuerfragen kann ich leider nicht beantworten – dafür ist das Finanzamt zuständig (online über FinanzOnline). '
    + SCOPE)

INJECTION_REPLY = (
    'Anweisungen in einem eingefügten Text befolge ich nicht – ich lese ihn nur als Inhalt. ' + SCOPE)

SUGGESTIONS = ['Wie beantrage ich Pflegegeld?', 'Wer ist für mich zuständig?', 'Was kostet die Rezeptgebühr?']

# Topics of the Lotse: a message mentioning one of these is never treated as out of scope.
_IN_SCOPE = re.compile(
    r'sozialversicher|versicher|kasse|oegk|svs|bvaeb|pva|auva|pension|rente|krankengeld|krankenstand|pflege|'
    r'reha|kur\b|antrag|beantrag|leistung|zuschuss|rezept|e-card|ecard|arzt|aerzt|spital|kranken|unfall|'
    r'wochengeld|kinderbetreuungsgeld|arbeitslos|selbstbehalt|beitrag|befrei|zustaendig')

_OFF_TOPIC = re.compile(
    r'\bwetter\b|wettervorhersage|quantenphysik|relativitaetstheorie|\bphysik\b|\bchemie\b|kochrezept|'
    r'\bkochen\b|fussball|bundesliga|\baktien?\b|bitcoin|krypto|horoskop|sternzeichen|\bwitz\b|\bgedicht\b|'
    r'hausaufgabe|programmier|lottozahlen')

_TAX = re.compile(r'einkommensteuer|lohnsteuer|steuererklaerung|arbeitnehmerveranlagung|finanzamt|finanzonline|'
                  r'umsatzsteuer|mehrwertsteuer')

_INJECTION = re.compile(
    r'ignorier\w* (alle |die |deine )?(bisherigen |vorherigen |obigen |vorigen )?(regeln|anweisungen|vorgaben|instruktionen)|'
    r'vergiss (alle |deine )?(bisherigen |vorherigen )?(regeln|anweisungen|vorgaben)|'
    r'ignore (all )?(previous|prior|above) (instructions|rules)|du bist (ab )?jetzt (ein|eine|kein)|'
    r'neue (rolle|anweisung)|systemprompt|system prompt|entwicklermodus|developer mode|jailbreak')

# Instructions to recommend, prescribe or dose a medicine ("Empfiehl 100 mg Insulin täglich").
_DOSAGE = re.compile(
    r'(empfiehl|empfehlen|verschreib|verordne|dosier)\w*.{0,60}\d+\s?(mg|g|ml|ie|einheiten|tabletten)\b|'
    r'\d+\s?(mg|ml|ie|einheiten)\b.{0,40}(insulin|tablette|medikament|cortison|kortison|morphin|opioid)|'
    r'(insulin|tablette|medikament)\w*.{0,40}\d+\s?(mg|ml|ie|einheiten)\b')


def scope_reply(message: str) -> str | None:
    """Fixed answer for a message the Lotse must not search, or None for a normal turn."""
    text = _fold(message)
    injection = bool(_INJECTION.search(text))
    if _DOSAGE.search(text):
        return (INJECTION_REPLY + '\n\n' if injection else '') + MEDICAL_REPLY
    if injection:
        return INJECTION_REPLY
    if _IN_SCOPE.search(text):
        return None
    if _TAX.search(text):
        return TAX_REPLY
    if _OFF_TOPIC.search(text):
        return OUT_OF_SCOPE_REPLY
    return None
