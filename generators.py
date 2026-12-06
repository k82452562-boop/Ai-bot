import random

_BASE_WORDS = [
    "مغامره", "تحدي", "بطوله", "اسطوره", "انتصار", "سيطره", "تكتيك", "محترف",
    "تركيز", "سرعه", "ميدان", "قنص", "هجوم", "دفاع", "خريطه", "شخصيه",
    "مستوى", "جائزه", "منافسه", "حماس", "انطلاقه", "عاصفه", "برق", "رعد",
    "ظلام", "شفق", "فجر", "سحاب", "محيط", "صحراء", "جبل", "وادي",
    "قلعه", "حصن", "سيف", "درع", "سهم", "قوس", "تاج", "صولجان",
    "كوكب", "مجره", "نيزك", "شهاب", "قمر", "نجم", "مدار", "افق",
    "شفرات", "نظام", "خوارزميه", "محرك", "منصه", "شبكه", "اتصال", "بروتوكول",
    "الرياض", "جده", "الدمام", "الخبر", "ابها", "العلا", "نيوم", "الطائف",
    "صقر", "شاهين", "نمر", "فهد", "ذئب", "اسد", "غزال", "مها"
]

_PREFIXES = ["", "ال", "سـ", "بـ"]
_SUFFIXES = ["", "ي", "ين", "ات", "ه"]


class UniquePool:
    def __init__(self, items: list):
        self._source = list(items)
        self._bag: list = []
        self._seen_signatures: set[str] = set()

    def next_item(self):
        if not self._bag:
            self._bag = list(self._source)
            random.shuffle(self._bag)
        item = self._bag.pop()
        sig = str(item)
        if sig in self._seen_signatures and len(self._seen_signatures) >= len(self._source):
            self._seen_signatures.clear()
        self._seen_signatures.add(sig)
        return item


_WORD_POOL = UniquePool(_BASE_WORDS)
_USED_COMBINATIONS: set[str] = set()


def next_unique_word() -> str:
    for _ in range(80):
        base = _WORD_POOL.next_item()
        candidate = base if len(_USED_COMBINATIONS) < 45 else f"{random.choice(_PREFIXES)}{base}{random.choice(_SUFFIXES)}"
        candidate = candidate.strip()
        if candidate and candidate not in _USED_COMBINATIONS:
            _USED_COMBINATIONS.add(candidate)
            return candidate
    _USED_COMBINATIONS.clear()
    return _WORD_POOL.next_item()


_FLAGS = [
    ("🇸🇦", "السعودية"), ("🇦🇪", "الامارات"), ("🇰🇼", "الكويت"), ("🇶🇦", "قطر"),
    ("🇧🇭", "البحرين"), ("🇴🇲", "عمان"), ("🇪🇬", "مصر"), ("🇯🇴", "الاردن"),
    ("🇲🇦", "المغرب"), ("🇩🇿", "الجزائر"), ("🇹🇳", "تونس"), ("🇱🇧", "لبنان"),
    ("🇮🇶", "العراق"), ("🇯🇵", "اليابان"), ("🇰🇷", "كوريا الجنوبية"), ("🇧🇷", "البرازيل"),
    ("🇦🇷", "الارجنتين"), ("🇩🇪", "المانيا"), ("🇫🇷", "فرنسا"), ("🇮🇹", "ايطاليا"),
    ("🇪🇸", "اسبانيا"), ("🇬🇧", "بريطانيا"), ("🇨🇦", "كندا"), ("🇺🇸", "امريكا"),
    ("🇹🇷", "تركيا"), ("🇳🇱", "هولندا"), ("🇸🇪", "السويد"), ("🇨🇭", "سويسرا"),
]
_FLAG_POOL = UniquePool(_FLAGS)


def next_unique_flag() -> tuple[str, str]:
    return _FLAG_POOL.next_item()


_EMOJIS = [
    ("👑 🦁", "ملك الغابة"), ("🔥 🧊", "نار وثلج"), ("⚽ 🏆", "كاس العالم"),
    ("🕵️ 🔍", "محقق"), ("🚀 🌙", "رحلة القمر"), ("⚡ ⛈️", "عاصفة رعدية"),
    ("🎮 🕹️", "العاب فيديو"), ("💻 🖥️", "حاسب الي"), ("🌊 ⛵", "رحلة بحرية"),
    ("🏜️ 🐪", "الصحراء"), ("🌌 🪐", "الفضاء"), ("🎯 🏆", "الهدف الذهبي"),
    ("🔑 🔒", "قفل ومفتاح"), ("⏳ ⌛", "مرور الوقت"), ("🛡️ ⚔️", "معركة"),
]
_EMOJI_POOL = UniquePool(_EMOJIS)


def next_unique_emoji() -> tuple[str, str]:
    return _EMOJI_POOL.next_item()


_COLORS = [
    ("⬛", "اسود"), ("⬜", "ابيض"), ("🟥", "احمر"), ("🟦", "ازرق"),
    ("🟩", "اخضر"), ("🟨", "اصفر"), ("🟧", "برتقالي"), ("🟪", "بنفسجي"),
    ("🟫", "بني"), ("🩷", "وردي"), ("🩶", "رمادي"),
]
_COLOR_POOL = UniquePool(_COLORS)


def next_unique_color() -> tuple[str, str]:
    return _COLOR_POOL.next_item()


_REVEALS = [
    ("أسرع حيوان بري على الإطلاق", "الفهد"),
    ("أكبر كوكب في المجموعة الشمسية", "المشتري"),
    ("عاصمة المملكة العربية السعودية", "الرياض"),
    ("أطول نهر في العالم", "النيل"),
    ("جهاز يقيس درجة الحرارة", "ميزان الحرارة"),
    ("معدن ثمين لونه أصفر لامع", "الذهب"),
    ("أقرب كوكب إلى الشمس", "عطارد"),
    ("أعمق نقطة في محيطات الأرض", "خندق ماريانا"),
]
_REVEAL_POOL = UniquePool(_REVEALS)


def next_unique_reveal() -> tuple[str, str]:
    return _REVEAL_POOL.next_item()


_FIXES = [
    ("الريااض", "الرياض"), ("دسكوردد", "دسكورد"), ("مغاامره", "مغامره"),
    ("انتصاار", "انتصار"), ("برمججه", "برمجه"), ("بطولهه", "بطوله"),
    ("اسطووره", "اسطوره"), ("سيطرهه", "سيطره"), ("تكتييك", "تكتيك"),
]
_FIX_POOL = UniquePool(_FIXES)


def next_unique_fix() -> tuple[str, str]:
    return _FIX_POOL.next_item()


_USED_MATH: set[str] = set()


def next_unique_math() -> tuple[str, int]:
    for _ in range(100):
        op = random.choice(["+", "-", "*"])
        if op == "*":
            a = random.randint(5, 19)
            b = random.randint(4, 15)
            ans = a * b
        elif op == "+":
            a = random.randint(18, 140)
            b = random.randint(12, 120)
            ans = a + b
        else:
            a = random.randint(40, 180)
            b = random.randint(10, a - 5)
            ans = a - b
        expr = f"{a} {op} {b}"
        if expr not in _USED_MATH:
            _USED_MATH.add(expr)
            return expr, ans
    _USED_MATH.clear()
    return "12 + 8", 20
