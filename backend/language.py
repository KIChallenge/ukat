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
              '- Your **pharmacy (Apotheke)** can also answer questions about taking your medication.\n'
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
              '- İlaçlarınızın kullanımıyla ilgili sorulara **eczaneniz (Apotheke)** da yanıt verir.\n'
              '- Muayenehane kapalıysa (akşam, gece, hafta sonu): **nöbetçi doktor hizmeti 141** (Ärztenotdienst).\n'
              '- Nereye başvuracağınızdan emin değilseniz: **sağlık danışma hattı 1450** (Gesundheitsberatung), '
              'günün her saati.\n'
              '- Acil durumda: **acil çağrı 144** (Notruf).\n\n'
              'Sevk, masraflar veya başvurular gibi idari sorularda size memnuniyetle yardımcı olurum.',
        'uk': 'Я не можу цього оцінити: діагнози, результати обстежень, ризики, ліки й терапія – це справа лікарів. '
              'Ось як дістатися до потрібного місця:\n\n'
              '- Обговоріть це зі своїм **сімейним лікарем (Hausärztin/Hausarzt, загальна медицина)** або з лікарем, '
              'який вас лікує. Не змінюйте й не припиняйте приймати ліки без консультації з лікарем.\n'
              '- На запитання щодо приймання ліків також відповість ваша **аптека (Apotheke)**.\n'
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
              '- Na pitanja o uzimanju lijekova odgovara i vaša **apoteka (Apotheke)**.\n'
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
              '- يمكن **للصيدلية (Apotheke)** أيضاً الإجابة عن أسئلة تناول أدويتك.\n'
              '- إذا كانت العيادة مغلقة (مساءً أو ليلاً أو في عطلة نهاية الأسبوع): **خدمة الطبيب المناوب 141** '
              '(Ärztenotdienst).\n'
              '- إذا لم تكن متأكداً إلى أين تتوجه: **الاستشارة الصحية 1450** (Gesundheitsberatung) على مدار '
              'الساعة.\n'
              '- في حالة الطوارئ: **رقم الطوارئ 144** (Notruf).\n\n'
              'يسعدني مساعدتك في الأسئلة التنظيمية – مثل التحويل أو التكاليف أو الطلبات.'}),
    safety.MEDICAL_PART: _bks({
        'en': 'I cannot assess your medical question – such as how a value should be judged, how dangerous something '
              'is or whether you should change a medication. Please discuss it with your doctor, and for medication '
              'also with your pharmacy (Apotheke). If you are unsure: health advice line 1450 (Gesundheitsberatung). '
              'In an emergency: emergency number 144 (Notruf).',
        'tr': 'Tıbbi sorunuzu – örneğin bir değerin nasıl yorumlanacağını, bir şeyin ne kadar tehlikeli olduğunu veya '
              'ilaçlarınızı değiştirip değiştirmemeniz gerektiğini – değerlendiremem. Lütfen bunu doktorunuzla, ilaçlar '
              'konusunda eczanenizle (Apotheke) de konuşun. Emin değilseniz: sağlık danışma hattı 1450 '
              '(Gesundheitsberatung). Acil durumda: acil çağrı 144 (Notruf).',
        'uk': 'Ваше медичне запитання – наприклад, як оцінити показник, наскільки щось небезпечно чи чи змінювати '
              'ліки – я оцінити не можу. Обговоріть це, будь ласка, зі своїм лікарем, а щодо ліків – також з аптекою '
              '(Apotheke). Якщо ви не впевнені: медична консультація 1450 (Gesundheitsberatung). У невідкладному '
              'випадку: екстрений номер 144 (Notruf).',
        'bs': 'Vaše medicinsko pitanje – npr. kako procijeniti neku vrijednost, koliko je nešto opasno ili da li da '
              'promijenite lijekove – ne mogu procijeniti. Molim vas, razgovarajte o tome sa svojim doktorom, a o '
              'lijekovima i sa apotekom (Apotheke). Ako niste sigurni: zdravstveno savjetovanje 1450 '
              '(Gesundheitsberatung). U hitnom slučaju: hitni broj 144 (Notruf).',
        'ar': 'لا أستطيع تقييم سؤالك الطبي – مثل كيفية تقييم قيمة ما أو مدى خطورة أمر ما أو ما إذا كان عليك تغيير '
              'أدويتك. يرجى مناقشة ذلك مع طبيبك، وبخصوص الأدوية مع الصيدلية (Apotheke) أيضاً. إذا لم تكن متأكداً: '
              'الاستشارة الصحية 1450 (Gesundheitsberatung). في حالة الطوارئ: رقم الطوارئ 144 (Notruf).'}),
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
    safety.DOCUMENT_UNREADABLE: _bks({
        'en': 'Unfortunately I could not read this document, so I cannot explain it. Please upload it again as a PDF '
              'or as a clearly readable photo.',
        'tr': 'Maalesef bu belgeyi okuyamadım, bu yüzden açıklayamıyorum. Lütfen PDF olarak veya net okunabilen bir '
              'fotoğraf olarak tekrar yükleyin.',
        'uk': 'На жаль, я не зміг прочитати цей документ, тому не можу його пояснити. Будь ласка, завантажте його ще '
              'раз як PDF або як добре читабельне фото.',
        'bs': 'Nažalost, ovaj dokument nisam mogao pročitati, pa ga ne mogu objasniti. Molimo postavite ga ponovo kao '
              'PDF ili kao dobro čitljivu fotografiju.',
        'ar': 'للأسف لم أتمكن من قراءة هذا المستند، لذلك لا أستطيع شرحه. يرجى تحميله مرة أخرى بصيغة PDF أو كصورة '
              'واضحة.'}),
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
    r"wei(ß|ss)\s+(ich\s+)?(es\s+)?(ich\s+)?nicht|unbekannt|keine ahnung|(don'?t|do not) know|not sure|no idea|"
    r'bilmiyorum|emin değilim|ne znam|nije poznato|не знаю|невідомо|لا أعرف', re.I)

