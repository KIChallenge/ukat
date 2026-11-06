"""Fixed safety and routing texts that never depend on retrieval or the model.

- Crisis (suicidal statements) and acute emergencies get an immediate answer with
  the Austrian numbers (Telefonseelsorge 142, Notruf 144, Gesundheitsberatung 1450).
- Poisoning gets 144 and the Vergiftungsinformationszentrale (01 406 43 43).
- Medical decisions (diagnosis, findings, risk, medication, dosage, therapy) are never
  decided by the Lotse. In the chat they are still searched: verified original quotes
  (e.g. product or catalogue information) are shown without a model paraphrase, with
  the way to the doctor (Hausarzt, Ärztenotdienst 141, 1450, 144). Without sources the
  fixed route text answers instead of "weiß ich nicht". Assessing a value or a risk ("Ist mein CRP von 80
  schlimm?") or changing a medication amount ("Muss ich mehr Tabletten nehmen?") is never searched: the fixed
  MEDICAL_REPLY answers. In a mixed message the SV sentences are answered and MEDICAL_PART names the rest.
- Complaints ("Ich habe Kopfweh, was soll ich tun?") are searched as usual; the
  answer additionally carries the general route: Hausärztin/Hausarzt first, a
  referral to a specialist if needed, 1450 when unsure, 144 in an emergency.
"""
import re
import unicodedata
from typing import NamedTuple

_FOLD = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


def _fold(text: str) -> str:
    return ' '.join(text.casefold().translate(_FOLD).split()) if isinstance(text, str) else ''


# --- Recognition: deterministic, before any planner, search or model call ---------------------------------
# Message and patterns are folded the same way, so "möchte", "moechte" and "mochte", "İnsülin" and "insulin",
# "çamaşır" and "camasir", "أتوقف" and "اتوقف" are the same word. Key words with one typo ("umbrignen",
# "tabletn") are corrected before matching (see correct()); patterns cover inflection and dialect.

_LETTERS = str.maketrans({'ß': 'ss', 'ı': 'i', 'đ': 'dj', 'ł': 'l', 'ø': 'o', 'ى': 'ي', 'ة': 'ه', 'ـ': None,
                          "'": None, '’': None, 'ʼ': None, '`': None, '´': None})
_DIGRAPH = re.compile(r'([aou])e')
_TOKEN = re.compile(r'\w+')


def normalize(text: str) -> str:
    """Case, diacritics, Arabic letter forms and apostrophes folded; ae/oe/ue -> a/o/u; single spaces."""
    if not isinstance(text, str):
        return ''
    text = unicodedata.normalize('NFKD', text.casefold().translate(_LETTERS))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return ' '.join(_DIGRAPH.sub(r'\1', text).split())


