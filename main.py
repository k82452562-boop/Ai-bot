import os
import re
import random
import discord
from discord.ext import commands
from data_bank import ARABIZI_MAP, ARABIC_BANK, NAMES_BANK, ENGLISH_BANK, SEED_USERNAMES

intents = discord.Intents.default()
intents.message_content = True


class UsernameBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=".", intents=intents)

    async def setup_hook(self):
        self.add_view(MainUsernamesView())


bot = UsernameBot()


def to_arabizi(text: str) -> str:
    out = []
    for ch in text.lower():
        if ch in ARABIZI_MAP:
            out.append(ARABIZI_MAP[ch])
        elif ch.isalnum() or ch in "._":
            out.append(ch)
    return "".join(out)


def load_external_words() -> list:
    extra = []
    for filename in ["custom_words.txt", "custom_names.txt", "custom_users.txt"]:
        if os.path.exists(filename):
            with open(filename, "r", encoding="utf-8") as f:
                for line in f:
                    word = line.strip().lower()
                    if word:
                        extra.append(word)
    return extra


def clean_discord_username(candidate: str) -> str:
    cleaned = re.sub(r"[^a-z0-9._]", "", candidate.lower())
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    cleaned = cleaned.strip(".")
    return cleaned


def parse_smart_query(query: str) -> dict:
    q = query.lower().strip()

    length = None
    match = re.search(r"\b([2-9]|10)\s*(حرف|حروف|احرف|طول)?\b", q)
    if match:
        val = int(match.group(1))
        if 2 <= val <= 10:
            length = val

    wants_arabizi = any(k in q for k in ["معرب", "عربي", "ارقام", "أرقام", "2", "3", "5", "7", "8", "9"])
    wants_name = any(k in q for k in ["اسم", "اسامي", "أسماء", "name"])
    wants_symbols = any(k in q for k in ["رمز", "رموز", "نقطة", "شرطة", "_", "."])

    stopwords = {
        "ابي", "ابغى", "ابغي", "اريد", "يوزر", "يوزرات", "اسم", "اسامي", "أسماء",
        "حرف", "حروف", "احرف", "معرب", "انقليزي", "انجليزي", "بمعنى", "له", "معنى",
        "او", "و", "في", "عن", "من", "الى", "على", "بطريقة", "شكل", "خفيف", "قوي",
        "جدا", "جدااا", "ابحث", "طلع", "لي", "ابيه", "يكون"
    }

    tokens = [re.sub(r"[^\w\u0600-\u06FF]", "", w) for w in q.split()]
    keywords = [t for t in tokens if t and t not in stopwords and not t.isdigit()]

    return {
        "length": length,
        "wants_arabizi": wants_arabizi,
        "wants_name": wants_name,
        "wants_symbols": wants_symbols,
        "keywords": keywords
    }


def smart_ai_search(query: str, limit: int = 15) -> list:
    parsed = parse_smart_query(query)
    target_len = parsed["length"]
    keywords = parsed["keywords"]
    extra_items = load_external_words()

    candidates = []
    seen = set()

    def add_candidate(raw_user: str, base_score: int, reason: str):
        u = clean_discord_username(raw_user)
        if not u or len(u) < 2 or u in seen:
            return
        score = base_score
        if target_len is not None:
            diff = abs(len(u) - target_len)
            if diff == 0:
                score += 40
            elif diff == 1:
                score += 15
            else:
                score -= diff * 12

        if parsed["wants_arabizi"] and any(ch.isdigit() for ch in u):
            score += 20
        if parsed["wants_symbols"] and ("_" in u or "." in u):
            score += 15

        seen.add(u)
        candidates.append((score, u, reason))

    for ar_word, tags in ARABIC_BANK.items():
        arab_u = to_arabizi(ar_word)
        matched = False
        reason = f"معرب كلمة ({ar_word})"

        for kw in keywords:
            if kw in ar_word or any(kw in t for t in tags):
                matched = True
                reason = f"مطابق للمعنى ({ar_word})"
                break

        if matched or parsed["wants_arabizi"]:
            add_candidate(arab_u, 75 if matched else 50, reason)
            if target_len and len(arab_u) != target_len:
                if len(arab_u) < target_len:
                    padded = arab_u + "".join(random.choices("2345789x", k=target_len - len(arab_u)))
                    add_candidate(padded, 65 if matched else 40, f"معرب معدل للطول ({ar_word})")
                else:
                    add_candidate(arab_u[:target_len], 65 if matched else 40, f"معرب مختصر ({ar_word})")

    for en_word, tags in ENGLISH_BANK.items():
        matched = False
        reason = f"كلمة إنجليزية ({en_word})"

        for kw in keywords:
            kw_lat = to_arabizi(kw)
            if kw in en_word or en_word in kw or (kw_lat and kw_lat in en_word) or any(kw in t for t in tags):
                matched = True
                reason = f"مطابق للمعنى الإنجليزي ({en_word})"
                break

        if matched or (not keywords):
            add_candidate(en_word, 70 if matched else 45, reason)
            if target_len and len(en_word) != target_len:
                if len(en_word) < target_len:
                    add_candidate(en_word + "_" * (target_len - len(en_word)), 55, f"معدل للطول ({en_word})")
                else:
                    add_candidate(en_word[:target_len], 55, f"مختصر للطول ({en_word})")

    for name in NAMES_BANK:
        matched = any(kw in name or to_arabizi(kw) in name for kw in keywords)
        if matched or parsed["wants_name"] or (not keywords):
            base = 80 if (matched and parsed["wants_name"]) else (65 if matched else 42)
            add_candidate(name, base, f"اسم ({name})")
            if parsed["wants_arabizi"]:
                add_candidate(to_arabizi(name), base + 10, f"اسم معرب ({name})")

    for item in list(SEED_USERNAMES) + extra_items:
        matched = any(kw in item or to_arabizi(kw) in item for kw in keywords)
        if matched or (not keywords):
            add_candidate(item, 72 if matched else 38, "من قاعدة اليوزرات")

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[:limit]


