import json
import os
import random
import sys
import tempfile
import textwrap
import time


GAME_NAME = "Lazerus: The Academy Trials"
COMPACT_TEXT_WIDTH = 40
COMPACT_BAR_SIZE = 6
COMPACT_CREDIT_PAUSE = 0.0
SAVE_FILE = "lazerus_save.json"
AUTOSAVE_FILE = "lazerus_autosave.json"
TOURNAMENT_SAVE_FILE = "lazerus_tournament_save.json"
SPELLBOOK_DROP_CHANCE = 0.01
MINOR_MANA_POTION_DROP_CHANCE = 0.25
animation_speed = 1.0
ACHIEVEMENTS = {
    "first_monster": "First Monster Defeated",
    "first_boss": "First Boss Defeated",
    "campaign_complete": "Academy Trial Conquered",
    "first_critical": "A Critical First",
}
RARE_SCROLL_DROP_CHANCE = 0.001


player = {
    "name": "",
    "gems": 0,
    "inventory": {
        "potions": 0,
        "mana_potions": 0,
        "minor_mana_potions": 0,
        "scrolls": [],
    },
}
bosses_defeated = 0
endless_mode = False
achievements = {key: False for key in ACHIEVEMENTS}
spellbook_state = "unfound"
rare_scrolls_found = []
tournament_best = 0


def slow_print(text, delay=0.02):
    if animation_speed == 0:
        print(text)
        return
    for char in text:
        print(char, end="", flush=True)
        animation_pause(delay)
    print()


_STANDARD_SLOW_PRINT = slow_print


def animation_pause(delay):
    if animation_speed:
        time.sleep(delay * animation_speed)


def ask(prompt):
    slow_print(prompt)
    return input(" > ").strip()


def make_bar(current, maximum, size=10, filled="█", empty="░"):
    if maximum <= 0:
        return empty * size
    length = round(max(0, min(current, maximum)) / maximum * size)
    return filled * length + empty * (size - length)


def enable_windows_terminal_controls():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetConsoleMode.restype = wintypes.BOOL
    kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetConsoleMode.restype = wintypes.BOOL

    handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
    mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    virtual_terminal_processing = 0x0004
    return bool(mode.value & virtual_terminal_processing) or bool(
        kernel32.SetConsoleMode(handle, mode.value | virtual_terminal_processing)
    )


def supports_terminal_controls():
    if not sys.stdout.isatty() or os.environ.get("TERM") == "dumb":
        return False
    if os.name == "nt":
        return bool(
            enable_windows_terminal_controls()
            or os.environ.get("WT_SESSION")
            or os.environ.get("ANSICON")
            or os.environ.get("ConEmuANSI") == "ON"
            or os.environ.get("TERM_PROGRAM") == "vscode"
        )
    return True


def accent_print(text, color):
    if not supports_terminal_controls() or os.environ.get("NO_COLOR"):
        slow_print(text)
        return
    print(f"\033[{color}m", end="", flush=True)
    try:
        slow_print(text)
    finally:
        print("\033[0m", end="", flush=True)


def section_header(title):
    slow_print(f"\n{title}\n--------------------")


def resource_bar(current, maximum, resource):
    bar = make_bar(current, maximum)
    if supports_terminal_controls() and not os.environ.get("NO_COLOR"):
        color = "31" if resource == "HP" else "34"
        return f"\033[{color}m{bar}\033[0m"
    return bar


_STANDARD_MAKE_BAR = make_bar


def compact_print(text, delay=0.02, *, animate=False):
    for line in str(text).splitlines() or [""]:
        wrapped = textwrap.fill(
            line,
            width=COMPACT_TEXT_WIDTH,
            break_long_words=False,
            break_on_hyphens=False,
        )
        if animate:
            _STANDARD_SLOW_PRINT(wrapped, delay)
        else:
            print(wrapped)


def compact_bar(current, maximum, size=COMPACT_BAR_SIZE, filled="█", empty="░"):
    return _STANDARD_MAKE_BAR(current, maximum, size=size, filled=filled, empty=empty)


def compact_resource(label, old_value, new_value, maximum):
    print(f"{label}: {new_value}/{maximum}")


def animate_resource(label, old_value, new_value, maximum):
    steps = max(1, min(12, abs(new_value - old_value)))
    line_width = len(f"{label}: [{make_bar(maximum, maximum)}] {maximum}/{maximum}")
    for step in range(steps + 1):
        value = round(old_value + (new_value - old_value) * step / steps)
        line = f"{label}: [{resource_bar(value, maximum, label)}] {value}/{maximum}"
        visible_width = len(f"{label}: [{make_bar(value, maximum)}] {value}/{maximum}")
        print(f"\r{line}{' ' * max(0, line_width - visible_width)}", end="", flush=True)
        animation_pause(0.04)
    print()


def hit_flash(amount, target="enemy", critical=False):
    if critical:
        for frame in ("★ CRITICAL HIT! ★", "✦ CRITICAL HIT! ✦"):
            print(f"\r{frame}", end="", flush=True)
            animation_pause(0.06)
        print()
        return
    icon = "❌" if target == "player" else "✶"
    for _ in range(2):
        print(f"\r{icon} {amount} damage {icon}", end="", flush=True)
        animation_pause(0.06)
    print()


def spell_cast_effect(spell):
    icon = SPELL_DATA[spell][2]
    for frame in ("✨", f" → {icon}", " → 💥"):
        print(frame, end="", flush=True)
        animation_pause(0.08)
    print()


def boss_warning(message="BOSS APPROACHING"):
    print(f"\n⚠️ {message}", end="", flush=True)
    animation_pause(0.15)
    print(" ...", end="", flush=True)
    animation_pause(0.15)
    print(" ⚠️", flush=True)


def closing_credits():
    slow_print(f"\nThanks for playing {GAME_NAME}!", 0.04)
    animation_pause(1)
    slow_print(f"\n             {GAME_NAME.upper()}", 0.05)
    animation_pause(1)
    slow_print("\n        Created by: Bellatrix Games", 0.04)
    animation_pause(1)
    slow_print("\n             Game Over", 0.06)
    animation_pause(2)
    slow_print("\nGoodbye, apprentice!", 0.04)


def compact_closing_credits():
    compact_print(f"\nThanks for playing {GAME_NAME}!", delay=0)
    animation_pause(COMPACT_CREDIT_PAUSE)
    compact_print(f"\n             {GAME_NAME.upper()}", delay=0)
    animation_pause(COMPACT_CREDIT_PAUSE)
    compact_print("\n        Created by: Bellatrix Games", delay=0)
    animation_pause(COMPACT_CREDIT_PAUSE)
    compact_print("\n             Game Over", delay=0)
    animation_pause(COMPACT_CREDIT_PAUSE)
    compact_print("\nGoodbye, apprentice!", delay=0)


def enable_compact_mode():
    global slow_print, animate_resource, hit_flash, spell_cast_effect, boss_warning, make_bar, closing_credits
    slow_print = compact_print
    animate_resource = compact_resource
    hit_flash = lambda amount, target="enemy", critical=False: None
    spell_cast_effect = lambda spell: None
    boss_warning = lambda message="BOSS APPROACHING": None
    make_bar = compact_bar
    closing_credits = compact_closing_credits


def choose_display_mode():
    print("Choose your display mode:")
    print("1. Standard — animated text and full-size status bars")
    print("2. Compact — wrapped text, short bars, and reduced animation")

    while True:
        choice = input(" > ").strip()
        if choice == "1":
            print("Standard display selected.\n")
            choose_animation_speed()
            return "standard"
        if choice == "2":
            enable_compact_mode()
            print("Compact display selected.\n")
            return "compact"
        print("Please enter 1 for Standard or 2 for Compact.")


def choose_animation_speed():
    global animation_speed
    print("Animation speed: 1. Normal  2. Fast  3. Instant")
    while True:
        choice = input(" > ").strip()
        if choice in ("1", "2", "3"):
            animation_speed = {"1": 1.0, "2": 0.5, "3": 0.0}[choice]
            return
        print("Please enter 1, 2, or 3.")


