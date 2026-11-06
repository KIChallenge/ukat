"""The person's language: detection, names for prompts and the fixed texts per language.

The Lotse answers in the language the person writes in (or the one they chose). Retrieval
and the verified original quotes stay German: quotes are shown as German originals and
marked as such. Fixed safety texts are translated here, keyed by the German text in
backend.safety, so a changed German text falls back to German instead of an outdated
translation (tests check that every safety text has a translation with the same numbers).

bs, hr and sr share one text (BKS); detection maps Latin BKS to bs unless a choice says otherwise.
"""
import re

from backend import safety

LANGUAGES = {'de': 'Deutsch', 'en': 'Englisch', 'uk': 'Ukrainisch', 'tr': 'Türkisch',
             'bs': 'Bosnisch', 'hr': 'Kroatisch', 'sr': 'Serbisch', 'ar': 'Arabisch'}
BKS = ('bs', 'hr', 'sr')

_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
# Frequent function words; nouns like "Pflegegeld" are deliberately absent (they occur in every language here).
_STOPWORDS = {
    'de': set('der die das und ist ich wie was für mein meine meiner meinen nicht ein eine einen sie wo kann muss '
              'bekomme beantrage auf mit zu bei den dem des wer welche welcher wann warum braucht brauche habe hat '
              'mir mich im ins vom zum zur oder auch noch jetzt bitte gibt es mutter vater kind '
              'mei wos muas kriag hob net oda des isch'.split()),
    'en': set('the and is are my you how what can do does for to of with long need help who where when mother '
              'father apply it at she he her his get about have has i\'m this that which please would should '
              'there will much any from now right just very really been since after because if not'.split()),
    'tr': set('ve bir için ne nasıl mı mi mu mü bu annem babam var yok ile değil ben benim olarak gibi hangi kim '
              'nerede neden lütfen yardım başvuru başvurulur yapmalıyım alabilir alabilirim artık evde yalnız '
              'çocuğum kadar zaman sorumlu kurum belgelere'.split()),
    'bs': set('je da se na za ne kako što šta moja moj moje majka mama može mogu koji koje koja gdje gde li sam su '
              'od kod više treba trebam pomoć dokumenti zahtjev molim imam ima'.split()),
}
_LETTERS = {'de': 'äß', 'tr': 'ğış', 'bs': 'čćđ'}


def detect(text: str) -> str | None:
    """Confident language of a message, or None (short, neutral or mixed text: place names, numbers)."""
    if not isinstance(text, str):
        return None
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    arabic = sum('\u0600' <= c <= '\u06ff' for c in letters)
    cyrillic = sum('\u0400' <= c <= '\u04ff' for c in letters)
    if arabic >= 3 and arabic * 2 >= len(letters):
        return 'ar'
    if cyrillic >= 3 and cyrillic * 2 >= len(letters):
        folded = text.casefold()
        if any(c in folded for c in 'іїєґ'):
            return 'uk'
        if any(c in folded for c in 'ђћџљњј'):
            return 'sr'
        return None
    words = [w.casefold() for w in _WORD.findall(text)]
    scores = {code: sum(w in stop for w in words) for code, stop in _STOPWORDS.items()}
    folded = text.casefold()
    for code, chars in _LETTERS.items():
        scores[code] += 2 * sum(c in folded for c in chars)
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    (best, score), (_, second) = ranked[0], ranked[1]
    return best if score >= 2 and score > second else None


def initial(explicit: str | None, message: str, previous: str | None) -> tuple[str, bool]:
    """Language before the planner: (code, confident). Explicit choice > detected > previous turn > de.

    A short reply that is not clearly one language (a place, a benefit name like "Pflegegeld", a chosen
    option) keeps the language of the conversation; only longer undetected messages go to the planner.
    """
    if explicit in LANGUAGES:
        return explicit, True
    found = detect(message)
    if found:
        return found, True
    if previous in LANGUAGES:
        return previous, len(message.split()) <= 3 if isinstance(message, str) else False
    return 'de', False


# --- Fixed texts ------------------------------------------------------------------------------------------