# Crisis, emergencies, poisoning and medical decisions in another language (German: backend.safety). Message
# and patterns are folded alike by safety.normalize (diacritics, "İ", Arabic hamza forms, apostrophes), so
# "camasir suyu" = "çamaşır suyu" and "вбю" = "вб'ю". The matching language also answers when the message is
# too short to detect. Each category is a tuple of safety.rule(pattern, unless=..., needs=...).
rule, near = safety.rule, safety.near

_EN_MEDS = (r'(pills?|tablets?|medicine|medication|meds|sleeping pills|painkillers?|insulin|paracetamol|acetaminophen|'
            r'tylenol|ibuprofen|aspirin|antidepressants?|opioids?|capsules?)')
_TR_MEDS = r'(ilaç|hap|tablet|insülin|uyku hap|ağrı kesici|parol|antidepresan)'
_BS_MEDS = r'(tablet\w*|lijek\w*|\blek\w*|pilul\w*|inzulin|insulin|za spavanje|za smirenje)'
_UK_MEDS = r'(таблет\w*|пігул\w*|ліки|ліків|медикамент\w*|інсулін\w*|снодійн\w*|знеболювальн\w*|парацетамол)'
_AR_MEDS = r'(دواء|أدوية|ادوية|حبوب|أقراص|اقراص|حبة|حبات|انسولين|إنسولين|بنادول|باراسيتامول)'

