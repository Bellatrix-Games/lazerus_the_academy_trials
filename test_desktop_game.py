import importlib.util
import json
import os
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import lazerus_the_academy_trials as game

HAS_PYGAME = importlib.util.find_spec("pygame") is not None
if HAS_PYGAME:
    import pygame
    from desktop_game import (
        Animation,
        AnimatedDesktopGame,
        CREDITS_CARDS,
        CREDITS_CARD_DURATION,
        CREDITS_FADE_DURATION,
        CREDITS_GOODBYE,
        COLORS,
        ENEMY_LORE,
        GameBridge,
        GameWindowClosed,
        HAIR_COLORS,
        InputRequest,
        OutputStream,
        ROBE_COLORS,
        SpriteAtlas,
        asset_slug,
        enemy_asset_name,
        parse_inline_options,
        parse_option,
        wrap_text,
    )


@unittest.skipUnless(HAS_PYGAME, "desktop tests require Pygame")
class DesktopGameTests(unittest.TestCase):
    def test_corrected_enemy_art_has_clear_edges(self):
        directory = Path(__file__).parent / "assets"
        paths = ("bosses/the_primordial_dragon.png", "bosses/the_thorned_queen.png",
                 "bosses/the_eclipsed_twin.png", "monsters/soul_vat_skeleton.png")
        for path in paths:
            with self.subTest(sprite=path):
                image = pygame.image.load(str(directory / path))
                bounds = image.get_bounding_rect(min_alpha=32)
                self.assertGreater(bounds.width, 0)
                self.assertGreater(bounds.left, 0)
                self.assertGreater(bounds.top, 0)
                self.assertLess(bounds.right, image.get_width())
                self.assertLess(bounds.bottom, image.get_height())

    def test_status_labels_have_contrast_without_obscuring_bar_fill(self):
        pygame.font.init()
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((400, 40))
        desktop.small_font = pygame.font.Font(None, 18)
        rect = pygame.Rect(10, 8, 360, 24)

        def luminance(rgb):
            channels = [v / 255 for v in rgb]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
            return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

        for label, color in (("HP", COLORS["hp"]), ("Mana", COLORS["mana"]), ("Enemy", COLORS["violet"])):
            for value, maximum in ((0, 100), (50, 100), (100, 100), (150, 100), (-10, 100), (0, 0)):
                with self.subTest(label=label, value=value, maximum=maximum):
                    desktop.screen.fill((0, 0, 0))
                    desktop._draw_bar(label, value, maximum, rect, color)
                    background = desktop.screen.get_at((rect.x + 5, rect.centery))[:3]
                    contrast = (luminance(COLORS["white"]) + 0.05) / (luminance(background) + 0.05)
                    self.assertGreaterEqual(contrast, 4.5)
                    label_width = max(140, desktop.small_font.size(f"{label}  {value}/{maximum}")[0] + 16)
                    start = rect.x + label_width + 8
                    width = rect.right - start
                    fill = max(0, min(1, value / maximum)) if maximum else 0
                    for fraction in (0.25, 0.75):
                        pixel = desktop.screen.get_at((round(start + width * fraction), rect.centery))[:3]
                        self.assertEqual(pixel == color, fraction < fill)

    def test_magic_glow_blends_without_darkening_the_scene(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((30, 30))
        desktop.screen.fill((70, 80, 90))
        effect = pygame.Surface((10, 10), pygame.SRCALPHA)
        effect.fill((0, 0, 0, 255))
        effect.set_at((5, 5), (40, 20, 10, 255))

        desktop._draw_effect_frame(effect, (15, 15), 10, 0.5, additive=True)

        self.assertEqual(desktop.screen.get_at((10, 10))[:3], (70, 80, 90))
        self.assertGreater(desktop.screen.get_at((15, 15)).r, 70)

    def test_scroll_stages_crossfade_and_support_spells_target_caster(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((600, 400))
        desktop.reduced_motion = False
        desktop.active_animation = threading.Event()
        desktop.animation_started = 0
        desktop.animation_duration = 1
        desktop.magic_effects = [pygame.Surface((10, 10)) for _ in range(6)]
        scene = pygame.Rect(0, 0, 600, 400)
        frames = [pygame.Surface((10, 10)) for _ in range(6)]
        desktop._combat_anchors = lambda scene, floor, now: ((180, 275), (220, 280), (438, 275), (400, 275))
        desktop.active_animation_name = "scroll"
        desktop.animation_note = "Scroll of Frost"
        with patch.object(desktop, "_scroll_frames", return_value=frames), \
             patch.object(desktop, "_draw_effect_frame") as draw:
            desktop._draw_scroll_effect(scene, 380, 0.22, behind=True)
            self.assertEqual([call.args[0] for call in draw.call_args_list], frames[:2])
            self.assertTrue(all(call.args[3] > 0 for call in draw.call_args_list))
            draw.reset_mock()
            desktop._draw_scroll_effect(scene, 380, 0.75, behind=True)
            self.assertEqual(draw.call_args_list[0].args[1], (438, 275))
            back_opacity = draw.call_args_list[0].args[3]
            draw.reset_mock()
            desktop._draw_scroll_effect(scene, 380, 0.75)
            self.assertEqual(draw.call_args_list[0].args[1], (400, 275))
            self.assertLess(draw.call_args_list[0].args[3], back_opacity)

        desktop.active_animation_name = "cast"
        desktop.animation_note = "Minor Mend"
        with patch.object(desktop, "_draw_effect_frame") as draw:
            desktop._draw_spell_effect(scene, 380, 0.5)
            draw.assert_not_called()
            desktop._draw_spell_effect(scene, 380, 0.5, behind=True)
            self.assertEqual(draw.call_args.args[1][0], scene.width * 0.30)
        desktop.animation_note = "Searing Rune"
        with patch.object(desktop, "_draw_effect_frame") as draw:
            desktop._draw_spell_effect(scene, 380, 0.5, behind=True)
            self.assertEqual(draw.call_args.args[1][0], scene.width * 0.73)

    def test_projectile_leaves_the_hand_and_impact_is_behind_the_enemy(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((600, 400))
        desktop.reduced_motion = False
        desktop.active_animation = threading.Event()
        desktop.active_animation_name = "cast"
        desktop.animation_note = "Fireball"
        desktop.animation_started = 0
        desktop.animation_duration = 1
        scene = pygame.Rect(0, 0, 600, 400)
        frames = [pygame.Surface((10, 10)) for _ in range(6)]
        desktop._combat_anchors = lambda scene, floor, now: ((180, 275), (220, 285), (438, 275), (400, 275))
        with patch.object(desktop, "_scroll_frames", return_value=frames), \
             patch.object(desktop, "_draw_effect_frame") as draw:
            desktop._draw_spell_effect(scene, 380, 0.50)
            center = draw.call_args_list[0].args[1]
            self.assertGreater(center[0], 220)
            self.assertLess(center[0], 400)
            self.assertGreater(center[1], 275)
            self.assertLessEqual(center[1], 285)
            draw.reset_mock()
            desktop._draw_spell_effect(scene, 380, 0.75, behind=True)
            self.assertIs(draw.call_args.args[0], frames[3])
            self.assertEqual(draw.call_args.args[1][0], scene.width * 0.73)

    def test_scroll_opens_beside_hand_and_meteor_projectile_is_softened(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((600, 400))
        desktop.reduced_motion = False
        desktop.active_animation = threading.Event()
        desktop.active_animation_name = "scroll"
        desktop.animation_started = 0
        desktop.animation_duration = 1
        desktop.animation_note = "Scroll of Meteor"
        desktop.scroll_launch = None
        frames = [pygame.Surface((20, 40)) for _ in range(6)]
        desktop._combat_anchors = lambda scene, floor, now: ((180, 275), (220, 280), (438, 275), (400, 275))
        scene = pygame.Rect(0, 0, 600, 400)
        with patch.object(desktop, "_scroll_frames", return_value=frames), \
             patch.object(desktop, "_draw_effect_frame") as draw:
            for progress in (0.1, 0.3):
                desktop._draw_scroll_effect(scene, 380, progress, behind=True)
                _, center, height, opacity = draw.call_args.args
                self.assertLess(center[0] - height / 4, 220)
                self.assertGreater(center[0], 220)
                self.assertLess(center[1], 280)
                self.assertLess(opacity, 1)
                draw.reset_mock()
            desktop._draw_scroll_effect(scene, 380, 0.55)
            meteor_height, meteor_opacity = draw.call_args.args[2:4]
            draw.reset_mock()
            desktop.animation_note = "Scroll of Frost"
            desktop._draw_scroll_effect(scene, 380, 0.55)
            self.assertLess(meteor_height, draw.call_args.args[2])
            self.assertLess(meteor_opacity, draw.call_args.args[3])

    def test_scroll_transforms_into_projectile_at_its_position(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((600, 400))
        desktop.reduced_motion = False
        desktop.active_animation = threading.Event()
        desktop.active_animation_name = "scroll"
        desktop.animation_started = 0
        desktop.animation_duration = 1
        desktop.scroll_launch = None
        desktop._combat_anchors = lambda scene, floor, now: ((180, 275), (220, 280), (438, 275), (400, 275))
        scene = pygame.Rect(0, 0, 600, 400)
        frames = [pygame.Surface((20, 40)) for _ in range(6)]
        for scroll in ("Scroll of Flames", "Scroll of Meteor"):
            desktop.animation_note = scroll
            with self.subTest(scroll=scroll), \
                 patch.object(desktop, "_scroll_frames", return_value=frames), \
                 patch.object(desktop, "_draw_effect_frame") as draw:
                desktop._draw_scroll_effect(scene, 380, 0.46, behind=True)
                self.assertIs(draw.call_args.args[0], frames[1])
                origin = draw.call_args.args[1]
                draw.reset_mock()
                desktop._draw_scroll_effect(scene, 380, 0.46)
                self.assertIs(draw.call_args.args[0], frames[2])
                self.assertAlmostEqual(draw.call_args.args[1][0], origin[0])
                self.assertAlmostEqual(draw.call_args.args[1][1], origin[1])
                draw.reset_mock()
                desktop._draw_scroll_effect(scene, 380, 0.55)
                self.assertGreater(draw.call_args.args[1][0], origin[0])

    def test_scroll_projectile_trajectory_does_not_follow_later_pose_changes(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((600, 400))
        desktop.reduced_motion = False
        desktop.active_animation = threading.Event()
        desktop.active_animation_name = "scroll"
        desktop.animation_note = "Scroll of Flames"
        desktop.animation_started = 0
        desktop.animation_duration = 1
        desktop.scroll_launch = None
        frames = [pygame.Surface((20, 40)) for _ in range(6)]
        scene = pygame.Rect(0, 0, 600, 400)
        desktop._combat_anchors = lambda scene, floor, now: (
            (180, 275), (220, 280) if now < 0.5 else (320, 280),
            (438, 275), (400, 275) if now < 0.5 else (480, 275),
        )
        with patch.object(desktop, "_scroll_frames", return_value=frames), \
             patch.object(desktop, "_draw_effect_frame") as draw:
            desktop._draw_scroll_effect(scene, 380, 0.48)
            first = draw.call_args.args[1]
            desktop._draw_scroll_effect(scene, 380, 0.50)
            next_frame = draw.call_args.args[1]
            self.assertLess(next_frame[0] - first[0], 20)
            desktop.animation_started = 1
            desktop._draw_scroll_effect(scene, 380, 1.48)
            new_cast = draw.call_args.args[1]
            self.assertGreater(new_cast[0] - first[0], 80)

    def test_portrait_enemy_motion_keeps_feet_grounded_and_respects_reduced_motion(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.enemy_name = "Cinderhide Orc"
        desktop.enemy_animation = Animation()
        desktop.monster_sprites = {"Cinderhide Orc": pygame.Surface((100, 160), pygame.SRCALPHA)}
        desktop.boss_sprites = {}
        desktop.reduced_motion = False
        idle, idle_rect, _, _, _ = desktop._enemy_pose(300, 380, 0)
        breathing, breath_rect, _, _, _ = desktop._enemy_pose(300, 380, 0.7)
        self.assertNotEqual(idle.get_size(), breathing.get_size())
        self.assertLessEqual(abs(idle_rect.bottom - breath_rect.bottom), 5)
        desktop.enemy_animation.name = "attack"
        desktop.enemy_animation.started = 0
        desktop.enemy_animation.duration = 1
        attacking, attack_rect, _, _, _ = desktop._enemy_pose(300, 380, 0.5)
        self.assertNotEqual(attacking.get_size(), idle.get_size())
        self.assertLess(attack_rect.centerx, idle_rect.centerx)
        desktop.reduced_motion = True
        still, still_rect, _, _, _ = desktop._enemy_pose(300, 380, 0.5)
        self.assertIs(still, desktop.monster_sprites["Cinderhide Orc"])
        self.assertEqual(still_rect.midbottom, (300, 385))

    def test_combat_anchors_follow_visible_character_and_enemy_bounds(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.enemy_name = "Grimoire Gremlin"
        apprentice = pygame.Surface((100, 100), pygame.SRCALPHA)
        enemy = pygame.Surface((100, 100), pygame.SRCALPHA)
        pygame.draw.rect(apprentice, (255, 255, 255, 255), (20, 10, 60, 80))
        pygame.draw.rect(enemy, (255, 255, 255, 255), (10, 30, 80, 40))
        with patch.object(desktop, "_apprentice_pose", return_value=(apprentice, pygame.Rect(50, 100, 100, 100))), \
             patch.object(desktop, "_enemy_pose", return_value=(enemy, pygame.Rect(300, 150, 100, 100), 0, 0, True)):
            caster, hand, target, contact = desktop._combat_anchors(pygame.Rect(0, 0, 600, 400), 380, 0.5)
        self.assertEqual(caster, (100, 150))
        self.assertEqual(target, (350, 200))
        self.assertEqual(contact, (330, 200))
        self.assertTrue(pygame.Rect(70, 110, 60, 80).collidepoint(hand))

    def test_enemy_card_keeps_lore_off_the_battlefield(self):
        pygame.font.init()
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((1280, 760))
        desktop.font = pygame.font.Font(None, 22)
        desktop.small_font = pygame.font.Font(None, 18)
        desktop.enemy_name = "Champion Grimoire Gremlin"
        name, lore = desktop._enemy_card_lines()
        self.assertEqual(" ".join(name), desktop.enemy_name)
        self.assertEqual(" ".join(lore), ENEMY_LORE["Grimoire Gremlin"])
        self.assertLessEqual(desktop._enemy_card_rect().bottom, desktop._updates_rect().top)
        self.assertEqual(set(ENEMY_LORE), {monster["name"] for monster in game.MONSTERS} | set(game.BOSS_NAMES))
        self.assertTrue(all(lore.count(".") == 2 for lore in ENEMY_LORE.values()))
        with patch.object(desktop, "_enemy_pose", return_value=(pygame.Surface((40, 40)),
                                                                pygame.Rect(100, 100, 40, 40), 120, 140, True)), \
             patch.object(desktop, "_draw_text") as draw_text:
            desktop._draw_enemy(120, 140, 0)
            draw_text.assert_not_called()
        desktop.enemy_name = ""
        self.assertIsNone(desktop._enemy_card_rect())
        self.assertEqual(desktop._updates_rect().top, 126)

    def test_game_output_is_queued_without_redirecting_process_stdout(self):
        bridge = GameBridge()
        output = OutputStream(bridge)
        output.print("first")
        output.print("second", end="")
        output.flush()
        self.assertEqual(bridge.events.get_nowait(), ("text", "first"))
        self.assertEqual(bridge.events.get_nowait(), ("text", "second"))

    def test_animation_progress_is_clamped(self):
        animation = Animation()
        animation.play("cast", 1)
        self.assertGreaterEqual(animation.progress(animation.started - 0.1), 0)
        self.assertLessEqual(animation.progress(animation.started + 2), 1)
        self.assertTrue(animation.is_finished(animation.started + 2))
        animation.update(animation.started + 2)
        self.assertEqual(animation.name, "idle")

    def test_scene_changes_do_not_play_repetitive_walk_animation_by_default(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.scene_name = "exterior"
        desktop.status_bars_visible = False
        desktop.reduced_motion = False
        desktop.player_animation = Animation()

        desktop._change_scene("hall")

        self.assertEqual(desktop.scene_name, "hall")
        self.assertEqual(desktop.player_animation.name, "idle")

    def test_classroom_spell_details_are_shown_on_demand(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.scene_name = "classroom"
        desktop.options = []
        desktop.messages = []
        desktop.option_details = {}
        desktop.prompt = InputRequest("Choose a lesson")

        desktop._add_message(
            "1. Learn Fireball (8 gems) — Deal 8-12 damage; burns the enemy"
        )

        self.assertEqual(desktop.options, [("1", "Learn Fireball (8 gems)")])
        self.assertEqual(desktop.messages, [])
        self.assertEqual(
            desktop._option_detail_text(desktop.options[0]),
            "Deal 8-12 damage; burns the enemy",
        )

    def test_apprentice_visible_feet_are_aligned_to_floor(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.screen = pygame.Surface((300, 300), pygame.SRCALPHA)
        desktop.player_animation = Animation()
        desktop.player_defeated = False
        desktop.apprentice_style = "A"
        desktop.reduced_motion = False
        sprite = pygame.Surface((40, 40), pygame.SRCALPHA)
        pygame.draw.rect(sprite, (255, 255, 255, 255), (10, 5, 20, 20))
        atlas = SpriteAtlas.__new__(SpriteAtlas)
        atlas.rows = {"idle": (sprite,)}
        desktop.apprentice_styles = {"A": atlas}

        desktop._draw_apprentice(150, 200, 0)

        self.assertEqual(desktop.screen.get_at((150, 204))[:3], (255, 255, 255))
        self.assertNotEqual(desktop.screen.get_at((150, 205))[:3], (255, 255, 255))

    def test_apprentice_idle_stays_still(self):
        atlas = SpriteAtlas.__new__(SpriteAtlas)
        sprite = pygame.Surface((40, 40), pygame.SRCALPHA)
        atlas.rows = {"idle": (sprite,)}
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.player_animation = Animation()
        desktop.player_defeated = False
        desktop.apprentice_style = "A"
        desktop.apprentice_styles = {"A": atlas}
        desktop.reduced_motion = False

        with patch.object(atlas, "frame", wraps=atlas.frame) as frame:
            desktop._apprentice_pose(150, 200, 1)
            frame.assert_called_once_with(
                "idle", desktop.player_animation.started, 0.0, 1, False, idle_fps=0,
            )

    def test_lazerus_intro_idle_stays_still(self):
        atlas = SpriteAtlas.__new__(SpriteAtlas)
        atlas.rows = {"idle": tuple(pygame.Surface((10, 10)) for _ in range(4))}
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.lazerus_scene_sprites = atlas
        desktop.screen = pygame.Surface((300, 300))
        desktop.reduced_motion = False
        with patch.object(atlas, "frame", wraps=atlas.frame) as frame:
            desktop._draw_lazerus_intro(150, 280, 5)
            frame.assert_called_once_with("idle", 0, 0, 5, False, idle_fps=0)
        self.assertIs(atlas.frame("idle", 0, 0, 1.9, idle_fps=0), atlas.rows["idle"][0])
        self.assertIs(atlas.frame("idle", 0, 0, 8.0, idle_fps=0), atlas.rows["idle"][0])
        self.assertIs(atlas.frame("idle", 0, 0, 3.0, True, idle_fps=0), atlas.rows["idle"][0])

    def test_game_bridge_delivers_prompt_response(self):
        bridge = GameBridge()
        response = []
        worker = threading.Thread(target=lambda: response.append(bridge.ask("Choose an option")))
        worker.start()
        kind, request = bridge.events.get(timeout=1)
        self.assertEqual((kind, request.prompt), ("prompt", "Choose an option"))
        bridge.answer(request, "2")
        worker.join(timeout=1)
        self.assertEqual(response, ["2"])

    def test_game_bridge_waits_for_animation_completion(self):
        bridge = GameBridge()
        completed = []
        worker = threading.Thread(target=lambda: (bridge.animate("cast", spell="Spark"), completed.append(True)))
        worker.start()
        event = bridge.events.get(timeout=1)
        self.assertEqual(event[:3], ("animation", "cast", {"spell": "Spark"}))
        self.assertTrue(worker.is_alive())
        event[3].set()
        worker.join(timeout=1)
        self.assertEqual(completed, [True])

    def test_closing_bridge_unblocks_waiting_prompt(self):
        bridge = GameBridge()
        errors = []

        def wait_for_input():
            try:
                bridge.ask("Choose an option")
            except GameWindowClosed:
                errors.append("closed")

        worker = threading.Thread(target=wait_for_input)
        worker.start()
        bridge.events.get(timeout=1)
        bridge.close()
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, ["closed"])

    def test_closing_bridge_unblocks_dialogue(self):
        bridge = GameBridge()
        errors = []

        def wait_for_dialogue():
            try:
                bridge.say("Lazerus", "Hello.")
            except GameWindowClosed:
                errors.append("closed")

        worker = threading.Thread(target=wait_for_dialogue)
        worker.start()
        kind, request = bridge.events.get(timeout=1)
        self.assertEqual((kind, request.speaker, request.prompt), ("dialogue", "Lazerus", "Hello."))
        bridge.close()
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, ["closed"])

    def test_closing_bridge_unblocks_active_animation(self):
        bridge = GameBridge()
        completed = []
        worker = threading.Thread(target=lambda: (bridge.animate("cast"), completed.append(True)))
        worker.start()
        bridge.events.get(timeout=1)
        bridge.close()
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(completed, [True])

    def test_menu_option_parser_ignores_non_options(self):
        self.assertEqual(parse_option(" 2. Attack"), ("2", "Attack"))
        self.assertEqual(parse_option("Player HP: 10/10"), None)
        self.assertEqual(parse_inline_options("Load which save? 1. Manual  2. Boss autosave  3. Cancel"),
                         [("1", "Manual"), ("2", "Boss autosave"), ("3", "Cancel")])
        self.assertEqual(parse_inline_options("Choose option 1. Please continue."), [])

    def test_art_asset_slug_matches_campaign_boss_filenames(self):
        self.assertEqual(asset_slug("The Academy's First Mage"), "the_academy_s_first_mage")
        self.assertEqual(asset_slug("Soul-Vat Skeleton"), "soul_vat_skeleton")

    def test_ranked_encounters_use_base_monster_art(self):
        self.assertEqual(enemy_asset_name("Veteran Grimoire Gremlin"), "Grimoire Gremlin")
        self.assertEqual(enemy_asset_name("Champion Rogue Arcanist"), "Rogue Arcanist")
        self.assertEqual(enemy_asset_name("Shadow Lord"), "Shadow Lord")
        self.assertEqual(enemy_asset_name("Shadow Lord Ascendant 3"), "Shadow Lord")

    def test_updated_combat_hooks_accept_critical_hits_and_phase_warnings(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.bridge = GameBridge()
        desktop.error = None

        def gameplay():
            game.boss_warning("PHASE TWO")
            game.hit_flash(3, critical=True)

        with patch.object(game, "start_game", gameplay):
            worker = threading.Thread(target=desktop._run_game)
            worker.start()
            try:
                warning = desktop.bridge.events.get(timeout=2)
                self.assertEqual(warning[:3], ("animation", "boss-warning", {"message": "PHASE TWO"}))
                warning[3].set()
                hit = desktop.bridge.events.get(timeout=2)
                self.assertEqual(hit[:3], ("animation", "hit", {
                    "amount": 3, "target": "enemy", "critical": True,
                }))
                hit[3].set()
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive())
                self.assertIsNone(desktop.error)
            finally:
                desktop.bridge.close()
                worker.join(timeout=2)

    def test_successful_spells_each_emit_one_cast_animation(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.bridge = GameBridge()
        desktop.error = None

        def gameplay():
            game.reset_game()
            game.mage.max_hp = 100
            game.mage.max_mana = 100
            for spell in game.SPELL_DATA:
                game.mage.hp = 50
                game.mage.mana = 100
                game.cast_spell(spell)
            game.mage.mana = 0
            game.cast_spell("Spark")
            game.mage.mana = 100
            game.mage.hp = game.mage.max_hp
            game.cast_spell("Minor Mend")

        with patch.object(game, "start_game", gameplay):
            worker = threading.Thread(target=desktop._run_game)
            worker.start()
            casts = []
            try:
                while True:
                    event = desktop.bridge.events.get(timeout=5)
                    if event[0] == "animation":
                        self.assertEqual(event[1], "cast")
                        casts.append(event[2]["spell"])
                        event[3].set()
                    elif event[0] == "finished":
                        break
                worker.join(timeout=2)
                self.assertIsNone(desktop.error)
                self.assertEqual(casts, list(game.SPELL_DATA))
            finally:
                desktop.bridge.close()
                worker.join(timeout=2)

    def test_scroll_use_emits_scroll_animation(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.bridge = GameBridge()
        desktop.error = None

        def gameplay():
            game.reset_game()
            game.player["inventory"]["scrolls"].append("Scroll of Frost")
            game.use_item()

        with patch.object(game, "start_game", gameplay):
            worker = threading.Thread(target=desktop._run_game)
            worker.start()
            seen = []
            answers = ["4", "1"]
            try:
                while True:
                    event = desktop.bridge.events.get(timeout=5)
                    if event[0] == "prompt":
                        desktop.bridge.answer(event[1], answers.pop(0))
                    elif event[0] == "animation":
                        seen.append((event[1], event[2]))
                        event[3].set()
                    elif event[0] == "finished":
                        break
                worker.join(timeout=2)
                self.assertEqual(seen, [("scroll", {"scroll": "Scroll of Frost"})])
            finally:
                desktop.bridge.close()
                worker.join(timeout=2)

    def test_boy_selection_can_be_confirmed(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.bridge = GameBridge()
        desktop.error = None
        answers = []

        def gameplay():
            answers.append(game.ask("🧙 Lazerus: What is your name?"))

        with patch.object(game, "start_game", gameplay):
            worker = threading.Thread(target=desktop._run_game)
            worker.start()
            try:
                dialogue = desktop.bridge.events.get(timeout=2)
                self.assertEqual(dialogue[0], "dialogue")
                desktop.bridge.answer(dialogue[1], "")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("welcome-finished",))
                name = desktop.bridge.events.get(timeout=2)
                self.assertEqual(name[0], "prompt")
                desktop.bridge.answer(name[1], "Rory")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("fitting-room", True))
                mirror = desktop.bridge.events.get(timeout=2)
                self.assertEqual(mirror[0], "dialogue")
                self.assertIn("magic mirror", mirror[1].prompt)
                desktop.bridge.answer(mirror[1], "")
                selection = desktop.bridge.events.get(timeout=2)
                self.assertIn("Boy", selection[1].prompt)
                desktop.bridge.answer(selection[1], "1")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("appearance", "A", "Brown", "Dark"))
                confirmation = desktop.bridge.events.get(timeout=2)
                self.assertIn("Choose Boy?", confirmation[1].prompt)
                desktop.bridge.answer(confirmation[1], "1")
                hair = desktop.bridge.events.get(timeout=2)
                self.assertIn("Choose hair color", hair[1].prompt)
                desktop.bridge.answer(hair[1], "6")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("appearance", "A", "Blue", "Dark"))
                hair_confirmation = desktop.bridge.events.get(timeout=2)
                self.assertIn("Choose Blue hair?", hair_confirmation[1].prompt)
                desktop.bridge.answer(hair_confirmation[1], "1")
                robe = desktop.bridge.events.get(timeout=2)
                self.assertIn("Choose robe color", robe[1].prompt)
                desktop.bridge.answer(robe[1], "2")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("appearance", "A", "Blue", "Light"))
                robe_confirmation = desktop.bridge.events.get(timeout=2)
                self.assertIn("Choose Light robes?", robe_confirmation[1].prompt)
                desktop.bridge.answer(robe_confirmation[1], "1")
                self.assertEqual(desktop.bridge.events.get(timeout=2), ("fitting-room", False))
                self.assertEqual(desktop.bridge.events.get(timeout=2)[0], "finished")
                worker.join(timeout=2)
                self.assertEqual(answers, ["Rory"])
                self.assertIsNone(desktop.error)
            finally:
                desktop.bridge.close()
                worker.join(timeout=2)

    def test_desktop_game_start_save_and_load(self):
        intro = [beat for section in game.LAZERUS_INTRO for beat in section]
        with tempfile.TemporaryDirectory() as directory:
            save = Path(directory) / "save.json"
            autosave = Path(directory) / "autosave.json"
            with patch.object(game, "SAVE_FILE", str(save)), patch.object(
                game, "AUTOSAVE_FILE", str(autosave)
            ), patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}):
                desktop = AnimatedDesktopGame()
                try:
                    self.assertEqual(set(desktop.scroll_sheets), set(game.SCROLL_DATA))
                    with patch.object(pygame.image, "load") as load:
                        for scroll in game.SCROLL_DATA:
                            desktop._scroll_frames(scroll)
                        load.assert_not_called()

                    def wait_for_prompt(text):
                        deadline = time.monotonic() + 5
                        while time.monotonic() < deadline:
                            desktop._consume_events()
                            if desktop.error:
                                self.fail(desktop.error)
                            if desktop.dialogue:
                                desktop._advance_dialogue()
                                continue
                            if desktop.prompt:
                                self.assertIn(text, desktop.prompt.prompt)
                                return
                            time.sleep(0.01)
                        self.fail(f"Timed out waiting for {text}")

                    for index, expected in enumerate(intro + ["You'll help me, apprentice. First, what's your name?"]):
                        deadline = time.monotonic() + 5
                        while time.monotonic() < deadline:
                            desktop._consume_events()
                            if desktop.dialogue:
                                break
                            time.sleep(0.01)
                        self.assertIsNotNone(desktop.dialogue)
                        self.assertEqual(desktop.dialogue.prompt, expected)
                        self.assertIsNone(desktop.prompt)
                        self.assertFalse(desktop.intro_finished)
                        self.assertTrue(desktop._is_intro_dialogue())
                        scene = desktop._scene_rect()
                        bubble = desktop._intro_bubble_rect()
                        self.assertTrue(scene.contains(bubble))
                        self.assertLessEqual(bubble.width, 320)
                        self.assertLess(bubble.bottom, scene.bottom - 227)
                        self.assertTrue(bubble.left < scene.x + int(scene.width * 0.72) < bubble.right)
                        for page in desktop._dialogue_pages():
                            self.assertTrue(all(desktop.lazerus_dialogue_font.size(line)[0] <= bubble.width - 32
                                                for line in page))
                            self.assertLessEqual(32 + len(page) * desktop.lazerus_dialogue_font.get_linesize(),
                                                 bubble.height - 23)
                        self.assertNotIn(f"Lazerus: {expected}", desktop.messages)
                        with patch.object(desktop, "_draw_apprentice") as draw_apprentice, \
                             patch.object(desktop, "_draw_lazerus_intro") as draw_lazerus, \
                             patch.object(desktop, "_draw_bar") as draw_bar, \
                             patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text, \
                             patch.object(pygame.draw, "rect", wraps=pygame.draw.rect) as draw_rect, \
                             patch.object(desktop.lazerus_sprites, "frame") as banner_portrait:
                            desktop._draw()
                            draw_apprentice.assert_called_once()
                            draw_lazerus.assert_called_once()
                            draw_bar.assert_not_called()
                            banner_portrait.assert_not_called()
                            self.assertNotIn("Tome of Knowledge", [call.args[0] for call in draw_text.call_args_list])
                            rendered_text = [call.args[0] for call in draw_text.call_args_list]
                            self.assertIn("WELCOME, APPRENTICE", rendered_text)
                            self.assertIn("A magical trial awaits you...", rendered_text)
                            self.assertNotIn("✨ Welcome to Lazerus: The Academy Trials!", rendered_text)
                            column_rect = pygame.Rect(desktop.screen.get_width() - 480, 70, 460,
                                                      desktop.screen.get_height() - 90)
                            self.assertTrue(any(call.args[1] == COLORS["parchment"] and call.args[2] == column_rect
                                                for call in draw_rect.call_args_list))
                        if index % 2:
                            desktop._handle_event(pygame.event.Event(
                                pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 50),
                            ))
                        else:
                            desktop._handle_event(pygame.event.Event(
                                pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r",
                            ))
                        self.assertNotIn(f"Lazerus: {expected}", desktop.messages)

                    wait_for_prompt("apprentice's name")
                    self.assertFalse(desktop.intro_finished)
                    right = pygame.Rect(desktop.screen.get_width() - 480, 70, 460,
                                        desktop.screen.get_height() - 90)
                    name_banner = desktop._prompt_rect(right)
                    name_input = desktop._input_rect()
                    self.assertEqual(name_input.top - name_banner.bottom, 16)
                    width = desktop._dialogue_rect().width - 156
                    long_word = "x" * 200
                    wrapped = wrap_text(long_word, desktop.font, width)
                    self.assertEqual("".join(wrapped), long_word)
                    self.assertTrue(all(desktop.font.size(line)[0] <= width for line in wrapped))
                    desktop.dialogue = InputRequest("Long dialogue " * 80, "Lazerus")
                    pages = desktop._dialogue_pages()
                    self.assertGreater(len(pages), 1)
                    self.assertEqual(" ".join(line for page in pages for line in page),
                                     desktop.dialogue.prompt.strip())
                    desktop._handle_event(pygame.event.Event(pygame.VIDEORESIZE, w=1100, h=720))
                    self.assertTrue(desktop._scene_rect().contains(desktop._intro_bubble_rect()))
                    intro_scene_height = desktop._scene_rect().height
                    desktop._draw()
                    pages = desktop._dialogue_pages()
                    for _ in pages[:-1]:
                        desktop._advance_dialogue()
                        self.assertIsNotNone(desktop.dialogue)
                    request = desktop.dialogue
                    desktop._advance_dialogue()
                    self.assertTrue(request.ready.is_set())
                    self.assertIsNone(desktop.dialogue)
                    desktop.dialogue = InputRequest("Later dialogue", "Lazerus")
                    desktop.intro_finished = True
                    with patch.object(desktop.lazerus_sprites, "frame",
                                      wraps=desktop.lazerus_sprites.frame) as banner_portrait, \
                         patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text:
                        desktop._draw()
                        banner_portrait.assert_called_once()
                        self.assertTrue(any(call.args[0] == "Later dialogue"
                                            and call.args[2] is desktop.lazerus_dialogue_font
                                            for call in draw_text.call_args_list))
                    desktop.intro_finished = False
                    desktop.dialogue = None
                    desktop._handle_event(pygame.event.Event(pygame.TEXTINPUT, text="ignored"))
                    self.assertEqual(desktop.input_text, "")
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=desktop._input_rect().center,
                    ))
                    self.assertIsNotNone(desktop.prompt)
                    desktop._handle_event(pygame.event.Event(pygame.TEXTINPUT, text="r"))
                    self.assertEqual(desktop.input_text, "r")
                    desktop._submit("Rory")
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        desktop._consume_events()
                        if desktop.dialogue:
                            break
                        time.sleep(0.01)
                    self.assertIsNotNone(desktop.dialogue)
                    self.assertIn("magic mirror", desktop.dialogue.prompt)
                    self.assertEqual(desktop.scene_name, "fitting_room")
                    with patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text, \
                         patch.object(pygame.draw, "rect", wraps=pygame.draw.rect) as draw_rect:
                        desktop._draw()
                        self.assertNotIn("WELCOME, APPRENTICE",
                                         [call.args[0] for call in draw_text.call_args_list])
                        column_rect = pygame.Rect(desktop.screen.get_width() - 480, 70, 460,
                                                  desktop.screen.get_height() - 90)
                        self.assertTrue(any(call.args[1] == COLORS["parchment"] and call.args[2] == column_rect
                                            for call in draw_rect.call_args_list))
                    desktop._advance_dialogue()
                    wait_for_prompt("Choose your apprentice")
                    self.assertEqual(desktop.scene_name, "fitting_room")
                    with patch.object(desktop, "_draw_bar") as draw_bar, \
                         patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text, \
                         patch.object(pygame.draw, "rect", wraps=pygame.draw.rect) as draw_rect:
                        desktop._draw()
                        draw_bar.assert_not_called()
                        self.assertNotIn("Tome of Knowledge", [call.args[0] for call in draw_text.call_args_list])
                        self.assertIn("1. Boy", [call.args[0] for call in draw_text.call_args_list])
                        column_rect = pygame.Rect(desktop.screen.get_width() - 480, 70, 460,
                                                  desktop.screen.get_height() - 90)
                        self.assertTrue(any(call.args[1] == COLORS["parchment"] and call.args[2] == column_rect
                                            for call in draw_rect.call_args_list))
                    self.assertEqual(desktop.options, [("1", "Boy"), ("2", "Girl")])
                    self.assertEqual(desktop._option_label(desktop.options[0]), "1. Boy")
                    desktop._submit("invalid")
                    wait_for_prompt("Choose your apprentice")
                    with patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text:
                        desktop._draw()
                        self.assertIn("Please choose Boy or Girl (1 or 2).",
                                      [call.args[0] for call in draw_text.call_args_list])
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=desktop._option_rect(1).center,
                    ))
                    wait_for_prompt("Choose Girl?")
                    self.assertEqual(desktop.apprentice_style, "B")
                    self.assertEqual(desktop.options, [("1", "Perfect!"), ("2", "Try another look")])
                    desktop._submit("invalid")
                    wait_for_prompt("Choose Girl?")
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=desktop._option_rect(1).center,
                    ))
                    wait_for_prompt("Choose your apprentice")
                    desktop._submit("boy")
                    wait_for_prompt("Choose Boy?")
                    self.assertEqual(desktop.apprentice_style, "A")
                    desktop._submit("back")
                    wait_for_prompt("Choose your apprentice")
                    desktop._submit("girl")
                    wait_for_prompt("Choose Girl?")
                    self.assertEqual(desktop.apprentice_style, "B")
                    desktop._submit("confirm")
                    wait_for_prompt("Choose hair color")
                    self.assertEqual([number for number, _ in desktop._visible_options()], ["1", "2", "3", "4", "5"])
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_PAGEDOWN, unicode=""))
                    self.assertEqual([number for number, _ in desktop._visible_options()], ["6", "7"])
                    desktop._submit("6")
                    wait_for_prompt("Choose Blue hair?")
                    self.assertEqual(desktop.apprentice_hair, "Blue")
                    desktop._submit("back")
                    wait_for_prompt("Choose hair color")
                    desktop._submit("silver")
                    wait_for_prompt("Choose Silver hair?")
                    self.assertEqual(desktop.apprentice_hair, "Silver")
                    desktop._submit("confirm")
                    wait_for_prompt("Choose robe color")
                    desktop._submit("back")
                    wait_for_prompt("Choose hair color")
                    desktop._submit("red")
                    wait_for_prompt("Choose Red hair?")
                    desktop._submit("confirm")
                    wait_for_prompt("Choose robe color")
                    desktop._submit("light")
                    wait_for_prompt("Choose Light robes?")
                    self.assertEqual(desktop.apprentice_robe, "Light")
                    desktop._submit("back")
                    wait_for_prompt("Choose robe color")
                    desktop._submit("dark")
                    wait_for_prompt("Choose Dark robes?")
                    desktop._submit("confirm")
                    wait_for_prompt("tutorial")
                    self.assertEqual(desktop.apprentice_style, "B")
                    self.assertEqual(desktop.scene_name, "exterior")
                    self.assertEqual((desktop.apprentice_hair, desktop.apprentice_robe), ("Red", "Dark"))
                    self.assertEqual([desktop._option_label(option) for option in desktop._visible_options()],
                                     ["Yes", "No"])
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=(desktop.screen.get_width() - 100, 35),
                    ))
                    self.assertEqual(desktop.apprentice_style, "B")
                    self.assertTrue(desktop.intro_finished)
                    with patch.object(desktop, "_draw_lazerus_intro") as draw_lazerus, \
                         patch.object(desktop, "_draw_bar") as draw_bar:
                        desktop._draw()
                        draw_lazerus.assert_not_called()
                        draw_bar.assert_not_called()
                    desktop.active_animation = threading.Event()
                    desktop.active_animation_name = "cast"
                    desktop.animation_started = time.monotonic()
                    desktop.animation_duration = 1
                    scene = desktop._scene_rect()
                    for spell in game.SPELL_DATA:
                        desktop.animation_note = spell
                        desktop.screen.fill((23, 31, 47))
                        before = pygame.image.tobytes(desktop.screen, "RGB")
                        desktop._draw_spell_effect(
                            scene, scene.bottom - 28, desktop.animation_started + 0.5,
                            behind=spell in ("Minor Mend", "Greater Restore", "Reflect", "Dodge", "Searing Rune"),
                        )
                        self.assertEqual(desktop.screen.get_at(scene.topleft)[:3], (23, 31, 47))
                        self.assertNotEqual(pygame.image.tobytes(desktop.screen, "RGB"), before)
                    desktop.active_animation_name = "scroll"
                    for scroll in game.SCROLL_DATA:
                        desktop.animation_note = scroll
                        for progress in (0.1, 0.3, 0.5, 0.68, 0.8, 0.95):
                            desktop.screen.fill((0, 0, 0))
                            desktop._draw_scroll_effect(scene, scene.bottom - 28, desktop.animation_started + progress,
                                                        behind=True)
                            desktop._draw_scroll_effect(scene, scene.bottom - 28, desktop.animation_started + progress)
                            self.assertNotEqual(pygame.image.tostring(desktop.screen, "RGB"),
                                                bytes(desktop.screen.get_width() * desktop.screen.get_height() * 3))
                    desktop.active_animation_name = "cast"
                    desktop.animation_note = "Spark"
                    desktop.screen.fill((0, 0, 0))
                    desktop._draw_spell_effect(scene, scene.bottom - 28, desktop.animation_started + 0.3)
                    first_frame = pygame.image.tostring(desktop.screen, "RGB")
                    desktop.screen.fill((0, 0, 0))
                    desktop._draw_spell_effect(scene, scene.bottom - 28, desktop.animation_started + 0.9)
                    self.assertNotEqual(first_frame, pygame.image.tostring(desktop.screen, "RGB"))
                    skipped = desktop.active_animation
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
                    self.assertTrue(skipped.is_set())
                    self.assertIsNone(desktop.active_animation)
                    desktop.active_animation = threading.Event()
                    reduced = desktop.active_animation
                    desktop._toggle_reduced_motion()
                    self.assertTrue(reduced.is_set())
                    with patch.object(pygame.image, "load") as load:
                        desktop._draw_spell_effect(scene, scene.bottom - 28, desktop.animation_started + 0.5)
                        load.assert_not_called()
                    desktop.reduced_motion = False
                    desktop.active_animation = None
                    with patch.object(desktop, "_draw_apprentice") as draw_apprentice:
                        desktop._draw()
                        wolf = desktop.monster_sprites["Hexfang Wolf"]
                        original = pygame.image.load(str(Path(__file__).parent / "assets/monsters/hexfang_wolf.png"))
                        expected = pygame.transform.smoothscale(pygame.transform.flip(original, True, False),
                                                                wolf.get_size())
                        self.assertEqual(pygame.image.tobytes(wolf, "RGB"), pygame.image.tobytes(expected, "RGB"))
                        skeleton = desktop.monster_sprites["Soul-Vat Skeleton"]
                        original = pygame.image.load(str(Path(__file__).parent / "assets/monsters/soul_vat_skeleton.png"))
                        expected = pygame.transform.smoothscale(original, skeleton.get_size())
                        self.assertEqual(pygame.image.tobytes(skeleton, "RGB"), pygame.image.tobytes(expected, "RGB"))
                        draw_apprentice.assert_called_once()
                    desktop._submit("no")
                    wait_for_prompt("Choose an option")
                    self.assertEqual(desktop.scene_name, "hall")
                    self.assertLess(desktop._scene_rect().height, intro_scene_height)
                    with patch.object(desktop, "_draw_bar") as draw_bar, \
                         patch.object(pygame.draw, "rect", wraps=pygame.draw.rect) as draw_rect, \
                         patch.object(desktop, "_draw_text", wraps=desktop._draw_text) as draw_text:
                        desktop._draw()
                        self.assertEqual([call.args[0] for call in draw_bar.call_args_list], ["HP", "Mana"])
                        self.assertIn("Tome of Knowledge", [call.args[0] for call in draw_text.call_args_list])
                        tome_rect = pygame.Rect(desktop.screen.get_width() - 480, 70, 460,
                                                desktop.screen.get_height() - 90)
                        self.assertTrue(any(call.args[1] == COLORS["parchment"] and call.args[2] == tome_rect
                                            for call in draw_rect.call_args_list))
                    self.assertFalse(any(parse_option(line) for line in desktop.messages))
                    desktop._submit("2")
                    wait_for_prompt("What would you like to buy")
                    with patch.object(desktop, "_draw_bar") as draw_bar:
                        desktop._draw()
                        self.assertEqual([call.args[0] for call in draw_bar.call_args_list], ["HP", "Mana"])
                    with patch.object(pygame.mouse, "get_pos", return_value=desktop._option_rect(0).center):
                        self.assertIn("40% of maximum HP", " ".join(desktop._panel_lines()))
                    with patch.object(pygame.mouse, "get_pos", return_value=desktop._option_rect(1).center):
                        self.assertIn("6-10 damage", " ".join(desktop._panel_lines()))
                    desktop._submit("7")
                    wait_for_prompt("Choose an option")
                    long_choice = "A spell with important details " * 8
                    desktop._add_message(f"10. {long_choice}")
                    self.assertNotIn(f"10. {long_choice}", desktop.messages)
                    desktop.focused_option = 8
                    desktop._handle_event(pygame.event.Event(
                        pygame.KEYDOWN, key=pygame.K_TAB, unicode="\t", mod=0,
                    ))
                    self.assertEqual(desktop.focused_option, 9)
                    self.assertEqual(desktop.option_page, 1)
                    self.assertEqual(desktop._panel_lines()[0], "More details:")
                    self.assertIn(long_choice.strip(), " ".join(desktop._panel_lines()[2:]))
                    desktop.options.pop()
                    desktop.focused_option = None
                    desktop.option_page = 0
                    desktop.messages.append("A previous update")
                    desktop.focused_option = 4
                    desktop._handle_event(pygame.event.Event(
                        pygame.KEYDOWN, key=pygame.K_TAB, unicode="\t", mod=0,
                    ))
                    desktop._handle_event(pygame.event.Event(
                        pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r",
                    ))
                    wait_for_prompt("Choose an option")
                    self.assertNotIn("A previous update", desktop.messages)
                    self.assertTrue(any("Apprentice Status" in line for line in desktop.messages))
                    desktop.messages.extend(f"Update {index}" for index in range(30))
                    self.assertGreater(len(desktop._update_lines()),
                                       desktop._updates_rect().height // desktop.small_font.get_linesize())
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
                    self.assertGreater(desktop.update_scroll, 0)
                    desktop._handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-100))
                    self.assertEqual(desktop.update_scroll, 0)
                    self.assertEqual([number for number, _ in desktop._visible_options()],
                                     ["1", "2", "3", "4", "5"])
                    desktop._handle_event(pygame.event.Event(pygame.VIDEORESIZE, w=1100, h=720))
                    desktop._draw()
                    next_button = desktop._option_page_rect("next")
                    self.assertFalse(next_button.colliderect(desktop._input_rect()))
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=next_button.center,
                    ))
                    self.assertEqual([number for number, _ in desktop._visible_options()],
                                     ["6", "7", "8", "9"])
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_PAGEUP, unicode=""))
                    self.assertEqual(desktop.option_page, 0)
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_PAGEDOWN, unicode=""))
                    self.assertEqual([number for number, _ in desktop._visible_options()],
                                     ["6", "7", "8", "9"])
                    desktop._submit("8")
                    wait_for_prompt("Choose an option")
                    self.assertEqual(desktop.option_page, 0)
                    self.assertEqual(json.loads(save.read_text(encoding="utf-8"))["player"]["name"], "Rory")
                    autosave.write_bytes(save.read_bytes())
                    desktop._submit("9")
                    wait_for_prompt("Load which save")
                    self.assertEqual(desktop._visible_options(),
                                     [("1", "Manual"), ("2", "Boss autosave"), ("3", "Cancel")])
                    desktop._handle_event(pygame.event.Event(
                        pygame.MOUSEBUTTONDOWN, button=1, pos=desktop._option_rect(1).center,
                    ))
                    wait_for_prompt("Load the save")
                    desktop._submit("yes")
                    wait_for_prompt("Choose an option")
                    self.assertTrue(any(f"Game loaded from {autosave}" in line for line in desktop.messages))
                    desktop._submit("7")
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        desktop._consume_events()
                        if desktop.dialogue:
                            break
                        time.sleep(0.01)
                    self.assertIsNotNone(desktop.dialogue)
                    request = desktop.dialogue
                    for index, expected in enumerate(CREDITS_CARDS):
                        self.assertIs(desktop.dialogue, request)
                        self.assertEqual(desktop.dialogue.speaker, "Credits")
                        self.assertEqual(desktop.dialogue_page, index)
                        self.assertEqual(" ".join(desktop._dialogue_pages()[index]), expected)
                        with patch.object(desktop, "_draw_credits", wraps=desktop._draw_credits) as credits, \
                             patch.object(desktop, "_draw_apprentice") as apprentice, \
                             patch.object(desktop, "_draw_dialogue") as dialogue, \
                             patch.object(desktop, "_credits_lazerus_frame",
                                          wraps=desktop._credits_lazerus_frame) as wave:
                            desktop._draw()
                            credits.assert_called_once()
                            apprentice.assert_not_called()
                            dialogue.assert_not_called()
                            if expected == CREDITS_GOODBYE:
                                wave.assert_not_called()
                            else:
                                wave.assert_called_once()
                        self.assertIs(desktop._credits_lazerus_frame(),
                                      desktop.lazerus_goodbye_frames[0])
                        for frame in desktop.lazerus_goodbye_frames:
                            bounds = frame.get_bounding_rect(min_alpha=50)
                            self.assertGreater(bounds.top, 0)
                            self.assertLess(bounds.bottom, frame.get_height())
                        peace = desktop.lazerus_peace_sprite
                        bounds = peace.get_bounding_rect(min_alpha=50)
                        self.assertGreater(bounds.top, 0)
                        self.assertLess(bounds.bottom, peace.get_height())
                        desktop.reduced_motion = True
                        self.assertIs(desktop._credits_lazerus_frame(),
                                      desktop.lazerus_goodbye_frames[0])
                        desktop.reduced_motion = False
                        desktop._advance_dialogue()
                    self.assertTrue(request.ready.is_set())
                    desktop.worker.join(timeout=2)
                    desktop._consume_events()
                    self.assertFalse(desktop.worker.is_alive())
                    self.assertIsNone(desktop.error)
                    self.assertEqual(desktop.apprentice_style, "B")
                    desktop._draw()
                finally:
                    desktop.bridge.close()
                    desktop.worker.join(timeout=2)
                    pygame.quit()

    def test_all_appearance_atlases_have_complete_frames(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}):
            pygame.init()
            pygame.display.set_mode((1, 1))
            try:
                root = Path(__file__).parent / "assets" / "characters" / "appearances"
                for style in ("a", "b"):
                    for hair in HAIR_COLORS:
                        for robe in ROBE_COLORS:
                            path = root / f"apprentice_{style}_{hair.lower()}_{robe.lower()}.png"
                            with self.subTest(path=path.name):
                                sheet = pygame.image.load(str(path)).convert_alpha()
                                self.assertEqual(sheet.get_size(), (1024, 1792))
                                for row in range(7):
                                    for column in range(4):
                                        frame = sheet.subsurface((column * 256, row * 256, 256, 256))
                                        bounds = frame.get_bounding_rect(min_alpha=32)
                                        self.assertGreater(bounds.width, 0)
                                        self.assertGreater(bounds.height, 0)
                                        self.assertGreater(bounds.left, 0)
                                        self.assertGreater(bounds.top, 0)
                                        self.assertLess(bounds.right, 256)
                                        self.assertLess(bounds.bottom, 256)
            finally:
                pygame.quit()

    def test_credits_advance_with_fades_and_hold_final_goodbye(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}), \
             patch.object(game, "start_game", lambda: None):
            desktop = AnimatedDesktopGame()
            desktop.worker.join(timeout=2)
            try:
                    request = InputRequest("", "Credits")
                    desktop.dialogue = request
                    desktop.dialogue_page = 0
                    desktop.credits_page_started = 10
                    self.assertEqual(desktop._credits_fade_alpha(10), 255)
                    self.assertEqual(desktop._credits_fade_alpha(10 + CREDITS_FADE_DURATION), 0)
                    self.assertGreater(desktop._credits_fade_alpha(10 + CREDITS_CARD_DURATION - 0.1), 0)
                    with patch("desktop_game.time.monotonic", return_value=10 + CREDITS_CARD_DURATION):
                        desktop._draw()
                    self.assertEqual(desktop.dialogue_page, 1)
                    self.assertEqual(desktop.credits_page_started, 10 + CREDITS_CARD_DURATION)
                    desktop.reduced_motion = True
                    self.assertEqual(desktop._credits_fade_alpha(desktop.credits_page_started), 0)
                    with patch("desktop_game.time.monotonic", return_value=10 + 2 * CREDITS_CARD_DURATION):
                        desktop._draw()
                    self.assertEqual(desktop.dialogue_page, 2)
                    self.assertIs(desktop.dialogue, request)
                    with patch("desktop_game.time.monotonic", return_value=100):
                        desktop._draw()
                    self.assertEqual(desktop.dialogue_page, 2)
                    self.assertIs(desktop.dialogue, request)
                    desktop.reduced_motion = False
                    self.assertEqual(desktop._credits_fade_alpha(100), 0)
                    desktop._handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
                    self.assertTrue(request.ready.is_set())
                    self.assertIsNone(desktop.dialogue)
            finally:
                    desktop.bridge.close()
                    pygame.quit()

    def test_defeat_frames_hold_until_restart_for_both_apprentices(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}), \
             patch.object(game, "start_game", lambda: None):
            desktop = AnimatedDesktopGame()
            desktop.worker.join(timeout=2)
            try:
                desktop.intro_finished = True
                for style, reduced_motion in (("A", False), ("B", True)):
                    desktop.apprentice_style = style
                    desktop.reduced_motion = reduced_motion
                    desktop.scene_name = "exploration"
                    desktop.enemy_name = "Hexfang Wolf"
                    desktop._add_message("You have fallen in battle…")
                    self.assertTrue(desktop.player_defeated)
                    self.assertEqual(desktop.scene_name, "exploration")
                    self.assertEqual(desktop.enemy_name, "Hexfang Wolf")
                    desktop.player_animation.started = time.monotonic() - 3
                    desktop._draw()
                    self.assertEqual(desktop.player_animation.name, "defeat")
                    atlas = desktop.apprentice_styles[style]
                    self.assertIs(
                        atlas.frame("defeat", desktop.player_animation.started,
                                    desktop.player_animation.duration, time.monotonic(), reduced_motion),
                        atlas.rows["defeat"][-1],
                    )
                    if not reduced_motion:
                        desktop._toggle_reduced_motion()
                        self.assertTrue(desktop.player_defeated)
                        self.assertIs(atlas.frame("defeat", 0, 0, time.monotonic(), True),
                                      atlas.rows["defeat"][-1])
                    desktop._add_message("🏛️ You enter the Academy Main Hall.")
                    self.assertFalse(desktop.player_defeated)
                    self.assertEqual(desktop.scene_name, "hall")
                    self.assertEqual(desktop.player_animation.name, "idle")
                    self.assertEqual(desktop.enemy_name, "")
            finally:
                desktop.bridge.close()
                pygame.quit()

    def test_item_hover_and_focus_show_details_even_when_labels_fit(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}), \
             patch.object(game, "start_game", lambda: None):
            desktop = AnimatedDesktopGame()
            desktop.worker.join(timeout=2)
            try:
                desktop.prompt = InputRequest("What would you like to buy")
                desktop.options = [("1", "Potion (10 gems)"),
                                   ("2", "Scroll of Flames (8 gems)"),
                                   ("5", "Mana Regeneration Potion (15 gems)")]
                for index, expected in ((0, "40% of maximum HP"),
                                        (1, "6-10 damage"),
                                        (2, "+2 bonus mana per turn for 3 turns")):
                    self.assertTrue(desktop._option_label_fits(desktop.options[index]))
                    with patch.object(pygame.mouse, "get_pos", return_value=desktop._option_rect(index).center):
                        self.assertIn(expected, " ".join(desktop._panel_lines()))
                desktop.prompt = InputRequest("Pick an item number")
                desktop.options = [("3", "Minor Mana Potion (1 available)")]
                desktop.focused_option = 0
                with patch.object(pygame.mouse, "get_pos", return_value=(0, 0)):
                    self.assertIn("+1 bonus mana per turn for 2 turns",
                                  " ".join(desktop._panel_lines()))
                desktop.prompt = InputRequest("Choose a scroll number")
                desktop.options = [("1", "Scroll of Blizzard — 12-16 damage")]
                with patch.object(pygame.mouse, "get_pos", return_value=(0, 0)):
                    self.assertIn("weaken the next enemy attack", " ".join(desktop._panel_lines()))
            finally:
                desktop.bridge.close()
                pygame.quit()

    def test_real_battle_defeat_pose_remains_until_restart(self):
        def gameplay():
            game.reset_game()
            game.mage.hp = 1
            result = game.battle({"name": "Hexfang Wolf", "hp": 100, "atk": 100, "reward": 1})
            if result == "defeat" and game.ask_to_restart():
                game.main_hall()

        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}), \
             patch.object(game, "start_game", gameplay), \
             patch.object(game.random, "random", return_value=0.9):
            desktop = AnimatedDesktopGame()
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    desktop._consume_events()
                    if desktop.error:
                        self.fail(desktop.error)
                    if desktop.active_animation:
                        desktop.active_animation.set()
                        desktop.active_animation = None
                    if desktop.prompt:
                        if "restart" in desktop.prompt.prompt:
                            break
                        desktop._submit("2")
                    time.sleep(0.01)
                else:
                    self.fail("Battle did not reach the restart prompt")
                self.assertTrue(desktop.player_defeated)
                self.assertEqual(desktop.scene_name, "exploration")
                desktop.player_animation.started = time.monotonic() - 3
                desktop._draw()
                self.assertEqual(desktop.player_animation.name, "defeat")
                desktop._submit("yes")
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    desktop._consume_events()
                    if desktop.prompt and desktop.prompt.prompt == "Choose an option":
                        break
                    time.sleep(0.01)
                else:
                    self.fail("Restart did not return to the hall")
                self.assertFalse(desktop.player_defeated)
                self.assertEqual(desktop.scene_name, "hall")
            finally:
                desktop.bridge.close()
                desktop.worker.join(timeout=2)
                pygame.quit()

    def test_real_battle_runs_critical_and_phase_two_through_bridge(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.bridge = GameBridge()
        desktop.error = None

        def gameplay():
            game.reset_game()
            game.battle({"name": "Shadow Lord", "hp": 4, "atk": 1,
                         "reward": 1, "special": "heavy"}, can_flee=False)

        with patch.object(game, "start_game", gameplay), \
             patch.object(game.random, "random", return_value=0.0), \
             patch.object(game.random, "uniform", return_value=1.5), \
             patch.object(game.random, "randint", return_value=1):
            worker = threading.Thread(target=desktop._run_game)
            worker.start()
            animations = []
            try:
                while True:
                    event = desktop.bridge.events.get(timeout=5)
                    if event[0] == "prompt":
                        desktop.bridge.answer(event[1], "2")
                    elif event[0] == "dialogue":
                        desktop.bridge.answer(event[1], "")
                    elif event[0] == "animation":
                        animations.append(event[1:3])
                        event[3].set()
                    elif event[0] == "finished":
                        break
                worker.join(timeout=2)
                self.assertIsNone(desktop.error)
                self.assertIn(("boss-warning", {"message": "PHASE TWO"}), animations)
                self.assertTrue(any(name == "hit" and details["critical"]
                                    for name, details in animations if name == "hit"))
            except queue.Empty:
                self.fail("Battle did not finish")
            finally:
                desktop.bridge.close()
                worker.join(timeout=2)

    def test_scaled_encounter_name_preserves_rank_without_level(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.messages = []
        desktop.options = []
        desktop.enemy_name = ""
        desktop.enemy_clear_at = 0
        desktop.is_boss_encounter = False
        desktop.scene_name = "hall"
        desktop.reduced_motion = True
        desktop._add_message("A Veteran Grimoire Gremlin (Level 5) appears!")
        self.assertEqual(desktop.enemy_name, "Veteran Grimoire Gremlin")
        self.assertEqual(desktop.scene_name, "exploration")

    def test_combat_resource_lines_update_hud_without_duplicate_journal_bars(self):
        desktop = AnimatedDesktopGame.__new__(AnimatedDesktopGame)
        desktop.messages = []
        desktop.enemy_name = ""
        desktop.enemy_hp = desktop.enemy_max_hp = 0
        desktop._add_message("Player HP: [████] 8/10")
        desktop._add_message("Player Mana: [████] 7/10")
        desktop._add_message("Shadow Lord HP: [████] 29/40")
        self.assertEqual(desktop.messages, [])
        self.assertEqual((desktop.enemy_name, desktop.enemy_hp, desktop.enemy_max_hp),
                         ("Shadow Lord", 29, 40))


if __name__ == "__main__":
    unittest.main()