BOSS_NAMES = [
    "Shadow Lord", "The Ashen Knight", "Frostfang the Eternal",
    "The Crystal Tyrant", "Dread Alchemist", "The Stormbound King",
    "Abyssal Warden", "The Lich Sovereign", "The Academy's First Mage",
    "The Void Matriarch", "The Iron Colossus", "The Thorned Queen",
    "The Eclipsed Twin", "The Primordial Dragon", "The Celestial Devourer",
]
BOSS_SPECIALS = [
    "burn", "heavy", "freeze", "drain", "burn", "heavy", "drain",
    "freeze", "burn", "drain", "heavy", "freeze", "burn", "heavy", "drain",
]
SPECIAL_DESCRIPTIONS = {
    "burn": "cinder blast (burns you)",
    "heavy": "crushing strike (deals extra damage)",
    "freeze": "frost attack (weakens your next action)",
    "drain": "mana-draining curse",
}

LAZERUS_INTRO = (
    (
        "I'm Lazerus. I died once—rather stupidly, as it happens.",
        "Tripped over my own robes and fell into a vat of souls.",
    ),
    (
        f"{BOSS_NAMES[-1]} had left it lying around while making soup.",
        "I'm back now, and I intend to cheat death…and get my vengeance.",
    ),
)
LAZERUS_HALLWAY_BANTER = (
    "Quiet. Suspiciously quiet. That's how I died, you know—no, wait, that was the robes.",
    "Nothing here. Good. I've had quite enough of things sneaking up on me.",
    "Don't relax, apprentice. Soup is never far from these halls.",
)
LAZERUS_SHOP_BANTER = (
    "Buy potions. I'd rather you didn't join me in the vat.",
    "Mind the hem on those robes. Learn from my mistakes.",
)
LAZERUS_LESSON_BANTER = (
    "Learn well. Death is a poor teacher—I should know.",
    "Pay attention. I'd hate to haunt you for failing.",
)
LAZERUS_VICTORY_BANTER = (
    "Ha! Another one down. Death takes notes, you know.",
    "Excellent. One step closer to cheating the reaper.",
    "Splendid work. I'd applaud, but my sleeves are a hazard.",
)
LAZERUS_BOSS_BANTER = (
    "A boss. Do try not to end up in a vat of souls.",
    "That's one of the soup chef's lieutenants. Show no mercy.",
)
LAZERUS_CRITICAL_BANTER = (
    "Oh, splendid. You manage a strike like that in your first life, and I spent mine tripping over my robes.",
    "A perfect hit? How lovely for you. In my day, the only thing I struck was the bottom of a soul vat.",
    "Clearly death wasted its time on me. The apprentice gets the glorious blow, and I got the soup chef's vat.",
)


def lazerus_says(line):
    slow_print(f'🧙 Lazerus: "{line}"')


def lazerus_banter(lines):
    lazerus_says(random.choice(lines))


def unlock(achievement):
    if not achievements[achievement]:
        achievements[achievement] = True
        slow_print(f"🏅 Achievement unlocked: {ACHIEVEMENTS[achievement]}!")