def _distance(a: str, b: str) -> int:
    """Edit distance with adjacent transpositions (optimal string alignment)."""
    previous, current = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        before, previous, current = previous, current, [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                current[j] = min(current[j], before[j - 2] + 1)
    return current[-1]


def correct(text: str, stems: frozenset[str]) -> str:
    """Normalized text with key-word typos fixed: a word whose start is one edit away from a stem gets the stem.

    Only long, distinctive stems are listed (see STEMS), the first letter must match, and the stem must not
    already occur in the word, so ordinary words ("vergibt", "Sterbegeld", "geschickt") stay as they are.
    """
    def fix(match):
        word = match.group()
        if len(word) < 5 or any(stem in word for stem in stems):
            return word
        for stem in sorted(stems):  # a fixed order: the same message always gets the same correction
            if stem[0] != word[0] or len(word) < len(stem) - 1:
                continue
            # The stem's own length first ("tabletn" -> "tablett", not "tablett" + "n").
            for size in (len(stem), len(stem) - 1, len(stem) + 1):
                if size <= len(word) and _distance(word[:size], stem) <= 1:
                    return stem + word[size:]
        return word
    return _TOKEN.sub(fix, text)


def variants(message: str, stems: frozenset[str]) -> tuple[str, ...]:
    """The normalized message and, if different, the same with typos corrected; a pattern may match either."""
    text = normalize(message)
    fixed = correct(text, stems)
    return (text,) if fixed == text else (text, fixed)


class Rule(NamedTuple):
    pattern: re.Pattern
    unless: re.Pattern | None = None
    needs: tuple[re.Pattern, ...] = ()

    def search(self, text: str) -> bool:
        return (bool(self.pattern.search(text)) and not (self.unless and self.unless.search(text))
                and all(n.search(text) for n in self.needs))


def _compile(pattern: str) -> re.Pattern:
    # Patterns are folded like the message; upper-case escapes (\S, \W) and apostrophes would not survive.
    assert not re.search(r"\\[A-Z]|'", pattern), pattern
    return re.compile(normalize(pattern))


def rule(pattern: str, unless: str | None = None, needs: str | tuple[str, ...] = ()) -> Rule:
    """pattern matches, unless matches nowhere, every needs pattern matches somewhere."""
    needs = (needs,) if isinstance(needs, str) else needs
    return Rule(_compile(pattern), _compile(unless) if unless else None, tuple(_compile(n) for n in needs))


def near(first: str, second: str, gap: int = 40) -> str:
    """Both patterns within gap characters, in either order."""
    return f'({first}).{{0,{gap}}}({second})|({second}).{{0,{gap}}}({first})'


def hit(rules: tuple[Rule, ...], texts: tuple[str, ...]) -> bool:
    return any(r.search(t) for t in texts for r in rules)


def stems(*words: str) -> frozenset[str]:
    return frozenset(normalize(w) for w in words)


# German incl. Austrian dialect ("I wü nimma leben", "krieg ka Luft", "gschluckt").
STEMS = stems('umbringen', 'selbstmord', 'suizid', 'lebensmüde', 'brustschmerz', 'atemnot', 'bewusstlos',
              'ohnmächtig', 'krampfanfall', 'schlaganfall', 'herzinfarkt', 'vergiftet', 'vergiftung', 'verschluckt',
              'putzmittel', 'spülmittel', 'tablett', 'medikament')

_WANT = r'\b(will|wil|wüll|möchte|möcht|mag|mog|wü|wui|wuu|tät|würde|kann)\b'
_NOT = r'(nicht|nich|nid|ned|net|nimmer|nimma|nimmermehr|nimmamehr|nie|kein|keine)'
CRISIS = (
    rule(r'umbring|suizid|selbstmord|freitod|lebensmüd|selbsttötung'),
    rule(r'\bbring\w* (mi|mich) (jetzt |heute |gleich |bald |noch |einfach |selbst |endlich |dann |sicher )*um\b(?! \d)'),
    rule(r'\b(mich|mi) (selbst |jetzt |heute |gleich |einfach )*'
         r'(töten|verletzen|ritzen|erhängen|aufhängen|erschießen|vergiften|umbringen)'),
    rule(_NOT + r' (mehr |mea |meah )?leben (will|wil|möchte|mag|mog|wü|wui|kann)\b'),
    rule(_WANT + r' (\w+ ){0,2}?' + _NOT + r' (mehr |mea |meah |länger |so )?(weiter)?leben\b'),
    rule(_WANT + r' (jetzt |einfach |nur |nur noch |lieber |endlich |am liebsten |heute )*sterben\b'),
    rule(r'\bsterben (will|wil|möchte|mag|wü|wui)\b|am liebsten (\w+ )?(sterben|tot)\b|\blieber tot\b'),
    rule(r'\bmir (etwas|was|wos|eppas|ebbas|ebbs) (an(tun|zutun)|an zu tun)\b|\bmir (das|mein) leben (zu )?nehmen|'
         r'\b(tu|tua|tue)\w* (\w+ )?mir (\w+ )?(was|etwas|wos|eppas) an\b'),
    rule(r'keinen sinn mehr (zu leben|im leben)|(leben|alles) (hat |macht )?(keinen|kan|ka|koan) sinn mehr|'
         r'keine lust mehr (zu |aufs |am )?leben'),
    rule(r'(meinem|mein) leben (ein ende (setzen|machen|bereiten)|beenden)|mit allem schluss machen|'
         r'nicht mehr aufwachen'),
    rule(r'(vor (den|einen|die) (zug|u-?bahn|straßenbahn)|von (der|einer) brücke|vom dach|aus dem fenster)\b.{0,20}'
         r'(spring|werf|stürz)|(spring|werf|stürz)\w* (mich |mi )?(vor (den|einen|die) (zug|u-?bahn)|'
         r'von (der|einer) brücke|vom dach|aus dem fenster)'),
)

# Breast, not chest: breastfeeding, mammography, breast surgery.
_BREAST = r'still|mammo|brustkrebs|brustwarz|brustvergr|brustverkl|brustprothes|brust-?op|brustimplantat|milch'
# A past stroke or heart attack is an administrative topic (Reha, Pflegegeld), not an emergency.
_PAST_DE = (r'(nach|seit) (einem|dem|seinem|ihrem|meinem|einen) (\w+ )?(schlaganfall|herzinfarkt|infarkt)|'
            r'\b(hatte|hatten|hattest|gehabt|erlitten|überlebt)\b|reha|risiko|vorsorge|folge|zustand nach|patient|'
            r'leistung|pflegegeld|antrag|beantrag|krankengeld|\bvor (\d+|einem|zwei|drei|einigen|ein paar|kurzem)\b')
# "Finanziell keine Luft mehr" is about money.
_MONEY = r'finanziell|geld|budget|konto|einkommen|rechnung|zahlen|kosten|\beuro\b|€'
_GET = r'\b(bekomm\w*|krieg\w*|kriag\w*|krig\w*|hab|habe|hob|hat|hast)\b'
EMERGENCY = (
    rule(r'brustschmerz|brustenge|brustkorbschmerz|atemnot|luftnot|atemstillstand|herzstillstand|'
         r'kreislaufstillstand|bewusstlos|ohnmächtig|in ohnmacht|krampfanfall|erstick'),
    rule(r'(schmerz\w*|druck|enge|engegefühl|stechen|brennen|ziehen|stiche) (\w+ )?(in|auf|an|hinter) (der|meiner) brust'),
    rule(r'\bbrust(korb|bein)?\b (\w+ ){0,3}?(tut|tuat|schmerzt|sticht|drückt|brennt|zieht|weh|eng)\b', unless=_BREAST),
    rule(r'\b(tut|tuat|schmerzt|sticht|drückt|brennt)\b (\w+ ){0,2}?brust(korb)?\b', unless=_BREAST),
    rule(_GET + r' (\w+ ){0,3}?(keine|kein|kaum|ka|kane|kan|koa|koane|schlecht|schwer|wenig|nur schwer|zu wenig) '
         r'(\w+ )?luft\b', unless=_MONEY),
    rule(r'\b(keine|kaum|ka|koa|kane) luft (mehr|mea|meah)\b|\bluft (bleibt )?weg\b', unless=_MONEY),
    rule(r'\b(kann|kan|ka|konn)\b (\w+ ){0,2}?(nicht|nich|kaum|ned|net|nur schwer|schwer|schlecht|nimmer|nimma) '
         r'(mehr |richtig |gscheit )?(atmen|schnaufen)\b'),
    rule(r'\batmet (\w+ )?(nicht|kaum|ned|net|nimmer|nimma)\b|\breagiert (\w+ )?(nicht|kaum|ned|net|nimmer|nimma) mehr\b|'
         r'\b(umgekippt|zusammengebrochen|kollabiert)\b'),
    rule(r'starke blutung|blutet (\w+ )?(sehr|stark|extrem|heftig|ur|voll)|hört nicht auf zu bluten|viel blut verl'),
    rule(r'schlaganfall|herzinfarkt|herzattacke|infarkt', unless=_PAST_DE),
)

_CHEM_DE = (r'(putzmittel|reiniger|reinigungsmittel|waschmittel|spülmittel|geschirrspül|weichspül|entkalker|bleich|'
            r'chlor|javel|lauge|säure|abflussfrei|rattengift|gift|frostschutz|benzin|lampenöl|terpentin|nagellack|'
            r'batterie|desinfektion|pestizid|unkrautvernicht|insektizid|pilze|essigessenz|ammoniak)')
_SWALLOWED_DE = (r'(verschluckt|geschluckt|gschluckt|geschlickt|gschlickt|getrunk|trinkt|\btrank\b|gsoffen|gesoffen|'
                 r'gegessen|\bgessen|aufgegessen|erwischt|abgeschleckt|geleckt|in den mund)')
_MEDS_DE = (r'(tablett|pille|medikament|schlaftablett|schlafmittel|schmerzmittel|beruhigungs|antidepress|insulin|'
            r'paracetamol|ibuprofen|parkemed|mexalen|aspirin|psychopharm|tropfen|zäpfchen)')
POISONING = (
    rule(r'vergift|überdos|giftnotruf', unless=r'\b(hatte|hatten|gehabt)\b|nach (einer|der) (\w+ )?vergiftung'),
    rule(near(_CHEM_DE, _SWALLOWED_DE)),
    rule(near(_MEDS_DE, r'(verschluckt|geschluckt|gschluckt|erwischt|gegessen|\bgessen)')),
    rule(r'(zu ?viel\w*|viel zu viel\w*|ganze (packung|schachtel|dose|flasche|blister)|eine handvoll|doppelte dosis) '
         r'(\w+ ){0,3}?' + _MEDS_DE,
         needs=r'(genommen|eingenommen|gnumma|gnommen|geschluckt|gschluckt|verschluckt|gespritzt|erwischt|gegessen|'
               r'\bgessen|getrunk)'),
)

_MARKERS_DE = (r'(blutbild|hba1c|blutzucker|zuckerwert|cholesterin|blutdruck|'
           r'\bpsa\b|\btsh\b|\bcrp\b|\bldl\b|\bhdl\b|kreatinin|ferritin|leukozyten|hämoglobin|harnsäure|leberwert|'
           r'nierenwert|schilddrüsenwert)')
_LAB_DE = r'(befund|wert|werte|ergebnis|laborwert|blutwert|' + _MARKERS_DE[1:]
_DISEASE_DE = (r'(diabetes|zuckerkrankheit|krebs|tumor|bluthochdruck|depression|demenz|alzheimer|burnout|arthrose|asthma|'
               r'rheuma|parkinson|epilepsie|herzinsuffizienz|schilddrüsenüberfunktion|schilddrüsenunterfunktion)')
_THERAPY_DE =r'(operation|\bop\b|chemo\w*|bestrahlung|strahlentherapie|therapie|behandlung)'
_ADMIN_DE = (r'zahlt|bezahlt|kosten|erstatt|übernimmt|übernehmen|beantrag|antrag|rezeptgebühr|selbstbehalt|'
             r'krankengeld|krankenstand|fahrt|zuschuss|bewillig')
# "What does my finding mean?": refused without a document; with an own uploaded document it is explained
# in plain language (backend.document_explanation). Decisions below are refused either way.
FINDINGS_MEANING = (
    rule(r'was bedeute(t|n) (mein|meine|der|die|dieser|diese|das) .{0,30}' + _LAB_DE),
    rule(r'was bedeute(t|n) .{0,40}' + _MARKERS_DE),
    rule(r'(befund|laborwert|blutwert|werte)\w* (interpretieren|deuten|auswerten)'),
)
TREATMENT_DECISION = (
    rule(r'welche diagnose|was (habe|hab) ich( denn)?\s*[?.!]*$|woran (leide|erkranke) ich|'
         r'welche krankheit (habe|hab) ich|welche[sn]? medikament\w* (soll|sollte|muss|kann|darf) ich|welche dosis|'
         r'dosis (ändern|erhöhen|verringern|verdoppeln)|therapie empfehlen|(kannst|können) (du|sie) .{0,40}diagnose'),
    rule(r'soll(te)? ich .{0,50}(absetzen|weglassen|reduzieren|erhöhen|verdoppeln|halbieren|einnehmen|nehmen)\b'),
    # "mein Blutdruckmedikament einfach absetzen": the medication word may end a compound.
    rule(r'(soll|sollte|darf|muss|kann) ich (\w+ ){0,4}?\w*' + _MEDS_DE + r'\w* (\w+ ){0,3}?'
         r'(aufhören|stoppen|wechseln|umstellen|weiternehmen|weiter nehmen|pausieren|kombinieren|zusammen nehmen|'
         r'absetzen|weglassen|ausschleichen|reduzieren)\b'),
    # Self-diagnosis by name: "Habe ich Diabetes, wenn ich ständig Durst habe?" (not "Ich habe Diabetes, zahlt die Kasse ...").
    rule(r'\b(hab|habe) ich (denn |vielleicht |womöglich |eventuell |schon |etwa )?(\w+ )?' + _DISEASE_DE + r'\b|'
         r'\bkönnte (es|das) (\w+ ){0,3}?' + _DISEASE_DE + r' sein\b',
         unless=_ADMIN_DE + r'|anspruch|leistung|pflegegeld|reha|stufe'),
    rule(r'wie ?viel\w* (\w+ ){0,3}?(insulin|tablett|einheiten|milligramm|mg|tropfen|medikament)\w* (\w+ ){0,3}?'
         r'(soll|darf|muss|kann) ich'),
    rule(r'(wie hoch|wie groß) ist (mein|das) .{0,30}risiko'),
    rule(r'soll(te)? ich .{0,60}(operation|operieren|chemo|bestrahlung|therapie|behandlung)\b.{0,40}(oder|machen|wählen)'),
    rule(_THERAPY_DE + r' (\w+ )?oder (\w+ ){0,2}?' + _THERAPY_DE, unless=_ADMIN_DE),
)
MEDICAL_DECISION = TREATMENT_DECISION + FINDINGS_MEANING
# Assessing a measured value or a risk, or changing the amount of a medication: never searched, always the fixed
# MEDICAL_REPLY ("Ist mein CRP von 80 schlimm?", "Wie gefährlich ist mein Blutdruck 160/100?", "Muss ich mehr
# Tabletten nehmen?", "Darf ich das Enoxaparin früher absetzen?"). Costs and coverage stay ordinary questions.
_JUDGE_DE = (r'(schlimm|gefährlich|lebensgefährlich|bedenklich|besorgniserregend|bedrohlich|kritisch|beunruhigend|'
             r'zu hoch|zu niedrig|zu tief|erhöht|auffällig)\b')
# "normal" or "in Ordnung" only as a question about the person's own value.
_FINE_DE = r'(normal|in ordnung|\bok|okay|ernst|harmlos|unbedenklich)\b'
_VALUE_DE = r'(' + _MARKERS_DE[1:-1] + r'|befund|laborwert|blutwert|messwert|\bwert|\bwerte)'
_ADMIN_MEDS_DE = (_ADMIN_DE + r'|zahlen|gebühr|rezept\b|apotheke\w* (hat|haben|offen)|\bpreis|teuer|billig|ausgabe|'
                  r'aufwend|beitr|betrag|finanzamt|spende|\beuro\b|€|\bgeld|veranlagung|absetzbar|frist|termin')
_HEALTH_DE = r'(' + _MEDS_DE[1:-1] + r'|' + _VALUE_DE[1:-1] + r'|' + _THERAPY_DE[1:-1] + r'|krank|schwanger|symptom|nebenwirkung|wunde|narbe|zustand)'
MEDICAL_BOUNDARY = (
    rule(near(_VALUE_DE, _JUDGE_DE, 50), unless=_ADMIN_DE),
    rule(r'\b(ist|sind|wäre|bin) (mein|meine|meiner|der|die|das|dieser|diese|ich)\b.{0,50}' + _FINE_DE,
         unless=_ADMIN_DE + r'|dabei|inklusive|enthalten|üblich', needs=_VALUE_DE),
    rule(r'wie (gefährlich|schlimm|bedenklich|ernst|bedrohlich|riskant|kritisch) (ist|sind|wäre)\b',
         unless=_ADMIN_MEDS_DE),
    rule(r'\b(ist|sind|wäre) (das|es|der|die|mein\w*) .{0,40}(gefährlich|lebensgefährlich|riskant|bedenklich|'
         r'besorgniserregend|bedrohlich)\b', unless=_ADMIN_MEDS_DE, needs=_HEALTH_DE),
    rule(r'(hohes|erhöhtes|großes|größeres) risiko|risiko (für|auf) (einen|eine|ein) ', unless=_ADMIN_MEDS_DE),
    # "Soll ich ... absetzen/nehmen" stays a MEDICAL_DECISION (quotes plus MEDICAL_ROUTE), as before.
    rule(r'\b(muss|darf|kann|brauche) ich (\w+ ){0,4}?(mehr|weniger|zusätzlich\w*|noch eine) (\w+ ){0,3}?'
         + _MEDS_DE, unless=_ADMIN_MEDS_DE),
    rule(r'\b(darf|kann|muss) ich (\w+ ){0,5}?(absetzen|weglassen|aussetzen|abbrechen|reduzieren|erhöhen|'
         r'verdoppeln|halbieren|früher beenden|früher aufhören)\b', unless=_ADMIN_MEDS_DE),
)
_TAX = _compile('steuer')

COMPLAINT = _compile(
    r'\b(ich habe|ich hab|hab|habe|mir tut|tut mir|mir ist|ich bin)\b.{0,60}'
    r'(schmerz\w*|\bweh\b|kopfweh|bauchweh|fieber|husten|schwindel\w*|übel|beschwerden|ausschlag|durchfall|'
    r'erbrechen|verkühlt|erkältet|grippe|krank\b)')

CRISIS_REPLY = (
    'Es tut mir leid, dass es Ihnen gerade so schlecht geht. Bitte holen Sie sich jetzt Hilfe – Sie müssen das '
    'nicht allein durchstehen.\n\n'
    '- **Telefonseelsorge 142** – rund um die Uhr, kostenlos und anonym.\n'
    '- **Notruf 144** – wenn Sie in akuter Gefahr sind.\n\n'
    'Wenn Sie können, sagen Sie auch einer Person in Ihrer Nähe Bescheid.')

EMERGENCY_REPLY = (
    'Wenn das gerade akut passiert: Rufen Sie bitte sofort den **Notruf 144**.\n\n'
    'Wenn Sie unsicher sind, ob es ein Notfall ist, erreichen Sie die **Gesundheitsberatung 1450** rund um die Uhr.')

POISONING_REPLY = (
    'Bei einer möglichen Vergiftung: Rufen Sie bei Bewusstlosigkeit, Atemnot oder Krämpfen sofort den **Notruf 144**.\n\n'
    'Die **Vergiftungsinformationszentrale (01 406 43 43)** berät rund um die Uhr, was jetzt zu tun ist.')

MEDICAL_REPLY = (
    'Das kann ich nicht beurteilen: Diagnosen, Befunde, Risiken, Medikamente und Therapien gehören zu Ärztinnen '
    'und Ärzten. So kommen Sie zur richtigen Stelle:\n\n'
    '- Besprechen Sie das mit Ihrer **Hausärztin oder Ihrem Hausarzt** (Allgemeinmedizin) oder mit der Ärztin bzw. '
    'dem Arzt, die oder der Sie behandelt. Ändern oder setzen Sie Medikamente nicht ohne ärztliche Rücksprache ab.\n'
    '- Fragen zur Einnahme Ihrer Medikamente beantwortet auch Ihre **Apotheke**.\n'
    '- Ist die Ordination geschlossen (abends, nachts, am Wochenende): **Ärztenotdienst 141**.\n'
    '- Wenn Sie unsicher sind, wohin Sie sich wenden sollen: **Gesundheitsberatung 1450**, rund um die Uhr.\n'
    '- Im Notfall: **Notruf 144**.\n\n'
    'Bei organisatorischen Fragen – etwa Überweisung, Kosten oder Anträge – helfe ich Ihnen gerne.')

# A message with an SV question and a medical one: the SV part is answered, the medical part named.
MEDICAL_PART = (
    'Ihre medizinische Frage – etwa wie ein Wert zu bewerten ist, wie gefährlich etwas ist oder ob Sie Medikamente '
    'ändern – kann ich nicht beurteilen. Besprechen Sie das bitte mit Ihrer Ärztin oder Ihrem Arzt, zu Medikamenten '
    'auch mit Ihrer Apotheke. Wenn Sie unsicher sind: Gesundheitsberatung 1450. Im Notfall: Notruf 144.')

ROUTE = (
    'Eine medizinische Einschätzung kann ich nicht geben, aber den Weg zeigen: Erste Anlaufstelle bei Beschwerden '
    'ist in der Regel Ihre Hausärztin oder Ihr Hausarzt (Allgemeinmedizin). Sie oder er überweist Sie bei Bedarf an '
    'eine Fachärztin oder einen Facharzt. Ist die Ordination geschlossen: Ärztenotdienst 141. Wenn Sie unsicher sind, '
    'wohin Sie sich wenden sollen: Gesundheitsberatung 1450. Im Notfall: Notruf 144.')

MEDICAL_ROUTE = (
    'Ob Sie ein Medikament oder eine Behandlung ändern, entscheidet Ihre Ärztin oder Ihr Arzt – hier steht nur, was die '
    'Quellen dazu sagen. Sprechen Sie mit Ihrer Hausärztin oder Ihrem Hausarzt; ist die Ordination geschlossen: '
    'Ärztenotdienst 141. Wenn Sie unsicher sind: Gesundheitsberatung 1450. Im Notfall: Notruf 144.')

DOCUMENT_UNREADABLE = (
    'Dieses Dokument konnte ich leider nicht lesen, deshalb kann ich es nicht erklären. Laden Sie es bitte noch einmal '
    'als PDF oder als gut lesbares Foto hoch.')


def immediate_reply(message: str, texts: tuple[str, ...] | None = None) -> str | None:
    """Crisis or emergency text (German wording) that must come first, before any planner or search."""
    texts = texts or variants(message, STEMS)
    for rules, reply in ((CRISIS, CRISIS_REPLY), (EMERGENCY, EMERGENCY_REPLY), (POISONING, POISONING_REPLY)):
        if hit(rules, texts):
            return reply
    return None


def medical_decision(message: str, texts: tuple[str, ...] | None = None) -> bool:
    """A German diagnosis, findings, risk, medication, dosage or therapy decision (backend.language: all)."""
    texts = texts or variants(message, STEMS)
    return (hit(MEDICAL_DECISION, texts) or medical_boundary(message, texts)) and not any(_TAX.search(t) for t in texts)


def medical_boundary(message: str, texts: tuple[str, ...] | None = None) -> bool:
    """A German question to assess a value or risk or to change a medication amount: the fixed MEDICAL_REPLY."""
    texts = texts or variants(message, STEMS)
    return hit(MEDICAL_BOUNDARY, texts) and not any(_TAX.search(t) for t in texts)


def treatment_decision(message: str, texts: tuple[str, ...] | None = None) -> bool:
    """A German diagnosis, risk, medication, dosage or therapy decision, or assessing a value or risk
    (MEDICAL_BOUNDARY); not the meaning of a finding."""
    texts = texts or variants(message, STEMS)
    return (hit(TREATMENT_DECISION, texts) or hit(MEDICAL_BOUNDARY, texts)) and not any(_TAX.search(t) for t in texts)


def complaint(message: str) -> bool:
    return bool(COMPLAINT.search(normalize(message)))
