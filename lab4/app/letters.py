"""FR-13: витягування документів, дат і дедлайну з тексту листа за правилами. Без мережі й бази."""

import re
from datetime import date

from app.sorting import uk_key

MONTHS = (
    "січня",
    "лютого",
    "березня",
    "квітня",
    "травня",
    "червня",
    "липня",
    "серпня",
    "вересня",
    "жовтня",
    "листопада",
    "грудня",
)
_DATE = re.compile(
    r"\b(?P<iso>\d{4}-\d{2}-\d{2})\b"
    r"|\b(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<y>\d{4})\b"
    rf"|\b(?P<day>\d{{1,2}}) (?P<month>{'|'.join(MONTHS)})(?: (?P<year>\d{{4}}))?\b"
)
# Слова безпосередньо перед датою або в тому самому реченні визначають її роль.
_VALIDITY = re.compile(r"(?:дійсн|чинн)\w*[^.;]*$")
_DEADLINE_BEFORE = re.compile(r"(?:не пізніше|\bстрок\w*|\bтермін\w*|останній день)[^.;,:]{0,60}$")
_NEAR_UNTIL = re.compile(r"(?:\bдо|не пізніше(?: ніж)?)\s*$")
_EVENT = re.compile(r"признач|запрош|запис\w* на|відбудеться|чекаємо вас|співбесід|візит|прийом")

# Документи: канонічна назва → ознака. Точніші назви стоять раніше й «забирають» свій фрагмент.
_DOCUMENTS = (
    ("закордонний паспорт", r"закордонн\w+ паспорт\w*"),
    ("паспорт", r"\bпаспорт\w*"),
    ("атестат", r"\bатестат\w*"),
    ("диплом", r"\bдиплом(?!ат)\w*"),
    ("сертифікат НМТ", r"сертифікат\w* (?:про )?нмт"),
    ("сертифікат", r"\bсертифікат\w*"),
    ("довідка 086/о", r"довідк\w+ (?:форми )?(?:№ ?)?086\S*"),
    ("медична довідка", r"медичн\w+ довідк\w+"),
    ("ідентифікаційний код", r"ідентифікаційн\w+ (?:код|номер)\w*|\bрнокпп\b"),
    ("страховий поліс", r"(?:медичн\w+ )?страхов\w+ поліс\w*|\bполіс\w*|медичн\w+ страх\w+|\bстрахівк\w+"),
    ("виписка з банку", r"виписк\w+ (?:з|із) (?:банк\w*|рахунк\w*)|банківськ\w+ виписк\w+"),
    ("трудова книжка", r"трудов\w+ книжк\w+"),
    ("трудовий договір", r"трудов\w+ догов[оі]р\w*"),
    ("договір про навчання", r"догов[оі]р\w* (?:про|на) навчання"),
    ("договір", r"\bдогов[оі]р\w*"),
    ("свідоцтво про народження", r"свідоцтв\w+ про народження"),
    ("мотиваційний лист", r"мотиваційн\w+ лист\w*"),
    ("лист про зарахування", r"лист\w* про зарахування"),
    ("резюме", r"\bрезюме\b"),
    ("анкета", r"\bанкет\w+"),
    ("заява", r"\bзаяв(?:а|у|и|і|ою)\b"),
    ("квитанція", r"\bквитанці\w+"),
    ("фотографія", r"\bфото(?:графі\w+|картк\w+)?\b"),
)
# «довідка про доходи», «довідка про склад сім’ї»: назву беремо з тексту, до двох слів після «про».
_CERTIFICATE = re.compile(r"\bдовідк\w+ про ([\w’-]+(?: сім’ї| проживання| роботи)?)")

_MISSING = re.compile(r"\bне мо(?:же|жемо|жуть|жна)\b[^.;]*?\bбез ([^.;]+)")

_CATEGORY_SIGNS = {
    "university": r"\bвступ|\bуніверс|\bзарахув|\bприймальн|\bбакалавр|\bмагістр|\bнавчанн|\bстудент|\bдекан|\bфакульт"
    r"|\bгуртожит|\bстипенд|\bабітурієнт",
    "visa": r"\bвіз(?:а|и|і|у|ою)\b|\bвізов|\bконсул|\bпосольс|\bшенген|\bбіометр",
    "employment": r"\bваканс|\bпосад|\bспівбесід|\bроботодав|\bпрацевлашт|\bкадр|\bтрудов|\bкандидат|\bзарплат",
}
# Відправник важливіший за тему: консульство пише про навчання, але це візовий лист.
_SENDERS = {
    "university": r"\bприймальн|\bдеканат|\bуніверситет (?:повідом|отрим|запрош|проси)",
    "visa": r"\bконсул|\bпосольс|\bвізов\w+ центр",
    "employment": r"\bроботодав|\bвідділ\w* кадр",
}
_NO_ACTION = re.compile(
    r"(?:дій|нічого)[^.;]{0,20}не (?:потрібно|треба)|не (?:потрібно|треба)[^.;]{0,20}(?:робити|надсилати|подавати)"
    r"|нічого не змін|завершено|\bзакрито\b|\bвидано\b"
)
_INFORMS = re.compile(r"\bдякуємо\b|\bотримал[иа]\b|\bотриман(?:о|ня)\b|\bзбережемо\b|\bповідомляємо, що\b")
_ACTION = re.compile(
    r"\bпода(?:ти|йте|єте)|\bнад(?:ати|айте|іслати|ішліть)|\bпринес|\bдонес|\bзаповн|\b[оc]плат|\bсплат"
    r"|\bпідпис|\bпідтверд(?:іть|ити)|\bпросим|\bпросить|\bпотріб|\bнеобхідн|\bтреба\b|\bповідомте|\bоновити"
    r"|\bвізьміть|\bбракує|\bвиконайте|\bуточніть|\bвимага"
)