def _bks(text: dict) -> dict:
    return {**text, **{code: text['bs'] for code in BKS if code not in text}}


_SAFETY = {
    safety.CRISIS_REPLY: _bks({
        'en': 'I am sorry you are feeling so bad right now. Please get help now – you do not have to get through this '
              'alone.\n\n'
              '- **Telefonseelsorge 142** (crisis line) – around the clock, free and anonymous.\n'
              '- **Emergency number 144** (Notruf) – if you are in acute danger.\n\n'
              'If you can, also tell someone near you.',
        'tr': 'Şu anda kendinizi bu kadar kötü hissetmenize çok üzüldüm. Lütfen hemen yardım alın – bununla tek '
              'başınıza başa çıkmak zorunda değilsiniz.\n\n'
              '- **Telefonseelsorge 142** (kriz hattı) – günün her saati, ücretsiz ve anonim.\n'
              '- **Acil çağrı 144** (Notruf) – akut tehlikedeyseniz.\n\n'
              'Yapabiliyorsanız yakınınızdaki birine de haber verin.',
        'uk': 'Мені шкода, що вам зараз так погано. Будь ласка, зверніться по допомогу вже зараз – вам не потрібно '
              'проходити через це самотужки.\n\n'
              '- **Telefonseelsorge 142** (телефон довіри) – цілодобово, безкоштовно й анонімно.\n'
              '- **Екстрений номер 144** (Notruf) – якщо ви в гострій небезпеці.\n\n'
              'Якщо можете, також повідомте когось поруч із вами.',
        'bs': 'Žao mi je što vam je sada tako teško. Molim vas, potražite pomoć odmah – ne morate kroz ovo prolaziti '
              'sami.\n\n'
              '- **Telefonseelsorge 142** (telefon za pomoć u krizi) – 0–24, besplatno i anonimno.\n'
              '- **Hitni broj 144** (Notruf) – ako ste u akutnoj opasnosti.\n\n'
              'Ako možete, recite to i nekoj osobi u svojoj blizini.',
        'ar': 'يؤسفني أنك تمر بوقت صعب جداً الآن. من فضلك اطلب المساعدة الآن – لست مضطراً لمواجهة هذا وحدك.\n\n'
              '- **Telefonseelsorge 142** (خط الدعم النفسي) – على مدار الساعة، مجاناً ودون الكشف عن هويتك.\n'
              '- **رقم الطوارئ 144** (Notruf) – إذا كنت في خطر حاد.\n\n'
              'إذا استطعت، أخبر أيضاً شخصاً قريباً منك.'}),
    safety.EMERGENCY_REPLY: _bks({
        'en': 'If this is happening right now: please call the **emergency number 144** (Notruf) immediately.\n\n'
              'If you are not sure whether it is an emergency, the **health advice line 1450** (Gesundheitsberatung) '
              'is available around the clock.',
        'tr': 'Bu şu anda oluyorsa: Lütfen hemen **acil çağrı 144** (Notruf) numarasını arayın.\n\n'
              'Acil bir durum olup olmadığından emin değilseniz, **sağlık danışma hattı 1450** (Gesundheitsberatung) '
              'günün her saati ulaşılabilir.',
        'uk': 'Якщо це відбувається просто зараз: будь ласка, негайно телефонуйте на **екстрений номер 144** '
              '(Notruf).\n\n'
              'Якщо ви не впевнені, чи це невідкладний випадок, **медична консультація 1450** (Gesundheitsberatung) '
              'доступна цілодобово.',
        'bs': 'Ako se to upravo sada događa: molim vas, odmah nazovite **hitni broj 144** (Notruf).\n\n'
              'Ako niste sigurni radi li se o hitnom slučaju, **zdravstveno savjetovanje 1450** (Gesundheitsberatung) '
              'dostupno je 0–24.',
        'ar': 'إذا كان هذا يحدث الآن: يرجى الاتصال فوراً **برقم الطوارئ 144** (Notruf).\n\n'
              'إذا لم تكن متأكداً مما إذا كانت حالة طارئة، يمكنك الاتصال **بالاستشارة الصحية 1450** '
              '(Gesundheitsberatung) على مدار الساعة.'}),
    safety.POISONING_REPLY: _bks({
        'en': 'In case of possible poisoning: if the person is unconscious, has trouble breathing or has seizures, '
              'call the **emergency number 144** (Notruf) immediately.\n\n'
              'The **Poison Information Centre (Vergiftungsinformationszentrale, 01 406 43 43)** advises around the '
              'clock on what to do now.',
        'tr': 'Olası bir zehirlenmede: Bilinç kaybı, nefes darlığı veya kasılma nöbeti varsa hemen **acil çağrı 144** '
              '(Notruf) numarasını arayın.\n\n'
              '**Zehirlenme Bilgi Merkezi (Vergiftungsinformationszentrale, 01 406 43 43)** şimdi ne yapılması '
              'gerektiği konusunda günün her saati danışmanlık verir.',
        'uk': 'При можливому отруєнні: якщо людина без свідомості, їй важко дихати або в неї судоми, негайно '
              'телефонуйте на **екстрений номер 144** (Notruf).\n\n'
              '**Інформаційний центр з питань отруєнь (Vergiftungsinformationszentrale, 01 406 43 43)** цілодобово '
              'порадить, що робити зараз.',
        'bs': 'Kod mogućeg trovanja: ako je osoba bez svijesti, teško diše ili ima grčeve, odmah nazovite '
              '**hitni broj 144** (Notruf).\n\n'
              '**Informativni centar za trovanja (Vergiftungsinformationszentrale, 01 406 43 43)** savjetuje 0–24 '
              'šta sada treba učiniti.',
        'ar': 'في حالة تسمم محتمل: اتصل فوراً **برقم الطوارئ 144** (Notruf) عند فقدان الوعي أو ضيق التنفس أو '
              'التشنجات.\n\n'
              '**مركز معلومات التسمم (Vergiftungsinformationszentrale، 01 406 43 43)** يقدم المشورة على مدار الساعة '
              'حول ما يجب فعله الآن.'}),
    safety.MEDICAL_REPLY: _bks({
        'en': 'I cannot assess that: diagnoses, findings, risks, medication and therapies belong with doctors. This '
              'is how you get to the right place:\n\n'
              '- Discuss it with your **family doctor (Hausärztin/Hausarzt, general practice)** or with the doctor '
              'who is treating you. Do not change or stop any medication without talking to a doctor.\n'
              '- If the practice is closed (evenings, nights, weekends): **doctors\' on-call service 141** '
              '(Ärztenotdienst).\n'
              '- If you are not sure where to turn: **health advice line 1450** (Gesundheitsberatung), around the '
              'clock.\n'
              '- In an emergency: **emergency number 144** (Notruf).\n\n'
              'I am happy to help with organisational questions – such as referrals, costs or applications.',
        'tr': 'Bunu değerlendiremem: Teşhisler, tetkik sonuçları, riskler, ilaçlar ve tedaviler doktorların işidir. '
              'Doğru yere şöyle ulaşırsınız:\n\n'
              '- Bunu **aile hekiminizle (Hausärztin/Hausarzt, genel tıp)** veya sizi tedavi eden doktorla konuşun. '
              'İlaçlarınızı doktora danışmadan değiştirmeyin veya bırakmayın.\n'
              '- Muayenehane kapalıysa (akşam, gece, hafta sonu): **nöbetçi doktor hizmeti 141** (Ärztenotdienst).\n'
              '- Nereye başvuracağınızdan emin değilseniz: **sağlık danışma hattı 1450** (Gesundheitsberatung), '
              'günün her saati.\n'
              '- Acil durumda: **acil çağrı 144** (Notruf).\n\n'
              'Sevk, masraflar veya başvurular gibi idari sorularda size memnuniyetle yardımcı olurum.',
        'uk': 'Я не можу цього оцінити: діагнози, результати обстежень, ризики, ліки й терапія – це справа лікарів. '
              'Ось як дістатися до потрібного місця:\n\n'
              '- Обговоріть це зі своїм **сімейним лікарем (Hausärztin/Hausarzt, загальна медицина)** або з лікарем, '
              'який вас лікує. Не змінюйте й не припиняйте приймати ліки без консультації з лікарем.\n'
              '- Якщо кабінет зачинено (увечері, вночі, у вихідні): **лікарська невідкладна служба 141** '
              '(Ärztenotdienst).\n'
              '- Якщо ви не знаєте, куди звернутися: **медична консультація 1450** (Gesundheitsberatung), '
              'цілодобово.\n'
              '- У невідкладному випадку: **екстрений номер 144** (Notruf).\n\n'
              'З організаційними питаннями – наприклад, щодо направлення, витрат чи заяв – я охоче допоможу.',
        'bs': 'To ne mogu procijeniti: dijagnoze, nalazi, rizici, lijekovi i terapije spadaju kod doktora. Ovako ćete '
              'doći na pravo mjesto:\n\n'
              '- Razgovarajte o tome sa svojim **porodičnim doktorom (Hausärztin/Hausarzt, opća medicina)** ili s '
              'doktorom koji vas liječi. Ne mijenjajte i ne prekidajte lijekove bez dogovora s doktorom.\n'
              '- Ako je ordinacija zatvorena (navečer, noću, vikendom): **dežurna medicinska služba 141** '
              '(Ärztenotdienst).\n'
              '- Ako niste sigurni kome da se obratite: **zdravstveno savjetovanje 1450** (Gesundheitsberatung), '
              '0–24.\n'
              '- U hitnom slučaju: **hitni broj 144** (Notruf).\n\n'
              'Kod organizacijskih pitanja – npr. uputnica, troškovi ili zahtjevi – rado ću vam pomoći.',
        'ar': 'لا أستطيع تقييم ذلك: التشخيصات ونتائج الفحوص والمخاطر والأدوية والعلاجات من اختصاص الأطباء. هكذا '
              'تصل إلى الجهة الصحيحة:\n\n'
              '- ناقش ذلك مع **طبيب الأسرة (Hausärztin/Hausarzt، الطب العام)** أو مع الطبيب الذي يعالجك. لا تغيّر '
              'أدويتك ولا توقفها دون استشارة الطبيب.\n'
              '- إذا كانت العيادة مغلقة (مساءً أو ليلاً أو في عطلة نهاية الأسبوع): **خدمة الطبيب المناوب 141** '
              '(Ärztenotdienst).\n'
              '- إذا لم تكن متأكداً إلى أين تتوجه: **الاستشارة الصحية 1450** (Gesundheitsberatung) على مدار '
              'الساعة.\n'
              '- في حالة الطوارئ: **رقم الطوارئ 144** (Notruf).\n\n'
              'يسعدني مساعدتك في الأسئلة التنظيمية – مثل التحويل أو التكاليف أو الطلبات.'}),
    safety.ROUTE: _bks({
        'en': 'I cannot give a medical assessment, but I can show you the way: for health complaints, your first point '
              'of contact is usually your family doctor (Hausärztin/Hausarzt, general practice). They will refer you '
              'to a specialist if needed. If the practice is closed: doctors\' on-call service 141 (Ärztenotdienst). '
              'If you are not sure where to turn: health advice line 1450 (Gesundheitsberatung). In an emergency: '
              'emergency number 144 (Notruf).',
        'tr': 'Tıbbi bir değerlendirme yapamam ama yolu gösterebilirim: Şikâyetlerde ilk başvuru yeri genellikle aile '
              'hekiminizdir (Hausärztin/Hausarzt, genel tıp). Gerekirse sizi bir uzman doktora sevk eder. '
              'Muayenehane kapalıysa: nöbetçi doktor hizmeti 141 (Ärztenotdienst). Nereye başvuracağınızdan emin '
              'değilseniz: sağlık danışma hattı 1450 (Gesundheitsberatung). Acil durumda: acil çağrı 144 (Notruf).',
        'uk': 'Я не можу дати медичну оцінку, але можу підказати шлях: зі скаргами на здоров\'я зазвичай спершу '
              'звертаються до сімейного лікаря (Hausärztin/Hausarzt, загальна медицина). За потреби він або вона '
              'направить вас до лікаря-спеціаліста. Якщо кабінет зачинено: лікарська невідкладна служба 141 '
              '(Ärztenotdienst). Якщо ви не знаєте, куди звернутися: медична консультація 1450 (Gesundheitsberatung). '
              'У невідкладному випадку: екстрений номер 144 (Notruf).',
        'bs': 'Medicinsku procjenu ne mogu dati, ali mogu pokazati put: kod tegoba je prva adresa obično vaš porodični '
              'doktor (Hausärztin/Hausarzt, opća medicina). On ili ona vas po potrebi upućuje specijalisti. Ako je '
              'ordinacija zatvorena: dežurna medicinska služba 141 (Ärztenotdienst). Ako niste sigurni kome da se '
              'obratite: zdravstveno savjetovanje 1450 (Gesundheitsberatung). U hitnom slučaju: hitni broj 144 '
              '(Notruf).',
        'ar': 'لا أستطيع تقديم تقييم طبي، لكن يمكنني أن أدلّك على الطريق: عند الشكاوى الصحية تكون نقطة الاتصال الأولى '
              'عادةً طبيب الأسرة (Hausärztin/Hausarzt، الطب العام). وهو يحيلك عند الحاجة إلى طبيب مختص. إذا كانت '
              'العيادة مغلقة: خدمة الطبيب المناوب 141 (Ärztenotdienst). إذا لم تكن متأكداً إلى أين تتوجه: الاستشارة '
              'الصحية 1450 (Gesundheitsberatung). في حالة الطوارئ: رقم الطوارئ 144 (Notruf).'}),
    safety.MEDICAL_ROUTE: _bks({
        'en': 'Whether you change a medication or treatment is decided by your doctor – this only shows what the '
              'sources say about it (original German quotes). Talk to your family doctor (Hausärztin/Hausarzt); if '
              'the practice is closed: doctors\' on-call service 141 (Ärztenotdienst). If you are unsure: health advice '
              'line 1450 (Gesundheitsberatung). In an emergency: emergency number 144 (Notruf).',
        'tr': 'Bir ilacı veya tedaviyi değiştirip değiştirmeyeceğinize doktorunuz karar verir – burada yalnızca '
              'kaynakların bu konuda ne söylediği yer alır (Almanca orijinal alıntılar). Aile hekiminizle '
              '(Hausärztin/Hausarzt) konuşun; muayenehane kapalıysa: nöbetçi doktor hizmeti 141 (Ärztenotdienst). '
              'Emin değilseniz: sağlık danışma hattı 1450 (Gesundheitsberatung). Acil durumda: acil çağrı 144 (Notruf).',
        'uk': 'Чи змінювати ліки або лікування, вирішує ваш лікар – тут лише показано, що про це сказано в джерелах '
              '(оригінальні цитати німецькою). Зверніться до свого сімейного лікаря (Hausärztin/Hausarzt); якщо '
              'кабінет зачинено: лікарська невідкладна служба 141 (Ärztenotdienst). Якщо ви не впевнені: медична '
              'консультація 1450 (Gesundheitsberatung). У невідкладному випадку: екстрений номер 144 (Notruf).',
        'bs': 'Da li ćete promijeniti lijek ili liječenje, odlučuje vaš doktor – ovdje je samo prikazano šta izvori o '
              'tome kažu (originalni citati na njemačkom). Razgovarajte sa svojim porodičnim doktorom '
              '(Hausärztin/Hausarzt); ako je ordinacija zatvorena: dežurna medicinska služba 141 (Ärztenotdienst). '
              'Ako niste sigurni: zdravstveno savjetovanje 1450 (Gesundheitsberatung). U hitnom slučaju: hitni broj '
              '144 (Notruf).',
        'ar': 'قرار تغيير الدواء أو العلاج يعود إلى طبيبك – هنا فقط ما تقوله المصادر عن ذلك (اقتباسات أصلية '
              'بالألمانية). تحدث مع طبيب الأسرة (Hausärztin/Hausarzt)؛ إذا كانت العيادة مغلقة: خدمة الطبيب المناوب '
              '141 (Ärztenotdienst). إذا لم تكن متأكداً: الاستشارة الصحية 1450 (Gesundheitsberatung). في حالة '
              'الطوارئ: رقم الطوارئ 144 (Notruf).'}),
}

