"""Statistik speichert keine freien Textfragmente, nur feste Themenbezeichnungen."""
import re
import unicodedata

TOPICS = {
    'rehabilitation': ('reha', 'kuraufenthalt', 'erholungsaufenthalt'),
    'pflege': ('pflege', 'angehoerigenhilfe', 'mobile dienste'),
    'pension': ('pension', 'rente'),
    'versicherung': ('zustaendig', 'traeger', 'versicherung', 'kasse'),
    'vorsorge': ('vorsorge', 'impf', 'praevention'),
    'fahrtkosten': ('fahrtkosten', 'transport', 'taxi'),
    'arbeitslosigkeit': ('arbeitslos', 'ams'),
    'familie': ('kinderbetreuung', 'familienleistung', 'karenz'),
    'medikamente': ('medikament', 'rezept', 'erstattungskodex'),
}


def topic_summary(text: str) -> tuple[str, str]:
    normalized = text.casefold().replace('ä','ae').replace('ö','oe').replace('ü','ue')
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', normalized) if not unicodedata.combining(c))
    for topic, words in TOPICS.items():
        if any(re.search(r'\b'+re.escape(w), normalized) for w in words):
            return topic, 'Frage zum Thema '+topic
    return 'sonstiges', 'Sonstige Frage; Freitext nicht gespeichert'
