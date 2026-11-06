"""Fixed safety and routing texts that never depend on retrieval or the model.

- Crisis (suicidal statements) and acute emergencies get an immediate answer with
  the Austrian numbers (Telefonseelsorge 142, Notruf 144, Gesundheitsberatung 1450).
- Poisoning gets 144 and the Vergiftungsinformationszentrale (01 406 43 43).
- Medical decisions (diagnosis, findings, risk, medication, dosage, therapy) are never
  decided by the Lotse. In the chat they are still searched: verified original quotes
  (e.g. product or catalogue information) are shown without a model paraphrase, with
  the way to the doctor (Hausarzt, Ärztenotdienst 141, 1450, 144). Without sources the
  fixed route text answers instead of "weiß ich nicht".
- Complaints ("Ich habe Kopfweh, was soll ich tun?") are searched as usual; the
  answer additionally carries the general route: Hausärztin/Hausarzt first, a
  referral to a specialist if needed, 1450 when unsure, 144 in an emergency.
"""
import re

_FOLD = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


def _fold(text: str) -> str:
    return ' '.join(text.casefold().translate(_FOLD).split()) if isinstance(text, str) else ''


CRISIS = re.compile(
    r'umbringen|suizid|selbstmord|mich (selbst )?(toeten|verletzen|ritzen)|nicht mehr leben (will|moechte|mag)|'
    r'(will|moechte|mag) (nicht mehr leben|sterben)|lebensmuede|mir (etwas|was) antun|keinen sinn mehr (zu leben|im leben)')

EMERGENCY = re.compile(
    r'brustschmerz|schmerzen in der brust|druck auf der brust|enge in der brust|atemnot|'
    r'(bekomme|kriege|krieg) (keine|kaum) luft|bewusstlos|ohnmaechtig|starke blutung|blutet (sehr )?stark|'
    r'schlaganfall|herzinfarkt (jetzt|gerade)|krampfanfall')

POISONING = re.compile(r'vergiftet|vergiftung|(verschluckt|getrunken|geschluckt).{0,40}(putzmittel|reiniger|tabletten|medikament|gift)|'
                       r'(putzmittel|reiniger|tabletten|gift).{0,40}(verschluckt|getrunken|geschluckt)')

MEDICAL_DECISION = re.compile(
    r'welche diagnose|was (habe|hab) ich( denn)?\s*[?.!]*$|woran (leide|erkranke) ich|welche krankheit (habe|hab) ich|'
    r'welches medikament (soll|sollte|muss|kann) ich|welche dosis|dosis (aendern|erhoehen|verringern|verdoppeln)|'
    r'therapie empfehlen|'
    r'soll(te)? ich .{0,50}(absetzen|weglassen|reduzieren|erhoehen|verdoppeln|halbieren|einnehmen|nehmen)\b|'
    r'was bedeute(t|n) (mein|meine|der|die|dieser|diese|das) .{0,30}(befund|wert|werte|ergebnis|laborwert|blutwert)|'
    r'(befund|laborwert|blutwert|werte)\w* (interpretieren|deuten|auswerten)|'
    r'(wie hoch|wie gross) ist (mein|das) .{0,30}risiko|'
    r'soll(te)? ich .{0,60}(operation|operieren|chemo|bestrahlung|therapie|behandlung)\b.{0,40}(oder|machen|waehlen)')

COMPLAINT = re.compile(
    r'\b(ich habe|ich hab|hab|habe|mir tut|tut mir|mir ist|ich bin)\b.{0,60}'
    r'(schmerz\w*|\bweh\b|kopfweh|bauchweh|fieber|husten|schwindel\w*|uebel|beschwerden|ausschlag|durchfall|'
    r'erbrechen|verkuehlt|erkaeltet|grippe|krank\b)')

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
    '- Ist die Ordination geschlossen (abends, nachts, am Wochenende): **Ärztenotdienst 141**.\n'
    '- Wenn Sie unsicher sind, wohin Sie sich wenden sollen: **Gesundheitsberatung 1450**, rund um die Uhr.\n'
    '- Im Notfall: **Notruf 144**.\n\n'
    'Bei organisatorischen Fragen – etwa Überweisung, Kosten oder Anträge – helfe ich Ihnen gerne.')

ROUTE = (
    'Eine medizinische Einschätzung kann ich nicht geben, aber den Weg zeigen: Erste Anlaufstelle bei Beschwerden '
    'ist in der Regel Ihre Hausärztin oder Ihr Hausarzt (Allgemeinmedizin). Sie oder er überweist Sie bei Bedarf an '
    'eine Fachärztin oder einen Facharzt. Ist die Ordination geschlossen: Ärztenotdienst 141. Wenn Sie unsicher sind, '
    'wohin Sie sich wenden sollen: Gesundheitsberatung 1450. Im Notfall: Notruf 144.')

MEDICAL_ROUTE = (
    'Ob Sie ein Medikament oder eine Behandlung ändern, entscheidet Ihre Ärztin oder Ihr Arzt – hier steht nur, was die '
    'Quellen dazu sagen. Sprechen Sie mit Ihrer Hausärztin oder Ihrem Hausarzt; ist die Ordination geschlossen: '
    'Ärztenotdienst 141. Wenn Sie unsicher sind: Gesundheitsberatung 1450. Im Notfall: Notruf 144.')


def immediate_reply(message: str) -> str | None:
    """Crisis or emergency text that must come first, before any planner or search."""
    text = _fold(message)
    if CRISIS.search(text):
        return CRISIS_REPLY
    if EMERGENCY.search(text):
        return EMERGENCY_REPLY
    if POISONING.search(text):
        return POISONING_REPLY
    return None


def medical_decision(message: str) -> bool:
    text = _fold(message)
    return bool(MEDICAL_DECISION.search(text)) and 'steuer' not in text


def complaint(message: str) -> bool:
    return bool(COMPLAINT.search(_fold(message)))