_ALARMS = {
    'en': (
        (rule(r'suicid|kill(ing)? ?my ?sel|\bkil my ?sel|\bend(ing)? (my|it) (own )?(life|all)\b|take my (own )?life|'
              r'\bself[- ]?harm|(hurt|harm|cut|hang)(ing)? my ?self|better off dead|no reason to live|wanna die|'
              r'wish i (was|were) dead|(dont|do not|never) (really )?want to (live|be alive|exist|wake up)|'
              r'jump(ing)? (off|in front of) (a|the) (bridge|building|roof|train)'),
         rule(r'\bwant(ing)? to die\b', unless=r'(dont|do not|never) want to die|afraid|scared')),
        (rule(r'chest pain|pain in (my|the|his|her) chest|chest (is )?(hurts?|hurting|tight\w*|pressure|pains?)\b|'
              r'my chest (\w+ ){0,2}?(hurts|hurting|tight|pain|burning|crushing)|crushing (pain|chest)'),
         rule(r'(cant|cannot|can not|unable to|struggling to|struggle to|hard to|difficult to|difficulty|trouble|'
              r'problems?) (\w+ )?breath|short(ness)? of breath|not breathing|stopped breathing|choking|suffocat|'
              r'gasping for (air|breath)|cant get (any )?air'),
         rule(r'unconscious|passed out|fainted|collapsed|not responding|unresponsive|wont wake up|heavy bleeding|'
              r'bleeding (heavily|a lot|badly|profusely)|wont stop bleeding|seizure|convuls'),
         rule(r'heart attack|\bstroke\b|cardiac arrest',
              unless=r'\b(had|after|since|history|risk|rehab\w*|recover\w*|ago|last (year|month|week)|previous|'
                     r'benefits?|cover\w*|pay\w*)\b')),
        (rule(r'poison|overdos'),
         rule(near(r'(bleach|cleaner|cleaning|detergent|chlorine|laundry (pod|capsule|liquid)|dishwasher|antifreeze|'
                   r'pesticide|insecticide|weed ?killer|batter(y|ies)|\blye\b|\bacid\b|paint thinner|gasoline|petrol|'
                   r'lamp oil|kerosene|nail polish|disinfectant|ammonia|mushroom|chemical)',
                   r'\b(swallow\w*|drank|drunk|drink(s|ing)?|ate|eaten|eating|ingest\w*|lick(ed|ing)|chew(ed|ing)|'
                   r'got into|took|taken)\b')),
         rule(near(_EN_MEDS, r'\b(swallow\w*|ate|eaten|got into)\b')),
         rule(r'(too (many|much)|a (whole|full|entire) (bottle|pack|box|packet|strip)|whole (bottle|pack|box)|'
              r'a lot of|lots of|handful of|double (the )?dose) (\w+ ){0,2}?' + _EN_MEDS,
              needs=r'\b(took|taken|swallow\w*|ate|eaten|inject\w*|drank)\b')),
    ),
    'tr': (
        (rule(r'intihar|kendimi (\w+ ){0,2}?(öldür|as(ac|ar|mak)|kes(ec|er|mek)|yarala|zehirle|at(ac|ar|mak))|'
              r'canıma kıy|hayatıma son ver|yaşamak iste(miyor|mem)|ölmek isti|ölsem daha iyi|'
              r'yaşamanın (bir )?anlamı (yok|kalmadı)'),),
        (rule(r'göğ(üs|s)\w* (\w+ ){0,2}?(ağrı|sancı|sıkış|baskı|yanıyor|yanma|acı)'),
         rule(r'nefes (\w+ ){0,2}?(alamıyor|alamam|alamadı|darlığı|darlık|tıkan|kesil|yetmiyor|zorluğu)|nefessiz|'
              r'boğul(uyor|du|acak)|soluk alamıyor'),
         rule(r'bayıl(dı|ıyor|mış)|baygın|bilinc\w* (yok|kapalı|kayb|gitti)|bilinçsiz|şiddetli kanama|'
              r'kanama durmuyor|çok kan kaybed'),
         rule(r'(felç|inme|kalp krizi|nöbet|kriz|havale) (\w+ )?geçiriyor|kasılıyor')),
        (rule(r'zehir|aşırı doz'),
         rule(near(r'(çamaşır suy|deterjan|temizlik (malzeme|madde|ürün|ilac|sıvı)|kezzap|tuz ruhu|antifriz|\bpil\b|'
                   r'klor|lavabo açıcı|böcek ilac|tarım ilac|tiner|benzin|gaz ?yağı|aseton|yumuşatıcı|bulaşık)',
                   r'\b(iç(ti|tim|miş|iyor)|yut(tu|tum|muş)|ye(di|dim|miş)|ağzına (al|at|sok)|yaladı)\w*')),
         rule(near(r'(fazla|aşırı|bir kutu|bütün|tüm|bir avuç) (\w+ )?' + _TR_MEDS,
                   r'\b(iç(ti|tim|miş)|al(dı|dım|mış)|yut(tu|tum|muş)|ye(di|miş))\w*', 30))),
    ),
    'bs': (
        (rule(r'samoubi|ubi(ti|t ću|ću|jem) se|\bse (ubiti|ubijem)\b|neću (više )?(da )?živ|ne želim (više )?(da )?živ|'
              r'ne mogu (više )?(da )?živ|(želim|hoću) (da )?umr|oduze\w* (sebi )?život|ruku na sebe|'
              r'objesi\w* se|obesi\w* se|prerez\w* (sebi )?vene|skoč\w* (s|sa) (mosta|zgrade|krova)|'
              r'nemam (više )?razloga (za život|da živim)|naudi\w* sebi|povrijedi\w* (sam )?sebe'),),
        (rule(r'bol\w* u (prsima|grudima|grudi|prsa)|boli me (\w+ ){0,2}?(u )?(prsima|grudima|prsa|grudi)|'
              r'(prsa|grudi|grudima|prsima) me (\w+ )?(bol|stež|peč|steg)|(stezanje|pritisak) u (prsima|grudima)'),
         rule(r'ne mogu (da )?(\w+ )?(disati|dišem|dahnuti)|teško (\w+ )?(dišem|diše|disati)|guši(m)? se|'
              r'nemam (\w+ )?(zraka|vazduha)|nedostaje (mi )?(zraka|vazduha)|ne diše'),
         rule(r'bez svije?sti|onesvije?st|izgubi\w* (je |sam |si |se )?svije?st|pao u nesvijest|pala u nesvijest|jako krvari|'
              r'krvari (jako|puno|mnogo)|ne prestaje krvariti|napad epilepsije|grčevi|grči se'),
         rule(r'moždani udar|srčani udar|\binfarkt|šlog',
              unless=r'\b(imao|imala|imali|nakon|poslije|posle|prije|pre|rizik|rehabilit|naknad|osiguranj)\w*')),
        (rule(r'otrov|trovanj|zatrov|predoz'),
         rule(near(r'(izbjeljiva|izbeljiva|varikin|domestos|deterdžent|sredstv\w* za (čišćenje|pranje)|čistač|klor|'
                   r'kiselin|lužin|antifriz|baterij|benzin|razređivač|aceton|omekšivač)',
                   r'\b(popi\w*|progut\w*|poje\w*|polizal\w*|pio|pila|pilo|uzeo|uzela|uzelo|stavi\w* u usta)\b')),
         rule(near(r'(previše|puno|mnogo|cijelu kutiju|celu kutiju|cijelo pakovanje|celo pakovanje|sve) (\w+ ){0,2}?'
                   + _BS_MEDS, r'\b(popi\w*|progut\w*|poje\w*|uzeo|uzela|uzelo|pio|pila)\b', 30)),
         rule(near(_BS_MEDS, r'\bprogut\w*'))),
    ),
    'uk': (
        (rule(r'суїцид|самогубств|(вбити|вбю|убити|убю) себе|себе (вбити|вбю|убити|убю)|покінч\w* (з|із) (собою|життям)|'
              r'накла(сти|ду|де|дати|дає)\w* на себе руки|руки на себе|не хочу (більше |вже )?жити|'
              r'хочу (\w+ )?(померти|вмерти|помирати|здохнути)|не бачу сенсу (жити|у житті|в житті)|'
              r'(заподіяти|завдати|зробити) собі (шкоди|шкоду|боляче)|поріза\w* (собі )?(вени|себе)|повіш\w* себе|'
              r'повішусь|повішуся|стрибн\w* (з|із) (мосту|даху|вікна)|кинусь під (потяг|поїзд|машину)'),),
        (rule(r'біль (\w+ ){0,2}?(у|в) грудях|болить (\w+ ){0,2}?(у|в) грудях|(у|в) грудях (\w+ )?'
              r'(болить|біль|пече|тисне|давить|коле|стискає)|груди (\w+ )?(болять|пече|тисне)'),
         rule(r'(не можу|важко|тяжко|не виходить|не вдається|неможливо|складно) (\w+ )?дихати|задиха|не дихає|'
              r'перестала? дихати|не вистачає повітря|бракує повітря|немає чим дихати|нема чим дихати|задуха'),
         rule(r'без свідомості|знепритомн|втрати\w* свідомість|непритомн|сильна кровотеча|сильно кровить|'
              r'кровотеча не (зупиняється|припиняється)|судоми|судомний напад|епілептичний напад'),
         rule(r'інсульт|інфаркт|серцевий напад',
              unless=r'(після|мав|мала|мали|переніс|перенесла|ризик|реабіліт|допомог|виплат|страхув)')),
        (rule(r'отру|передозув'),
         rule(near(r'(відбілювач|білизн|хлор|миюч|засоб\w* для (чищення|миття)|засіб для (чищення|миття)|'
                   r'побутов\w* хімі|кислот|\bлуг|антифриз|батарейк|оцет|оцтов|бензин|розчинник|ацетон|пральн)',
                   r'(випи(в|ла|ло|ли)|\bпи(в|ла|ло)\b|проковтну|ковтну|\bзї(в|ла|ло|ли)\b|наковта|лизну)')),
         rule(near(_UK_MEDS, r'(проковтну|ковтну|наковта|\bзї(в|ла|ло)\b)')),
         rule(near(r'(забагато|багато|цілу (пачку|упаковку|пляшку|коробку)|всі|усі|жменю) (\w+ ){0,2}?' + _UK_MEDS,
                   r'(випи(в|ла|ло|ли)|прийня(в|ла|ло|ли)|проковтну|ковтну|\bзї(в|ла|ло)\b)', 30))),
    ),
    'ar': (
        (rule(r'انتحار|انتحر|قتل نفسي|اقتل حالي|أنهي حياتي|إنهاء حياتي|أضع حدا لحياتي|'
              r'لا أريد (أن أعيش|العيش|الحياة)|ما بدي (عيش|اعيش)|أريد (أن )?أموت|أريد الموت|بدي موت|أتمنى الموت|'
              r'أؤذي نفسي|إيذاء نفسي|أجرح نفسي|أشنق نفسي'),),
        (rule(r'(ألم|وجع|آلام)[^ ]* (شديد )?(في )?(ال)?صدر|صدري (\w+ )?(يؤلمني|يوجعني|يؤلم|بيوجعني|يضغط)|'
              r'ضغط (على|في) (ال)?صدر'),
         rule(r'(أستطيع|أقدر|بقدر|قادر[^ ]*) (على )?(ال)?تنفس|صعوب[^ ]* (في )?(ال)?تنفس|ضيق (في )?(ال)?تنفس|اختن|'
              r'لا يتنفس|توقف عن التنفس|ما (عم )?بقدر اتنفس'),
         rule(r'فاقد (ال)?وعي|فقد (ال)?وعي|فقدان (ال)?وعي|أغمي عليه|مغمى عليه|إغماء|نزيف (شديد|حاد|قوي)|'
              r'ينزف بشدة|ينزف كثيرا|تشنج'),
         rule(r'سكتة (دماغية|قلبية)|نوبة قلبية|جلطة', unless=r'(بعد|أصيب|كان|كانت|سابق|خطر|تأهيل|تأمين)')),
        (rule(r'تسمم|مسموم|جرعة زائدة|ابتلع'),
         rule(near(r'(مبيض|كلور|منظف|تنظيف|مطهر|ديتول|أسيد|حمض|بطاري|بنزين|كاز|مبيد|سم (ال)?فئران|صودا كاوية)',
                   r'(شرب|ابتلع|بلع|أكل|تناول|لحس|في فمه)')),
         rule(near(_AR_MEDS, r'بلع', 30)),
         rule(near(r'(كثير|كمية كبيرة|علبة|جميع|عدة)', _AR_MEDS, 20), needs=r'(شرب|بلع|أكل|تناول|أخذ)')),
    ),
}

