import builtins
import math
import queue
import re
import sys
import threading
import time
from pathlib import Path

try:
    import pygame
except ImportError as error:
    raise SystemExit(
        "The animated desktop version needs Pygame. Install it with "
        "`python -m pip install -r requirements-desktop.txt`."
    ) from error

import lazerus_the_academy_trials as game


WIDTH, HEIGHT = 1280, 760
FPS = 60
SCROLL_DURATION = 2.2
SCROLL_FLIPPED = {"Scroll of Meteor", "Scroll of Blizzard"}  # projectile art faces left
SCROLL_STAGES = ((0.0, 0.22), (0.22, 0.46), (0.46, 0.69), (0.69, 0.78), (0.78, 0.89), (0.89, 1.0))
CREDITS_GOODBYE = "Thanks for playing! Goodbye, apprentice."
CREDITS_CARDS = (game.GAME_NAME, "Created by: Bellatrix Games", CREDITS_GOODBYE)
CREDITS_CARD_DURATION = 5.0
CREDITS_FADE_DURATION = 0.6
HAIR_COLORS = ("Black", "Brown", "Blond", "Silver", "Red", "Blue")
ROBE_COLORS = ("Dark", "Light")
APPRENTICE_ROWS = ("idle", "walk", "cast", "attack", "hit", "defeat", "victory")
RIGHT_FACING_ENEMIES = {
    "Hexfang Wolf", "Cinderhide Orc", "Rogue Arcanist", "Shadow Lord",
    "Frostfang the Eternal", "The Primordial Dragon",
}
ENEMY_LORE = {
    "Grimoire Gremlin": "This mischievous creature lurks among the Academy's books. Its favorite hiding place bites back.",
    "Soul-Vat Skeleton": "Old soul-vat magic keeps these bones moving. Even empty bones can be dangerous.",
    "Hexfang Wolf": "Arcane energy has sharpened this wolf's fangs. It stalks the halls with uncanny patience.",
    "Cinderhide Orc": "Its hide bears the marks of many fiery battles. It charges through danger rather than around it.",
    "Rogue Arcanist": "This wayward spellcaster roams the Academy's halls. Keep an eye on their magical supplies.",
    "Animated Quill": "A stray enchantment has given this quill a life of its own. Its nib is sharper than it looks.",
    "Dust Sprite": "This little spirit gathers in the Academy's neglected corners. A cloud of dust often gives it away.",
    "Runaway Homunculus": "An experiment slipped free of its maker. Now it scurries through the Academy on its own.",
    "Shadow Lord": "A formidable presence waits in the dark. Its power has earned it a place among the Academy's greatest threats.",
    "The Ashen Knight": "This armored warrior carries the weight of countless battles. Ash marks its passage through the arena.",
    "Frostfang the Eternal": "Frost clings to this ancient opponent. Its icy magic can leave an apprentice reeling.",
    "The Crystal Tyrant": "Gleaming crystal surrounds this imperious foe. Beneath the brilliance lies a dangerous will.",
    "Dread Alchemist": "Potions and forbidden experiments are this alchemist's tools. Their concoctions are best admired from a distance.",
    "The Stormbound King": "Storms answer this ruler's call. A crushing blow can follow even the briefest calm.",
    "Abyssal Warden": "This guardian watches from the depths. Its presence carries the chill of a place untouched by light.",
    "The Lich Sovereign": "Ancient magic binds this ruler to the world. Death has done little to diminish its ambition.",
    "The Academy's First Mage": "The Academy's earliest mage stands among its greatest trials. Old magic still answers that familiar name.",
    "The Void Matriarch": "A presence from the void gathers its strength. Its magic threatens to swallow the light around it.",
    "The Iron Colossus": "Heavy iron guards this towering opponent. Each deliberate movement hints at tremendous strength.",
    "The Thorned Queen": "Thorns surround this regal adversary. Approach with care, even when the arena seems still.",
    "The Eclipsed Twin": "Light and shadow mingle around this mysterious foe. The eclipse offers little warning of its next move.",
    "The Primordial Dragon": "This ancient dragon is a force from an older age. Its sheer presence fills the arena.",
    "The Celestial Devourer": "Lazerus holds this formidable foe responsible for his untimely fall. The final confrontation has been a long time coming.",
}
COLORS = {
    "background": (27, 15, 42),
    "panel": (50, 29, 66),
    "panel_edge": (150, 94, 174),
    "parchment": (244, 220, 190),
    "parchment_shadow": (195, 154, 132),
    "ink": (49, 30, 55),
    "violet": (169, 91, 255),
    "violet_light": (225, 176, 255),
    "gold": (238, 184, 91),
    "hp": (210, 78, 93),
    "mana": (85, 145, 224),
    "white": (255, 246, 232),
}


class GameWindowClosed(Exception):
    pass


class InputRequest:
    def __init__(self, prompt, speaker=None):
        self.prompt = prompt
        self.speaker = speaker
        self.ready = threading.Event()
        self.value = None


class GameBridge:
    """Thread-safe input, output, and animation events for the existing game."""

    def __init__(self):
        self.events = queue.Queue()
        self._active_request = None
        self._active_animation = None
        self._request_lock = threading.Lock()
        self._closed = False

    def write_line(self, text):
        for line in str(text).split("\n"):
            self.events.put(("text", line))

    def ask(self, prompt):
        return self._request(prompt)

    def say(self, speaker, text):
        self._request(text, speaker)

    def _request(self, prompt, speaker=None):
        request = InputRequest(prompt, speaker)
        with self._request_lock:
            if self._closed:
                raise GameWindowClosed
            self._active_request = request
        self.events.put(("dialogue" if speaker else "prompt", request))
        request.ready.wait()
        if request.value is None:
            raise GameWindowClosed
        with self._request_lock:
            self._active_request = None
        return request.value

    def animate(self, name, **details):
        finished = threading.Event()
        with self._request_lock:
            if self._closed:
                raise GameWindowClosed
            self._active_animation = finished
        self.events.put(("animation", name, details, finished))
        finished.wait()
        with self._request_lock:
            self._active_animation = None

    def answer(self, request, value):
        request.value = value
        request.ready.set()

    def close(self):
        with self._request_lock:
            self._closed = True
            request = self._active_request
            animation = self._active_animation
        if request is not None:
            request.ready.set()
        if animation is not None:
            animation.set()


class OutputStream:
    def __init__(self, bridge):
        self.bridge = bridge
        self.buffer = ""

    def write(self, text):
        self.buffer += text
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self.bridge.write_line(line)
        return len(text)

    def print(self, *values, sep=" ", end="\n", file=None, flush=False):
        if file is not None and file is not sys.stdout:
            builtins.print(*values, sep=sep, end=end, file=file, flush=flush)
            return
        self.write(sep.join(str(value) for value in values) + end)
        if flush:
            self.flush()

    def flush(self):
        if self.buffer:
            self.bridge.write_line(self.buffer)
            self.buffer = ""


class Animation:
    def __init__(self):
        self.name = "idle"
        self.started = time.monotonic()
        self.duration = 0.0

    def play(self, name, duration):
        self.name = name
        self.started = time.monotonic()
        self.duration = duration

    def progress(self, now=None):
        if not self.duration:
            return 0.0
        now = time.monotonic() if now is None else now
        return max(0.0, min(1.0, (now - self.started) / self.duration))

    def is_finished(self, now=None):
        return self.duration > 0 and self.progress(now) >= 1

    def update(self, now=None):
        if self.is_finished(now):
            self.name = "idle"
            self.duration = 0.0


def parse_option(line):
    match = re.match(r"^\s*(\d+)\.\s+(.+?)\s*$", line)
    if not match:
        return None
    return match.group(1), match.group(2)


def parse_inline_options(prompt):
    options = re.findall(r"(?:^|\s)(\d+)\.\s+(.+?)(?=\s+\d+\.\s+|$)", prompt)
    return options if len(options) > 1 else []


def wrap_text(text, font, max_width):
    words = str(text).split()
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if font.size(candidate)[0] <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        for character in word:
            if current and font.size(current + character)[0] > max_width:
                lines.append(current)
                current = character
            else:
                current += character
    if current:
        lines.append(current)
    return lines or [""]


def asset_slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def enemy_asset_name(name):
    if re.fullmatch(r"Shadow Lord Ascendant [1-9]\d*", name):
        return "Shadow Lord"
    return re.sub(r"^(?:Veteran|Elite|Champion) ", "", name)


class SpriteAtlas:
    COLUMNS = 4
    ROWS = 6

    def __init__(self, path, row_names, display_size, flip_horizontal=False):
        sheet = pygame.image.load(str(path)).convert_alpha()
        row_count = len(row_names)
        frame_width = sheet.get_width() // self.COLUMNS
        if not row_count or sheet.get_width() % self.COLUMNS or sheet.get_height() % row_count:
            raise ValueError(f"Invalid {self.COLUMNS}x{row_count} animation atlas: {path}")
        frame_height = sheet.get_height() // row_count
        self.rows = {}
        for row, name in enumerate(row_names):
            frames = []
            for column in range(self.COLUMNS):
                source = pygame.Rect(
                    column * frame_width,
                    row * frame_height,
                    frame_width,
                    frame_height,
                )
                frame = sheet.subsurface(source).copy()
                if flip_horizontal:
                    frame = pygame.transform.flip(frame, True, False)
                frames.append(pygame.transform.smoothscale(frame, display_size))
            self.rows[name] = tuple(frames)

    def frame(self, animation, started, duration, now, reduced_motion=False, idle_fps=2.5):
        frames = self.rows.get(animation, self.rows["idle"])
        if reduced_motion:
            if animation == "defeat":
                return frames[-1]
            return self.rows["idle"][0]
        if animation == "idle":
            index = int(now * idle_fps) % len(frames)
        else:
            progress = 1.0 if duration <= 0 else min(1.0, max(0.0, (now - started) / duration))
            index = min(int(progress * len(frames)), len(frames) - 1)
        return frames[index]


class AnimatedDesktopGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(f"{game.GAME_NAME} — Animated Desktop")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("georgia", 18)
        self.small_font = pygame.font.SysFont("georgia", 15)
        self.title_font = pygame.font.SysFont("georgia", 28, bold=True)
        dialogue_fonts = "palatino linotype,book antiqua,georgia,dejavuserif"
        self.lazerus_dialogue_font = pygame.font.SysFont(dialogue_fonts, 20)
        self.lazerus_name_font = pygame.font.SysFont(dialogue_fonts, 20, bold=True, italic=True)
        asset_directory = Path(__file__).resolve().parent / "assets"
        character_directory = asset_directory / "characters"
        self.appearance_directory = character_directory / "appearances"
        self.appearance_cache = {}
        apprentice_rows = ("idle", "walk", "cast", "hit", "victory", "defeat")
        self.apprentice_styles = {
            style: SpriteAtlas(
                character_directory / f"apprentice_{style.lower()}_actions.png",
                apprentice_rows,
                (240, 240),
            )
            for style in ("A", "B")
        }
        self.apprentice_style = "A"
        self.apprentice_hair = "Brown"
        self.apprentice_robe = "Dark"
        self.gremlin_sprites = SpriteAtlas(
            asset_directory / "animations" / "grimoire_gremlin.png",
            ("idle", "move", "attack", "hit", "special", "defeat"),
            (210, 210),
            flip_horizontal=True,
        )
        self.lazerus_sprites = SpriteAtlas(
            asset_directory / "animations" / "lazerus_actions.png",
            ("idle", "walk", "cast", "hit", "victory", "defeat"),
            (120, 120),
        )
        self.lazerus_scene_sprites = SpriteAtlas(
            asset_directory / "animations" / "lazerus_actions.png",
            ("idle", "walk", "cast", "hit", "victory", "defeat"),
            (220, 220),
        )
        sheet = pygame.image.load(str(asset_directory / "animations" / "lazerus_actions.png")).convert_alpha()
        frame_width = sheet.get_width() // SpriteAtlas.COLUMNS
        frame_height = sheet.get_height() // SpriteAtlas.ROWS
        # The victory poses sit lower than their grid row in this artwork.
        self.lazerus_goodbye_frames = tuple(
            pygame.transform.smoothscale(
                sheet.subsurface((column * frame_width, 4 * frame_height + 38,
                                  frame_width, frame_height + 8)),
                (330, 340),
            )
            for column in range(2)
        )
        peace = pygame.image.load(str(asset_directory / "animations" / "lazerus_peace.png")).convert_alpha()
        bounds = peace.get_bounding_rect(min_alpha=10).inflate(24, 24).clip(peace.get_rect())
        peace = peace.subsurface(bounds)
        scale = min(330 / peace.get_width(), 340 / peace.get_height())
        self.lazerus_peace_sprite = pygame.transform.smoothscale(
            peace, (round(peace.get_width() * scale), round(peace.get_height() * scale))
        )
        self.monster_sprites = self._load_roster_sprites(
            asset_directory / "monsters",
            (monster["name"] for monster in game.MONSTERS),
            (220, 240),
        )
        self.boss_sprites = self._load_roster_sprites(
            asset_directory / "bosses",
            game.BOSS_NAMES,
            (250, 250),
        )
        background_directory = asset_directory / "backgrounds"
        self.backgrounds = {
            "exterior": pygame.image.load(background_directory / "academy_exterior.png").convert(),
            "fitting_room": pygame.image.load(background_directory / "academy_fitting_room.png").convert(),
            "hall": pygame.image.load(background_directory / "academy_main_hall.png").convert(),
            "classroom": pygame.image.load(background_directory / "spell_classroom.png").convert(),
            "shop": pygame.image.load(background_directory / "academy_shop.png").convert(),
            "exploration": pygame.image.load(background_directory / "exploration_area.png").convert(),
            "boss_arena": pygame.image.load(background_directory / "boss_arena.png").convert(),
        }
        self.background_cache_key = None
        self.background_cache_surface = None
        self.scroll_effect_directory = asset_directory / "scroll_effects"
        self.scroll_sheets = {}
        for scroll in game.SCROLL_DATA:
            self._scroll_frames(scroll)
        self.scroll_launch = None
        self.magic_effect_sheet = pygame.image.load(
            str(asset_directory / "animations" / "spell_effects.png")
        ).convert_alpha()
        cell_width = self.magic_effect_sheet.get_width() // 3
        cell_height = self.magic_effect_sheet.get_height() // 2
        self.magic_effects = [
            self.magic_effect_sheet.subsurface(
                (index % 3 * cell_width, index // 3 * cell_height, cell_width, cell_height)
            ).copy().premul_alpha()
            for index in range(6)
        ]
        projectile = self.magic_effects[0]
        self.magic_effects[0] = projectile.subsurface(projectile.get_bounding_rect(min_alpha=20)).copy()
        self.bridge = GameBridge()
        self.messages = []
        self.option_details = {}
        self.update_scroll = 0
        self.options = []
        self.option_page = 0
        self.focused_option = None
        self.prompt = None
        self.dialogue = None
        self.dialogue_page = 0
        self.credits_page_started = 0.0
        self.credits_fade_surface = None
        self.intro_finished = False
        self.prompt_animation_started = 0.0
        self.input_text = ""
        self.input_focused = False
        self.active_animation = None
        self.active_animation_name = ""
        self.animation_started = 0.0
        self.animation_duration = 0.0
        self.player_animation = Animation()
        self.player_defeated = False
        self.enemy_animation = Animation()
        self.enemy_name = ""
        self.enemy_hp = 0
        self.enemy_max_hp = 0
        self.enemy_clear_at = 0.0
        self.animation_note = ""
        self.scene_name = "exterior"
        self.status_bars_visible = False
        self.is_boss_encounter = False
        self.reduced_motion = False
        self.error = None
        self.worker = threading.Thread(target=self._run_game, daemon=True)
        self.worker.start()

    @staticmethod
    def _load_roster_sprites(directory, names, size):
        sprites = {}
        for name in names:
            path = directory / f"{asset_slug(name)}.png"
            sprite = pygame.image.load(str(path)).convert_alpha()
            if name in RIGHT_FACING_ENEMIES:
                sprite = pygame.transform.flip(sprite, True, False)
            scale = min(size[0] / sprite.get_width(), size[1] / sprite.get_height())
            sprite = pygame.transform.smoothscale(
                sprite, (max(1, round(sprite.get_width() * scale)),
                         max(1, round(sprite.get_height() * scale)))
            )
            sprite.set_alpha(235)
            sprites[name] = sprite
        return sprites

    def _set_appearance(self, style, hair, robe):
        key = (style, hair, robe)
        if key not in self.appearance_cache:
            path = self.appearance_directory / (
                f"apprentice_{style.lower()}_{hair.lower()}_{robe.lower()}.png"
            )
            self.appearance_cache[key] = SpriteAtlas(path, APPRENTICE_ROWS, (240, 240))
        self.apprentice_styles[style] = self.appearance_cache[key]
        self.apprentice_style, self.apprentice_hair, self.apprentice_robe = key

    def _run_game(self):
        missing = object()
        patched = {
            "print": getattr(game, "print", missing),
            "ask": game.ask,
            "lazerus_says": game.lazerus_says,
            "LAZERUS_INTRO": game.LAZERUS_INTRO,
            "slow_print": game.slow_print,
            "animate_resource": game.animate_resource,
            "hit_flash": game.hit_flash,
            "spell_cast_effect": game.spell_cast_effect,
            "scroll_cast_effect": game.scroll_cast_effect,
            "cast_spell": game.cast_spell,
            "boss_warning": game.boss_warning,
            "supports_terminal_controls": game.supports_terminal_controls,
            "accent_print": game.accent_print,
            "closing_credits": game.closing_credits,
        }
        output = OutputStream(self.bridge)
        game.print = output.print
        name_submitted = False
        greeting_finished = False

        def ask(prompt):
            nonlocal name_submitted
            prefix = "🧙 Lazerus: "
            if prompt.startswith(prefix):
                self.bridge.say("Lazerus", prompt[len(prefix):])
                answer = self.bridge.ask("What is your apprentice's name?")
                self.bridge.events.put(("fitting-room", True))
                self.bridge.say(
                    "Lazerus",
                    "Step up to the magic mirror, apprentice! Let's find a look worthy of the Academy.",
                )
                hair, robe = "Brown", "Dark"
                step = "style"
                while True:
                    if step == "style":
                        selection = self.bridge.ask("Choose your apprentice: 1. Boy  2. Girl").strip().lower()
                        if selection not in ("1", "boy", "a", "2", "girl", "b"):
                            self.bridge.write_line("Please choose Boy or Girl (1 or 2).")
                            continue
                        style = "A" if selection in ("1", "boy", "a") else "B"
                        label = "Boy" if style == "A" else "Girl"
                        self.bridge.events.put(("appearance", style, hair, robe))
                        step = "confirm-style"
                    elif step == "hair":
                        selection = self.bridge.ask(
                            "Choose hair color: 1. Black  2. Brown  3. Blond  "
                            "4. Silver  5. Red  6. Blue  7. Back"
                        ).strip().lower()
                        if selection in ("7", "back"):
                            step = "style"
                            continue
                        options = {str(index): color for index, color in enumerate(HAIR_COLORS, 1)}
                        options.update({color.lower(): color for color in HAIR_COLORS})
                        if selection not in options:
                            self.bridge.write_line("Please choose a hair color or Back.")
                            continue
                        hair = options[selection]
                        self.bridge.events.put(("appearance", style, hair, robe))
                        step = "confirm-hair"
                    elif step == "robe":
                        selection = self.bridge.ask(
                            "Choose robe color: 1. Dark  2. Light  3. Back"
                        ).strip().lower()
                        if selection in ("3", "back"):
                            step = "hair"
                            continue
                        options = {str(index): color for index, color in enumerate(ROBE_COLORS, 1)}
                        options.update({color.lower(): color for color in ROBE_COLORS})
                        if selection not in options:
                            self.bridge.write_line("Please choose Dark, Light, or Back.")
                            continue
                        robe = options[selection]
                        self.bridge.events.put(("appearance", style, hair, robe))
                        step = "confirm-robe"
                    else:
                        description = {"confirm-style": label, "confirm-hair": f"{hair} hair",
                                       "confirm-robe": f"{robe} robes"}[step]
                        choice = self.bridge.ask(
                            f"Choose {description}? 1. Perfect!  2. Try another look"
                        ).strip().lower()
                        if choice in ("2", "back", "try another look"):
                            step = {"confirm-style": "style", "confirm-hair": "hair",
                                    "confirm-robe": "robe"}[step]
                        elif choice in ("1", "confirm", "perfect", "perfect!"):
                            if step == "confirm-robe":
                                self.bridge.events.put(("fitting-room", False))
                                name_submitted = True
                                return answer
                            step = "hair" if step == "confirm-style" else "robe"
                        else:
                            self.bridge.write_line("Please choose Perfect! or Try another look (1 or 2).")
            return self.bridge.ask(prompt)

        def lazerus_says(text):
            nonlocal greeting_finished
            self.bridge.say("Lazerus", text)
            if name_submitted and not greeting_finished:
                greeting_finished = True
                self.bridge.events.put(("intro-finished",))

        game.ask = ask
        game.lazerus_says = lazerus_says
        game.LAZERUS_INTRO = tuple((beat,) for section in game.LAZERUS_INTRO for beat in section)
        game.slow_print = lambda text, delay=0: self.bridge.write_line(text)
        game.animate_resource = lambda *args, **kwargs: None
        game.hit_flash = lambda amount, target="enemy", critical=False: self.bridge.animate(
            "hit", amount=amount, target=target, critical=critical
        )
        game.spell_cast_effect = lambda spell: self.bridge.animate("cast", spell=spell)
        game.scroll_cast_effect = lambda scroll: self.bridge.animate("scroll", scroll=scroll)

        def cast_spell(spell, chilled=False):
            result = patched["cast_spell"](spell, chilled)
            if result in ("healed", "reflect", "dodge"):
                self.bridge.animate("cast", spell=spell)
            return result

        game.cast_spell = cast_spell
        game.boss_warning = lambda message="BOSS APPROACHING": self.bridge.animate(
            "boss-warning", message=message
        )
        game.supports_terminal_controls = lambda: False
        game.accent_print = lambda text, _color: self.bridge.write_line(text)
        def closing_credits():
            self.bridge.say("Credits", "")

        game.closing_credits = closing_credits
        try:
            game.start_game()
            output.flush()
        except GameWindowClosed:
            pass
        except Exception as error:
            self.error = f"Game stopped unexpectedly: {error}"
            self.bridge.events.put(("error", self.error))
        finally:
            output.flush()
            for name, function in patched.items():
                if name == "print" and function is missing:
                    delattr(game, name)
                else:
                    setattr(game, name, function)
            self.bridge.events.put(("finished",))

    def _consume_events(self):
        while True:
            try:
                event = self.bridge.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "text":
                self._add_message(event[1])
            elif event[0] == "prompt":
                self.prompt = event[1]
                self.prompt_animation_started = time.monotonic()
                self.input_text = ""
                self.input_focused = False
                pygame.key.stop_text_input()
                inline_options = parse_inline_options(self.prompt.prompt)
                if inline_options:
                    self.options = inline_options
                    self.option_page = 0
            elif event[0] == "dialogue":
                self.dialogue = event[1]
                self.dialogue_page = 0
                if self.dialogue.speaker == "Credits":
                    self.credits_page_started = time.monotonic()
            elif event[0] == "intro-finished":
                self.intro_finished = True
            elif event[0] == "appearance":
                self._set_appearance(*event[1:])
            elif event[0] == "fitting-room":
                self._change_scene("fitting_room" if event[1] else "exterior", animate_player=False)
            elif event[0] == "animation":
                _, name, details, finished = event
                self.active_animation = finished
                self.active_animation_name = name
                self.animation_started = time.monotonic()
                self.scroll_launch = None
                self.animation_duration = {
                    "cast": 1.8,
                    "scroll": SCROLL_DURATION,
                    "hit": 0.45,
                    "boss-warning": 0.8,
                }.get(name, 0.6)
                self.animation_note = details.get("spell", details.get("scroll", details.get("message", "")))
                if self.reduced_motion:
                    self.animation_duration = 0
                    finished.set()
                    self.active_animation = None
                    continue
                if name in ("cast", "scroll"):
                    self.player_animation.play("cast", self.animation_duration)
                elif name == "hit" and details.get("target") == "player":
                    self.player_animation.play("hit", self.animation_duration)
                    self.enemy_animation.play("attack", self.animation_duration)
                elif name == "hit":
                    self.enemy_animation.play("hit", self.animation_duration)
                    self.enemy_hp = max(0, self.enemy_hp - details.get("amount", 0))
                elif name == "boss-warning":
                    self.enemy_animation.play("entrance", self.animation_duration)
            elif event[0] == "error":
                self.error = event[1]
                self._add_message(event[1])
            elif event[0] == "finished":
                self.prompt = None
                self.dialogue = None
                self._add_message("Game session ended.")

    def _add_message(self, line):
        if re.match(r"^Player (?:HP|Mana): \[.*\] \d+/\d+$", line):
            return
        enemy_hp = re.match(r"^(.+?) HP: \[.*\] (\d+)/(\d+)$", line)
        if enemy_hp and enemy_hp.group(1) != "Player":
            self.enemy_name = enemy_hp.group(1)
            self.enemy_hp = int(enemy_hp.group(2))
            self.enemy_max_hp = int(enemy_hp.group(3))
            return
        option = parse_option(line)
        if option:
            if self.scene_name == "classroom" and " — " in option[1]:
                number, label, detail = option[0], *option[1].split(" — ", 1)
                self.option_details[number] = detail
                option = (number, label)
            self.options.append(option)
            self.options = self.options[-20:]
            return
        if line.strip() in ("Explore and prepare", "Apprentice", "Game",
                            "Attack spells", "Defense spells", "Healing spells", "Training"):
            return
        if not line.strip() and (not self.messages or not self.messages[-1].strip()):
            return
        self.messages.append(line)
        self.messages = self.messages[-100:]
        self.update_scroll = 0
        enemy = re.search(r"^(?:A |💀 )(.+?)(?: \(Level \d+\))? (?:appears|emerges)!$", line)
        if enemy:
            self.enemy_name = enemy.group(1)
            self.enemy_clear_at = 0
            self._change_scene(
                "boss_arena" if self.is_boss_encounter else "exploration",
                animate_player=False,
            )
            if not self.reduced_motion:
                self.enemy_animation.play("entrance", 0.8)
        if re.match(r"💀 Boss \d+", line):
            self.is_boss_encounter = True
        if "Academy Main Hall" in line or "Endless Ascendant Mode" in line:
            self.is_boss_encounter = False
            if self.player_defeated:
                self.player_defeated = False
                self.player_animation = Animation()
                self.enemy_name = ""
                self.enemy_hp = self.enemy_max_hp = 0
                self.enemy_clear_at = 0
            self._change_scene("hall")
        elif "Academy Shop" in line:
            self._change_scene("shop")
        elif "Spell Classroom" in line:
            self._change_scene("classroom")
        elif line.startswith("The hallway is quiet"):
            self._change_scene("exploration")
        if "Victory!" in line:
            if not self.reduced_motion:
                self.player_animation.play("victory", 0.8)
                self.enemy_animation.play("defeat", 0.8)
                self.enemy_clear_at = time.monotonic() + 0.8
            else:
                self.enemy_name = ""
                self.enemy_hp = self.enemy_max_hp = 0
        elif "You flee from battle!" in line:
            if not self.reduced_motion:
                self.enemy_animation.play("exit", 0.45)
                self.enemy_clear_at = time.monotonic() + 0.45
            else:
                self.enemy_name = ""
                self.enemy_hp = self.enemy_max_hp = 0
        elif "You have fallen in battle" in line:
            self.player_defeated = True
            self.player_animation.play("defeat", 0 if self.reduced_motion else 0.8)
            self.enemy_clear_at = 0
        if self.enemy_clear_at:
            self._change_scene("hall", animate_player=False)

    def _change_scene(self, scene_name, animate_player=False):
        if scene_name == "hall":
            self.status_bars_visible = True
        if scene_name == self.scene_name:
            return
        self.scene_name = scene_name
        if animate_player and not self.reduced_motion:
            self.player_animation.play("walk", 0.55)

    def _submit(self, value=None):
        if self.prompt is None:
            return
        value = self.input_text.strip() if value is None else value
        if not value:
            return
        request = self.prompt
        self.prompt = None
        self.options.clear()
        self.option_details.clear()
        self.option_page = 0
        self.focused_option = None
        self.messages.clear()
        self.update_scroll = 0
        self.input_text = ""
        self.input_focused = False
        pygame.key.stop_text_input()
        self.bridge.answer(request, value)

    def _toggle_reduced_motion(self):
        self.reduced_motion = not self.reduced_motion
        if self.reduced_motion:
            self.player_animation = Animation()
            if self.player_defeated:
                self.player_animation.play("defeat", 0)
            self.enemy_animation = Animation()
            if self.active_animation:
                self.active_animation.set()
                self.active_animation = None
        self._add_message(f"Reduced motion {'on' if self.reduced_motion else 'off'}.")

    def _advance_dialogue(self, now=None):
        if self.dialogue is None:
            return
        pages = self._dialogue_pages()
        if self.dialogue_page + 1 < len(pages):
            self.dialogue_page += 1
            if self.dialogue.speaker == "Credits":
                self.credits_page_started = time.monotonic() if now is None else now
        else:
            request = self.dialogue
            self.dialogue = None
            self.dialogue_page = 0
            self.bridge.answer(request, "")

    def _handle_event(self, event):
        if event.type == pygame.QUIT:
            self.bridge.close()
            return False
        if event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(
                (max(event.w, 1100), max(event.h, 720)),
                pygame.RESIZABLE,
            )
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if self.dialogue is not None:
                if event.button == 1:
                    self._advance_dialogue()
                return True
            if self.prompt is not None:
                if self._input_rect().collidepoint(event.pos):
                    self.input_focused = True
                    self.focused_option = None
                    pygame.key.start_text_input()
                    pygame.key.set_text_input_rect(self._input_rect())
                    return True
                if len(self.options) > 5 and not self._is_yes_no_prompt():
                    if self._option_page_rect("previous").collidepoint(event.pos):
                        self._change_option_page(-1)
                        return True
                    if self._option_page_rect("next").collidepoint(event.pos):
                        self._change_option_page(1)
                        return True
                for index, option in enumerate(self._visible_options()):
                    rect = self._option_rect(index)
                    if rect.collidepoint(event.pos):
                        self._submit(option[0])
                        break
        elif event.type == pygame.TEXTINPUT:
            if self.prompt is not None and self.dialogue is None and self.input_focused:
                self.input_text += event.text
        elif event.type == pygame.MOUSEWHEEL:
            self._scroll_updates(event.y)
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_DOWN):
            self._scroll_updates(3 if event.key == pygame.K_UP else -3)
        elif event.type == pygame.KEYDOWN and self.dialogue is not None:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._advance_dialogue()
            elif event.key == pygame.K_F2:
                self._toggle_reduced_motion()
            elif event.key == pygame.K_ESCAPE:
                self.bridge.close()
                return False
        elif event.type == pygame.KEYDOWN and self.prompt is not None:
            if event.key == pygame.K_F2:
                self._toggle_reduced_motion()
            elif event.key == pygame.K_TAB:
                self.input_focused = False
                pygame.key.stop_text_input()
                self._focus_option(-1 if event.mod & pygame.KMOD_SHIFT else 1)
            elif event.key == pygame.K_PAGEUP:
                self._change_option_page(-1)
            elif event.key == pygame.K_PAGEDOWN:
                self._change_option_page(1)
            elif event.key == pygame.K_SPACE and self.active_animation:
                self.active_animation.set()
                self.active_animation = None
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.focused_option is not None and not self.input_text.strip():
                    options = self._all_options()
                    if self.focused_option < len(options):
                        self._submit(options[self.focused_option][0])
                else:
                    self._submit()
            elif event.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
            elif event.key == pygame.K_ESCAPE:
                self.bridge.close()
                return False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.bridge.close()
                return False
            if event.key == pygame.K_SPACE and self.active_animation:
                self.active_animation.set()
                self.active_animation = None
            elif event.key == pygame.K_F2:
                self._toggle_reduced_motion()
        return True

    def _is_yes_no_prompt(self):
        return bool(self.prompt and re.search(r"\byes/no\b", self.prompt.prompt, re.IGNORECASE))

    def _all_options(self):
        if self._is_yes_no_prompt():
            return [("yes", "Yes"), ("no", "No")]
        return self.options

    def _visible_options(self):
        if self._is_yes_no_prompt():
            return self._all_options()
        start = self.option_page * 5
        return self.options[start:start + 5]

    def _focus_option(self, direction):
        options = self._all_options()
        if not options:
            return
        if self.focused_option is None:
            self.focused_option = 0 if direction > 0 else len(options) - 1
        else:
            self.focused_option = (self.focused_option + direction) % len(options)
        if not self._is_yes_no_prompt():
            self.option_page = self.focused_option // 5
        self.update_scroll = 0

    def _change_option_page(self, direction):
        if self._is_yes_no_prompt():
            return
        last_page = max(0, (len(self.options) - 1) // 5)
        self.option_page = max(0, min(last_page, self.option_page + direction))
        self.focused_option = None

    def _option_page_rect(self, direction):
        x = self.screen.get_width() - 462
        if direction == "next":
            x += 350
        return pygame.Rect(x, 568 + self._prompt_offset(), 94, 26)

    def _option_rect(self, index):
        width = self.screen.get_width()
        panel_x = width - 480
        return pygame.Rect(panel_x + 18, 414 + index * 30 + self._prompt_offset(), 444, 26)

    def _input_rect(self):
        right = self.screen.get_width() - 480
        return pygame.Rect(right + 18, self.screen.get_height() - 74 + self._prompt_offset(), 424, 36)

    def _prompt_rect(self, right):
        input_rect = self._input_rect()
        if not self._visible_options():
            top = input_rect.y - 42 - 16
        else:
            top = right.bottom - 100 + self._prompt_offset()
        return pygame.Rect(right.x + 18, top, right.width - 36, 42)

    def _enemy_card_lines(self):
        name = wrap_text(self.enemy_name, self.font, 392)
        lore = ENEMY_LORE.get(
            enemy_asset_name(self.enemy_name),
            "A mysterious opponent stands in your path. Watch carefully and choose your spells wisely.",
        )
        return name, wrap_text(lore, self.small_font, 392)

    def _enemy_card_rect(self):
        if not self.enemy_name:
            return None
        name, lore = self._enemy_card_lines()
        height = 20 + len(name) * self.font.get_linesize() + len(lore) * self.small_font.get_linesize()
        return pygame.Rect(self.screen.get_width() - 462, 126, 424, height)

    def _updates_rect(self):
        card = self._enemy_card_rect()
        top = card.bottom + 10 if card else 126
        return pygame.Rect(self.screen.get_width() - 462, top, 424, 381 - top)

    def _update_lines(self):
        return [line for message in self.messages
                for line in wrap_text(message, self.small_font, self._updates_rect().width)]

    def _option_label(self, option):
        if option[0].lower() == option[1].lower():
            return option[1]
        return f"{option[0]}. {option[1]}"

    def _option_label_fits(self, option):
        return self.small_font.size(self._option_label(option))[0] <= 426

    def _option_detail_text(self, option):
        if self.prompt and option[0] in self.option_details:
            return self.option_details[option[0]]
        if self.prompt and self.prompt.prompt in (
                "What would you like to buy", "Pick an item number", "Choose a scroll number"):
            for name in (*game.POTION_DESCRIPTIONS, *game.SCROLL_DATA):
                if option[1] == name or option[1].startswith((name + " ", name + "(", name + "—")):
                    detail = (game.POTION_DESCRIPTIONS[name] if name in game.POTION_DESCRIPTIONS
                              else game.describe_scroll(name))
                    return f"{self._option_label(option).split(' — ', 1)[0]} — {detail}"
        if not self._option_label_fits(option):
            return self._option_label(option)
        return None

    def _detail_option(self):
        if self.prompt is None:
            return None
        for index, option in enumerate(self._visible_options()):
            if self._option_rect(index).collidepoint(pygame.mouse.get_pos()):
                return option if self._option_detail_text(option) else None
        options = self._all_options()
        if self.focused_option is not None and self.focused_option < len(options):
            option = options[self.focused_option]
            return option if self._option_detail_text(option) else None
        return None

    def _panel_lines(self):
        option = self._detail_option()
        if option:
            return ["More details:", ""] + wrap_text(
                self._option_detail_text(option), self.small_font, self._updates_rect().width
            )
        return self._update_lines()

    def _scroll_updates(self, amount):
        capacity = max(1, self._updates_rect().height // self.small_font.get_linesize())
        maximum = max(0, len(self._panel_lines()) - capacity)
        self.update_scroll = max(0, min(maximum, self.update_scroll + amount))

    def _visible_update_lines(self):
        lines = self._panel_lines()
        capacity = max(1, self._updates_rect().height // self.small_font.get_linesize())
        self.update_scroll = min(self.update_scroll, max(0, len(lines) - capacity))
        end = len(lines) - self.update_scroll
        return lines[max(0, end - capacity):end]

    def _scene_rect(self):
        width, height = self.screen.get_size()
        scene_height = int((height - 90) * 0.68) if self.status_bars_visible else height - 144
        return pygame.Rect(38, 88, width - 556, scene_height)

    def _dialogue_rect(self):
        scene = self._scene_rect()
        return pygame.Rect(scene.x + 12, scene.y + 12, scene.width - 24, 146)

    def _intro_bubble_rect(self):
        scene = self._scene_rect()
        width = min(320, scene.width - 24)
        lines = wrap_text(self.dialogue.prompt, self.lazerus_dialogue_font, width - 32)
        height = 66 + min(3, len(lines)) * self.lazerus_dialogue_font.get_linesize()
        anchor_x = scene.x + int(scene.width * 0.72)
        x = max(scene.x + 12, min(scene.right - 12 - width, anchor_x - width * 2 // 3))
        y = max(scene.y + 12, scene.bottom - 260 - height - 16)
        return pygame.Rect(x, y, width, height)

    def _is_intro_dialogue(self):
        return self.dialogue is not None and self.dialogue.speaker == "Lazerus" and not self.intro_finished

    def _dialogue_pages(self):
        if self.dialogue.speaker == "Credits":
            width = min(self.screen.get_width() - 80, 760)
            per_page = max(1, 100 // self.title_font.get_linesize())
            pages = []
            for text in CREDITS_CARDS:
                lines = wrap_text(text, self.title_font, width - 60)
                pages.extend(lines[index:index + per_page] for index in range(0, len(lines), per_page))
            return pages
        intro = self._is_intro_dialogue()
        rect = self._intro_bubble_rect() if intro else self._dialogue_rect()
        font = self.lazerus_dialogue_font if self.dialogue.speaker == "Lazerus" else self.font
        lines = wrap_text(self.dialogue.prompt, font, rect.width - (32 if intro else 156))
        per_page = max(1, (rect.height - 66) // font.get_linesize())
        return [lines[index:index + per_page] for index in range(0, len(lines), per_page)]

    def _draw_dialogue(self, now):
        if self._is_intro_dialogue():
            rect = self._intro_bubble_rect()
            scene = self._scene_rect()
            anchor_x = scene.x + int(scene.width * 0.72)
            tip = (anchor_x, scene.bottom - 227)
            pygame.draw.polygon(self.screen, COLORS["gold"],
                                [(anchor_x - 17, rect.bottom - 2),
                                 (anchor_x + 17, rect.bottom - 2), tip])
            pygame.draw.polygon(self.screen, COLORS["parchment"],
                                [(anchor_x - 12, rect.bottom - 3),
                                 (anchor_x + 12, rect.bottom - 3),
                                 (tip[0], tip[1] - 4)])
            pygame.draw.rect(self.screen, COLORS["parchment"], rect, border_radius=16)
            pygame.draw.rect(self.screen, COLORS["gold"], rect, 2, border_radius=16)
            self._draw_text("Lazerus", (rect.x + 16, rect.y + 8), self.lazerus_name_font, COLORS["ink"])
            pages = self._dialogue_pages()
            self.dialogue_page = min(self.dialogue_page, len(pages) - 1)
            for index, line in enumerate(pages[self.dialogue_page]):
                self._draw_text(line, (rect.x + 16, rect.y + 32 + index * self.lazerus_dialogue_font.get_linesize()),
                                self.lazerus_dialogue_font, COLORS["ink"])
            self._draw_text("Click or Enter", (rect.x + 16, rect.bottom - 23),
                            self.small_font, COLORS["ink"])
            return
        rect = self._dialogue_rect()
        pygame.draw.rect(self.screen, COLORS["panel"], rect, border_radius=12)
        pygame.draw.rect(self.screen, COLORS["gold"], rect, 2, border_radius=12)
        portrait = self.lazerus_sprites.frame("idle", 0, 0, now, self.reduced_motion, idle_fps=0)
        self.screen.blit(portrait, (rect.x + 10, rect.y + 13))
        self._draw_text(self.dialogue.speaker, (rect.x + 140, rect.y + 10),
                        self.lazerus_name_font, COLORS["gold"])
        pages = self._dialogue_pages()
        self.dialogue_page = min(self.dialogue_page, len(pages) - 1)
        for index, line in enumerate(pages[self.dialogue_page]):
            self._draw_text(line, (rect.x + 140, rect.y + 34 + index * self.lazerus_dialogue_font.get_linesize()),
                            self.lazerus_dialogue_font, COLORS["white"])
        self._draw_text("Click or press Enter to continue", (rect.x + 140, rect.bottom - 23),
                        self.small_font, COLORS["parchment"])

    def _prompt_offset(self):
        if not self.prompt or self.reduced_motion:
            return 0
        progress = min(1.0, (time.monotonic() - self.prompt_animation_started) / 0.24)
        return round(14 * (1 - progress))

    def _draw_text(self, text, position, font=None, color=None):
        font = font or self.font
        color = color or COLORS["ink"]
        self.screen.blit(font.render(str(text), True, color), position)

    def _draw_wrapped(self, text, rect, font=None, color=None, line_gap=2):
        font = font or self.small_font
        color = color or COLORS["ink"]
        y = rect.y
        for line in wrap_text(text, font, rect.width):
            self._draw_text(line, (rect.x, y), font, color)
            y += font.get_linesize() + line_gap
            if y > rect.bottom:
                break

    def _draw_intro_card(self, right):
        panel = pygame.Rect(right.x, right.y, right.width, right.height)
        pygame.draw.rect(self.screen, COLORS["parchment"], panel, border_radius=16)
        pygame.draw.rect(self.screen, COLORS["panel_edge"], panel, 3, border_radius=16)
        padding = 24
        title_y = panel.y + 24
        self._draw_text("WELCOME, APPRENTICE", (panel.x + padding, title_y),
                        self.title_font, COLORS["ink"])

        divider_y = title_y + self.title_font.get_linesize() + 10
        pygame.draw.line(self.screen, COLORS["parchment_shadow"],
                         (panel.x + padding, divider_y), (panel.right - padding, divider_y), 2)

        subtitle_y = divider_y + 18
        self._draw_text("A magical trial awaits you...", (panel.x + padding, subtitle_y),
                        self.font, COLORS["ink"])
        hint_y = panel.bottom - self.small_font.get_linesize() - 20
        body_rect = pygame.Rect(
            panel.x + padding,
            subtitle_y + self.font.get_linesize() + 14,
            panel.width - padding * 2,
            max(0, hint_y - subtitle_y - self.font.get_linesize() - 36),
        )
        self._draw_wrapped(
            "Follow Lazerus's story, then choose your name and appearance to begin your Academy trial.",
            body_rect,
            self.small_font,
            COLORS["ink"],
        )
        pygame.draw.line(self.screen, COLORS["parchment_shadow"],
                         (panel.x + padding, hint_y - 12), (panel.right - padding, hint_y - 12), 2)
        hint = "Click or press Enter to continue"
        hint_x = panel.centerx - self.small_font.size(hint)[0] // 2
        self._draw_text(hint, (hint_x, hint_y), self.small_font, COLORS["ink"])

    def _draw_background(self, scene):
        key = (self.scene_name, scene.size)
        if key != self.background_cache_key:
            background = self.backgrounds[self.scene_name]
            scale = max(scene.width / background.get_width(), scene.height / background.get_height())
            scaled_size = (
                round(background.get_width() * scale),
                round(background.get_height() * scale),
            )
            scaled = pygame.transform.smoothscale(background, scaled_size)
            crop = pygame.Rect(0, 0, scene.width, scene.height)
            crop.center = scaled.get_rect().center
            self.background_cache_surface = scaled.subsurface(crop).copy()
            self.background_cache_key = key
        self.screen.blit(self.background_cache_surface, scene.topleft)
        pygame.draw.rect(self.screen, COLORS["panel_edge"], scene, 2, border_radius=16)
        now = time.monotonic()
        for index in range(14):
            x = scene.x + 30 + (index * 67) % max(1, scene.width - 60)
            y = scene.y + 20 + (index * 43) % max(1, scene.height - 40)
            if not self.reduced_motion:
                y += math.sin(now * 1.4 + index) * 7
            pygame.draw.circle(self.screen, COLORS["violet_light"], (int(x), int(y)), 2 + index % 2)

    def _apprentice_pose(self, center_x, floor_y, now):
        animation = self.player_animation
        if not self.player_defeated:
            animation.update(now)
        sprite = self.apprentice_styles[self.apprentice_style].frame(
            animation.name,
            animation.started,
            animation.duration,
            now,
            self.reduced_motion,
            idle_fps=0,
        )
        rect = sprite.get_rect(midbottom=(center_x, floor_y + 5))
        rect.bottom += sprite.get_height() - sprite.get_bounding_rect(min_alpha=32).bottom
        return sprite, rect

    def _draw_apprentice(self, center_x, floor_y, now):
        sprite, rect = self._apprentice_pose(center_x, floor_y, now)
        pygame.draw.ellipse(self.screen, (27, 17, 38), (center_x - 60, floor_y - 9, 120, 18))
        self.screen.blit(sprite, rect)

    def _draw_lazerus_intro(self, center_x, floor_y, now):
        sprite = self.lazerus_scene_sprites.frame("idle", 0, 0, now, self.reduced_motion, idle_fps=0)
        rect = sprite.get_rect(midbottom=(center_x, floor_y + 5))
        pygame.draw.ellipse(self.screen, (27, 17, 38), (center_x - 55, floor_y - 9, 110, 18))
        self.screen.blit(sprite, rect)

    def _enemy_pose(self, center_x, floor_y, now):
        animation = self.enemy_animation
        animation.update(now)
        progress = animation.progress(now)
        asset_name = enemy_asset_name(self.enemy_name)
        if asset_name == "Grimoire Gremlin":
            action = {
                "entrance": "move",
                "exit": "move",
            }.get(animation.name, animation.name)
            sprite = self.gremlin_sprites.frame(
                action,
                animation.started,
                animation.duration,
                now,
                self.reduced_motion,
            )
            rect = sprite.get_rect(midbottom=(center_x, floor_y + 5))
            return sprite, rect, center_x, floor_y, True
        bounce = math.sin(now * 3.2) * 5 if animation.name == "idle" and not self.reduced_motion else 0
        wobble = math.sin(progress * math.pi) * 8 if animation.name == "hit" and not self.reduced_motion else 0
        lunge = math.sin(progress * math.pi) * 30 if animation.name == "attack" and not self.reduced_motion else 0
        exit_shift = progress * 150 if animation.name == "exit" and not self.reduced_motion else 0
        defeat_sink = progress * 70 if animation.name == "defeat" and not self.reduced_motion else 0
        x = int(center_x + wobble - lunge + exit_shift)
        y = int(floor_y + bounce + defeat_sink)
        sprite = self.boss_sprites.get(asset_name) or self.monster_sprites.get(asset_name)
        if sprite:
            if not self.reduced_motion:
                motion = math.sin(progress * math.pi)
                if animation.name == "idle":
                    breath = math.sin(now * 2.2)
                    scale_x, scale_y, angle = 1 - breath * 0.012, 1 + breath * 0.012, 0
                elif animation.name == "attack":
                    scale_x, scale_y, angle = 1 + 0.035 * motion, 1 - 0.025 * motion, 4 * motion
                elif animation.name == "hit":
                    scale_x, scale_y, angle = 1 - 0.035 * motion, 1 + 0.025 * motion, -4 * motion
                else:
                    scale_x, scale_y, angle = 1, 1, 0
                size = (max(1, round(sprite.get_width() * scale_x)),
                        max(1, round(sprite.get_height() * scale_y)))
                if size != sprite.get_size():
                    sprite = pygame.transform.smoothscale(sprite, size)
                if angle:
                    sprite = pygame.transform.rotate(sprite, angle)
            rect = sprite.get_rect(midbottom=(x, y + 5))
            return sprite, rect, x, y, False
        return None, pygame.Rect(x - 54, y - 100, 108, 100), x, y, False

    def _draw_enemy(self, center_x, floor_y, now):
        if not self.enemy_name:
            return
        sprite, rect, x, y, gremlin = self._enemy_pose(center_x, floor_y, now)
        if sprite:
            if gremlin:
                pygame.draw.ellipse(self.screen, (27, 17, 38), (center_x - 54, floor_y - 9, 108, 18))
            else:
                width = max(24, min(140, round(rect.width * 0.7)))
                shadow = pygame.Surface((width, 18), pygame.SRCALPHA)
                pygame.draw.ellipse(shadow, (27, 17, 38, 75), shadow.get_rect())
                self.screen.blit(shadow, shadow.get_rect(center=(x, floor_y)))
            self.screen.blit(sprite, rect)
            return
        pygame.draw.ellipse(self.screen, (27, 17, 38), (x - 54, y - 9, 108, 18))
        color = (100, 55, 127) if "Sprite" in self.enemy_name else (82, 59, 106)
        pygame.draw.ellipse(self.screen, color, (x - 40, y - 93, 80, 80))
        pygame.draw.polygon(self.screen, color, [(x - 28, y - 39), (x - 51, y - 12), (x - 17, y - 26)])
        pygame.draw.polygon(self.screen, color, [(x + 27, y - 42), (x + 53, y - 13), (x + 16, y - 25)])
        pygame.draw.circle(self.screen, COLORS["violet_light"], (x - 13, y - 60), 5)
        pygame.draw.circle(self.screen, COLORS["violet_light"], (x + 13, y - 60), 5)

    def _combat_anchors(self, scene, floor_y, now):
        caster_x = scene.x + int(scene.width * 0.30)
        sprite, rect = self._apprentice_pose(caster_x, floor_y, now)
        bounds = sprite.get_bounding_rect(min_alpha=32).move(rect.topleft)
        caster = bounds.center
        hand = (bounds.right - bounds.width * 0.12, bounds.top + bounds.height * 0.60)
        enemy_x = scene.x + int(scene.width * 0.73)
        if self.enemy_name:
            sprite, rect, _, _, _ = self._enemy_pose(enemy_x, floor_y, now)
            if sprite:
                rect = sprite.get_bounding_rect(min_alpha=32).move(rect.topleft)
            target = rect.center
            contact = (rect.left + rect.width * 0.25, rect.centery)
        else:
            target = (enemy_x, floor_y - 85)
            contact = target
        return caster, hand, target, contact

    def _draw_bar(self, label, value, maximum, rect, color):
        text = self.small_font.render(f"{label}  {value}/{maximum}", True, COLORS["white"])
        max_text_width = max(1, rect.width - 64)
        if text.get_width() > max_text_width:
            height = max(1, round(text.get_height() * max_text_width / text.get_width()))
            text = pygame.transform.smoothscale(text, (max_text_width, height))
        label_width = min(rect.width - 48, max(140, text.get_width() + 16))
        label_rect = pygame.Rect(rect.x, rect.y, label_width, rect.height)
        bar_rect = pygame.Rect(label_rect.right + 8, rect.y, rect.width - label_width - 8, rect.height)
        pygame.draw.rect(self.screen, (63, 45, 70), label_rect, border_radius=8)
        self.screen.blit(text, text.get_rect(midleft=(label_rect.x + 8, label_rect.centery)))
        pygame.draw.rect(self.screen, (63, 45, 70), bar_rect, border_radius=8)
        if maximum > 0:
            fill = max(0, min(bar_rect.width, round(bar_rect.width * value / maximum)))
            if fill:
                pygame.draw.rect(self.screen, color, (bar_rect.x, bar_rect.y, fill, bar_rect.height), border_radius=8)
        pygame.draw.rect(self.screen, COLORS["parchment"], bar_rect, 2, border_radius=8)

    def _draw_enemy_card(self):
        card = self._enemy_card_rect()
        if card is None:
            return
        pygame.draw.rect(self.screen, COLORS["panel"], card, border_radius=10)
        pygame.draw.rect(self.screen, COLORS["gold"], card, 2, border_radius=10)
        names, lore = self._enemy_card_lines()
        y = card.y + 8
        for line in names:
            self._draw_text(line, (card.x + 12, y), self.font, COLORS["gold"])
            y += self.font.get_linesize()
        for line in lore:
            self._draw_text(line, (card.x + 12, y), self.small_font, COLORS["parchment"])
            y += self.small_font.get_linesize()

    def _draw_effect_frame(self, frame, center, height, opacity, additive=False, angle=0, contrast=False):
        if opacity <= 0:
            return
        size = (max(1, round(frame.get_width() * height / frame.get_height())), max(1, round(height)))
        image = pygame.transform.smoothscale(frame, size)
        if angle:
            image = pygame.transform.rotate(image, angle)
        alpha = round(255 * min(1, opacity))
        position = image.get_rect(center=(round(center[0]), round(center[1])))
        if additive:
            if contrast:
                shadow = image.copy()
                strength = round(alpha * 0.45)
                shadow.fill((strength, strength, strength, strength), special_flags=pygame.BLEND_RGBA_MULT)
                self.screen.blit(shadow, position, special_flags=pygame.BLEND_PREMULTIPLIED)
            image.fill((alpha, alpha, alpha), special_flags=pygame.BLEND_RGB_MULT)
            self.screen.blit(image, position, special_flags=pygame.BLEND_RGB_ADD)
        else:
            image.set_alpha(alpha)
            self.screen.blit(image, position)

    def _draw_spell_effect(self, scene, floor_y, now, behind=False):
        if self.reduced_motion or self.active_animation_name != "cast" or not self.active_animation:
            return
        progress = max(0.0, min(1.0, (now - self.animation_started) / max(0.01, self.animation_duration)))
        spell = self.animation_note
        healing = spell in ("Minor Mend", "Greater Restore")
        aura = healing or spell in ("Reflect", "Dodge", "Searing Rune")
        if aura and not behind:
            return
        caster, hand, target, contact = self._combat_anchors(scene, floor_y, now)
        old_clip = self.screen.get_clip()
        self.screen.set_clip(scene)
        try:
            if spell in ("Reflect", "Dodge", "Minor Mend", "Greater Restore", "Searing Rune"):
                index = {"Reflect": 1, "Dodge": 2, "Minor Mend": 3,
                         "Greater Restore": 4, "Searing Rune": 5}[spell]
                center = target if spell == "Searing Rune" else caster
                opacity = (0.6 if healing else 0.72) * min(1, progress / 0.2, (1 - progress) / 0.25)
                height = min(scene.height * (0.75 if healing else 0.65), 320 if healing else 280)
                height *= 0.8 + 0.2 * math.sin(progress * math.pi)
                self._draw_effect_frame(self.magic_effects[index], center, height, opacity,
                                        additive=True, angle=math.sin(progress * math.pi * 2) * 5)
                return

            if spell == "Mana Leech":
                projectile = self.magic_effects[0]
                impact = self._scroll_frames("Scroll of Thunder")[5]
                power = 1
            else:
                family = game.spell_family(spell)
                scroll = ("Scroll of Flames" if family == "Fireball" else
                          "Scroll of Frost" if family == "Ice Shard" else "Scroll of Thunder")
                frames = self._scroll_frames(scroll)
                projectile, impact = frames[2], frames[3]
                power = {"Inferno": 1.2, "Hellfire": 1.4, "Glacial Spike": 1.2,
                         "Absolute Zero": 1.4, "Advanced Spark": 1.2}.get(spell, 1)

            if behind:
                impact_opacity = max(0, min(0.8, (progress - 0.65) / 0.12, (1 - progress) / 0.22))
                self._draw_effect_frame(impact, target, min(scene.height * 0.40, 165) * power,
                                        impact_opacity)
            else:
                travel = max(0.0, min(1.0, (progress - 0.45) / 0.27))
                height = min(scene.height * 0.21, 86) * power
                aspect = projectile.get_width() / projectile.get_height()
                height = min(height, max(1, contact[0] - hand[0]) * 0.65 / aspect)
                half_width = height * aspect / 2
                start_x, end_x = hand[0] + half_width, contact[0] - half_width
                center = (start_x + (end_x - start_x) * travel,
                          hand[1] + (contact[1] - hand[1]) * travel)
                projectile_opacity = max(0, min(0.85, (progress - 0.40) / 0.10, (0.82 - progress) / 0.14))
                self._draw_effect_frame(projectile, center, height,
                                        projectile_opacity, additive=spell == "Mana Leech",
                                        contrast=spell == "Mana Leech")
                impact_opacity = max(0, min(0.35, (progress - 0.68) / 0.15, (0.98 - progress) / 0.25))
                self._draw_effect_frame(impact, contact, min(scene.height * 0.16, 65) * power, impact_opacity)
        finally:
            self.screen.set_clip(old_clip)

    def _scroll_frames(self, scroll):
        if scroll not in self.scroll_sheets:
            sheet = pygame.image.load(str(self.scroll_effect_directory / f"{asset_slug(scroll)}.png")).convert_alpha()
            width, height = sheet.get_width() // 3, sheet.get_height() // 2
            frames = []
            for index in range(6):
                cell = sheet.subsurface((index % 3 * width, index // 3 * height, width, height))
                frame = cell.subsurface(cell.get_bounding_rect(min_alpha=16)).copy()
                if index == 2 and scroll in SCROLL_FLIPPED:
                    frame = pygame.transform.flip(frame, True, False)
                if index < 2:
                    frame.fill((235, 226, 228), special_flags=pygame.BLEND_RGB_MULT)
                frames.append(frame)
            self.scroll_sheets[scroll] = frames
        return self.scroll_sheets[scroll]

    def _draw_scroll_effect(self, scene, floor_y, now, behind=False):
        if self.reduced_motion or self.active_animation_name != "scroll" or not self.active_animation:
            return
        frames = self._scroll_frames(self.animation_note)
        progress = max(0.0, min(1.0, (now - self.animation_started) / max(0.01, self.animation_duration)))
        _, caster, target, contact = self._combat_anchors(scene, floor_y, now)
        old_clip = self.screen.get_clip()
        self.screen.set_clip(scene)
        try:
            overlap = 0.045
            for stage, (start, end) in enumerate(SCROLL_STAGES):
                fade_in = progress / overlap if stage == 0 else (progress - start + overlap) / (2 * overlap)
                fade_out = ((1 - progress) / overlap if stage == 5 else
                            (end + overlap - progress) / (2 * overlap))
                opacity = max(0, min(1, fade_in, fade_out))
                if not opacity:
                    continue
                if (behind and stage == 2) or (not behind and stage < 2):
                    continue
                t = max(0, min(1, (progress - start) / (end - start)))
                base_height = (68, 96, 110, 165, 205, 190)[stage]
                height = min(base_height, scene.height * 0.48) * (0.88 + 0.12 * t)
                if stage < 2:
                    width = frames[stage].get_width() * height / frames[stage].get_height()
                    center = (caster[0] + width * 0.25, caster[1] - height * 0.35 - 4 * t)
                    opacity *= 0.94
                elif stage == 2:
                    launch_key = (self.animation_started, self.animation_note, tuple(scene), floor_y)
                    if self.scroll_launch is None or self.scroll_launch[0] != launch_key:
                        self.scroll_launch = (launch_key, caster, contact)
                    _, launch_caster, launch_contact = self.scroll_launch
                    if self.animation_note == "Scroll of Meteor":
                        height *= 0.8
                        opacity *= 0.82
                    aspect = frames[stage].get_width() / frames[stage].get_height()
                    height = min(height, max(1, launch_contact[0] - launch_caster[0]) * 0.65 / aspect)
                    height *= 0.65 + 0.35 * t
                    open_height = min(96, scene.height * 0.48)
                    open_width = frames[1].get_width() * open_height / frames[1].get_height()
                    origin = (launch_caster[0] + open_width * 0.25, launch_caster[1] - open_height * 0.35 - 4)
                    end_x = launch_contact[0] - height * aspect / 2
                    center = (origin[0] + (end_x - origin[0]) * t,
                              origin[1] + (launch_contact[1] - origin[1]) * t)
                    if self.animation_note == "Scroll of Meteor":
                        center = (center[0], center[1] - min(scene.height * 0.22, 90) * math.sin(math.pi * t))
                else:
                    center = target if behind else contact
                    if not behind:
                        height *= 0.4
                        opacity *= 0.28
                self._draw_effect_frame(frames[stage], center, height, opacity)
        finally:
            self.screen.set_clip(old_clip)

    def _draw_option_button(self, index, option):
        rect = self._option_rect(index)
        absolute_index = index if self._is_yes_no_prompt() else self.option_page * 5 + index
        hovered = rect.collidepoint(pygame.mouse.get_pos()) or self.focused_option == absolute_index
        background = (116, 72, 143) if hovered else (82, 54, 105)
        pygame.draw.rect(self.screen, background, rect, border_radius=7)
        pygame.draw.rect(self.screen, COLORS["gold"], rect, 1, border_radius=7)
        label = self._option_label(option)
        if not self._option_label_fits(option):
            while label and self.small_font.size(label + "...")[0] > rect.width - 18:
                label = label[:-1]
            label += "..."
        self._draw_text(label, (rect.x + 9, rect.y + 4), self.small_font, COLORS["white"])

    def _credits_lazerus_frame(self):
        return self.lazerus_goodbye_frames[0]

    def _credits_fade_alpha(self, now):
        if self.reduced_motion:
            return 0
        elapsed = max(0.0, now - self.credits_page_started)
        visible = min(1.0, elapsed / CREDITS_FADE_DURATION)
        if self.dialogue_page < len(self._dialogue_pages()) - 1:
            visible = min(visible, max(0.0, (CREDITS_CARD_DURATION - elapsed) / CREDITS_FADE_DURATION))
        return round(255 * (1 - visible))

    def _draw_credits(self, now):
        width, height = self.screen.get_size()
        self._draw_background(pygame.Rect(0, 0, width, height))
        panel = pygame.Rect(0, 55, min(width - 80, 760), 190)
        panel.centerx = width // 2
        pygame.draw.rect(self.screen, COLORS["panel"], panel, border_radius=18)
        pygame.draw.rect(self.screen, COLORS["gold"], panel, 2, border_radius=18)
        heading = "Ending Credits"
        self._draw_text(heading, (panel.centerx - self.font.size(heading)[0] // 2, panel.y + 18),
                        self.font, COLORS["gold"])
        pages = self._dialogue_pages()
        self.dialogue_page = min(self.dialogue_page, len(pages) - 1)
        for index, line in enumerate(pages[self.dialogue_page]):
            self._draw_text(line, (panel.centerx - self.title_font.size(line)[0] // 2,
                                   panel.y + 68 + index * self.title_font.get_linesize()),
                            self.title_font, COLORS["white"])
        sprite = (self.lazerus_peace_sprite if self.dialogue_page == len(pages) - 1
                  else self._credits_lazerus_frame())
        self.screen.blit(sprite, sprite.get_rect(midbottom=(width // 2, height - 90)))
        hint = ("Click or press Enter to finish" if self.dialogue_page == len(pages) - 1
                else "Click or press Enter to skip")
        hint_rect = pygame.Rect(0, height - 64, self.small_font.size(hint)[0] + 24, 28)
        hint_rect.centerx = width // 2
        pygame.draw.rect(self.screen, COLORS["panel"], hint_rect, border_radius=8)
        self._draw_text(hint, (width // 2 - self.small_font.size(hint)[0] // 2, height - 55),
                        self.small_font, COLORS["white"])
        alpha = self._credits_fade_alpha(now)
        if alpha:
            if self.credits_fade_surface is None or self.credits_fade_surface.get_size() != (width, height):
                self.credits_fade_surface = pygame.Surface((width, height)).convert()
                self.credits_fade_surface.fill(COLORS["background"])
            self.credits_fade_surface.set_alpha(alpha)
            self.screen.blit(self.credits_fade_surface, (0, 0))

    def _draw(self):
        if self.dialogue is not None and self.dialogue.speaker == "Credits":
            now = time.monotonic()
            if (self.dialogue_page < len(self._dialogue_pages()) - 1
                    and now - self.credits_page_started >= CREDITS_CARD_DURATION):
                self._advance_dialogue(now)
            self._draw_credits(now)
            pygame.display.flip()
            return
        width, height = self.screen.get_size()
        self.screen.fill(COLORS["background"])
        header = pygame.Rect(20, 16, width - 40, 42)
        pygame.draw.rect(self.screen, COLORS["panel"], header, border_radius=12)
        pygame.draw.rect(self.screen, COLORS["panel_edge"], header, 2, border_radius=12)
        self._draw_text("LAZERUS  |  THE ACADEMY TRIALS", (36, 22), self.title_font, COLORS["parchment"])
        left = pygame.Rect(20, 70, width - 520, height - 90)
        right = pygame.Rect(width - 480, 70, 460, height - 90)
        intro_card = not self.status_bars_visible and not self.intro_finished and self.prompt is None
        pygame.draw.rect(self.screen, COLORS["panel"], left, border_radius=18)
        pygame.draw.rect(self.screen, COLORS["panel_edge"], left, 2, border_radius=18)
        if self.status_bars_visible:
            pygame.draw.rect(self.screen, COLORS["parchment"], right, border_radius=16)
            pygame.draw.rect(self.screen, COLORS["panel_edge"], right, 3, border_radius=16)
        elif self.prompt:
            prompt_panel = pygame.Rect(right.x, right.y, right.width, right.height)
            pygame.draw.rect(self.screen, COLORS["parchment"], prompt_panel, border_radius=16)
            pygame.draw.rect(self.screen, COLORS["panel_edge"], prompt_panel, 3, border_radius=16)

        scene = self._scene_rect()
        self._draw_background(scene)
        floor_y = scene.bottom - 28
        now = time.monotonic()
        if self.enemy_clear_at and now >= self.enemy_clear_at:
            self.enemy_name = ""
            self.enemy_hp = self.enemy_max_hp = 0
            self.enemy_clear_at = 0
        if not self.player_defeated:
            self.player_animation.update(now)
        self.enemy_animation.update(now)
        self._draw_spell_effect(scene, floor_y, now, behind=True)
        self._draw_scroll_effect(scene, floor_y, now, behind=True)
        self._draw_apprentice(scene.x + int(scene.width * 0.30), floor_y, now)
        if not self.intro_finished:
            self._draw_lazerus_intro(scene.x + int(scene.width * 0.72), floor_y, now)
        self._draw_enemy(scene.x + int(scene.width * 0.73), floor_y, now)
        self._draw_spell_effect(scene, floor_y, now)
        self._draw_scroll_effect(scene, floor_y, now)
        if self.active_animation and self.animation_duration:
            elapsed = now - self.animation_started
            if elapsed >= self.animation_duration:
                self.active_animation.set()
                self.active_animation = None
                self.animation_note = ""
            elif self.animation_note:
                if self.active_animation_name in ("cast", "scroll"):
                    label = self.font.size(self.animation_note)
                    pygame.draw.rect(self.screen, COLORS["panel"],
                                     (scene.centerx - label[0] // 2 - 8, scene.y + 12,
                                      label[0] + 16, label[1] + 8), border_radius=6)
                self._draw_text(self.animation_note,
                                (scene.centerx - self.font.size(self.animation_note)[0] // 2, scene.y + 16),
                                self.font, COLORS["violet_light"])
            elif self.active_animation_name == "boss-warning":
                self._draw_text("BOSS APPROACHING", (scene.centerx - 110, scene.y + 18), self.font, COLORS["gold"])
            elif self.animation_note == "" and elapsed < 0.4:
                pygame.draw.circle(self.screen, COLORS["gold"], (scene.centerx, scene.y + 38), 20, 3)
        if self.dialogue is not None:
            self._draw_dialogue(now)

        if self.status_bars_visible:
            hud = pygame.Rect(left.x + 18, scene.bottom + 12, left.width - 36, left.bottom - scene.bottom - 30)
            pygame.draw.rect(self.screen, COLORS["panel"], hud, border_radius=12)
            pygame.draw.rect(self.screen, COLORS["panel_edge"], hud, 2, border_radius=12)
            self._draw_text(game.player.get("name") or "Apprentice", (hud.x + 18, hud.y + 12), self.font, COLORS["parchment"])
            self._draw_bar("HP", game.mage.hp, game.mage.max_hp, pygame.Rect(hud.x + 18, hud.y + 44, hud.width - 36, 24), COLORS["hp"])
            self._draw_bar("Mana", game.mage.mana, game.mage.max_mana, pygame.Rect(hud.x + 18, hud.y + 76, hud.width - 36, 24), COLORS["mana"])
            if self.enemy_name:
                self._draw_bar("Enemy", self.enemy_hp, self.enemy_max_hp, pygame.Rect(hud.x + 18, hud.y + 108, hud.width - 36, 24), COLORS["violet"])
            hint_position = (hud.x + 18, hud.bottom - 22)
        else:
            hint_position = (left.x + 18, left.bottom - 22)
        self._draw_text(
            f"Space: skip   F2: reduced motion {'on' if self.reduced_motion else 'off'}",
            hint_position,
            self.small_font,
            COLORS["parchment"],
        )

        if self.status_bars_visible:
            self._draw_text("Tome of Knowledge", (right.x + 18, right.y + 14), self.title_font, COLORS["ink"])
        if self.status_bars_visible and self.prompt and not self.reduced_motion:
            progress = min(1.0, (now - self.prompt_animation_started) / 0.35)
            glow = int(120 + 100 * (1 - progress))
            pygame.draw.rect(
                self.screen,
                (glow, int(glow * 0.72), 88),
                right.inflate(4, 4),
                2,
                border_radius=18,
            )
        if self.status_bars_visible:
            self._draw_enemy_card()
        if intro_card:
            self._draw_intro_card(right)
        if not intro_card and (self.status_bars_visible or self.messages or self._detail_option()):
            if not self.status_bars_visible:
                updates_panel = pygame.Rect(right.x, right.y, right.width, right.height)
                pygame.draw.rect(self.screen, COLORS["parchment"], updates_panel, border_radius=16)
                pygame.draw.rect(self.screen, COLORS["panel_edge"], updates_panel, 3, border_radius=16)
            update_rect = self._updates_rect()
            visible_messages = self._visible_update_lines()
            y = update_rect.bottom - len(visible_messages) * self.small_font.get_linesize()
            for line in visible_messages:
                self._draw_text(line, (update_rect.x, y), self.small_font, COLORS["ink"])
                y += self.small_font.get_linesize()
            hints = []
            if len(self._panel_lines()) > update_rect.height // self.small_font.get_linesize():
                hints.append("Scroll: wheel or Up/Down")
            if self.prompt and any(self._option_detail_text(option) for option in self._all_options()):
                hints.append("Hover or Tab for details")
            if hints:
                self._draw_text(" | ".join(hints), (right.x + 18, right.y + 40), self.small_font, COLORS["ink"])
            if self.status_bars_visible:
                pygame.draw.line(self.screen, COLORS["parchment_shadow"], (right.x + 16, 392), (right.right - 16, 392), 2)
        if self.prompt:
            for index, option in enumerate(self._visible_options()):
                self._draw_option_button(index, option)
            if len(self.options) > 5 and not self._is_yes_no_prompt():
                for direction, label in (("previous", "Previous"), ("next", "Next")):
                    rect = self._option_page_rect(direction)
                    pygame.draw.rect(self.screen, COLORS["panel_edge"], rect, border_radius=7)
                    self._draw_text(label, (rect.x + 10, rect.y + 4), self.small_font, COLORS["white"])
                count = (len(self.options) + 4) // 5
                self._draw_text(
                    f"Page {self.option_page + 1}/{count} (PgUp/PgDn)",
                    (right.x + 130, 574 + self._prompt_offset()),
                    self.small_font,
                    COLORS["ink"],
                )
            prompt_rect = self._prompt_rect(right)
            self._draw_wrapped(self.prompt.prompt, prompt_rect, self.small_font, COLORS["ink"])
            input_rect = self._input_rect()
            pygame.draw.rect(self.screen, COLORS["white"], input_rect, border_radius=7)
            pygame.draw.rect(self.screen, COLORS["gold"] if self.input_focused else COLORS["panel_edge"],
                             input_rect, 2, border_radius=7)
            text = self.input_text or ("Type and press Enter" if self.input_focused else "Click here to type")
            color = COLORS["ink"] if self.input_text else (130, 113, 127)
            self._draw_text(text[-45:], (input_rect.x + 10, input_rect.y + 8), self.small_font, color)
        elif self.error:
            if not self.status_bars_visible:
                error_panel = pygame.Rect(right.x, right.y, right.width, right.height)
                pygame.draw.rect(self.screen, COLORS["parchment"], error_panel, border_radius=16)
            error_rect = pygame.Rect(right.x + 18, right.bottom - 70, right.width - 36, 60)
            self._draw_wrapped(self.error, error_rect, self.small_font, (140, 30, 40))
        pygame.display.flip()

    def run(self):
        running = True
        while running:
            self._consume_events()
            for event in pygame.event.get():
                running = self._handle_event(event) and running
            self._draw()
            self.clock.tick(FPS)
        self.bridge.close()
        if self.worker.is_alive():
            self.worker.join(timeout=1)
        pygame.quit()


def main():
    AnimatedDesktopGame().run()


if __name__ == "__main__":
    main()