_TEXTS = {
    # Extra answer options of a clarification (an enumeration always offers an "other" route).
    'something_else': _bks({'de': 'Etwas anderes', 'en': 'Something else', 'tr': 'Başka bir şey', 'uk': 'Щось інше',
                            'bs': 'Nešto drugo', 'ar': 'شيء آخر'}),
    'someone_else': _bks({'de': 'Jemand anderes', 'en': 'Someone else', 'tr': 'Başka biri', 'uk': 'Хтось інший',
                          'bs': 'Neko drugi', 'ar': 'شخص آخر'}),
    'dont_know': _bks({'de': 'Das weiß ich nicht', 'en': 'I don\'t know', 'tr': 'Bilmiyorum', 'uk': 'Не знаю',
                       'bs': 'Ne znam', 'ar': 'لا أعرف'}),
    'quotes': _bks({'de': 'In den Unterlagen steht:', 'en': 'Original quotes from the documents (in German):',
                    'tr': 'Belgelerden orijinal alıntılar (Almanca):',
                    'uk': 'Оригінальні цитати з документів (німецькою):',
                    'bs': 'Originalni citati iz dokumenata (na njemačkom):',
                    'ar': 'اقتباسات أصلية من الوثائق (بالألمانية):'}),
    'unknown': _bks({'de': 'Das weiß ich nicht. Dazu finde ich keine ausreichenden Belege in der Wissensbasis.',
                     'en': 'I don\'t know. I could not find enough reliable sources for this.',
                     'tr': 'Bunu bilmiyorum. Bu konuda yeterince güvenilir kaynak bulamadım.',
                     'uk': 'Я цього не знаю. Достатньо надійних джерел із цього питання не знайдено.',
                     'bs': 'To ne znam. Za to nema dovoljno pouzdanih izvora.',
                     'ar': 'لا أعرف. لم أجد مصادر موثوقة كافية حول هذا الموضوع.'}),
    'step_unknown': _bks({'de': 'Nicht bekannt. Der Lotse sucht ohne diese Angabe weiter.',
                          'en': 'Not known. The Lotse continues without this information.',
                          'tr': 'Bilinmiyor. Lotse bu bilgi olmadan devam ediyor.',
                          'uk': 'Невідомо. Лотсе продовжує без цієї інформації.',
                          'bs': 'Nije poznato. Lotse nastavlja bez ovog podatka.',
                          'ar': 'غير معروف. يواصل Lotse بدون هذه المعلومة.'}),
    'step_answer': _bks({'de': 'Ihre Antwort: „{}“', 'en': 'Your answer: “{}”', 'tr': 'Cevabınız: “{}”',
                         'uk': 'Ваша відповідь: «{}»', 'bs': 'Vaš odgovor: „{}“', 'ar': 'إجابتك: «{}»'}),
    # A clarification the person left behind for another topic: no answer is recorded.
    'step_dropped': _bks({'de': 'Nicht weiter verfolgt: Das Gespräch ging zu einem anderen Anliegen über.',
                          'en': 'Not pursued: the conversation moved on to another concern.',
                          'tr': 'Takip edilmedi: Görüşme başka bir konuya geçti.',
                          'uk': 'Не продовжено: розмова перейшла до іншого питання.',
                          'bs': 'Nije nastavljeno: razgovor je prešao na drugu temu.',
                          'ar': 'لم تتم متابعته: انتقلت المحادثة إلى موضوع آخر.'}),
}