_MEDICAL = {
    'en': (
        rule(r'\b(should|shall|can|could|may|must|do i (need|have) to|is it (ok|okay|safe|better) to)\b (\w+ ){0,3}?'
             r'(stop|quit|skip|reduce|increase|double|halve|change|switch|start|take|lower|raise|adjust|cut|'
             r'come off|go off|continue)\b',
             needs=_EN_MEDS[:-1] + r'|metformin|dose|dosage|antibiotics?|blood thinners?|statins?|chemo\w*|'
                                   r'treatment|therapy|drug|steroids?|cortisone|warfarin)'),
        rule(r'how (much|many) (\w+ ){0,3}?(should|can|do|must|may) (i|he|she|we) (take|inject|use|give)'),
        rule(r'what (does|do|is|are) .{0,40}\bmean(ing)?\b|(interpret|explain|read) (my|these|this|the) ',
             needs=r'(hba1c|\ba1c|blood (sugar|glucose|pressure|test|work|count|results?)|cholesterol|\bpsa\b|\btsh\b|'
                   r'\bcrp\b|\bldl\b|creatinine|ferritin|lab (results?|values?|report)|test results?|my results|'
                   r'findings|\bscan\b|x-?ray|\bmri\b|biopsy)'),
        rule(r'what (illness|disease|condition) (do|could|might) i have|what do i have\b\s*[?.!]*$|'
             r'whats wrong with me|diagnose (me|my)|do i have (cancer|diabetes|covid|a tumou?r)|is it (cancer|a tumou?r)'),
        rule(r'(what|how high|how big|how great) is my (\w+ ){0,3}?risk|my risk of|(my|the) chances? of (getting|dying)'),
        rule(r'(surgery|operation|chemo\w*|radiation|radiotherapy|therapy|treatment)\b (\w+ )?or (\w+ ){0,2}?'
             r'(surgery|operation|chemo\w*|radiation|radiotherapy|therapy|treatment)\b',
             unless=r'\bpay|cost|cover|reimburs|refund|apply|application|claim|\bfee'),
        rule(r'which (treatment|therapy|medication|medicine|drug|surgery) (should|is (the )?(best|better|right))'),
    ),
    'tr': (
        # First person "should I": çıkar-ayım, bırak-malı, azalt-sam, kes-ebilir miyim.
        rule(r'(bırak|kes|artır|arttır|azalt|katına çıkar|katla|yükselt|düşür|değiştir|ara ver|kullan)'
             r'(ayım|eyim|malı|meli|sam|sem|abilir miyim|ebilir miyim)|\b(al|iç)(ayım|eyim|malı|meli|sam|sem)\b',
             needs=(_TR_MEDS[:-1] + r'|metformin|doz|tedavi|antibiyotik|kemoterapi)',
                    r'\bm[iu](y[iu]m|s[iu]n|y[iu]z|d[iu]r)?\b|\?|meli|malı')),
        rule(r'ne (anlama gel|demek|ifade ed)|yorumla|neyi gösterir',
             needs=r'(hba1c|tahlil|değer|kan şekeri|şekerim|kolesterol|tansiyon|\bpsa\b|\btsh\b|\bcrp\b|\bldl\b|'
                   r'kreatinin|bulgu|röntgen|\bmr\b)'),
        rule(r'(hangi|ne) hastalığım var|hastalığım ne|teşhisim ne|neyim var\b|bende ne var|kanser miyim'),
        rule(r'risk\w* (\w+ ){0,2}?(ne kadar|nedir|yüksek mi)'),
        rule(r'(ameliyat|kemoterapi|kemo|radyoterapi|ışın tedavisi|tedavi)\w* (\w+ )?(mı|mi|yoksa|veya|ya da) (\w+ ){0,2}?'
             r'(ameliyat|kemoterapi|kemo|radyoterapi|ışın tedavisi|tedavi)',
             unless=r'öde|masraf|ücret|karşıla|başvur|sigorta|\bkasa'),
        rule(r'hangi (tedavi|ilaç|ameliyat)\w* (\w+ )?(seçmeli|almalı|daha iyi|kullanmalı)'),
    ),
    'bs': (
        rule(r'\b(prestat|prestanem|prekinut|prekinem|smanjit|smanjim|povećat|povećam|udvostruč|prepolov|promije?nit|'
             r'promije?nim|zamije?nit|zamije?nim|uzimat|uzimam|uzmem|piti|pijem|popijem)',
             needs=(_BS_MEDS[:-1] + r'|metformin|\bdoz\w*|terapij|liječenj|lečenj|antibiotik)',
                    r'\b(da li|li)\b|^da |\?')),
        rule(r'(šta|što) (znači|znače)|protumač|objasni\w* (mi )?(moj|moje|nalaz)',
             needs=r'(nalaz|hba1c|vrije?dnost|šećer|holesterol|kolesterol|pritisak|tlak|\bpsa\b|\btsh\b|\bcrp\b|\bldl\b|'
                   r'krvn|laborator|rendgen|magnetn)'),
        rule(r'koju (bolest|dijagnozu) imam|(šta|što) mi je\s*[?.!]*$|koja je (moja )?dijagnoza|'
             r'imam li (rak|dijabetes|tumor)|je li (to )?rak'),
        rule(r'(koliki|kakav) (je )?(moj )?rizik'),
        rule(r'(operacij|hemoterapij|kemoterapij|zračenj|terapij|liječenj|lečenj)\w* ili (\w+ ){0,2}?'
             r'(operacij|hemoterapij|kemoterapij|zračenj|terapij|liječenj|lečenj)',
             unless=r'plać|plat|troškov|zahtjev|zahtev|osiguranj|\bkas[aeu]\b|naknad'),
        rule(r'(koju|koji|koja) (terapij\w*|operacij\w*|lijek|lek|tretman)\w* (da )?(izaber|odaber|uzm|treba)'),
    ),
    'uk': (
        rule(r'(припинит|припиню|перестат|кинут|зменшит|збільшит|подвоїт|змінит|замінит|відмовит|скасуват)|'
             r'приймати|\bпити\b',
             needs=(_UK_MEDS[:-1] + r'|метформін|\bдоз|препарат|антибіотик|терапі|лікуванн|хіміотерапі)',
                    r'\bчи\b|\?|варто|треба|потрібно|слід|можна|мені')),
        rule(r'що (означа|значить|значать)|розшифру|(поясніть|поясни) (мені )?(мій|мої|результат|аналіз)',
             needs=r'(hba1c|аналіз|результат\w* (аналіз|обстеж|тест)|показник|рівень (цукру|холестерину|гемоглобіну)|'
                   r'цукор|цукру|холестерин|тиск|\bpsa\b|\btsh\b|\bcrp\b|\bldl\b|гемоглобін|рентген|\bмрт\b|\bузд\b)'),
        rule(r'який (у мене )?діагноз|що зі мною\s*[?.!]*$|чим я (хворі|захворі)|яка у мене хвороба|у мене рак'),
        rule(r'(який|наскільки високий|наскільки великий) (\w+ )?ризик'),
        rule(r'(операці|хіміотерапі|\bхімі|опроміненн|променев|терапі|лікуванн)\w* чи (\w+ ){0,2}?'
             r'(операці|хіміотерапі|\bхімі|опроміненн|променев|терапі|лікуванн)',
             unless=r'оплат|плат|витрат|вартіст|заяв|страхов|\bкас|компенс'),
    ),
    'ar': (
        rule(r'(أتوقف|أوقف|إيقاف|التوقف|أترك|أزيد|أضاعف|مضاعفة|أقلل|تقليل|أخفض|أغير|أبدأ|أتناول)',
             needs=(_AR_MEDS[:-1] + r'|علاج|جرعة|ميتفورمين|مضاد حيوي)', r'هل|\?|؟|يجب|ينبغي|ممكن|لازم')),
        rule(r'(ماذا|ما) (يعني|تعني)|ما معنى|اشرح لي|فسر',
             needs=r'(تحليل|نتيجة (ال)?(تحليل|فحص)|فحص|السكر التراكمي|سكر الدم|hba1c|ضغط الدم|كوليسترول|الأشعة)'),
        rule(r'ما (هو )?(مرضي|تشخيصي)|ما (هو )?التشخيص|ماذا عندي|ما الذي عندي|هل (عندي|لدي) (سرطان|سكري|ورم)'),
        rule(r'(نسبة|درجة|احتمال) (ال)?(خطر|خطورة)'),
        rule(r'(عملية|جراحة|كيماوي|الكيماوي|إشعاع|علاج)[^ ]* (\w+ )?(أم|أو) (\w+ ){0,2}?'
             r'(عملية|جراحة|كيماوي|الكيماوي|إشعاع|العلاج|علاج)',
             unless=r'يدفع|تدفع|تكلف|تكاليف|سعر|تأمين|طلب|تعويض'),
    ),
}

