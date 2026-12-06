import os
import discord
from discord.ext import commands
from username_engine import build_verified_results, save_used_username

intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class UsernameStudioBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=".", intents=intents)

    async def setup_hook(self):
        self.add_view(StudioControlView())


bot = UsernameStudioBot()

FORMAT_LABELS = {
    "dot_wrap": "تنسيق النقطتين (.jdj.)",
    "dot_under": "تنسيق النقطة والشرطة (._jdj)",
    "bot_choice": "اختيار البوت للتنسيق",
    "none": "بدون تنسيق إضافي",
}

MODE_LABELS = {
    "meaning": "معنى أو كلمة محددة (مثل: وهق / oh8)",
    "quad_random": "يوزرات رباعية عشوائية صحيحة بالكامل",
    "smart": "بحث ذكي شامل (معاني + أسماء + كلمات)",
}


class MeaningQueryModal(discord.ui.Modal, title="تحديد المعنى أو الكلمة المطلوبة"):
    meaning_input = discord.ui.TextInput(
        label="اكتب المعنى أو الكلمة أو الصيغة",
        placeholder="مثال: وهق أو oh8 أو ظل أو برق",
        required=True,
        max_length=40,
    )

    def __init__(self, parent_view: "StudioControlView", user_id: int):
        super().__init__()
        self.parent_view = parent_view
        self.user_id = user_id

    async def on_submit(self, interaction: discord.Interaction):
        state = self.parent_view.get_state(self.user_id)
        topic = self.meaning_input.value.strip()
        state["topic"] = topic
        state["mode"] = "meaning"

        results = await build_verified_results(
            guild=interaction.guild,
            mode="meaning",
            fmt_mode=state["fmt"],
            topic=topic,
            count=10,
        )
        await send_results_embed(interaction, results, state, extra_note=f"المعنى/الطلب: `{topic}`")


class MarkUsedModal(discord.ui.Modal, title="تسجيل يوزر كمستخدم"):
    used_input = discord.ui.TextInput(
        label="اكتب اليوزر الذي تم استخدامه لاستبعاده",
        placeholder="مثال: .wh8. أو ._oh8",
        required=True,
        max_length=32,
    )

    async def on_submit(self, interaction: discord.Interaction):
        taken = self.used_input.value.strip().lower()
        save_used_username(taken)
        await interaction.response.send_message(
            f"تم تسجيل **`{taken}`** كمستخدم ولن يظهر في النتائج القادمة.",
            ephemeral=True,
        )