# Латинські літери, які на вигляд збігаються з українськими: «cічня» з латинською c — теж січня.
_LOOKALIKES = str.maketrans("aceiopxyABCEHIKMOPTXY", "асеіорхуАВСЕНІКМОРТХУ")
_MIXED_WORD = re.compile(r"[A-Za-z]*[А-Яа-яІіЇїЄєҐґ][A-Za-zА-Яа-яІіЇїЄєҐґ]*")


def normalize(text):
    text = " ".join(text.replace("ʼ", "’").replace("'", "’").split())
    return _MIXED_WORD.sub(lambda m: m[0].translate(_LOOKALIKES), text)


def _build(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:  # 31.02.2027 — не дата
        return None


def _parse(match, today):
    if match["iso"]:
        return _build(*map(int, match["iso"].split("-")))
    if match["d"]:
        return _build(int(match["y"]), int(match["m"]), int(match["d"]))
    month = MONTHS.index(match["month"]) + 1
    if match["year"]:
        return _build(int(match["year"]), month, int(match["day"]))
    # Рік не вказано: беремо дату, найближчу до сьогодні. Людина має це перевірити.
    years = range(max(today.year - 1, 1), min(today.year + 1, 9999) + 1)
    options = [d for d in (_build(year, month, int(match["day"])) for year in years) if d]
    return min(options, key=lambda d: abs((d - today).days), default=None)


def extract_dates(text, today):
    """Список (дата, роль) у порядку зростання; роль: deadline, event або other."""
    low = normalize(text).lower()
    found = {}
    for match in _DATE.finditer(low):
        value = _parse(match, today)
        if value is None:
            continue
        # Крапки всередині дат не є кінцем речення.
        before = re.split(r"(?<=\D)[.;!?] ", low[: match.start()])[-1]
        if _VALIDITY.search(before):
            kind = "other"
        elif _NEAR_UNTIL.search(before) or _DEADLINE_BEFORE.search(before):
            kind = "deadline"
        elif _EVENT.search(before):
            kind = "event"
        else:
            kind = "other"
        rank = ("deadline", "event", "other")
        if value not in found or rank.index(kind) < rank.index(found[value]):
            found[value] = kind
    return sorted(found.items())


def extract_documents(text):
    low = normalize(text).lower()
    found = set()
    for name, sign in _DOCUMENTS:
        low, count = re.subn(sign, " ", low)
        if count:
            found.add(name)
    found.update("довідка про " + m[1] for m in _CERTIFICATE.finditer(low))
    return sorted(found, key=uk_key)


def required_documents(text):
    """Назви для підсумку: лише те, що справді треба надати, з уточненням, якщо воно є в листі."""
    low = normalize(text).lower()
    names = extract_documents(text)
    # «Не можемо розглянути анкету без довідки»: бракує довідки, а анкета вже є.
    missing = [name for m in _MISSING.finditer(low) for name in extract_documents(m[1])]
    if missing:
        names = sorted(set(missing), key=uk_key)
    receipt = re.search(r"\bквитанці\w+ (про \w+)", low)
    return [f"{name} {receipt[1]}" if name == "квитанція" and receipt else name for name in names]


def is_urgent(text):
    return bool(re.search(r"якнайшвидше|якомога швидше|негайно|невідкладно", normalize(text).lower()))


def detect_category(text):
    low = normalize(text).lower()
    scores = {
        name: len(re.findall(sign, low)) + 3 * bool(re.search(_SENDERS[name], low))
        for name, sign in _CATEGORY_SIGNS.items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] else "other"


def is_informational(text):
    """Лист прямо каже, що дій не потрібно, або лише повідомляє про вже зроблене."""
    low = normalize(text).lower()
    return bool(_NO_ACTION.search(low)) or bool(_INFORMS.search(low)) and not _ACTION.search(low)