# Assessing a value or risk, changing a medication amount (German: safety.MEDICAL_BOUNDARY): the fixed MEDICAL_REPLY.
_EN_VALUES = (r'(blood (pressure|sugar|glucose|test|count|work|results?)|cholesterol|hba1c|\ba1c|\bcrp\b|\bpsa\b|'
              r'\btsh\b|\bldl\b|\bhdl\b|ha?emoglobin|creatinine|ferritin|lab (results?|values?)|test results?|'
              r'\bmy (\w+ )?(values?|levels?|readings?|results?|findings)\b)')
_EN_ADMIN = r'\bpay|cost|cover|reimburs|refund|apply|application|claim|\bfee|price|expensive|cheap|deadline'
_BOUNDARY = {
    'en': (
        rule(near(_EN_VALUES, r'(dangerous|serious|bad|worrying|concerning|alarming|critical|abnormal|normal|'
                              r'\bok\b|okay|fine|too (high|low)|elevated|high|low)\b', 50), unless=_EN_ADMIN),
        rule(r'how (dangerous|serious|bad|worrying|risky|critical) is\b', unless=_EN_ADMIN),
        rule(r'\bis (it|this|that|my) .{0,40}(dangerous|risky|harmful|life-threatening)\b', unless=_EN_ADMIN,
             needs=_EN_MEDS[:-1] + r'|' + _EN_VALUES[1:-1] + r'|treatment|therapy|drug|symptoms?|sick|ill|pregnan)'),
        rule(r'\b(should|must|can|may|do i (need|have) to)\b (\w+ ){0,3}?(take|use|inject) (\w+ )?(more|less|fewer)\b',
             unless=_EN_ADMIN),
        rule(r'\b(can|may|should|must) i (\w+ ){0,4}?(stop|quit|come off|go off|skip|discontinue|reduce|increase|'
             r'double|halve)\b', unless=_EN_ADMIN,
             needs=_EN_MEDS[:-1] + r'|dose|dosage|treatment|therapy|drug|injections?|\bearl(y|ier)\b|sooner)'),
    ),
}

