import json
import os

DB_FILE = "points.json"
CREDIT_LINE = "-# من صنع <@391638472022163456>"

# تتبع اللعبة الجارية في كل روم فقط (بدون كول داون بعد الانتهاء)
_CHANNEL_STATE: dict[int, dict] = {}


def is_channel_busy_or_cooldown(channel_id: int, cooldown_seconds: float = 0.0) -> tuple[bool, str]:
    state = _CHANNEL_STATE.get(channel_id)
    if state and state.get("active"):
        game_name = state.get("game_name", "لعبة")
        return True, f"توجد لعبة جارية حالياً في هذا الروم (**{game_name}**). انتظر حتى تنتهي."
    return False, ""


def start_channel_game(channel_id: int, game_name: str) -> None:
    _CHANNEL_STATE[channel_id] = {
        "active": True,
        "game_name": game_name,
    }


def end_channel_game(channel_id: int) -> None:
    prev_name = _CHANNEL_STATE.get(channel_id, {}).get("game_name", "لعبة")
    _CHANNEL_STATE[channel_id] = {
        "active": False,
        "game_name": prev_name,
    }


def _load() -> dict:
    if not os.path.exists(DB_FILE):
        return {}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data: dict) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def add_points(guild_id: int, user_id: int, amount: int = 1) -> int:
    data = _load()
    g_key = str(guild_id)
    u_key = str(user_id)
    if g_key not in data:
        data[g_key] = {}
    new_val = max(0, data[g_key].get(u_key, 0) + amount)
    data[g_key][u_key] = new_val
    _save(data)
    return new_val


def reset_guild_points(guild_id: int) -> None:
    data = _load()
    data[str(guild_id)] = {}
    _save(data)


def get_points(guild_id: int, user_id: int) -> int:
    data = _load()
    return data.get(str(guild_id), {}).get(str(user_id), 0)


def get_leaderboard(guild_id: int, limit: int = 10) -> list[tuple[int, int]]:
    data = _load().get(str(guild_id), {})
    sorted_users = sorted(data.items(), key=lambda x: x[1], reverse=True)
    return [(int(uid), pts) for uid, pts in sorted_users[:limit] if pts > 0]