def next_boss_details():
    number = bosses_defeated + 1
    if number <= len(BOSS_NAMES):
        name = BOSS_NAMES[number - 1]
        special = BOSS_SPECIALS[number - 1]
    else:
        ascendant = number - len(BOSS_NAMES)
        name = f"Shadow Lord Ascendant {ascendant}"
        special = BOSS_SPECIALS[(number - 1) % len(BOSS_SPECIALS)]
    strongest_spell = max(
        (spell_damage_range(spell)[1] for spell in mage.spells if spell in DAMAGE_SPELLS),
        default=2,
    )
    return {
        "number": number,
        "name": name,
        "hp": max(40 + (number - 1) * 10, 6 * strongest_spell),
        "atk": max(7 + (number - 1), (mage.max_hp + 4) // 5),
        "reward": 30 + (number - 1) * 8,
        "special": special,
    }


class LoopMage:
    def __init__(self):
        self.reset()

    def reset(self):
        self.level = 1
        self.exp = 0
        self.exp_to_next_level = 10
        self.max_hp = self.hp = 10
        self.max_mana = self.mana = 10
        self.spells = ["Spark"]
        self.burn_turns = 0
        self.frozen_turns = 0
        self.mana_regen_bonus = 0
        self.mana_regen_turns = 0

    def gain_exp(self, amount):
        self.exp += amount
        while self.exp >= self.exp_to_next_level:
            self.exp -= self.exp_to_next_level
            self.level_up()

    def level_up(self):
        self.level += 1
        self.exp_to_next_level = self.level * 10
        self.max_hp += 3
        self.max_mana += 2
        self.hp, self.mana = self.max_hp, self.max_mana
        accent_print(f"\n✨ You reached Level {self.level}!", "32")
        slow_print(f"HP increased to {self.max_hp}; Mana increased to {self.max_mana}.")
        if self.level % 5 == 0:
            lazerus_says("Splendid progress. Mind your robes on the way up.")

    def recover_mana(self, amount=1):
        old = self.mana
        bonus = self.mana_regen_bonus if self.mana_regen_turns else 0
        self.mana = min(self.max_mana, self.mana + amount + bonus)
        if self.mana > old:
            animate_resource("Mana", old, self.mana, self.max_mana)
        if self.mana_regen_turns:
            restored = self.mana - old
            self.mana_regen_turns -= 1
            slow_print(f"Mana regeneration restores {restored} mana "
                       f"({self.mana_regen_turns} turns remaining).")
            if not self.mana_regen_turns:
                self.mana_regen_bonus = 0
                slow_print("The mana regeneration fades.")


mage = LoopMage()
MONSTERS = [
    {"name": "Grimoire Gremlin", "hp": 6, "atk": 2, "reward": 4},
    {"name": "Soul-Vat Skeleton", "hp": 7, "atk": 2, "reward": 5},
    {"name": "Hexfang Wolf", "hp": 7, "atk": 2, "reward": 5},
    {"name": "Cinderhide Orc", "hp": 8, "atk": 2, "reward": 6},
    {"name": "Rogue Arcanist", "hp": 8, "atk": 2, "reward": 6},
    {"name": "Animated Quill", "hp": 4, "atk": 1, "reward": 3},
    {"name": "Dust Sprite", "hp": 5, "atk": 2, "reward": 4},
    {"name": "Runaway Homunculus", "hp": 6, "atk": 2, "reward": 5},
]


def scale_hallway_monster(monster, level, ranked=False):
    scaled = {
        **monster,
        "level": level,
        "hp": monster["hp"] + min(16, (level - 1) // 2),
        "atk": monster["atk"] + (level - 1) // 6,
        "reward": monster["reward"] + level - 1,
    }
    if ranked and level >= 5:
        rank, name = (3, "Champion") if level >= 20 else (2, "Elite") if level >= 10 else (1, "Veteran")
        scaled["display_name"] = f"{name} {monster['name']}"
        scaled["hp"] += rank
        scaled["atk"] += 1
        scaled["reward"] += 2 * rank
    return scaled


TOURNAMENT_MILESTONES = {10: 100, 25: 250, 50: 500}
TOURNAMENT_MONSTERS = {
    "medium": (
        {"name": "Runebound Sentinel", "hp": 65, "atk": 8, "reward": 25},
        {"name": "Ashfang Stalker", "hp": 70, "atk": 9, "reward": 27},
        {"name": "Vault Wraith", "hp": 75, "atk": 8, "reward": 28},
    ),
    "difficult": (
        {"name": "Emberclaw Champion", "hp": 95, "atk": 12, "reward": 40, "special": "burn"},
        {"name": "Glacial Revenant", "hp": 100, "atk": 11, "reward": 42, "special": "freeze"},
        {"name": "Soulforge Titan", "hp": 110, "atk": 12, "reward": 45, "special": "heavy"},
    ),
}
SPELL_DATA = {
    "Spark": (2, 4, "⚡", 2), "Advanced Spark": (4, 6, "⚡", 3),
    "Searing Rune": (3, 5, "🔥", 3), "Mana Leech": (2, 4, "⚡", 4),
    "Fireball": (4, 7, "🔥", 4), "Inferno": (7, 11, "🔥", 5),
    "Hellfire": (11, 16, "🔥", 6), "Ice Shard": (3, 6, "❄️", 3),
    "Glacial Spike": (6, 10, "❄️", 4), "Absolute Zero": (10, 15, "❄️", 5),
    "Reflect": (0, 0, "", 5), "Dodge": (0, 0, "", 2),
    "Minor Mend": (0, 0, "💚", 3), "Greater Restore": (0, 0, "💚", 5),
}
SCROLL_DATA = {
    "Scroll of Flames": (6, 10, "🔥"),
    "Scroll of Frost": (5, 8, "❄️"),
    "Scroll of Thunder": (7, 12, "⚡"),
    "Scroll of Meteor": (12, 16, "☄️"),
    "Scroll of Blizzard": (12, 16, "🌨️"),
}
RARE_SCROLLS = ("Scroll of Meteor", "Scroll of Blizzard")
SCROLL_EFFECTS = {
    "Scroll of Meteor": (("burn", 2, 1), "burn for 1 damage per turn for 2 turns"),
    "Scroll of Blizzard": (("freeze", 1, 0), "weaken the next enemy attack"),
}
DAMAGE_SPELLS = tuple(spell for spell, data in SPELL_DATA.items() if data[1] > 0)
spell_upgrades = {spell: {"low": 0, "high": 0} for spell in DAMAGE_SPELLS}
spell_training = {"Fireball": 0, "Ice Shard": 0}
SPELL_FAMILIES = {
    "Fireball": ("Fireball", "Inferno", "Hellfire"),
    "Ice Shard": ("Ice Shard", "Glacial Spike", "Absolute Zero"),
}
SPELL_REPLACEMENTS = {
    "Inferno": "Fireball", "Hellfire": "Inferno",
    "Glacial Spike": "Ice Shard", "Absolute Zero": "Glacial Spike",
    "Advanced Spark": "Spark", "Greater Restore": "Minor Mend",
}
LEGACY_SPELL_NAMES = {
    "Fireball II": "Inferno", "Fireball III": "Hellfire",
    "Ice Shard II": "Glacial Spike", "Ice Shard III": "Absolute Zero",
}
SPELL_EXTRA_EFFECTS = {
    "Searing Rune": "apply 2 turns of 1-point burn",
    "Mana Leech": "restore 1 mana",
    "Fireball": "burn for 2 damage per turn for 3 turns",
    "Inferno": "burn for 3 damage per turn for 3 turns",
    "Hellfire": "burn for 4 damage per turn for 3 turns",
    "Ice Shard": "weaken the next enemy attack",
    "Glacial Spike": "weaken the next 2 enemy attacks",
    "Absolute Zero": "weaken the next 3 enemy attacks",
}
SPELL_STATUS_EFFECTS = {
    "Fireball": ("burn", 3, 2), "Inferno": ("burn", 3, 3), "Hellfire": ("burn", 3, 4),
    "Searing Rune": ("burn", 2, 1),
    "Ice Shard": ("freeze", 1, 0), "Glacial Spike": ("freeze", 2, 0),
    "Absolute Zero": ("freeze", 3, 0),
}


def spell_family(spell):
    return next((family for family, members in SPELL_FAMILIES.items() if spell in members), None)


def spell_damage_range(spell, inherited_from=None):
    low, high, _icon, _cost = SPELL_DATA[spell]
    for source in (spell, inherited_from):
        upgrade = spell_upgrades.get(source, {"low": 0, "high": 0})
        low += upgrade["low"]
        high += upgrade["high"]
    family = spell_family(spell)
    if family:
        low += spell_training[family]
        high += spell_training[family]
    return low, high


def describe_spell(spell, inherited_from=None):
    if spell not in SPELL_DATA:
        return "Unknown spell"
    low, high = spell_damage_range(spell, inherited_from)
    cost = SPELL_DATA[spell][3]
    special = {
        "Reflect": f"Reflect the next enemy attack — costs {cost} mana",
        "Dodge": f"Dodge the next enemy attack — costs {cost} mana",
        "Minor Mend": f"Restore 10% of maximum HP — costs {cost} mana",
        "Greater Restore": f"Restore HP to full — costs {cost} mana",
        "Searing Rune": f"Deal {low}-{high} damage and {SPELL_EXTRA_EFFECTS['Searing Rune']} — costs {cost} mana",
        "Mana Leech": f"Deal {low}-{high} damage and {SPELL_EXTRA_EFFECTS['Mana Leech']} — costs {cost} mana",
    }
    if spell in special:
        return special[spell]
    family = spell_family(spell)
    if family:
        return (f"Deal {low}-{high} damage (Level {spell_training[family] + 1}) — "
                f"{SPELL_EXTRA_EFFECTS[spell]} — costs {cost} mana")
    return f"Deal {low}-{high} damage — costs {cost} mana"


def cast_spell(spell, chilled=False):
    if spell not in SPELL_DATA:
        slow_print("Unknown spell.")
        return None
    low, high, icon, cost = SPELL_DATA[spell]
    if mage.mana < cost:
        slow_print("Not enough mana!")
        return None
    if spell in ("Minor Mend", "Greater Restore"):
        if mage.hp >= mage.max_hp:
            slow_print("You are already at full HP!")
            return None
        mage.mana -= cost
        old_hp = mage.hp
        if spell == "Greater Restore":
            healed = mage.max_hp - mage.hp
            mage.hp = mage.max_hp
            slow_print(f"You cast Greater Restore! {icon} It restores {healed} HP and fully heals you.")
        else:
            healed = min(max(1, int(mage.max_hp * 0.10)), mage.max_hp - mage.hp)
            mage.hp += healed
            slow_print(f"You cast Minor Mend! {icon} It restores {healed} HP.")
        animate_resource("HP", old_hp, mage.hp, mage.max_hp)
        return "healed"

    old_mana = mage.mana
    mage.mana -= cost
    animate_resource("Mana", old_mana, mage.mana, mage.max_mana)
    if spell == "Reflect":
        slow_print("You prepare a reflective barrier…")
        return "reflect"
    if spell == "Dodge":
        slow_print("You prepare to dodge the next attack…")
        return "dodge"

    upgrade = spell_upgrades.get(spell, {"low": 0, "high": 0})
    low += upgrade["low"]
    high += upgrade["high"]
    family = spell_family(spell)
    if family:
        low += spell_training[family]
        high += spell_training[family]

    damage = random.randint(low, high)
    if chilled:
        damage = max(1, damage // 2)
    effect = SPELL_STATUS_EFFECTS.get(spell)
    spell_cast_effect(spell)
    slow_print(f"You cast {spell}! {icon} It deals {damage} damage.")
    if spell == "Mana Leech":
        old_mana = mage.mana
        mage.mana = min(mage.max_mana, mage.mana + 1)
        if mage.mana > old_mana:
            animate_resource("Mana", old_mana, mage.mana, mage.max_mana)
    return ("damage", damage, effect)


def add_potion():
    player["inventory"]["potions"] += 1
    slow_print("You received a potion!")


def add_mana_potion(minor=False):
    key = "minor_mana_potions" if minor else "mana_potions"
    player["inventory"][key] += 1
    name = "Minor Mana Potion" if minor else "Mana Regeneration Potion"
    amount, duration = (1, 2) if minor else (2, 3)
    slow_print(f"You received a {name}! It restores +{amount} bonus mana per turn for {duration} turns.")


def add_scroll(name):
    player["inventory"]["scrolls"].append(name)
    slow_print(f"You received a scroll: {name}!")


def drink_mana_potion(inventory, *, minor):
    key = "minor_mana_potions" if minor else "mana_potions"
    name = "Minor Mana Potion" if minor else "Mana Regeneration Potion"
    amount, duration = (1, 2) if minor else (2, 3)
    if inventory[key] <= 0:
        slow_print(f"You have no {name}s!")
        return None
    if mage.mana >= mage.max_mana:
        slow_print("Your mana is already full!")
        return None
    if mage.mana_regen_turns:
        slow_print("Mana regeneration is already active.")
        return None
    inventory[key] -= 1
    mage.mana_regen_bonus = amount
    mage.mana_regen_turns = duration
    slow_print(f"You drink a {name}. Gain +{amount} bonus mana each turn for {duration} turns.")
    return "used"


def use_item(chilled=False):
    inventory = player["inventory"]
    if (inventory["potions"] == 0 and inventory["mana_potions"] == 0
            and inventory["minor_mana_potions"] == 0 and not inventory["scrolls"]):
        slow_print("You have no items to use!")
        return None
    slow_print("\nChoose an item:")
    slow_print(f"1. Potion ({inventory['potions']} available)")
    slow_print(f"2. Mana Regeneration Potion ({inventory['mana_potions']} available)")
    slow_print(f"3. Minor Mana Potion ({inventory['minor_mana_potions']} available)")
    slow_print("4. Scrolls")
    choice = ask("Pick an item number")
    if choice == "1":
        if inventory["potions"] <= 0:
            slow_print("You have no potions!")
            return None
        missing = mage.max_hp - mage.hp
        if not missing:
            slow_print("You are already at full HP!")
            return None
        old_hp = mage.hp
        healed = min(max(1, int(mage.max_hp * 0.40)), missing)
        inventory["potions"] -= 1
        mage.hp += healed
        slow_print(f"You drink a potion and restore {healed} HP!")
        animate_resource("HP", old_hp, mage.hp, mage.max_hp)
        return "used"
    if choice == "2":
        return drink_mana_potion(inventory, minor=False)
    if choice == "3":
        return drink_mana_potion(inventory, minor=True)
    if choice == "4":
        if not inventory["scrolls"]:
            slow_print("You have no scrolls!")
            return None
        for index, scroll in enumerate(inventory["scrolls"], 1):
            if scroll not in SCROLL_DATA:
                slow_print(f"{index}. {scroll} — unknown effect")
                continue
            low, high, _icon = SCROLL_DATA[scroll]
            effect = f"; {SCROLL_EFFECTS[scroll][1]}" if scroll in SCROLL_EFFECTS else ""
            slow_print(f"{index}. {scroll} — {low}-{high} damage{effect}, single use")
        selected = ask("Choose a scroll number")
        if not selected.isdigit() or not 1 <= int(selected) <= len(inventory["scrolls"]):
            slow_print("Invalid scroll.")
            return None
        scroll = inventory["scrolls"].pop(int(selected) - 1)
        if scroll not in SCROLL_DATA:
            slow_print("The scroll fizzles… nothing happens.")
            return "used"
        low, high, icon = SCROLL_DATA[scroll]
        damage = random.randint(low, high)
        if chilled:
            damage = max(1, damage // 2)
        slow_print(f"The {scroll} erupts! {icon} It deals {damage} damage!")
        return ("damage", damage, SCROLL_EFFECTS[scroll][0] if scroll in SCROLL_EFFECTS else None)
    slow_print("Invalid choice.")
    return None


def award_victory(enemy, spellbook_drop=False):
    global spellbook_state
    reward = enemy["reward"]
    accent_print(f"\n🏆 Victory! You defeated the {enemy.get('display_name', enemy['name'])}!", "32")
    mage.gain_exp(reward)
    player["gems"] += reward
    accent_print(f"Reward: {reward} EXP and {reward} gems!", "32")
    if not enemy.get("special"):
        unlock("first_monster")
    lazerus_banter(LAZERUS_VICTORY_BANTER)
    if spellbook_drop and spellbook_state == "unfound" and random.random() < SPELLBOOK_DROP_CHANCE:
        spellbook_state = "held"
        slow_print("📖 You found an old spellbook! Bring it to the classroom for a free family training level.")
    undiscovered = [scroll for scroll in RARE_SCROLLS if scroll not in rare_scrolls_found]
    if spellbook_drop and undiscovered and random.random() < RARE_SCROLL_DROP_CHANCE:
        scroll = random.choice(undiscovered)
        rare_scrolls_found.append(scroll)
        add_scroll(scroll)
        slow_print("A rare, single-use scroll! Each kind can be found only once.")
    if (spellbook_drop and enemy.get("name") == "Rogue Arcanist"
            and random.random() < MINOR_MANA_POTION_DROP_CHANCE):
        add_mana_potion(minor=True)
        slow_print("The Rogue Arcanist's focus crystal yielded a Minor Mana Potion.")


def boss_attack(enemy):
    special = enemy.get("special")
    if special and random.random() < 0.35:
        if special == "burn":
            damage = enemy["atk"]
            mage.hp -= damage
            mage.burn_turns = max(mage.burn_turns, 2)
            slow_print(f"🔥 {enemy['name']} unleashes a cinder blast for {damage} damage! You burn for 2 turns.")
        elif special == "heavy":
            damage = enemy["atk"] + 3
            mage.hp -= damage
            slow_print(f"💥 {enemy['name']} uses a crushing strike for {damage} damage!")
        elif special == "freeze":
            damage = max(1, enemy["atk"] - 1)
            mage.hp -= damage
            mage.frozen_turns = max(mage.frozen_turns, 1)
            slow_print(f"❄️ {enemy['name']} freezes you for {damage} damage! Your next action is weakened.")
        elif special == "drain":
            damage = enemy["atk"]
            mage.hp -= damage
            drained = min(2, mage.mana)
            mage.mana -= drained
            slow_print(f"🌀 {enemy['name']} drains {damage} HP and {drained} mana!")
        hit_flash(damage, "player")
        return
    damage = enemy["atk"]
    mage.hp -= damage
    slow_print(f"You take {damage} damage!")
    hit_flash(damage, "player")


def show_combat_recap(recap):
    new_achievements = [name for key, name in ACHIEVEMENTS.items()
                        if achievements[key] and key not in recap["achievements_before"]]
    reward = recap["reward"] if recap["result"] == "victory" else 0
    slow_print(f"\nCombat recap — {recap['result'].title()}: {recap['damage']} damage dealt; "
               f"{reward} EXP and {reward} gems earned.")
    slow_print("Achievements earned: " + (", ".join(new_achievements) if new_achievements else "None"))


def battle(enemy, can_flee=True, player_attack_range=(1, 2), spellbook_drop=False, recap=None):
    deferred_recap = recap is not None
    if recap is None:
        recap = {}
    recap.update(damage=0, reward=enemy["reward"],
                 achievements_before={key for key, unlocked in achievements.items() if unlocked})

    def finish(result):
        recap["result"] = result
        mage.mana_regen_bonus = mage.mana_regen_turns = 0
        if not deferred_recap:
            show_combat_recap(recap)
        return result

    def deal_damage(amount):
        nonlocal enemy_hp
        recap["damage"] += min(amount, max(0, enemy_hp))
        enemy_hp -= amount

    level = f" (Level {enemy['level']})" if "level" in enemy else ""
    enemy_name = enemy.get("display_name", enemy["name"])
    slow_print(f"\nA {enemy_name}{level} appears!")
    enemy_hp = enemy["hp"]
    enemy_burn_turns = enemy_burn_damage = enemy_frozen_turns = 0
    reflect_active = dodge_active = phase_two = False
    mage.burn_turns = mage.frozen_turns = 0
    mage.mana_regen_bonus = mage.mana_regen_turns = 0
    turn = 1

    while enemy_hp > 0 and mage.hp > 0:
        slow_print(f"\n--- Turn {turn} ---")
        chilled = mage.frozen_turns > 0
        if chilled:
            slow_print("❄️ You are chilled; your next action deals half damage.")
        print(f"\nPlayer HP: [{resource_bar(mage.hp, mage.max_hp, 'HP')}] {mage.hp}/{mage.max_hp}")
        print(f"Player Mana: [{resource_bar(mage.mana, mage.max_mana, 'Mana')}] {mage.mana}/{mage.max_mana}")
        print(f"{enemy_name} HP: [{resource_bar(enemy_hp, enemy['hp'], 'HP')}] {enemy_hp}/{enemy['hp']}")
        slow_print("\nChoose your action:\n1. Cast Spell\n2. Attack\n3. Use Item")
        if can_flee:
            slow_print("4. Run")
        action = ask("What will you do")
        actions = {"1": "cast a spell", "2": "attack", "3": "use an item"}
        if can_flee:
            actions["4"] = "run"
        if action in actions:
            if supports_terminal_controls() and sys.stdin.isatty() and not os.environ.get("NO_COLOR"):
                print("\033[2A\r\033[2K\033[1B\r\033[2K\033[1A\r", end="")
            print(f"{player['name'] or 'The apprentice'} chose to {actions[action]}.")
        turn_used, effect = True, None

        if action == "1":
            for index, spell in enumerate(mage.spells, 1):
                slow_print(f"{index}. {spell} — {describe_spell(spell)}")
            slow_print(f"{len(mage.spells) + 1}. Cancel")
            selected = ask("Choose a spell number")
            if not selected.isdigit():
                slow_print("Invalid spell.")
                continue
            selected = int(selected)
            if selected == len(mage.spells) + 1:
                continue
            if not 1 <= selected <= len(mage.spells):
                slow_print("Invalid spell.")
                continue
            result = cast_spell(mage.spells[selected - 1], chilled)
            if result is None:
                turn_used = False
            elif result == "reflect":
                reflect_active = True
            elif result == "dodge":
                dodge_active = True
            elif isinstance(result, tuple) and result[0] == "damage":
                damage, effect = result[1], result[2]
                deal_damage(damage)
                hit_flash(damage)
        elif action == "2":
            low, high = player_attack_range
            damage = random.randint(low, high)
            if chilled:
                damage = max(1, damage // 2)
            critical = random.random() < 0.10
            if critical:
                boosted = damage * random.uniform(1.5, 1.8)
                rounded = int(boosted)
                damage = max(damage + 1, rounded + (random.random() < boosted - rounded))
                slow_print(f"💥 Critical hit! You strike for {damage} damage!")
                first_critical = not achievements["first_critical"]
                unlock("first_critical")
                if first_critical or random.random() < 0.25:
                    lazerus_banter(LAZERUS_CRITICAL_BANTER)
            else:
                slow_print(f"You strike for {damage} damage!")
            deal_damage(damage)
            hit_flash(damage, critical=critical)
        elif action == "3":
            result = use_item(chilled)
            if result is None:
                turn_used = False
            elif isinstance(result, tuple) and result[0] == "damage":
                damage, effect = result[1], result[2]
                deal_damage(damage)
                hit_flash(damage)
        elif action == "4" and can_flee:
            slow_print("You flee from battle!")
            return finish("fled")
        else:
            slow_print("Invalid action.")
            continue
        if not turn_used:
            continue
        if chilled:
            mage.frozen_turns -= 1

        if effect and effect[0] == "burn" and enemy_hp > 0:
            _, enemy_burn_turns, enemy_burn_damage = effect
            slow_print(f"🔥 The enemy burns for {enemy_burn_damage} damage over {enemy_burn_turns} turns!")
        elif effect and effect[0] == "freeze" and enemy_hp > 0:
            enemy_frozen_turns = max(enemy_frozen_turns, effect[1])
            slow_print(f"❄️ The enemy's next {effect[1]} attack(s) will be weakened.")
        if enemy_hp <= 0:
            award_victory(enemy, spellbook_drop)
            return finish("victory")
        if enemy_burn_turns:
            deal_damage(enemy_burn_damage)
            enemy_burn_turns -= 1
            slow_print(f"🔥 Burning deals {enemy_burn_damage} damage. {enemy['name']} HP: {max(0, enemy_hp)}")
            hit_flash(enemy_burn_damage)
            if enemy_hp <= 0:
                award_victory(enemy, spellbook_drop)
                return finish("victory")

        if enemy_frozen_turns:
            enemy_frozen_turns -= 1
            damage = max(1, enemy["atk"] // 2)
            mage.hp -= damage
            slow_print(f"❄️ {enemy['name']}'s weakened attack deals {damage} damage!")
        elif dodge_active:
            slow_print("You dodge the attack!")
            dodge_active = False
        elif reflect_active:
            damage = enemy["atk"]
            slow_print("Your barrier reflects one attack; the enemy's special is prevented.")
            deal_damage(damage)
            hit_flash(damage)
            reflect_active = False
            if enemy_hp <= 0:
                award_victory(enemy, spellbook_drop)
                return finish("victory")
        elif enemy.get("special"):
            boss_attack(enemy)
        else:
            damage = enemy["atk"]
            mage.hp -= damage
            slow_print(f"You take {damage} damage!")
            hit_flash(damage, "player")
        if mage.hp <= 0:
            slow_print("You have fallen in battle…")
            return finish("defeat")
        if mage.burn_turns:
            mage.hp -= 1
            mage.burn_turns -= 1
            slow_print(f"🔥 You take 1 burn damage ({mage.burn_turns} turns remaining).")
            hit_flash(1, "player")
            if mage.hp <= 0:
                slow_print("You have fallen in battle…")
                return finish("defeat")
        mage.recover_mana(1)
        if enemy.get("special") and not phase_two and enemy_hp <= enemy["hp"] // 2:
            phase_two = True
            enemy["atk"] += 2
            boss_warning("PHASE TWO")
            accent_print(f"\n⚠️ {enemy['name']} enters phase two! Attack increased by 2.", "33")
        turn += 1
    return finish("defeat" if mage.hp <= 0 else "victory")


def random_encounter():
    if random.random() < 0.5:
        template = random.choice(MONSTERS)
        ranked = mage.level >= 5 and random.random() < 0.25
        monster = scale_hallway_monster(template, mage.level, ranked=ranked)
        return battle(monster, spellbook_drop=True)
    slow_print("The hallway is quiet… for now.")
    lazerus_banter(LAZERUS_HALLWAY_BANTER)
    return "safe"


def spell_upgrade_cost(spell):
    upgrade = spell_upgrades[spell]
    return 12 + 3 * max(upgrade["low"], upgrade["high"])


def shop():
    print()
    lazerus_banter(LAZERUS_SHOP_BANTER)
    prices = {
        "1": ("Potion", 10, lambda: add_potion()),
        "2": ("Scroll of Flames", 8, lambda: add_scroll("Scroll of Flames")),
        "3": ("Scroll of Frost", 8, lambda: add_scroll("Scroll of Frost")),
        "4": ("Scroll of Thunder", 10, lambda: add_scroll("Scroll of Thunder")),
        "5": ("Mana Regeneration Potion", 15, lambda: add_mana_potion()),
    }
    while True:
        section_header(f"🏪 Academy Shop — Gems: {player['gems']}")
        if slow_print is compact_print:
            for index, (name, cost, _purchase) in prices.items():
                details = ["+2 bonus mana per turn for 3 turns"] if index == "5" else []
                compact_menu_entry(index, name, cost, details)
            compact_menu_entry("6", "Upgrade a spell (from 12 gems)", None, [])
            print()
            slow_print("7. Leave shop")
        else:
            slow_print("1. Potion (10 gems)\n2. Scroll of Flames (8 gems)\n3. Scroll of Frost (8 gems)\n4. Scroll of Thunder (10 gems)\n5. Mana Regeneration Potion — 15 gems (+2 bonus mana per turn for 3 turns)\n6. Upgrade a spell (from 12 gems)\n7. Leave shop")
        choice = ask("What would you like to buy")
        if choice in prices:
            _name, cost, purchase = prices[choice]
            if player["gems"] < cost:
                slow_print("Not enough gems!")
            else:
                player["gems"] -= cost
                purchase()
        elif choice == "6":
            upgradeable = [spell for spell in mage.spells if spell in spell_upgrades]
            if player["gems"] < 12:
                slow_print("Not enough gems!")
                continue
            if not upgradeable:
                slow_print("You have no upgradeable spells yet.")
                continue
            for index, spell in enumerate(upgradeable, 1):
                cost = spell_upgrade_cost(spell)
                if slow_print is compact_print:
                    compact_menu_entry(index, spell, cost, compact_spell_details(spell))
                else:
                    slow_print(f"{index}. {spell} ({cost} gems) — {describe_spell(spell)}")
            selected = ask("Choose a spell number")
            if not selected.isdigit() or not 1 <= int(selected) <= len(upgradeable):
                slow_print("Invalid spell.")
                continue
            spell = upgradeable[int(selected) - 1]
            cost = spell_upgrade_cost(spell)
            if player["gems"] < cost:
                slow_print("Not enough gems!")
                continue
            spell_upgrades[spell]["low"] += 1
            spell_upgrades[spell]["high"] += 1
            player["gems"] -= cost
            slow_print(f"✨ {spell} has been upgraded!")
        elif choice == "7":
            return
        else:
            slow_print("Invalid choice.")


def compact_menu_entry(index, title, cost, details):
    price = "" if cost is None else f" — {'free' if cost == 0 else f'{cost} gems'}"
    compact_print(f"\n{index}. {title}{price}")
    for detail in details:
        print(textwrap.fill(
            detail, width=COMPACT_TEXT_WIDTH, initial_indent="   ", subsequent_indent="   ",
            break_long_words=False, break_on_hyphens=False,
        ))


def replacement_details(spell, inherited_from):
    if not inherited_from:
        return []
    details = [f"Replaces {inherited_from}"]
    upgrade = spell_upgrades.get(inherited_from)
    if upgrade and (upgrade["low"] or upgrade["high"]):
        if upgrade["low"] == upgrade["high"]:
            bonus = f"+{upgrade['low']} damage"
        else:
            bounds = []
            if upgrade["low"]:
                bounds.append(f"+{upgrade['low']} min")
            if upgrade["high"]:
                bounds.append(f"+{upgrade['high']} max")
            bonus = f"{', '.join(bounds)} damage"
        details.append(f"Shop bonus kept: {bonus}")
    family = spell_family(spell)
    if family and spell_training[family]:
        details.append(f"Training kept: +{spell_training[family]} damage")
    return details


def compact_spell_details(spell, inherited_from=None):
    mana_cost = SPELL_DATA[spell][3]
    spell_effect = describe_spell(spell, inherited_from=inherited_from).partition(" — costs ")[0]
    if spell in DAMAGE_SPELLS:
        low, high = spell_damage_range(spell, inherited_from=inherited_from)
        details = [f"Damage: {low}-{high} | Mana: {mana_cost}"]
        if spell in SPELL_EXTRA_EFFECTS:
            details.append(f"Effect: {SPELL_EXTRA_EFFECTS[spell]}")
        family = spell_family(spell)
        if family:
            details.append(f"Level {spell_training[family] + 1}")
    else:
        details = [f"Mana: {mana_cost}", spell_effect]
    details.extend(replacement_details(spell, inherited_from))
    return details


def lessons():
    global spellbook_state
    print()
    lazerus_banter(LAZERUS_LESSON_BANTER)
    if spellbook_state == "unfound":
        print()
        lazerus_says("Some creatures carry old spellbooks. Bring one here and we might learn something useful.")
    sale = [("Fireball", 8), ("Inferno", 14), ("Hellfire", 22), ("Ice Shard", 8), ("Glacial Spike", 14), ("Absolute Zero", 22), ("Searing Rune", 6), ("Mana Leech", 6), ("Advanced Spark", 8), ("Reflect", 0), ("Dodge", 0), ("Minor Mend", 5), ("Greater Restore", 12)]
    while True:
        available = []
        for spell, cost in sale:
            family = spell_family(spell)
            owned_family = family and any(s in mage.spells for s in SPELL_FAMILIES[family])
            if spell in ("Fireball", "Ice Shard") and owned_family:
                continue
            replacement = SPELL_REPLACEMENTS.get(spell)
            if spell in mage.spells or (replacement and replacement not in mage.spells):
                continue
            available.append((spell, cost, None))
        for family in SPELL_FAMILIES:
            if any(s in mage.spells for s in SPELL_FAMILIES[family]):
                available.append((f"Train {family}", 8 + spell_training[family] * 4, family))
        section_header(f"📘 Spell Classroom — Gems: {player['gems']}")
        choices = {}
        current_group = None
        for index, (spell, cost, family) in enumerate(available, 1):
            choices[str(index)] = (spell, cost, family)
            if family:
                group = "Training"
            elif spell in ("Reflect", "Dodge"):
                group = "Defense spells"
            elif spell in ("Minor Mend", "Greater Restore"):
                group = "Healing spells"
            else:
                group = "Attack spells"
            if group != current_group:
                slow_print(f"\n{group}")
                current_group = group
            replacement = SPELL_REPLACEMENTS.get(spell)
            if family:
                current = next(s for s in SPELL_FAMILIES[family] if s in mage.spells)
                detail = f"Add +1 damage to {current} ({family} family, Level {spell_training[family] + 2}); keeps current spell"
                compact_details = [detail]
            else:
                detail = describe_spell(spell, inherited_from=replacement)
                compact_details = compact_spell_details(spell, inherited_from=replacement)
                for replacement_detail in replacement_details(spell, replacement):
                    detail += f" — {replacement_detail}"
            if slow_print is compact_print:
                compact_menu_entry(index, spell, cost, compact_details)
            else:
                action = spell if family else f"Learn {spell}"
                slow_print(f"{index}. {action} ({'free' if cost == 0 else f'{cost} gems'}) — {detail}")
        if spellbook_state == "held":
            for family in SPELL_FAMILIES:
                if any(s in mage.spells for s in SPELL_FAMILIES[family]):
                    current = next(s for s in SPELL_FAMILIES[family] if s in mage.spells)
                    if current_group != "Training":
                        slow_print("\nTraining")
                        current_group = "Training"
                    index = str(len(choices) + 1)
                    choices[index] = (f"Use spellbook for {family}", 0, family)
                    if slow_print is compact_print:
                        compact_menu_entry(index, f"Use spellbook: train {family}", 0, [
                            f"Add +1 damage to {current}; Level {spell_training[family] + 2}; consumes book",
                        ])
                    else:
                        slow_print(f"{index}. Use spellbook: train {family} — add +1 damage to {current}, Level {spell_training[family] + 2} (free, consumes book)")
            if not any(choice[0].startswith("Use spellbook") for choice in choices.values()):
                slow_print("Your spellbook can train a family after you learn Fireball or Ice Shard.")
        leave = str(len(choices) + 1)
        if slow_print is compact_print:
            print()
        slow_print(f"{leave}. Leave classroom")
        choice = ask("Choose a lesson")
        if choice == leave:
            return
        if choice not in choices:
            slow_print("Invalid choice.")
            continue
        spell, cost, family = choices[choice]
        if player["gems"] < cost:
            slow_print("Not enough gems!")
            continue
        player["gems"] -= cost
        if family:
            spell_training[family] += 1
            if spell.startswith("Use spellbook"):
                spellbook_state = "used"
                slow_print("The spellbook is consumed.")
            slow_print(f"✨ {family} is now Level {spell_training[family] + 1}!")
            continue
        replacement = SPELL_REPLACEMENTS.get(spell)
        if replacement and replacement in mage.spells:
            if replacement in spell_upgrades and spell in spell_upgrades:
                for bound in ("low", "high"):
                    spell_upgrades[spell][bound] += spell_upgrades[replacement][bound]
                    spell_upgrades[replacement][bound] = 0
            mage.spells[mage.spells.index(replacement)] = spell
        else:
            mage.spells.append(spell)
        slow_print(f"✨ You learned {spell}!")


def show_status():
    slow_print("\n📊 Apprentice Status")
    slow_print(f"Name: {player['name'] or 'Unnamed Apprentice'}")
    slow_print(f"Level: {mage.level} | EXP: {mage.exp}/{mage.exp_to_next_level}")
    print(f"HP: [{resource_bar(mage.hp, mage.max_hp, 'HP')}] {mage.hp}/{mage.max_hp}")
    print(f"Mana: [{resource_bar(mage.mana, mage.max_mana, 'Mana')}] {mage.mana}/{mage.max_mana}")
    slow_print(f"Gems: {player['gems']} | Bosses defeated: {bosses_defeated}")
    slow_print(f"Tournament best: {tournament_best}")
    slow_print(f"Potions: {player['inventory']['potions']} HP, "
               f"{player['inventory']['mana_potions']} Mana, "
               f"{player['inventory']['minor_mana_potions']} Minor Mana | "
               f"Scrolls: {len(player['inventory']['scrolls'])}")
    if spellbook_state == "held":
        slow_print("Old spellbook: use in the classroom after learning Fireball or Ice Shard")
    slow_print("Spells: " + ", ".join(mage.spells))
    unlocked = [name for key, name in ACHIEVEMENTS.items() if achievements[key]]
    slow_print("Achievements: " + (", ".join(unlocked) if unlocked else "None yet"))
    for family, level in spell_training.items():
        if level:
            slow_print(f"{family} training: Level {level + 1}")


def boss_battle():
    global bosses_defeated
    boss = next_boss_details()
    boss_number = f"{boss['number']}/{len(BOSS_NAMES)}" if boss["number"] <= len(BOSS_NAMES) else str(boss["number"])
    slow_print(f"\n💀 Boss {boss_number}: {boss['name']}")
    slow_print(f"HP: {boss['hp']} | Attack: {boss['atk']} | Reward: {boss['reward']} EXP and gems")
    slow_print("Boss HP and attack may scale up with your maximum HP and strongest damage spell.")
    slow_print(f"Special ability: {SPECIAL_DESCRIPTIONS[boss['special']]}. Phase two begins at half HP and adds 2 attack.")
    if boss["number"] == 1:
        slow_print("Tip: Rest before the fight if you are not at full HP and mana. You can also prepare Reflect or use a potion.")
    if not ask_yes_no("Face this boss? (yes/no)"):
        slow_print("You return to the main hall.")
        return "cancelled"
    lazerus_banter(LAZERUS_BOSS_BANTER)
    boss_warning()
    slow_print(f"\n💀 {boss['name']} emerges!")
    recap = {}
    result = battle(boss, can_flee=False, player_attack_range=(1, 2), recap=recap)
    if result != "victory":
        show_combat_recap(recap)
        return result
    bosses_defeated += 1
    unlock("first_boss")
    if bosses_defeated == len(BOSS_NAMES):
        slow_print("\n🏆 The Celestial Devourer, the mightiest of the Academy's bosses, has fallen!")
        slow_print("\n🎉 You have conquered the Academy Trial!")
        unlock("campaign_complete")
        lazerus_says("Death has been cheated, vengeance served. Not bad for a man who tripped over his own robes.")
        show_combat_recap(recap)
        save_game(AUTOSAVE_FILE, autosave=True)
        return "campaign_victory"
    slow_print(f"\n🏆 Boss {bosses_defeated} defeated! The next boss is now available.")
    if bosses_defeated % 3 == 0:
        lazerus_says("Another milestone. The final boss is getting closer—and so is my revenge.")
        old_hp, old_mana = mage.max_hp, mage.max_mana
        mage.max_hp += 5
        mage.max_mana += 2
        mage.hp, mage.mana = mage.max_hp, mage.max_mana
        add_potion()
        slow_print("🌟 Milestone reward! +5 max HP, +2 max Mana, a potion, and full recovery!")
        animate_resource("HP", old_hp, mage.hp, mage.max_hp)
        animate_resource("Mana", old_mana, mage.mana, mage.max_mana)
    show_combat_recap(recap)
    save_game(AUTOSAVE_FILE, autosave=True)
    return "victory"


def tournament_opponent(round_number):
    difficulty = "difficult" if round_number % 3 == 0 or round_number % 10 == 0 else "medium"
    opponent = random.choice(TOURNAMENT_MONSTERS[difficulty]).copy()
    tier = (round_number - 1) // 5
    strongest_spell = max(
        (spell_damage_range(spell)[1] for spell in mage.spells if spell in DAMAGE_SPELLS),
        default=2,
    )
    opponent["hp"] = max(opponent["hp"], 4 * strongest_spell) + tier * 12
    opponent["atk"] = max(opponent["atk"], (mage.max_hp + 9) // 10) + tier
    opponent["reward"] += tier * 3
    return difficulty, opponent


def tournament():
    global tournament_best
    if not endless_mode:
        slow_print("Tournament Mode unlocks after completing the campaign and entering Endless Mode.")
        return
    slow_print("Tournament: fight until defeat or retire between rounds. Results save to a separate tournament slot.")
    if not ask_yes_no("Enter the tournament? (yes/no)"):
        return
    streak = 0
    while True:
        difficulty, opponent = tournament_opponent(streak + 1)
        slow_print(f"\nTournament round {streak + 1}: {opponent['name']} ({difficulty})")
        slow_print(f"HP: {opponent['hp']} | Attack: {opponent['atk']}")
        if battle(opponent, can_flee=False) != "victory":
            mage.hp = 1
            mage.burn_turns = mage.frozen_turns = 0
            slow_print("The tournament ends in defeat. You return safely to the hall with 1 HP.")
            lazerus_says("Train harder and try again. Even I had to fall before I could rise.")
            break
        streak += 1
        if streak > tournament_best:
            tournament_best = streak
            if streak in TOURNAMENT_MILESTONES:
                reward = TOURNAMENT_MILESTONES[streak]
                player["gems"] += reward
                slow_print(f"Tournament milestone: {streak} wins! Earned {reward} bonus gems.")
        slow_print(f"Current streak: {streak} | Personal best: {tournament_best}")
        if not ask_yes_no("Fight the next tournament opponent? (yes/no)"):
            slow_print("You retire from the tournament and return to the hall.")
            break
        mage.hp = min(mage.max_hp, mage.hp + max(1, mage.max_hp // 5))
        mage.mana = min(mage.max_mana, mage.mana + max(1, mage.max_mana // 5))
        slow_print("Between rounds you recover 20% of your maximum HP and mana.")
    slow_print(f"Tournament finished: {streak} wins. Personal best: {tournament_best}.")
    save_game(TOURNAMENT_SAVE_FILE, autosave=True)


def reset_game():
    global bosses_defeated, endless_mode, spellbook_state, tournament_best
    mage.reset()
    player["gems"] = 0
    player["inventory"]["potions"] = 0
    player["inventory"]["mana_potions"] = 0
    player["inventory"]["minor_mana_potions"] = 0
    player["inventory"]["scrolls"].clear()
    bosses_defeated = 0
    endless_mode = False
    for key in achievements:
        achievements[key] = False
    spellbook_state = "unfound"
    rare_scrolls_found.clear()
    tournament_best = 0
    for upgrade in spell_upgrades.values():
        upgrade["low"] = upgrade["high"] = 0
    for family in spell_training:
        spell_training[family] = 0


def save_game(path=None, autosave=False):
    path = SAVE_FILE if path is None else path
    if not autosave and os.path.exists(path) and not ask_yes_no("Overwrite the existing save? (yes/no)"):
        slow_print("Save cancelled.")
        return
    data = {
        "version": 3,
        "player": player,
        "mage": {
            "level": mage.level, "exp": mage.exp, "exp_to_next_level": mage.exp_to_next_level,
            "max_hp": mage.max_hp, "hp": mage.hp, "max_mana": mage.max_mana, "mana": mage.mana,
            "spells": mage.spells,
        },
        "bosses_defeated": bosses_defeated,
        "endless_mode": endless_mode,
        "spell_upgrades": spell_upgrades,
        "spell_training": spell_training,
        "spellbook_state": spellbook_state,
        "achievements": achievements,
        "rare_scrolls_found": rare_scrolls_found,
        "tournament_best": tournament_best,
    }
    slow_print("Saving...")
    temporary_path = None
    try:
        directory = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as save:
            temporary_path = save.name
            json.dump(data, save, ensure_ascii=False, indent=2)
            save.write("\n")
        os.replace(temporary_path, path)
        temporary_path = None
        slow_print(f"{'Autosaved' if autosave else 'Game saved'} to {path}.")
    except OSError as error:
        slow_print(f"Could not save game: {error}")
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except OSError as error:
                slow_print(f"Could not remove temporary save file {temporary_path}: {error}")


def validate_save(data):
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def nonnegative(value):
        return type(value) is int and value >= 0

    require(isinstance(data, dict) and type(data.get("version")) is int and data["version"] in (1, 2, 3),
            "Unsupported or missing save version.")
    if data["version"] >= 2:
        require(data.get("spellbook_state") in ("unfound", "held", "used"), "Invalid spellbook state.")
    saved_achievements = data.get("achievements", {})
    require(isinstance(saved_achievements, dict)
            and all(key in ACHIEVEMENTS and type(value) is bool
                    for key, value in saved_achievements.items()), "Invalid achievements.")
    if data["version"] == 3:
        found = data.get("rare_scrolls_found")
        require(isinstance(found, list) and all(isinstance(s, str) and s in RARE_SCROLLS for s in found)
                and len(found) == len(set(found)), "Invalid rare scroll discoveries.")
    require(nonnegative(data.get("tournament_best", 0)), "Invalid tournament best.")
    saved_player = data.get("player")
    saved_mage = data.get("mage")
    upgrades = data.get("spell_upgrades")
    training = data.get("spell_training")
    require(isinstance(saved_player, dict) and isinstance(saved_mage, dict), "Missing player or mage data.")
    inventory = saved_player.get("inventory")
    require(isinstance(saved_player.get("name"), str) and nonnegative(saved_player.get("gems")),
            "Invalid player data.")
    require(isinstance(inventory, dict) and nonnegative(inventory.get("potions")), "Invalid inventory.")
    require(nonnegative(inventory.get("mana_potions", 0))
            and nonnegative(inventory.get("minor_mana_potions", 0)), "Invalid mana potions.")
    scrolls = inventory.get("scrolls")
    require(isinstance(scrolls, list) and all(isinstance(s, str) and s in SCROLL_DATA for s in scrolls),
            "Invalid scrolls.")
    if data["version"] < 3:
        require(not any(s in RARE_SCROLLS for s in scrolls), "Invalid scrolls.")
    for field in ("level", "exp", "exp_to_next_level", "max_hp", "hp", "max_mana", "mana"):
        require(nonnegative(saved_mage.get(field)), f"Invalid {field}.")
    require(saved_mage["level"] >= 1 and saved_mage["exp_to_next_level"] == saved_mage["level"] * 10
            and saved_mage["exp"] < saved_mage["exp_to_next_level"], "Invalid level or experience.")
    require(saved_mage["max_hp"] > 0 and 0 < saved_mage["hp"] <= saved_mage["max_hp"]
            and saved_mage["max_mana"] > 0 and saved_mage["mana"] <= saved_mage["max_mana"],
            "Invalid HP or mana.")
    spells = saved_mage.get("spells")
    valid_spells = set(SPELL_DATA) | (set(LEGACY_SPELL_NAMES) if data["version"] < 3 else set())
    require(isinstance(spells, list) and bool(spells)
            and all(isinstance(s, str) and s in valid_spells for s in spells)
            and len(spells) == len(set(spells)), "Invalid spells.")
    legacy_upgrades = (set(spell_upgrades) - set(LEGACY_SPELL_NAMES.values())) | set(LEGACY_SPELL_NAMES)
    valid_upgrade_keys = (set(spell_upgrades), legacy_upgrades) if data["version"] < 3 else (set(spell_upgrades),)
    require(isinstance(upgrades, dict) and set(upgrades) in valid_upgrade_keys, "Invalid spell upgrades.")
    require(len({LEGACY_SPELL_NAMES.get(s, s) for s in spells}) == len(spells), "Invalid spells.")
    for upgrade in upgrades.values():
        require(isinstance(upgrade, dict) and set(upgrade) == {"low", "high"}
                and nonnegative(upgrade["low"]) and nonnegative(upgrade["high"]), "Invalid spell upgrade.")
    require(isinstance(training, dict) and set(training) == set(spell_training)
            and all(nonnegative(level) for level in training.values()), "Invalid spell training.")
    count = data.get("bosses_defeated")
    endless = data.get("endless_mode")
    require(nonnegative(count) and type(endless) is bool
            and (count >= len(BOSS_NAMES) if endless else count <= len(BOSS_NAMES)), "Invalid campaign progress.")
    if data["version"] == 3:
        require(all(s in found for s in scrolls if s in RARE_SCROLLS)
                and len([s for s in scrolls if s in RARE_SCROLLS]) == len(set(s for s in scrolls if s in RARE_SCROLLS)),
                "Invalid rare scroll inventory.")


def load_game():
    global bosses_defeated, endless_mode, spellbook_state, tournament_best
    slots = {"1": SAVE_FILE, "2": AUTOSAVE_FILE, "4": TOURNAMENT_SAVE_FILE}
    existing = {choice: path for choice, path in slots.items() if os.path.exists(path)}
    if len(existing) > 1:
        while True:
            prompt = "Load which save? 1. Manual  2. Boss autosave  3. Cancel"
            if "4" in existing:
                prompt += "  4. Tournament"
            choice = ask(prompt)
            if choice == "3":
                slow_print("Load cancelled.")
                return
            if choice in existing:
                path = existing[choice]
                break
            slow_print("Choose an existing save slot or cancel.")
    else:
        path = next(iter(existing.values()), SAVE_FILE)
    if not ask_yes_no("Load the save and replace current progress? (yes/no)"):
        slow_print("Load cancelled.")
        return
    try:
        with open(path, encoding="utf-8") as save:
            data = json.load(save)
        validate_save(data)
    except (OSError, ValueError, UnicodeError) as error:
        slow_print(f"Could not load game: {error}")
        return
    if data["version"] < 3:
        data["mage"]["spells"] = [LEGACY_SPELL_NAMES.get(s, s) for s in data["mage"]["spells"]]
        data["spell_upgrades"] = {LEGACY_SPELL_NAMES.get(s, s): value
                                   for s, value in data["spell_upgrades"].items()}
    player.clear()
    player.update(data["player"])
    player["inventory"].setdefault("mana_potions", 0)
    player["inventory"].setdefault("minor_mana_potions", 0)
    for field, value in data["mage"].items():
        if field in ("level", "exp", "exp_to_next_level", "max_hp", "hp", "max_mana", "mana", "spells"):
            setattr(mage, field, value)
    mage.burn_turns = mage.frozen_turns = 0
    bosses_defeated = data["bosses_defeated"]
    endless_mode = data["endless_mode"]
    spell_upgrades.clear()
    spell_upgrades.update(data["spell_upgrades"])
    spell_training.clear()
    spell_training.update(data["spell_training"])
    spellbook_state = data["spellbook_state"] if data["version"] >= 2 else "unfound"
    saved_achievements = data.get("achievements", {})
    achievements.update({key: saved_achievements.get(key, False) for key in ACHIEVEMENTS})
    rare_scrolls_found[:] = data["rare_scrolls_found"] if data["version"] == 3 else []
    tournament_best = data.get("tournament_best", 0)
    slow_print(f"Welcome back, {player['name'] or 'Unnamed Apprentice'}!")
    slow_print(f"Game loaded from {path}.")


def ask_to_restart():
    while True:
        choice = ask("Would you like to restart? (yes/no)").lower()
        if choice in ("yes", "y"):
            reset_game()
            return True
        if choice in ("no", "n"):
            closing_credits()
            return False
        slow_print("Please answer yes or no.")


def offer_endless_mode():
    global endless_mode
    slow_print("\n🌌 The Academy Trial is complete.")
    if ask_yes_no("Enter Endless Ascendant Mode? (yes/no)"):
        endless_mode = True
        mage.hp, mage.mana = mage.max_hp, mage.max_mana
        slow_print("Endless Ascendant Mode unlocked! Ascendant bosses continue beyond the 15-boss campaign.")
        return True
    closing_credits()
    return False


def ask_yes_no(prompt):
    while True:
        choice = ask(prompt).lower()
        if choice in ("yes", "y"):
            return True
        if choice in ("no", "n"):
            return False
        slow_print("Please answer yes or no.")


def main_hall():
    while True:
        section_header("🌌 Endless Ascendant Mode" if endless_mode else "🏛️ You enter the Academy Main Hall.")
        slow_print("\nExplore and prepare\n1. Explore Hallway\n2. Visit Shop\n3. Attend Lessons\n4. Face the Boss")
        slow_print("\nApprentice\n5. Rest (restore HP and Mana)\n6. View Status")
        slow_print("\nGame\n7. Quit Game\n8. Save Game\n9. Load Game")
        if endless_mode:
            slow_print("\nTournament\n10. Enter Tournament")
        choice = ask("Choose an option")
        if choice == "1":
            result = random_encounter()
        elif choice == "2":
            shop()
            continue
        elif choice == "3":
            lessons()
            continue
        elif choice == "4":
            result = boss_battle()
            if result == "campaign_victory" and not endless_mode:
                if offer_endless_mode():
                    continue
                return
        elif choice == "5":
            old_hp, old_mana = mage.hp, mage.mana
            mage.hp, mage.mana = mage.max_hp, mage.max_mana
            slow_print("You rest and recover your strength.")
            animate_resource("HP", old_hp, mage.hp, mage.max_hp)
            animate_resource("Mana", old_mana, mage.mana, mage.max_mana)
            continue
        elif choice == "6":
            show_status()
            continue
        elif choice == "7":
            closing_credits()
            return
        elif choice == "8":
            save_game()
            continue
        elif choice == "9":
            load_game()
            if bosses_defeated == len(BOSS_NAMES) and not endless_mode:
                if not offer_endless_mode():
                    return
            continue
        elif choice == "10" and endless_mode:
            tournament()
            continue
        else:
            slow_print("Invalid choice.")
            continue
        if result == "defeat":
            if ask_to_restart():
                continue
            return


def start_game():
    reset_game()
    slow_print(f"✨ Welcome to {GAME_NAME}!")
    slow_print("A magical trial awaits you...")
    for section in LAZERUS_INTRO:
        if slow_print is compact_print:
            for beat in section:
                compact_print("\n🧙 Lazerus:")
                compact_print(f'"{beat}"', delay=0.015, animate=True)
                input("\nPress Enter to continue...")
        else:
            lazerus_says(" ".join(section))
    player["name"] = ask("🧙 Lazerus: You'll help me, apprentice. First, what's your name?")
    lazerus_says(f"{player['name']}, is it? Fine. Let's go cheat death.")
    if slow_print is compact_print:
        input("\nPress Enter to continue...")
    if ask_yes_no("Would you like a quick tutorial? (yes/no)"):
        slow_print("\nChoose numbered options and press Enter. Explore to fight monsters and earn gems.")
        slow_print("In battle, cast spells, attack, or use items. Rest in the hall to restore HP and mana.")
        slow_print("Visit lessons for spells and the shop for supplies, then face bosses when ready.")
        slow_print("Save and load from the hall. Boss victories also create a separate autosave.")
    main_hall()


if __name__ == "__main__":
    choose_display_mode()
    start_game()