async def send_results_embed(
    interaction: discord.Interaction,
    results: list[str],
    state: dict,
    extra_note: str = "",
):
    fmt_name = FORMAT_LABELS.get(state["fmt"], state["fmt"])
    mode_name = MODE_LABELS.get(state["mode"], state["mode"])

    if not results:
        await interaction.response.send_message(
            "لم يتم العثور على نتائج جديدة صالحة حالياً. جرّب تغيير التنسيق أو توسيع الكلمة.",
            ephemeral=True,
        )
        return

    lines = "\n".join([f"`{i + 1}.` `{u}`" for i, u in enumerate(results)])
    header = f"**الوضع:** {mode_name}\n**التنسيق الإلزامي:** {fmt_name}"
    if extra_note:
        header += f"\n**التفاصيل:** {extra_note}"

    embed = discord.Embed(
        title="النتائج المعتمدة بعد التحقق",
        description=f"{header}\n\n{lines}",
        color=0x2B2D31,
    )
    embed.set_footer(text="تمت تصفية النتائج حسب القواعد واستبعاد المسجل كمستخدم.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


class StudioControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.user_states: dict[int, dict] = {}

    def get_state(self, user_id: int) -> dict:
        if user_id not in self.user_states:
            self.user_states[user_id] = {
                "fmt": "dot_wrap",
                "mode": "meaning",
                "topic": "وهق",
            }
        return self.user_states[user_id]

    @discord.ui.select(
        custom_id="mandatory_format_select",
        placeholder="1. اختر طريقة التنسيق الإلزامية (.jdj. / ._jdj / اختيار البوت)",
        row=0,
        options=[
            discord.SelectOption(
                label="تنسيق النقطتين (.jdj.)",
                description="يضع نقطة في البداية والنهاية مثل: .wh8.",
                value="dot_wrap",
            ),
            discord.SelectOption(
                label="تنسيق النقطة والشرطة (._jdj)",
                description="يبدأ بـ ._ متبوعاً باليوزر مثل: ._wh8",
                value="dot_under",
            ),
            discord.SelectOption(
                label="اختيار البوت للتنسيق",
                description="يختار البوت تنسيقاً مناسباً لكل نتيجة",
                value="bot_choice",
            ),
            discord.SelectOption(
                label="بدون تنسيق إضافي",
                description="إظهار الصيغة الأساسية مباشرة",
                value="none",
            ),
        ],
    )
    async def select_format(self, interaction: discord.Interaction, select: discord.ui.Select):
        state = self.get_state(interaction.user.id)
        state["fmt"] = select.values[0]
        await interaction.response.send_message(
            f"تم تحديد التنسيق الإلزامي: **{FORMAT_LABELS[state['fmt']]}**\nالآن اختر نوع البحث أو اضغط **بدء البحث**.",
            ephemeral=True,
        )

    @discord.ui.select(
        custom_id="search_mode_select",
        placeholder="2. اختر نوع البحث (معنى محدد / رباعي عشوائي / بحث ذكي)",
        row=1,
        options=[
            discord.SelectOption(
                label="بحث بمعنى أو صيغة محددة (مثل: وهق / oh8)",
                description="يولد صيغاً متعددة لنفس المعنى ويحصرها عليه",
                value="meaning",
            ),
            discord.SelectOption(
                label="بحث يوزرات رباعية عشوائية صحيحة بالكامل",
                description="يوزرات رباعية مضبوطة ومطابقة لقواعد دسكورد",
                value="quad_random",
            ),
            discord.SelectOption(
                label="بحث ذكي شامل",
                description="يدمج المعاني والكلمات والأسماء والصيغ المتنوعة",
                value="smart",
            ),
        ],
    )
    async def select_mode(self, interaction: discord.Interaction, select: discord.ui.Select):
        state = self.get_state(interaction.user.id)
        chosen_mode = select.values[0]
        state["mode"] = chosen_mode

        if chosen_mode == "meaning":
            await interaction.response.send_modal(MeaningQueryModal(self, interaction.user.id))
        else:
            results = await build_verified_results(
                guild=interaction.guild,
                mode=chosen_mode,
                fmt_mode=state["fmt"],
                topic=state.get("topic", ""),
                count=10,
            )
            await send_results_embed(interaction, results, state)

    @discord.ui.button(
        custom_id="run_search_btn",
        label="بدء البحث الآن",
        style=discord.ButtonStyle.secondary,
        row=2,
    )
    async def run_search_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        state = self.get_state(interaction.user.id)
        if state["mode"] == "meaning":
            await interaction.response.send_modal(MeaningQueryModal(self, interaction.user.id))
            return

        results = await build_verified_results(
            guild=interaction.guild,
            mode=state["mode"],
            fmt_mode=state["fmt"],
            topic=state.get("topic", ""),
            count=10,
        )
        await send_results_embed(interaction, results, state)

    @discord.ui.button(
        custom_id="mark_used_btn",
        label="تسجيل يوزر كمستخدم",
        style=discord.ButtonStyle.secondary,
        row=2,
    )
    async def mark_used_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(MarkUsedModal())


@bot.command(name="يوزرات", aliases=["users", "finder"])
async def usernames_panel(ctx):
    embed = discord.Embed(
        title="منصة البحث وتوليد اليوزرات",
        description=(
            "مرحباً بك. تم تصميم هذه اللوحة لتكون واضحة ومباشرة:\n\n"
            "**1. التنسيق الإلزامي (القائمة الأولى):**\n"
            "اختر طريقة التنسيق المطلوبة بوضوح: `.jdj.` أو `._jdj` أو أن يختار البوت التنسيق.\n\n"
            "**2. نوع البحث (القائمة الثانية):**\n"
            "• **معنى أو صيغة محددة:** يفتح لك نافذة تكتب فيها المعنى أو الكلمة (مثل: `وهق` أو `oh8`) ليخرج لك صيغاً متعددة لنفس المعنى بعد التحقق.\n"
            "• **رباعي عشوائي صحيح بالكامل:** يولد يوزرات رباعية صحيحة ومطابقة لشروط دسكورد.\n"
            "• **بحث ذكي شامل:** يجمع بين المعاني والكلمات والأسماء.\n\n"
            "**3. استبعاد المستخدم:**\n"
            "إذا وجدت يوزراً مستخدماً، اضغط **تسجيل يوزر كمستخدم** حتى لا يعرضه البوت مرة أخرى."
        ),
        color=0x1E1F22,
    )
    embed.set_footer(text="النتائج تظهر بشكل خاص لكل مستخدم للحفاظ على ترتيب الروم.")
    await ctx.send(embed=embed, view=StudioControlView())


TOKEN = os.getenv("TOKEN") or os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("لم يتم العثور على متغير البيئة TOKEN في الخادم.")

bot.run(TOKEN)