def generate_usernames(length: int, style: str, meaning_mode: str, count: int = 15) -> list:
    generated = set()
    chars_alpha = "abcdefghijklmnopqrstuvwxyz"
    chars_alnum = "abcdefghijklmnopqrstuvwxyz0123456789"
    arabizi_nums = "2345789"

    arab_keys = list(ARABIC_BANK.keys())
    eng_keys = list(ENGLISH_BANK.keys())

    attempts = 0
    while len(generated) < count and attempts < 600:
        attempts += 1
        user = ""

        if meaning_mode == "english":
            valid = [w for w in eng_keys if len(w) == length]
            if valid:
                user = random.choice(valid)
            else:
                base = random.choice(eng_keys)
                if len(base) < length:
                    filler = random.choice(["_", "."]) if style == "symbols" else random.choice(arabizi_nums)
                    user = (base + filler + "".join(random.choices(chars_alnum, k=length)))[:length]
                else:
                    user = base[:length]

        elif meaning_mode == "arabizi":
            raw_word = random.choice(arab_keys)
            converted = to_arabizi(raw_word)
            if len(converted) == length:
                user = converted
            elif len(converted) < length:
                pad_pool = "_." if style == "symbols" else arabizi_nums
                while len(converted) < length:
                    converted += random.choice(pad_pool)
                user = converted[:length]
            else:
                user = converted[:length]

        else:
            if style == "letters":
                user = "".join(random.choices(chars_alpha, k=length))
            elif style == "alnum":
                pool = chars_alpha + arabizi_nums
                user = "".join(random.choices(pool, k=length))
            elif style == "symbols":
                if length >= 3:
                    c1 = random.choice(chars_alpha)
                    sep = random.choice(["_", "."])
                    rest = "".join(random.choices(chars_alnum, k=length - 2))
                    user = f"{c1}{sep}{rest}"
                else:
                    user = "".join(random.choices(chars_alnum, k=length))

        user = clean_discord_username(user)
        if len(user) == length:
            generated.add(user)

    return list(generated)