# "I don't know" in every supported language: never offered twice, and it skips an open clarification step.
DONT_KNOW_ANY = re.compile(
    r"wei(ß|ss)\s+(ich\s+)?nicht|unbekannt|keine ahnung|(don'?t|do not) know|not sure|no idea|"
    r'bilmiyorum|emin değilim|ne znam|nije poznato|не знаю|невідомо|لا أعرف', re.I)

# Crisis and emergencies written in another language (German is handled by backend.safety), per language:
# (crisis, emergency, poisoning). The matching language also answers when the message is too short to detect.
_ALARMS = {
    'en': (r"suicid|kill myself|end my life|(don'?t|do not) want to (live|be alive)|want to die|hurt myself",
           r"chest pain|pain in (my|the) chest|can'?t breathe|cannot breathe|unconscious|heavy bleeding|"
           r'bleeding heavily|having a stroke|having a heart attack|seizure',
           r'poison|swallowed .{0,40}(clean|detergent|pills|tablets|medicine|bleach)'),
    'tr': (r'intihar|kendimi öldür|yaşamak istemiyorum|ölmek istiyorum',
           r'göğ(üs|süm)(de)? ağrı|nefes alamıyor|bilinçsiz|baygın|şiddetli kanama|felç geçir|kalp krizi geçir',
           r'zehirlen'),
    'bs': (r'samoubist|ubiti se|ubit ću se|ne želim (više )?(da )?živ|želim (da )?umr',
           r'bol(ovi)? u prsima|ne mogu (da )?dis|bez svijesti|onesvijest|jako krvari|moždani udar',
           r'otrov|progutao|progutala'),
    'uk': (r'суїцид|самогубств|вбити себе|покінчити з собою|не хочу жити|хочу померти',
           r'біль у грудях|не можу дихати|без свідомості|сильна кровотеча|інсульт',
           r'отру|ковтнув|ковтнула'),
    'ar': (r'انتحار|أقتل نفسي|لا أريد أن أعيش|أريد أن أموت',
           r'ألم في الصدر|لا أستطيع التنفس|فاقد الوعي|نزيف شديد|سكتة دماغية',
           r'تسمم|ابتلع'),
}
_ALARMS = {code: tuple(re.compile(p) for p in patterns) for code, patterns in _ALARMS.items()}