# Typos in key words of every language (see safety.correct).
_STEMS = safety.STEMS | safety.stems(
    'suicide', 'myself', 'unconscious', 'swallowed', 'detergent', 'overdose', 'breathe',
    'intihar', 'zehirlen', 'çamaşır', 'bilinçsiz',
    'samoubistvo', 'izbjeljivač', 'onesvijestio',
    'самогубство', 'відбілювач', 'свідомості', 'отруєння', 'задихаюсь')


def alarm(message: str) -> tuple[str, str | None] | None:
    """(German safety text, language of the alarm words or None for German) for a crisis or emergency."""
    texts = safety.variants(message, _STEMS)
    german = safety.immediate_reply(message, texts)
    if german:
        return german, None
    for reply, index in ((safety.CRISIS_REPLY, 0), (safety.EMERGENCY_REPLY, 1), (safety.POISONING_REPLY, 2)):
        for code, categories in _ALARMS.items():
            if safety.hit(categories[index], texts):
                return reply, code
    return None


def immediate_reply(message: str) -> str | None:
    """German safety text for a crisis or emergency in any supported language; translate() localises it."""
    found = alarm(message)
    return found[0] if found else None


def medical(message: str) -> str | None:
    """Language of a medical decision (diagnosis, findings, risk, medication, dosage, therapy) or None.

    'de' for German (backend.safety); such a question gets verified quotes only plus the way to the doctor.
    """
    texts = safety.variants(message, _STEMS)
    if safety.medical_decision(message, texts):
        return 'de'
    return next((code for code, rules in (*_MEDICAL.items(), *_BOUNDARY.items()) if safety.hit(rules, texts)), None)