GUIDES_DATA = {
    "types": {
        "title": "أنواع اليوزرات وطرق تصنيفها",
        "desc": (
            "**1. اليوزرات الصافية (Clean / Letters):**\n"
            "تتكون من حروف إنجليزية فقط بدون أرقام أو رموز (مثل: `void`, `apex`). تعتبر الأعلى قيمة والأكثر طلباً.\n\n"
            "**2. يوزرات الإنجليزي المعرب (Arabizi):**\n"
            "تدمج الحروف مع أرقام بديلة للأحرف العربية غير الموجودة بالإنجليزية (مثل: `5ald` لخالد، `98r` لصقر، `7rb` لحرب).\n\n"
            "**3. اليوزرات بالرموز (Semi-Clean):**\n"
            "تعتمد على النقطة `.` أو الشرطة السفلية `_` لكسر التكرار والحصول على كلمة نادرة (مثل: `v.oid`, `zen_`).\n\n"
            "**4. اليوزرات ذات المعنى (OG / Meaningful):**\n"
            "كلمات حقيقية لها معنى واضح أو أسماء شخصية أو صفات قوية قصيرة من 3 إلى 5 حروف."
        )
    },
    "arabizi": {
        "title": "دليل التحويل إلى الإنجليزي المعرب",
        "desc": (
            "يعتمد نظام المعرب في البوت على تحويل الأحرف العربية إلى أرقام مطابقة لشكل الحرف، مع تكييفها لقوانين دسكورد:\n\n"
            "- **`2`** = `ء` / `أ` / `إ` (مثال: `2ml` = أمل)\n"
            "- **`3`** = `ع` / `غ` (مثال: `3z` = عز، `3ym` = غيم)\n"
            "- **`4`** = `ذ` (مثال: `4yb` = ذيب)\n"
            "- **`5`** = `خ` (مثال: `5ald` = خالد)\n"
            "- **`6`** = `ط` (مثال: `6lal` = طلال)\n"
            "- **`7`** = `ح` (مثال: `7rb` = حرب)\n"
            "- **`8`** = `ق` (مثال: `8mr` = قمر)\n"
            "- **`9`** = `ص` / `ض` (مثال: `98r` = صقر، `9w2` = ضوء)\n\n"
            "*ملاحظة: دسكورد يمنع الفاصلة العليا `'` في اليوزرات، لذلك تُدمج `غ` في `3` و `ض` في `9` تلقائياً.*"
        )
    },
    "rules": {
        "title": "قوانين وشروط يوزرات دسكورد",
        "desc": (
            "عند اختيار أو توليد أي يوزر في دسكورد، يجب أن يلتزم بالشروط الرسمية التالية:\n\n"
            "- **الطول المسموح:** من **2** إلى **32** حرفاً.\n"
            "- **الأحرف المسموحة:** الحروف الإنجليزية الصغيرة (`a-z`) والأرقام (`0-9`) فقط.\n"
            "- **الرموز المسموحة:** الشرطة السفلية `_` والنقطة `.` فقط.\n"
            "- **الممنوعات:**\n"
            "  1. يُمنع استخدام نقطتين متتاليتين (`..`).\n"
            "  2. يُمنع استخدام المسافات أو الرموز الخاصة مثل `@` و `#` و `'`.\n"
            "  3. جميع الحروف الكبيرة تتحول تلقائياً إلى صغيرة."
        )
    },
    "how_to_use": {
        "title": "طريقة استخدام البوت والبحث الذكي",
        "desc": (
            "**أولاً: التوليد السريع من القوائم (في هذه الرسالة)**\n"
            "اختر عدد الحروف، ثم النمط، ثم المعنى من القوائم بالأسفل واضغط **توليد قائمة اليوزرات**.\n\n"
            "**ثانياً: البحث الذكي (`.بحث`)**\n"
            "اكتب طلبك بأسلوبك الطبيعي وسيقوم البوت بتحليل الطول، النوع، والمعنى من قاعدة البيانات:\n"
            "- `.بحث يوزر 4 حروف معرب بمعنى صقر أو ذيب`\n"
            "- `.بحث اسم خفيف 4 حروف`\n"
            "- `.بحث يوزر انجليزي بمعنى ظل او ليل`"
        )
    }
}


class MainUsernamesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.user_choices = {}

    def _get_state(self, user_id: int) -> dict:
        if user_id not in self.user_choices:
            self.user_choices[user_id] = {
                "length": 4,
                "style": "alnum",
                "meaning": "arabizi"
            }
        return self.user_choices[user_id]

    @discord.ui.select(
        custom_id="guide_select_menu",
        placeholder="اقرأ الشرح: اختر القسم لمعرفة الطريقة والقواعد...",
        row=0,
        options=[
            discord.SelectOption(label="1. أنواع اليوزرات وطرق تصنيفها", value="types"),
            discord.SelectOption(label="2. شرح جدول الإنجليزي المعرب (2 - 9)", value="arabizi"),
            discord.SelectOption(label="3. شروط وقوانين يوزرات دسكورد", value="rules"),
            discord.SelectOption(label="4. طريقة استخدام البوت والبحث الذكي", value="how_to_use"),
        ]
    )
    async def select_guide(self, interaction: discord.Interaction, select: discord.ui.Select):
        choice = select.values[0]
        info = GUIDES_DATA[choice]
        embed = discord.Embed(
            title=info["title"],
            description=info["desc"],
            color=0x2B2D31
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.select(
        custom_id="length_select_menu",
        placeholder="عدد الحروف (الافتراضي: 4 حروف)",
        row=1,
        options=[
            discord.SelectOption(label="3 حروف (ثلاثي)", value="3"),
            discord.SelectOption(label="4 حروف (رباعي)", value="4"),
            discord.SelectOption(label="5 حروف (خماسي)", value="5"),
            discord.SelectOption(label="6 حروف (سداسي)", value="6"),
        ]
    )
    async def select_length(self, interaction: discord.Interaction, select: discord.ui.Select):
        state = self._get_state(interaction.user.id)
        state["length"] = int(select.values[0])
        await interaction.response.defer()

    @discord.ui.select(
        custom_id="style_select_menu",
        placeholder="طريقة اليوزر (الافتراضي: حروف + أرقام معرب)",
        row=2,
        options=[
            discord.SelectOption(label="حروف صافية فقط (abcd)", value="letters"),
            discord.SelectOption(label="حروف + أرقام معرب (5ald / 7rb)", value="alnum"),
            discord.SelectOption(label="مع رموز دسكورد (_ أو .)", value="symbols"),
        ]
    )
    async def select_style(self, interaction: discord.Interaction, select: discord.ui.Select):
        state = self._get_state(interaction.user.id)
        state["style"] = select.values[0]
        await interaction.response.defer()

    @discord.ui.select(
        custom_id="meaning_select_menu",
        placeholder="المعنى (الافتراضي: إنجليزي معرب)",
        row=3,
        options=[
            discord.SelectOption(label="إنجليزي معرب (بنظام الأرقام 2-9)", value="arabizi"),
            discord.SelectOption(label="كلمات إنجليزية لها معنى", value="english"),
            discord.SelectOption(label="بدون معنى (توليد عشوائي مرتب)", value="random"),
        ]
    )
    async def select_meaning(self, interaction: discord.Interaction, select: discord.ui.Select):
        state = self._get_state(interaction.user.id)
        state["meaning"] = select.values[0]
        await interaction.response.defer()

    @discord.ui.button(
        custom_id="generate_usernames_btn",
        label="توليد قائمة اليوزرات",
        style=discord.ButtonStyle.secondary,
        row=4
    )
    async def generate_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = self._get_state(interaction.user.id)
        results = generate_usernames(state["length"], state["style"], state["meaning"], count=15)

        if not results:
            await interaction.response.send_message("لم يتم العثور على تركيبات مطابقة، جرب تغيير الخيارات.", ephemeral=True)
            return

        formatted_list = "\n".join([f"- `{u}`" for u in results])
        embed = discord.Embed(
            title="قائمة اليوزرات المقترحة",
            description=(
                f"**المواصفات:** `{state['length']} حروف` | `{state['style']}` | `{state['meaning']}`\n\n"
                f"{formatted_list}"
            ),
            color=0x2B2D31
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.command(name="يوزرات", aliases=["users", "finder"])
async def usernames_panel(ctx):
    embed = discord.Embed(
        title="دليل ومنصة توليد اليوزرات",
        description=(
            "مرحباً بك في قسم اليوزرات. يمكنك استعراض الشرح الكامل للطرق والقواعد أو توليد يوزرات مخصصة مباشرة من القوائم بالأسفل:\n\n"
            "**1. قائمة الشرح:**\n"
            "اختر من القائمة الأولى لقراءة شرح أنواع اليوزرات، جدول الإنجليزي المعرب، وقوانين دسكورد.\n\n"
            "**2. التوليد المخصص:**\n"
            "حدد عدد الحروف، النمط، والمعنى ثم اضغط على **توليد قائمة اليوزرات**.\n\n"
            "**3. البحث الذكي بالوصف:**\n"
            "استخدم الأمر `.بحث` متبوعاً بوصفك، مثال:\n"
            "`.بحث يوزر 4 حروف معرب بمعنى صقر أو ذيب`"
        ),
        color=0x1E1F22
    )
    embed.set_footer(text="جميع النتائج والشروحات تظهر لك بشكل خاص للحفاظ على ترتيب الروم.")
    await ctx.send(embed=embed, view=MainUsernamesView())


@bot.command(name="بحث", aliases=["smart", "find"])
async def smart_search_cmd(ctx, *, query: str = ""):
    if not query.strip():
        await ctx.send("اكتب وصف اليوزر المطلوب بعد الأمر، مثال:\n`.بحث يوزر 4 حروف معرب بمعنى ظل أو ليل`")
        return

    matches = smart_ai_search(query, limit=15)
    if not matches:
        await ctx.send("لم يتم العثور على نتائج مطابقة، جرب توسيع وصف البحث.")
        return

    lines = [f"`{idx+1}.` **`{u}`** — *{reason}*" for idx, (score, u, reason) in enumerate(matches)]
    embed = discord.Embed(
        title="نتائج البحث الذكي",
        description=f"**الطلب:** `{query}`\n\n" + "\n".join(lines),
        color=0x2B2D31
    )
    await ctx.send(embed=embed)


TOKEN = os.getenv("TOKEN") or os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("لم يتم العثور على متغير البيئة TOKEN في الخادم.")

bot.run(TOKEN)