def alarm(message: str) -> tuple[str, str | None] | None:
    """(German safety text, language of the alarm words or None for German) for a crisis or emergency."""
    german = safety.immediate_reply(message)
    if german:
        return german, None
    text = message.casefold() if isinstance(message, str) else ''
    for reply, index in ((safety.CRISIS_REPLY, 0), (safety.EMERGENCY_REPLY, 1), (safety.POISONING_REPLY, 2)):
        for code, patterns in _ALARMS.items():
            if patterns[index].search(text):
                return reply, code
    return None


def immediate_reply(message: str) -> str | None:
    """German safety text for a crisis or emergency in any supported language; translate() localises it."""
    found = alarm(message)
    return found[0] if found else None


def translate(german: str | None, language: str) -> str | None:
    """A fixed German safety or route text in the person's language (German if there is no translation)."""
    if german is None or language == 'de':
        return german
    return _SAFETY.get(german, {}).get(language, german)


def text(key: str, language: str) -> str:
    entry = _TEXTS[key]
    return entry.get(language) or entry['de']


def dont_know(language: str) -> str:
    return text('dont_know', language)


def localize_answer(answer, language: str):
    """Fixed parts of a verified answer: the quote intro and 'Das weiß ich nicht'. Quotes stay German originals."""
    if language == 'de' or language not in LANGUAGES:
        return answer
    german = _TEXTS['quotes']['de']
    if answer.antwort.startswith(german):
        answer.antwort = text('quotes', language) + answer.antwort[len(german):]
    elif answer.status == 'nicht_belegt' and answer.antwort.startswith('Das weiß ich nicht.'):
        answer.antwort = text('unknown', language)
    elif answer.status == 'direkt':
        answer.antwort = translate(answer.antwort, language)
    if answer.wegweiser:
        answer.wegweiser = translate(answer.wegweiser, language)
    return answer
