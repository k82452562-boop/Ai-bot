import json
import os
import random
import re
from data_bank import ARABIC_BANK, ARABIZI_MAP, ENGLISH_BANK, NAMES_BANK, SEED_USERNAMES

USED_FILE = "used_usernames.json"


def load_used_usernames() -> set:
    if not os.path.exists(USED_FILE):
        return set()
    try:
        with open(USED_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return {str(x).lower().strip() for x in data}
    except Exception:
        pass
    return set()


def save_used_username(username: str) -> None:
    used = load_used_usernames()
    used.add(username.lower().strip())
    with open(USED_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(used), f, ensure_ascii=False, indent=2)


def to_arabizi(text: str) -> str:
    out = []
    for ch in text.lower():
        if ch in ARABIZI_MAP:
            out.append(ARABIZI_MAP[ch])
        elif ch.isalnum() or ch in "._":
            out.append(ch)
    return "".join(out)


def is_valid_discord_username(username: str) -> bool:
    """يتحقق من مطابقة اليوزر لقواعد دسكورد الرسمية بدقة."""
    if not username or not (2 <= len(username) <= 32):
        return False
    if not re.fullmatch(r"[a-z0-9._]+", username):
        return False
    if ".." in username:
        return False
    if username.startswith(".") or username.endswith("."):
        return False
    return True


def apply_mandatory_format(core: str, fmt_mode: str) -> str:
    """
    يطبق التنسيق الإلزامي المختار:
    - 'dot_wrap': .jdj.
    - 'dot_under': ._jdj
    - 'bot_choice': يختار البوت تنسيقاً مناسباً
    - 'none': بدون تنسيق إضافي
    """
    clean_core = re.sub(r"[^a-z0-9]", "", core.lower())
    if not clean_core:
        clean_core = "x9z"

    if fmt_mode == "dot_wrap":
        return f".{clean_core}."
    if fmt_mode == "dot_under":
        return f"._{clean_core}"
    if fmt_mode == "bot_choice":
        choice = random.choice(["dot_wrap", "dot_under", "plain"])
        if choice == "dot_wrap":
            return f".{clean_core}."
        if choice == "dot_under":
            return f"._{clean_core}"
        return clean_core
    return clean_core


def is_taken_in_guild(guild, username: str) -> bool:
    """يتحقق مما إذا كان اليوزر مستخدماً من قبل عضو في السيرفر الحالي."""
    if guild is None:
        return False
    target = username.lower()
    for member in guild.members:
        if member.name.lower() == target:
            return True
        if member.global_name and member.global_name.lower() == target:
            return True
    return False


async def verify_username_availability(guild, username: str, extra_blocked: set) -> tuple[bool, str]:
    """
    دالة فحص شاملة قبل عرض اليوزر للمستخدم:
    ترجع (مقبول_أم_لا, السبب).
    يمكن لأي أداة AI لاحقاً إضافة فحص خارجي داخل هذه الدالة.
    """
    u = username.lower().strip()
    if not is_valid_discord_username(u):
        return False, "غير مطابق لصيغة دسكورد"
    if u in extra_blocked:
        return False, "مستخدم أو مستبعد مسبقاً"
    if is_taken_in_guild(guild, u):
        return False, "مستخدم داخل السيرفر"
    return True, "صالح وغير مستخدم في السجل"


def _meaning_variations(topic: str) -> list[str]:
    """
    يولد صيغاً متعددة لنفس المعنى أو الكلمة (مثل: وهق، oh8، ظل، برق...).
    """
    t = topic.strip().lower()
    variants = set()

    # تحويل مباشر للمعرب والإنجليزي
    arab_conv = re.sub(r"[^a-z0-9]", "", to_arabizi(t))
    if arab_conv:
        variants.add(arab_conv)

    # لو المستخدم كتب صيغة مثل oh8 أو wh8 أو 3z
    if re.fullmatch(r"[a-z0-9]{2,8}", t):
        variants.add(t)
        # بدائل شائعة للأحرف والأرقام المشابهة في الشكل/النطق
        leet_swaps = {
            "o": ["0", "oh", "u"],
            "0": ["o", "oh"],
            "w": ["v", "wh", "uu"],
            "v": ["w", "wh"],
            "h": ["8", "4"],
            "8": ["h", "q", "gh"],
            "3": ["e", "a", "gh"],
            "9": ["s", "z", "q"],
            "7": ["h", "j"],
            "5": ["kh", "k"],
            "2": ["a", "e"],
        }
        variants.add(t[::-1])
        for idx, ch in enumerate(t):
            if ch in leet_swaps:
                for rep in leet_swaps[ch]:
                    replaced = t[:idx] + rep + t[idx + 1 :]
                    variants.add(re.sub(r"[^a-z0-9]", "", replaced))

    # بحث في القاموس العربي والمعاني
    for ar_word, tags in ARABIC_BANK.items():
        if t in ar_word or ar_word in t or any(t in tag or tag in t for tag in tags):
            conv = re.sub(r"[^a-z0-9]", "", to_arabizi(ar_word))
            if conv:
                variants.add(conv)
                variants.add(conv[:4])
                variants.add(conv[:3] + random.choice(["x", "z", "9", "8", "7"]))

    # بحث في القاموس الإنجليزي والمعاني
    for en_word, tags in ENGLISH_BANK.items():
        if t in en_word or en_word in t or any(t in tag or tag in t for tag in tags):
            clean_en = re.sub(r"[^a-z0-9]", "", en_word)
            if clean_en:
                variants.add(clean_en)
                variants.add(clean_en[:4])

    # بحث في الأسماء واليوزرات الجاهزة
    for name in NAMES_BANK:
        if t in name:
            variants.add(name)
            variants.add(re.sub(r"[^a-z0-9]", "", to_arabizi(name)))

    for seed in SEED_USERNAMES:
        base_seed = re.sub(r"[^a-z0-9]", "", seed)
        if t in base_seed:
            variants.add(base_seed)

    # لو ما لقى مطابقات كافية، يركب صيغ قريبة من الكلمة نفسها
    if not variants:
        seed_base = arab_conv if arab_conv else re.sub(r"[^a-z0-9]", "", t)
        if not seed_base:
            seed_base = "wh8"
        variants.add(seed_base)
        for suffix in ["x", "z", "9", "8", "7", "3", "2", "k", "r"]:
            variants.add(f"{seed_base}{suffix}")
            if len(seed_base) > 2:
                variants.add(f"{seed_base[:-1]}{suffix}")

    return [v for v in variants if 2 <= len(v) <= 12]


async def build_verified_results(
    guild,
    mode: str,
    fmt_mode: str,
    topic: str = "",
    count: int = 10,
) -> list[str]:
    """
    يبني قائمة يوزرات بعد التحقق من صحتها وعدم تكرارها أو استخدامها.
    mode:
      - 'meaning': يولد فقط صيغاً مرتبطة بالمعنى/الكلمة المطلوبة (مثل وهق أو oh8)
      - 'quad_random': يولد يوزرات رباعية (4 أحرف/أرقام صافية) صحيحة بالكامل
      - 'smart': بحث ذكي عام يدمج المعاني والأسماء والكلمات
    """
    used_set = load_used_usernames()
    accepted: list[str] = []
    seen_in_batch: set[str] = set()

    vowels = "aeiou"
    consonants = "bcdfghjklmnpqrstvwxyz"
    digits = "23456789"
    alnum = "abcdefghijklmnopqrstuvwxyz0123456789"

    def gen_quad_core() -> str:
        pattern = random.choice(["cvcv", "cvcc", "c numerals", "c_num"])
        if pattern == "cvcv":
            return f"{random.choice(consonants)}{random.choice(vowels)}{random.choice(consonants)}{random.choice(vowels)}"
        if pattern == "cvcc":
            return f"{random.choice(consonants)}{random.choice(vowels)}{random.choice(consonants)}{random.choice(consonants)}"
        if pattern == "c numerals":
            return f"{random.choice(consonants)}{random.choice(vowels)}{random.choice(consonants)}{random.choice(digits)}"
        return "".join(random.choices(alnum, k=4))

    if mode == "meaning":
        base_variants = _meaning_variations(topic if topic.strip() else "وهق")
        # نولد تنويعات إضافية من الجذور الأساسية لضمان تعدد الطرق لنفس المعنى
        expanded = list(base_variants)
        for base in base_variants:
            for extra in ["", "x", "z", "9", "8", "7", "3", "v", "w", "o"]:
                cand = f"{base}{extra}" if extra else base
                if 2 <= len(cand) <= 10:
                    expanded.append(cand)
        random.shuffle(expanded)

        for core in expanded:
            final_u = apply_mandatory_format(core, fmt_mode)
            if final_u in seen_in_batch:
                continue
            ok, _ = await verify_username_availability(guild, final_u, used_set)
            if ok:
                seen_in_batch.add(final_u)
                accepted.append(final_u)
                if len(accepted) >= count:
                    break

    elif mode == "quad_random":
        attempts = 0
        while len(accepted) < count and attempts < 800:
            attempts += 1
            core = gen_quad_core()
            final_u = apply_mandatory_format(core, fmt_mode)
            if final_u in seen_in_batch:
                continue
            ok, _ = await verify_username_availability(guild, final_u, used_set)
            if ok:
                seen_in_batch.add(final_u)
                accepted.append(final_u)

    else:  # 'smart'
        pool_cores = []
        if topic.strip():
            pool_cores.extend(_meaning_variations(topic))
        for ar_w in random.sample(list(ARABIC_BANK.keys()), k=min(12, len(ARABIC_BANK))):
            pool_cores.append(re.sub(r"[^a-z0-9]", "", to_arabizi(ar_w)))
        for en_w in random.sample(list(ENGLISH_BANK.keys()), k=min(12, len(ENGLISH_BANK))):
            pool_cores.append(en_w)
        for nm in random.sample(NAMES_BANK, k=min(10, len(NAMES_BANK))):
            pool_cores.append(nm)
        for _ in range(25):
            pool_cores.append(gen_quad_core())

        random.shuffle(pool_cores)
        for core in pool_cores:
            final_u = apply_mandatory_format(core, fmt_mode)
            if final_u in seen_in_batch:
                continue
            ok, _ = await verify_username_availability(guild, final_u, used_set)
            if ok:
                seen_in_batch.add(final_u)
                accepted.append(final_u)
                if len(accepted) >= count:
                    break

    return accepted