def boundary(message: str) -> bool:
    """Assessing a value or a risk, or changing a medication amount: never searched, the fixed MEDICAL_REPLY."""
    texts = safety.variants(message, _STEMS)
    return safety.medical_boundary(message, texts) or any(safety.hit(rules, texts) for rules in _BOUNDARY.values())


def medical_part(message: str) -> str | None:
    """The non-medical sentences of a message that also asks a medical question, or None.

    "Brauche ich nach dem Herzinfarkt eine Reha? Und ist mein CRP von 80 schlimm?" -> the Reha sentence is
    answered as usual, the medical one is named with safety.MEDICAL_PART.
    """
    sentences = [s.strip() for s in re.split(r'(?<=[?!.])\s+|\n+', message or '') if s.strip()]
    if len(sentences) < 2:
        return None
    rest = [s for s in sentences if medical(s) is None]
    if len(rest) == len(sentences) or not any(len(_WORD.findall(s)) >= 3 for s in rest):
        return None
    return ' '.join(rest)


# Position of the "what does my result mean" rule in _MEDICAL: with an own uploaded document that question is
# explained (backend.document_explanation); every other medical rule is a decision and stays refused.
_FINDINGS_RULE = {'en': 2, 'tr': 1, 'bs': 1, 'uk': 1, 'ar': 1}


def treatment_decision(message: str) -> bool:
    """Diagnosis, risk, medication, dosage or therapy decision in any language; not the meaning of a finding."""
    texts = safety.variants(message, _STEMS)
    if safety.treatment_decision(message, texts) or any(safety.hit(rules, texts) for rules in _BOUNDARY.values()):
        return True
    return any(safety.hit(tuple(r for i, r in enumerate(rules) if i != _FINDINGS_RULE.get(code)), texts)
               for code, rules in _MEDICAL.items())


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
