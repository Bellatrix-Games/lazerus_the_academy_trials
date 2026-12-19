import contextlib
import ctypes
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import lazerus_the_academy_trials as game

STANDARD_SPELL_EFFECT = game.spell_cast_effect
STANDARD_BOSS_WARNING = game.boss_warning
STANDARD_HIT_FLASH = game.hit_flash
STANDARD_PRINT = game.slow_print
STANDARD_RESOURCE = game.animate_resource


class BaseGameTest(unittest.TestCase):
    def setUp(self):
        game.reset_game()
        game.player["name"] = "Apprentice"
        game.enable_compact_mode()
        self.output = io.StringIO()
        self.redirect = contextlib.redirect_stdout(self.output)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)


class AnimationTests(BaseGameTest):
    @staticmethod
    def defeated_battle(enemy, **kwargs):
        kwargs["recap"].update(result="defeat", damage=0, reward=enemy["reward"],
                               achievements_before=set())
        return "defeat"

    def test_standard_damage_spells_animate_before_damage(self):
        for spell, icon in (("Fireball", "🔥"), ("Ice Shard", "❄️"), ("Advanced Spark", "⚡")):
            with self.subTest(spell=spell):
                self.output.seek(0)
                self.output.truncate()
                game.mage.mana = game.mage.max_mana
                with patch.object(game, "spell_cast_effect", STANDARD_SPELL_EFFECT), \
                     patch.object(game.time, "sleep") as sleep, \
                     patch.object(game.random, "randint", side_effect=lambda low, high: low):
                    result = game.cast_spell(spell)
                output = self.output.getvalue()
                self.assertEqual(result[0], "damage")
                self.assertIn(f"✨ → {icon} → 💥", output)
                self.assertLess(output.index("💥"), output.index(f"You cast {spell}"))
                self.assertEqual(sleep.call_count, 3)

    def test_failed_cast_has_no_animation(self):
        game.mage.mana = 0
        with patch.object(game, "spell_cast_effect", STANDARD_SPELL_EFFECT), \
             patch.object(game.time, "sleep") as sleep:
            self.assertIsNone(game.cast_spell("Spark"))
        self.assertIn("Not enough mana", self.output.getvalue())
        sleep.assert_not_called()

    def test_spell_mana_update_uses_max_mana(self):
        game.mage.mana = game.mage.max_mana = 10
        with patch.object(game, "animate_resource", STANDARD_RESOURCE), \
             patch.object(game.time, "sleep"):
            self.assertEqual(game.cast_spell("Reflect"), "reflect")
        output = self.output.getvalue()
        self.assertIn("Mana: [", output)
        self.assertIn("] 5/10", output)
        self.assertNotIn("5/100", output)

    def test_boss_warning_and_name_appear_before_battle(self):
        with patch.object(game, "boss_warning", STANDARD_BOSS_WARNING), \
             patch.object(game, "slow_print", STANDARD_PRINT), \
             patch.object(game.time, "sleep") as sleep, \
             patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.defeated_battle) as battle:
            self.assertEqual(game.boss_battle(), "defeat")
        output = self.output.getvalue()
        self.assertLess(output.index("BOSS APPROACHING"), output.index("Shadow Lord emerges!"))
        self.assertGreater(sleep.call_count, 2)
        battle.assert_called_once()

    def test_boss_phase_two_uses_warning_animation(self):
        enemy = {"name": "Target", "hp": 10, "atk": 1, "reward": 1, "special": "heavy"}
        with patch.object(game, "boss_warning", wraps=STANDARD_BOSS_WARNING) as warning, \
             patch.object(game.time, "sleep"), \
             patch.object(game, "ask", return_value="2"), \
             patch.object(game.random, "randint", return_value=5), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(
                game.battle(enemy, can_flee=False, player_attack_range=(5, 5)),
                "victory",
            )
        warning.assert_called_once_with("PHASE TWO")
        self.assertIn("PHASE TWO", self.output.getvalue())

    def test_compact_mode_skips_phase_two_warning_animation(self):
        enemy = {"name": "Target", "hp": 10, "atk": 1, "reward": 1, "special": "heavy"}
        with patch.object(game.time, "sleep") as sleep, \
             patch.object(game, "ask", return_value="2"), \
             patch.object(game.random, "randint", return_value=5), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(
                game.battle(enemy, can_flee=False, player_attack_range=(5, 5)),
                "victory",
            )
        self.assertNotIn("⚠️ PHASE TWO", self.output.getvalue())
        sleep.assert_not_called()

    def test_critical_hit_flash_respects_animation_speed(self):
        with patch.object(game, "animation_speed", 1.0), patch.object(game.time, "sleep") as sleep:
            STANDARD_HIT_FLASH(8, critical=True)
        self.assertEqual(sleep.call_count, 2)
        self.assertIn("★ CRITICAL HIT!", self.output.getvalue())
        self.assertIn("✦ CRITICAL HIT!", self.output.getvalue())

        self.output.seek(0)
        self.output.truncate()
        with patch.object(game, "animation_speed", 0), patch.object(game.time, "sleep") as sleep:
            STANDARD_HIT_FLASH(8, critical=True)
        sleep.assert_not_called()

    def test_compact_mode_skips_new_animations(self):
        with patch.object(game.time, "sleep") as sleep, \
             patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.defeated_battle):
            game.cast_spell("Spark")
            game.boss_battle()
        output = self.output.getvalue()
        self.assertIn("You cast Spark!", output)
        self.assertIn("Shadow Lord emerges!", output)
        self.assertNotIn("BOSS APPROACHING", output)
        self.assertNotIn("→ 💥", output)
        sleep.assert_not_called()

    def test_animation_speed_choices_and_instant_output(self):
        with patch.object(game, "animation_speed", 1.0), \
             patch("builtins.input", side_effect=["invalid", "2"]):
            game.choose_animation_speed()
            self.assertEqual(game.animation_speed, 0.5)
        with patch.object(game, "animation_speed", 1.0), \
             patch("builtins.input", return_value="3"), \
             patch.object(game.time, "sleep") as sleep:
            game.choose_animation_speed()
            STANDARD_PRINT("Instant text")
            STANDARD_SPELL_EFFECT("Spark")
            STANDARD_BOSS_WARNING()
            sleep.assert_not_called()
        self.assertIn("Instant text", self.output.getvalue())

    def test_tutorial_can_be_viewed_or_skipped(self):
        for answer, displayed in (("yes", True), ("no", False)):
            self.output.seek(0)
            self.output.truncate()
            with patch("builtins.input", return_value=""), \
                 patch.object(game.time, "sleep"), \
                 patch.object(game, "ask", side_effect=["Apprentice", answer]), \
                 patch.object(game, "main_hall"):
                game.start_game()
            self.assertEqual("Choose numbered options" in self.output.getvalue(), displayed)


class GameplayTests(BaseGameTest):
    @staticmethod
    def defeated_battle(enemy, **kwargs):
        kwargs["recap"].update(result="defeat", damage=0, reward=enemy["reward"],
                               achievements_before=set())
        return "defeat"

    def test_compact_opening_pauses_between_animated_story_beats(self):
        snapshots = []
        answers = iter(["", "", "", "", "Apprentice", "", "no"])

        def respond(prompt):
            snapshots.append((prompt, self.output.getvalue()))
            return next(answers)

        with patch("builtins.input", side_effect=respond), \
             patch.object(game.time, "sleep") as sleep, \
             patch.object(game, "main_hall") as main_hall:
            game.start_game()

        self.assertEqual([prompt for prompt, _ in snapshots], [
            "\nPress Enter to continue...", "\nPress Enter to continue...",
            "\nPress Enter to continue...", "\nPress Enter to continue...",
            " > ", "\nPress Enter to continue...", " > ",
        ])
        self.assertIn("I died once", " ".join(snapshots[0][1].split()))
        self.assertIn('🧙 Lazerus:\n"', snapshots[0][1])
        self.assertNotIn("Tripped over", snapshots[0][1])
        self.assertIn("Tripped over", snapshots[1][1])
        self.assertNotIn("making soup", snapshots[1][1])
        self.assertIn("making soup", snapshots[2][1])
        self.assertNotIn("what's your name?", snapshots[3][1])
        self.assertIn("Apprentice, is it?", snapshots[5][1])
        sleep.assert_any_call(0.015)
        main_hall.assert_called_once()

    def test_standard_opening_does_not_add_compact_pauses(self):
        with patch.object(game, "slow_print", STANDARD_PRINT), \
             patch.object(game.time, "sleep"), \
             patch("builtins.input", side_effect=["Apprentice", "no"]) as user_input, \
             patch.object(game, "main_hall") as main_hall:
            game.start_game()
        self.assertEqual([call.args[0] for call in user_input.call_args_list], [" > ", " > "])
        main_hall.assert_called_once()

    def test_resource_animation_clears_stale_digit_when_value_shrinks(self):
        with patch.object(self.output, "isatty", return_value=False), \
             patch.object(game.time, "sleep"):
            STANDARD_RESOURCE("Mana", 12, 7, 12)
        lines = self.output.getvalue().splitlines()
        self.assertIn("7/12 ", lines[-1])
        self.assertNotIn("7/122", self.output.getvalue())

    def test_combat_recap_counts_actual_damage_rewards_and_new_achievements(self):
        enemy = {"name": "Target", "hp": 1, "atk": 1, "reward": 4}
        with patch.object(game, "ask", return_value="2"), \
             patch.object(game.random, "randint", return_value=2), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(game.battle(enemy), "victory")
        output = " ".join(self.output.getvalue().split())
        self.assertIn("Victory: 1 damage dealt; 4 EXP and 4 gems earned", output)
        self.assertIn("Achievements earned: First Monster Defeated", output)

    def test_recap_for_flee_and_defeat_has_no_rewards(self):
        enemy = {"name": "Target", "hp": 5, "atk": 20, "reward": 4}
        with patch.object(game, "ask", return_value="4"):
            self.assertEqual(game.battle(enemy), "fled")
        self.assertIn("Fled: 0 damage dealt; 0", " ".join(self.output.getvalue().split()))
        with patch.object(game, "ask", return_value="2"), \
             patch.object(game.random, "randint", return_value=1), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(game.battle(enemy), "defeat")
        self.assertIn("Defeat: 1 damage dealt; 0", " ".join(self.output.getvalue().split()))

    def test_critical_hit_awards_achievement_and_reports_it(self):
        enemy = {"name": "Target", "hp": 1, "atk": 1, "reward": 4}
        with patch.object(game, "ask", return_value="2"), \
             patch.object(game.random, "randint", return_value=1), \
             patch.object(game.random, "random", return_value=0), \
             patch.object(game.random, "uniform", return_value=1.5), \
             patch.object(game, "hit_flash", STANDARD_HIT_FLASH), \
             patch.object(game.time, "sleep"):
            self.assertEqual(game.battle(enemy), "victory")
        self.assertTrue(game.achievements["first_critical"])
        self.assertIn("A Critical First", " ".join(self.output.getvalue().split()))
        self.assertIn("CRITICAL HIT!", self.output.getvalue())

    def test_windows_console_enables_colors_for_resources_and_notifications(self):
        kernel32 = MagicMock()
        kernel32.GetStdHandle.return_value = 123
        kernel32.GetConsoleMode.side_effect = lambda handle, mode: setattr(mode._obj, "value", 3) or 1
        kernel32.SetConsoleMode.return_value = 1
        with patch.object(game.os, "name", "nt"), \
             patch.object(ctypes, "windll", create=True) as windll, \
             patch.dict(os.environ, {}, clear=True), \
             patch.object(self.output, "isatty", return_value=True):
            windll.kernel32 = kernel32
            game.show_status()
            game.accent_print("Warning", "33")
        output = self.output.getvalue()
        self.assertIn("HP: [\033[31m", output)
        self.assertIn("Mana: [\033[34m", output)
        self.assertIn("\033[33mWarning", output)
        kernel32.SetConsoleMode.assert_called_with(123, 7)

    def test_windows_console_falls_back_when_ansi_cannot_be_enabled(self):
        kernel32 = MagicMock()
        kernel32.GetConsoleMode.return_value = 0
        with patch.object(game.os, "name", "nt"), \
             patch.object(ctypes, "windll", create=True) as windll, \
             patch.dict(os.environ, {}, clear=True), \
             patch.object(self.output, "isatty", return_value=True):
            windll.kernel32 = kernel32
            game.show_status()
            game.accent_print("Warning", "33")
        self.assertNotIn("\033[", self.output.getvalue())
        kernel32.SetConsoleMode.assert_not_called()

    def test_windows_console_does_not_reset_an_enabled_mode(self):
        kernel32 = MagicMock()
        kernel32.GetConsoleMode.side_effect = lambda handle, mode: setattr(mode._obj, "value", 7) or 1
        with patch.object(ctypes, "windll", create=True) as windll:
            windll.kernel32 = kernel32
            self.assertTrue(game.enable_windows_terminal_controls())
        kernel32.SetConsoleMode.assert_not_called()

    def test_highlights_keep_compact_text_wrapped_and_reset_color(self):
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True), \
             patch.object(game.random, "choice", side_effect=lambda lines: lines[0]):
            game.award_victory({"name": "Target", "reward": 10})
        output = self.output.getvalue()
        self.assertIn("\033[32m\n🏆 Victory!", output)
        self.assertIn("\033[32m\n✨ You reached Level 2!", output)
        self.assertIn("\033[32mReward: 10 EXP and 10 gems!", output)
        self.assertEqual(output.count("\033[32m"), output.count("\033[0m"))
        plain = re.sub(r"\033\[[0-9;]*m", "", output)
        self.assertTrue(all(len(line) <= game.COMPACT_TEXT_WIDTH for line in plain.splitlines()))
        self.assertEqual(game.player["gems"], 10)

    def test_warning_highlight_respects_no_color_and_plain_output(self):
        for environment, is_tty, expected_color in (
            ({"TERM": "xterm"}, True, True),
            ({"TERM": "xterm", "NO_COLOR": "1"}, True, False),
            ({"TERM": "dumb"}, True, False),
            ({"TERM": "xterm"}, False, False),
        ):
            with self.subTest(environment=environment, is_tty=is_tty):
                self.output.seek(0)
                self.output.truncate()
                with patch.dict(os.environ, environment, clear=True), \
                     patch.object(self.output, "isatty", return_value=is_tty):
                    game.accent_print("⚠️ Phase two", "33")
                output = self.output.getvalue()
                self.assertIn("⚠️ Phase two", output)
                self.assertEqual("\033[33m" in output, expected_color)

    def test_level_up_banter_only_on_milestones(self):
        game.mage.level = 3
        game.mage.level_up()
        self.assertNotIn("Splendid progress", self.output.getvalue())
        game.mage.level_up()
        self.assertIn("Splendid progress", self.output.getvalue())

    def test_boss_phase_two_is_highlighted(self):
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True), \
             patch.object(game, "ask", side_effect=["2", "4"]), \
             patch.object(game.random, "randint", return_value=2), \
             patch.object(game.random, "random", return_value=0.9):
            self.assertEqual(game.battle({"name": "Target", "hp": 4, "atk": 1,
                                          "reward": 1, "special": "heavy"}), "fled")
        self.assertIn("\033[33m\n⚠️ Target enters phase two!", self.output.getvalue())

    def test_hall_hides_boss_preview_and_groups_options(self):
        for endless in (False, True):
            with self.subTest(endless=endless):
                self.output.seek(0)
                self.output.truncate()
                game.endless_mode = endless
                with patch.object(game, "ask", return_value="7"):
                    game.main_hall()
                output = self.output.getvalue()
                self.assertNotIn("Shadow Lord", output)
                self.assertNotIn("Next challenge:", output)
                self.assertIn("--------------------\n\nExplore and prepare", output)
                self.assertIn("Explore and prepare\n1. Explore Hallway", output)
                self.assertIn("\nApprentice\n5. Rest", output)
                self.assertIn("\nGame\n7. Quit Game", output)

    def test_boss_preview_can_be_cancelled_without_starting_combat(self):
        with patch.object(game, "ask", side_effect=["4", "maybe", "no", "7"]), \
             patch.object(game, "battle") as battle:
            game.main_hall()
        output = " ".join(self.output.getvalue().split())
        self.assertEqual(self.output.getvalue().count("You enter the Academy Main Hall."), 2)
        self.assertIn("Boss 1/15: Shadow Lord", output)
        self.assertIn("HP: 40 | Attack: 7 | Reward: 30 EXP and gems", output)
        self.assertIn("Special ability: cinder blast", output)
        self.assertIn("Please answer yes or no", output)
        self.assertEqual(game.bosses_defeated, 0)
        battle.assert_not_called()

    def test_status_still_shows_boss_progress(self):
        game.bosses_defeated = 3
        game.show_status()
        self.assertIn("Bosses defeated: 3", self.output.getvalue())

    def test_endless_boss_preview_and_confirmation(self):
        game.bosses_defeated = len(game.BOSS_NAMES)
        game.endless_mode = True
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.defeated_battle) as battle:
            self.assertEqual(game.boss_battle(), "defeat")
        self.assertIn("Boss 16: Shadow Lord Ascendant 1", " ".join(self.output.getvalue().split()))
        battle.assert_called_once()

    def test_bosses_scale_up_with_player_power_without_lowering_base_stats(self):
        first = game.next_boss_details()
        self.assertEqual((first["hp"], first["atk"]), (40, 7))
        game.mage.max_hp = 200
        game.mage.spells = ["Spark", "Fireball"]
        game.spell_upgrades["Fireball"] = {"low": 30, "high": 30}
        game.spell_training["Fireball"] = 4
        for defeated, base_hp, base_atk in ((0, 40, 7), (14, 180, 21), (15, 190, 22)):
            with self.subTest(defeated=defeated):
                game.bosses_defeated = defeated
                boss = game.next_boss_details()
                self.assertEqual(boss["hp"], max(base_hp, 6 * 41))
                self.assertEqual(boss["atk"], max(base_atk, 40))

    def test_scaled_boss_preview_matches_battle(self):
        game.mage.max_hp = 200
        game.spell_upgrades["Spark"] = {"low": 50, "high": 50}
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.defeated_battle) as battle:
            self.assertEqual(game.boss_battle(), "defeat")
        boss = battle.call_args.args[0]
        self.assertEqual((boss["hp"], boss["atk"]), (324, 40))
        self.assertIn("HP: 324 | Attack: 40", " ".join(self.output.getvalue().split()))
        self.assertIn("Boss HP and attack may scale up", " ".join(self.output.getvalue().split()))

    def test_overpowered_final_boss_rewards_preparation(self):
        for prepared in (False, True):
            with self.subTest(prepared=prepared):
                game.reset_game()
                game.mage.level = 40
                game.mage.exp_to_next_level = 400
                game.mage.max_hp = game.mage.hp = 127
                game.mage.max_mana = game.mage.mana = 88
                game.mage.spells = ["Spark", "Fireball"]
                game.spell_upgrades["Fireball"] = {"low": 651, "high": 651}
                game.player["inventory"]["potions"] = 5 if prepared else 0
                game.bosses_defeated = 14
                boss = game.next_boss_details()

                def choose(prompt):
                    if prompt == "What will you do":
                        return "3" if game.mage.hp <= 60 and game.player["inventory"]["potions"] else "1"
                    if prompt == "Choose a spell number":
                        return "2"
                    if prompt == "Pick an item number":
                        return "1"
                    self.fail(f"Unexpected prompt: {prompt}")

                with patch.object(game, "ask", side_effect=choose), \
                     patch.object(game.random, "random", return_value=0.5), \
                     patch.object(game.random, "randint", side_effect=lambda low, high: high):
                    self.assertEqual(game.battle(boss, can_flee=False),
                                     "victory" if prepared else "defeat")

    def test_combat_turns_advance_only_after_a_used_turn(self):
        with patch.object(game, "ask", side_effect=["invalid", "2", "4"]), \
             patch.object(game.random, "randint", return_value=1):
            self.assertEqual(game.battle({"name": "Target", "hp": 50, "atk": 1, "reward": 1}), "fled")
        output = self.output.getvalue()
        self.assertEqual(output.count("--- Turn 1 ---"), 2)
        self.assertEqual(output.count("--- Turn 2 ---"), 1)

    def test_combat_bars_use_distinct_colors_in_a_supported_terminal(self):
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True), \
             patch.object(game, "ask", return_value="4"):
            game.battle({"name": "Shadow Lord", "hp": 40, "atk": 7, "reward": 1})
        output = self.output.getvalue()
        self.assertIn(f"Player HP: [\033[31m{game.make_bar(10, 10)}\033[0m] 10/10", output)
        self.assertIn(f"Player Mana: [\033[34m{game.make_bar(10, 10)}\033[0m] 10/10", output)
        self.assertIn(f"Shadow Lord HP: [\033[31m{game.make_bar(40, 40)}\033[0m] 40/40", output)

    def test_resource_animation_uses_color_but_plain_output_does_not(self):
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True), \
             patch.object(game.time, "sleep"):
            STANDARD_RESOURCE("Mana", 4, 3, 10)
        self.assertIn("\033[34m", self.output.getvalue())
        self.output.seek(0)
        self.output.truncate()
        with patch.dict(os.environ, {"TERM": "xterm", "NO_COLOR": "1"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True):
            game.show_status()
        self.assertNotIn("\033[", self.output.getvalue())
        self.output.seek(0)
        self.output.truncate()
        with patch.dict(os.environ, {"TERM": "dumb"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True):
            game.show_status()
        self.assertNotIn("\033[", self.output.getvalue())

    def test_combat_choice_announces_player_action_and_ignores_invalid_choices(self):
        game.mage.max_hp = game.mage.hp = 100
        game.mage.spells = ["Spark"]
        with patch.object(game, "ask", side_effect=["invalid", "1", "2", "2", "3", "4"]), \
             patch.object(game.random, "randint", return_value=1):
            game.battle({"name": "Target", "hp": 50, "atk": 1, "reward": 1})
        output = self.output.getvalue()
        for action in ("cast a spell", "attack", "use an item", "run"):
            self.assertIn(f"Apprentice chose to {action}.", output)
        self.assertIn("Invalid action.", output)
        self.assertEqual(output.count("Apprentice chose to"), 4)
        self.assertNotIn("\033[", output)

    def test_interactive_choice_replaces_prompt_and_fallback_names_apprentice(self):
        game.player["name"] = ""
        with patch.dict(os.environ, {"TERM": "xterm"}, clear=True), \
             patch.object(self.output, "isatty", return_value=True), \
             patch.object(sys.stdin, "isatty", return_value=True), \
             patch("builtins.input", return_value="4"):
            game.battle({"name": "Target", "hp": 50, "atk": 1, "reward": 1})
        self.assertIn("\033[2A\r\033[2K\033[1B\r\033[2K\033[1A\r"
                      "The apprentice chose to run.", self.output.getvalue())

    def test_compact_shop_spaces_choices_and_preserves_purchases_and_upgrades(self):
        game.player["gems"] = 30
        with patch.object(game, "ask", side_effect=["1", "6", "1", "7"]), \
             patch.object(game.random, "choice", side_effect=lambda lines: lines[0]):
            game.shop()
        output = self.output.getvalue()
        self.assertIn("🏪 Academy Shop — Gems: 30\n--------------------", output)
        self.assertIn("1. Potion — 10 gems\n\n2. Scroll of Flames — 8 gems", output)
        self.assertIn("5. Mana Regeneration Potion — 15 gems", output)
        self.assertIn("6. Upgrade a spell (from 12 gems)\n\n7. Leave shop", output)
        self.assertIn("1. Spark — 12 gems\n   Damage: 2-4 | Mana: 2", output)
        self.assertEqual(game.player["inventory"]["potions"], 1)
        self.assertEqual(game.player["gems"], 8)
        self.assertEqual(game.spell_upgrades["Spark"], {"low": 1, "high": 1})

    def test_spell_upgrade_prices_increase_and_check_selected_spell(self):
        game.player["gems"] = 39
        with patch.object(game, "ask", side_effect=["6", "1", "6", "1", "6", "1", "7"]):
            game.shop()
        self.assertEqual(game.spell_upgrades["Spark"], {"low": 2, "high": 2})
        self.assertEqual(game.player["gems"], 12)
        output = " ".join(self.output.getvalue().split())
        self.assertIn("Spark — 12 gems", output)
        self.assertIn("Spark — 15 gems", output)
        self.assertIn("Spark — 18 gems", output)
        self.assertIn("Not enough gems!", output)

    def test_shop_sells_mana_regeneration_potion(self):
        game.player["gems"] = 20
        with patch.object(game, "ask", side_effect=["5", "7"]):
            game.shop()
        self.assertEqual(game.player["inventory"]["mana_potions"], 1)
        self.assertEqual(game.player["gems"], 5)
        self.assertIn(
            "Mana Regeneration Potion — 15 gems +2 bonus mana per turn for 3 turns",
            " ".join(self.output.getvalue().split()),
        )

    def test_shop_and_classroom_separate_lazerus_comments(self):
        print("Previous menu")
        with patch.object(game, "ask", return_value="7"), \
             patch.object(game.random, "choice", side_effect=lambda lines: lines[0]):
            game.shop()
        output = self.output.getvalue()
        self.assertIn("Previous menu\n\n🧙 Lazerus:", output)
        self.assertIn("join me in the vat.\"\n\n🏪 Academy Shop", output)

        self.output.seek(0)
        self.output.truncate()
        print("Previous menu")
        with patch.object(game, "ask", return_value="9"), \
             patch.object(game.random, "choice", side_effect=lambda lines: lines[0]):
            game.lessons()
        output = self.output.getvalue()
        self.assertIn("Previous menu\n\n🧙 Lazerus:", output)
        self.assertIn("teacher—I should know.\"\n\n🧙 Lazerus:", output)
        self.assertIn("learn something useful.\"\n\n📘 Spell Classroom", output)

    def test_compact_classroom_separates_spells_and_shows_costs_and_effects(self):
        with patch.object(game, "ask", return_value="9"):
            game.lessons()
        output = self.output.getvalue()
        self.assertIn("Spell Classroom — Gems: 0", output)
        self.assertIn("Spell Classroom — Gems: 0\n--------------------", output)
        self.assertIn("Attack spells\n\n1. Fireball", output)
        self.assertIn("Defense spells\n\n6. Reflect", output)
        self.assertIn("Healing spells\n\n8. Minor Mend", output)
        self.assertIn("1. Fireball — 8 gems\n   Damage: 4-7 | Mana: 4", output)
        self.assertIn("2. Ice Shard — 8 gems\n   Damage: 3-6 | Mana: 3", output)
        self.assertIn("3. Searing Rune — 6 gems\n   Damage: 3-5 | Mana: 3", output)
        self.assertIn("apply 2 turns of 1-point burn", " ".join(output.split()))
        self.assertIn("6. Reflect — free\n   Mana: 5\n   Reflect the next enemy attack", output)
        self.assertIn("Replaces Spark", output)
        self.assertNotIn("bonus kept", output)
        self.assertNotIn("+0", output)
        self.assertIn("\n9. Leave classroom\n", output)

    def test_compact_classroom_retains_inherited_bonuses_and_spellbook_option(self):
        game.mage.spells = ["Spark", "Fireball"]
        game.spell_upgrades["Fireball"] = {"low": 2, "high": 2}
        game.spell_training["Fireball"] = 1
        game.spellbook_state = "held"
        with patch.object(game, "ask", side_effect=["11"]):
            game.lessons()
        output = self.output.getvalue()
        self.assertIn("1. Inferno — 14 gems\n   Damage: 10-14 | Mana: 5", output)
        self.assertIn("Level 2", output)
        self.assertIn("Replaces Fireball", output)
        self.assertIn("Shop bonus kept: +2 damage", output)
        self.assertIn("Training kept: +1 damage", output)
        self.assertIn("\nTraining\n", output)
        self.assertIn("Use spellbook: train Fireball — free", output)
        self.assertIn("consumes book", output)

    def test_battle_resource_bars_identify_owners_and_values(self):
        game.mage.hp = 7
        game.mage.mana = 4
        with patch.object(game, "ask", return_value="4"):
            self.assertEqual(
                game.battle({"name": "Shadow Lord", "hp": 40, "atk": 7, "reward": 1}),
                "fled",
            )
        output = self.output.getvalue()
        self.assertIn(f"Player HP: [{game.make_bar(7, game.mage.max_hp)}] 7/{game.mage.max_hp}", output)
        self.assertIn(f"Player Mana: [{game.make_bar(4, game.mage.max_mana)}] 4/{game.mage.max_mana}", output)
        self.assertIn("Shadow Lord HP: [", output)
        self.assertIn("] 40/40", output)

    def test_searing_rune_burn_stays_at_one_damage(self):
        game.mage.max_hp = game.mage.hp = 100
        game.mage.spells = ["Searing Rune"]
        with patch.object(game, "ask", side_effect=["1", "1", "2", "4"]), \
             patch.object(game.random, "randint", side_effect=lambda low, high: low):
            self.assertEqual(game.battle({"name": "Target", "hp": 50, "atk": 1, "reward": 1}), "fled")
        self.assertEqual(self.output.getvalue().count("Burning deals 1 damage"), 2)
        self.assertNotIn("Burning deals 2 damage", self.output.getvalue())

    def test_chill_survives_invalid_or_cancelled_actions(self):
        game.mage.max_hp = game.mage.hp = 100
        with patch.object(game, "ask", side_effect=["2", "invalid", "1", "2", "2", "4"]), \
             patch.object(game.random, "random", side_effect=[0.5, 0, 0.5, 0]), \
             patch.object(game.random, "randint", side_effect=lambda low, high: high):
            game.battle({"name": "Target", "hp": 100, "atk": 4, "reward": 1, "special": "freeze"})
        output = self.output.getvalue()
        self.assertIn("You strike for 2 damage!", output)
        self.assertIn("You strike for 1 damage!", output)

    def test_chilled_spell_and_scroll_report_actual_damage(self):
        game.player["inventory"]["scrolls"] = ["Scroll of Flames"]
        with patch.object(game.random, "randint", side_effect=lambda low, high: high):
            self.assertEqual(game.cast_spell("Spark", chilled=True)[1], 2)
            with patch.object(game, "ask", side_effect=["4", "1"]):
                self.assertEqual(game.use_item(chilled=True)[1], 5)
        self.assertIn("It deals 2 damage", self.output.getvalue())
        self.assertIn("It deals 5 damage", " ".join(self.output.getvalue().split()))

    def test_spell_upgrades_transfer_to_replacement(self):
        game.player["gems"] = 100
        game.spell_upgrades["Spark"] = {"low": 3, "high": 3}
        with patch.object(game, "ask", side_effect=["5", "8"]):
            game.lessons()
        self.assertIn("Advanced Spark", game.mage.spells)
        self.assertEqual(game.spell_upgrades["Advanced Spark"], {"low": 3, "high": 3})
        self.assertEqual(game.spell_upgrades["Spark"], {"low": 0, "high": 0})
        self.assertEqual(game.spell_upgrade_cost("Advanced Spark"), 21)

        game.mage.spells = ["Spark", "Fireball"]
        game.spell_upgrades["Fireball"] = {"low": 2, "high": 2}
        with patch.object(game, "ask", side_effect=["1", "10"]):
            game.lessons()
        self.assertIn("Inferno", game.mage.spells)
        self.assertEqual(game.spell_upgrades["Inferno"], {"low": 2, "high": 2})
        self.assertEqual(game.spell_upgrades["Fireball"], {"low": 0, "high": 0})

    def test_special_spell_descriptions_include_upgrades(self):
        for spell, expected in (("Searing Rune", "6-8"), ("Mana Leech", "5-7")):
            game.spell_upgrades[spell] = {"low": 3, "high": 3}
            self.assertIn(expected, game.describe_spell(spell))

    def test_training_keeps_current_spell_and_replacements_keep_training(self):
        game.mage.spells = ["Spark", "Fireball"]
        game.player["gems"] = 100
        with patch.object(game, "ask", side_effect=["9", "1", "10"]), \
             patch.object(game, "slow_print", print):
            game.lessons()
        self.assertIn("Train Fireball (8 gems) — Add +1 damage to Fireball", self.output.getvalue())
        self.assertIn("Replaces Fireball", self.output.getvalue())
        self.assertIn("Add +1 damage to Inferno", self.output.getvalue())
        self.assertEqual(game.mage.spells, ["Spark", "Inferno"])
        self.assertEqual(game.spell_damage_range("Inferno"), (8, 12))

    def test_ice_replacement_keeps_training_and_shop_upgrades(self):
        game.mage.spells = ["Spark", "Ice Shard"]
        game.spell_training["Ice Shard"] = 1
        game.spell_upgrades["Ice Shard"] = {"low": 2, "high": 2}
        game.player["gems"] = 14
        with patch.object(game, "ask", side_effect=["2", "10"]), \
             patch.object(game, "slow_print", print):
            game.lessons()
        self.assertIn("Learn Glacial Spike", self.output.getvalue())
        self.assertIn("Replaces Ice Shard", self.output.getvalue())
        self.assertIn("Add +1 damage to Glacial Spike", self.output.getvalue())
        self.assertEqual(game.mage.spells, ["Spark", "Glacial Spike"])
        self.assertEqual(game.spell_damage_range("Glacial Spike"), (9, 13))

    def test_distinct_replacement_effects_work_in_battle(self):
        for spell, expected, count in (("Inferno", "Burning deals 3 damage", 3),
                                       ("Glacial Spike", "weakened attack deals 2 damage", 2)):
            with self.subTest(spell=spell):
                game.reset_game()
                game.mage.max_hp = game.mage.hp = 100
                game.mage.spells = [spell]
                self.output.seek(0)
                self.output.truncate()
                with patch.object(game, "ask", side_effect=["1", "1", "2", "2", "4"]), \
                     patch.object(game.random, "randint", side_effect=lambda low, high: low):
                    self.assertEqual(game.battle({"name": "Target", "hp": 100, "atk": 4, "reward": 1}), "fled")
                self.assertEqual(" ".join(self.output.getvalue().split()).count(expected), count)

    def test_rare_scrolls_drop_once_each_only_from_hallway_victories(self):
        game.spellbook_state = "used"
        enemy = {"name": "Target", "reward": 1}
        with patch.object(game.random, "random", return_value=0.001), \
             patch.object(game.random, "choice", side_effect=lambda items: items[0]):
            game.award_victory(enemy, spellbook_drop=True)
        self.assertEqual(game.rare_scrolls_found, [])
        with patch.object(game.random, "random", return_value=0.0009), \
             patch.object(game.random, "choice", side_effect=lambda items: items[0]):
            game.award_victory(enemy)
            self.assertEqual(game.rare_scrolls_found, [])
            game.award_victory(enemy, spellbook_drop=True)
            game.award_victory(enemy, spellbook_drop=True)
            game.award_victory(enemy, spellbook_drop=True)
        self.assertEqual(game.rare_scrolls_found, list(game.RARE_SCROLLS))
        self.assertEqual(game.player["inventory"]["scrolls"], list(game.RARE_SCROLLS))
        with patch.object(game, "ask", side_effect=["4", "1"]), \
             patch.object(game.random, "randint", return_value=16):
            self.assertEqual(game.use_item(chilled=True), ("damage", 8, ("burn", 2, 1)))
        self.assertEqual(game.player["inventory"]["scrolls"], ["Scroll of Blizzard"])
        self.assertEqual(game.rare_scrolls_found, list(game.RARE_SCROLLS))
        self.assertIn("12-16 damage; burn for 1 damage", " ".join(self.output.getvalue().split()))
        self.assertIn("single use", " ".join(self.output.getvalue().split()))

    def test_rare_scroll_effects_apply_in_combat(self):
        for scroll, expected in (("Scroll of Meteor", "Burning deals 1 damage"),
                                 ("Scroll of Blizzard", "weakened attack deals 2 damage")):
            with self.subTest(scroll=scroll):
                game.reset_game()
                game.mage.max_hp = game.mage.hp = 100
                game.player["inventory"]["scrolls"] = [scroll]
                self.output.seek(0)
                self.output.truncate()
                with patch.object(game, "ask", side_effect=["3", "4", "1", "4"]), \
                     patch.object(game.random, "randint", side_effect=lambda low, high: low):
                    self.assertEqual(game.battle({"name": "Target", "hp": 100, "atk": 4, "reward": 1}), "fled")
                self.assertIn(expected, " ".join(self.output.getvalue().split()))
                self.assertEqual(game.player["inventory"]["scrolls"], [])

    def test_endless_prompt_retries_invalid_answer(self):
        with patch.object(game, "ask", side_effect=["maybe", "yes"]):
            self.assertTrue(game.offer_endless_mode())
        self.assertTrue(game.endless_mode)
        self.assertIn("Please answer yes or no", self.output.getvalue())

    def test_classroom_previews_carried_bonuses_and_cost(self):
        game.mage.spells = ["Spark", "Fireball"]
        game.spell_upgrades["Fireball"] = {"low": 2, "high": 2}
        game.spell_training["Fireball"] = 1
        game.player["gems"] = 14
        with patch.object(game, "ask", side_effect=["1", "10"]), \
             patch.object(game, "slow_print", print):
            game.lessons()
        output = self.output.getvalue()
        self.assertIn("Inferno (14 gems) — Deal 10-14 damage (Level 2) — burn for 3 damage per turn for 3 turns — costs 5 mana", output)
        self.assertIn("Replaces Fireball — Shop bonus kept: +2 damage — Training kept: +1 damage", output)
        self.assertIn("Deal 10-14 damage", game.describe_spell("Inferno"))
        with patch.object(game.random, "randint", side_effect=lambda low, high: low):
            self.assertEqual(game.cast_spell("Inferno")[1], 10)

    def test_replacement_bonus_displays_only_nonzero_values(self):
        game.spell_upgrades["Fireball"] = {"low": 0, "high": 3}
        game.spell_training["Fireball"] = 0
        details = game.compact_spell_details("Inferno", inherited_from="Fireball")
        self.assertIn("Damage: 7-14 | Mana: 5", details)
        self.assertIn("Shop bonus kept: +3 max damage", details)
        self.assertFalse(any("+0" in detail for detail in details))
        self.assertFalse(any("Training kept" in detail for detail in details))
        game.spell_upgrades["Fireball"] = {"low": 0, "high": 0}
        game.spell_training["Fireball"] = 2
        details = game.compact_spell_details("Inferno", inherited_from="Fireball")
        self.assertIn("Training kept: +2 damage", details)
        self.assertFalse(any("Shop bonus kept" in detail for detail in details))

    def test_spellbook_drops_only_on_hallway_victory_at_one_percent(self):
        game.rare_scrolls_found[:] = game.RARE_SCROLLS
        game.mage.spells = ["Spark"]
        for roll, expected in ((0.01, "unfound"), (0.0099, "held")):
            with patch.object(game, "ask", side_effect=["1", "1", "1", "1"]), \
                 patch.object(game.random, "randint", return_value=4), \
                 patch.object(game.random, "random", side_effect=[0, roll]), \
                 patch.object(game.random, "choice", side_effect=lambda items: items[0]):
                self.assertEqual(game.random_encounter(), "victory")
            self.assertEqual(game.spellbook_state, expected)
        with patch.object(game.random, "random") as roll:
            game.award_victory(game.MONSTERS[0], spellbook_drop=True)
            roll.assert_not_called()
        self.assertEqual(game.spellbook_state, "held")
        with patch.object(game, "ask", side_effect=["1", "1"]), \
             patch.object(game.random, "randint", return_value=4), \
             patch.object(game.random, "random", return_value=0) as roll:
            self.assertEqual(game.battle({"name": "Boss", "hp": 1, "atk": 1, "reward": 1}, can_flee=False), "victory")
            roll.assert_not_called()
        game.spellbook_state = "unfound"
        with patch.object(game, "ask", return_value="4"), \
             patch.object(game.random, "random") as roll:
            self.assertEqual(game.battle(game.MONSTERS[0], spellbook_drop=True), "fled")
            roll.assert_not_called()
        self.assertEqual(game.spellbook_state, "unfound")

    def test_spellbook_requires_family_and_can_train_either_once(self):
        game.rare_scrolls_found[:] = game.RARE_SCROLLS
        game.spellbook_state = "held"
        with patch.object(game, "ask", return_value="9"), patch.object(game, "slow_print", print):
            game.lessons()
        self.assertIn("after you learn Fireball or Ice Shard", self.output.getvalue())
        self.assertEqual(game.spellbook_state, "held")
        game.mage.spells = ["Spark", "Fireball", "Ice Shard"]
        game.spell_training["Ice Shard"] = 2
        game.player["gems"] = 0
        def choose(prompt):
            lines = self.output.getvalue().splitlines()
            options = [line for line in lines if re.match(r"\d+\. Use spellbook: train Ice Shard", line)]
            if options and game.spellbook_state == "held":
                return options[-1].split(".")[0]
            return [line for line in lines if re.match(r"\d+\. Leave classroom", line)][-1].split(".")[0]
        with patch.object(game, "ask", side_effect=choose), patch.object(game, "slow_print", print):
            game.lessons()
        self.assertEqual(game.spellbook_state, "used")
        self.assertEqual(game.spell_training["Ice Shard"], 3)
        self.assertEqual(game.spell_training["Fireball"], 0)
        self.assertEqual(game.player["gems"], 0)
        with patch.object(game.random, "random") as roll:
            game.award_victory(game.MONSTERS[0], spellbook_drop=True)
            roll.assert_not_called()
        self.assertEqual(game.spellbook_state, "used")
        self.assertIn("Train Ice Shard (20 gems)", self.output.getvalue())


class ManaPotionTests(BaseGameTest):
    def test_mana_regeneration_potion_restores_bonus_for_three_turns(self):
        game.player["inventory"]["mana_potions"] = 1
        game.mage.mana = 0
        with patch.object(game, "ask", side_effect=["3", "2", "2", "2", "4"]), \
             patch.object(game.random, "randint", return_value=1), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(
                game.battle({"name": "Target", "hp": 50, "atk": 1, "reward": 1}),
                "fled",
            )
        self.assertEqual(game.player["inventory"]["mana_potions"], 0)
        self.assertEqual(game.mage.mana, 9)
        self.assertEqual(game.mage.mana_regen_turns, 0)
        output = " ".join(self.output.getvalue().split())
        self.assertEqual(output.count("Mana regeneration restores"), 3)
        self.assertIn("The mana regeneration fades.", output)

    def test_minor_mana_potion_regenerates_for_two_turns(self):
        game.player["inventory"]["minor_mana_potions"] = 1
        game.mage.mana = 2
        with patch.object(game, "ask", return_value="3"):
            self.assertEqual(game.use_item(), "used")
        self.assertEqual(game.mage.mana_regen_bonus, 1)
        self.assertEqual(game.mage.mana_regen_turns, 2)
        game.mage.recover_mana()
        self.assertEqual(game.mage.mana, 4)
        self.assertEqual(game.mage.mana_regen_turns, 1)
        game.mage.recover_mana()
        self.assertEqual(game.mage.mana, 6)
        self.assertEqual(game.mage.mana_regen_bonus, 0)
        self.assertEqual(game.mage.mana_regen_turns, 0)

    def test_active_mana_regeneration_does_not_stack_or_consume_another_potion(self):
        game.player["inventory"]["minor_mana_potions"] = 1
        game.mage.mana = 2
        game.mage.mana_regen_bonus = 2
        game.mage.mana_regen_turns = 2
        with patch.object(game, "ask", return_value="3"):
            self.assertIsNone(game.use_item())
        self.assertEqual(game.player["inventory"]["minor_mana_potions"], 1)
        self.assertEqual(game.mage.mana_regen_bonus, 2)
        self.assertEqual(game.mage.mana_regen_turns, 2)

    def test_rogue_arcanist_drops_minor_mana_potion_only_in_hallway(self):
        arcanist = {"name": "Rogue Arcanist", "reward": 1}
        game.spellbook_state = "used"
        game.rare_scrolls_found[:] = game.RARE_SCROLLS
        with patch.object(game.random, "random", side_effect=[0.2499, 0.25]) as roll:
            game.award_victory(arcanist, spellbook_drop=True)
            game.award_victory(arcanist, spellbook_drop=True)
            game.award_victory(arcanist, spellbook_drop=False)
            game.award_victory({"name": "Dust Sprite", "reward": 1}, spellbook_drop=True)
        self.assertEqual(game.player["inventory"]["minor_mana_potions"], 1)
        self.assertEqual(roll.call_count, 2)


class HallwayScalingTests(BaseGameTest):
    def test_encounter_uses_apprentice_level_without_changing_monster_template(self):
        arcanist = next(monster for monster in game.MONSTERS if monster["name"] == "Rogue Arcanist")
        original = arcanist.copy()
        game.mage.level = 10
        with patch.object(game.random, "random", return_value=0), \
             patch.object(game.random, "choice", return_value=arcanist), \
             patch.object(game, "battle", return_value="victory") as battle:
            self.assertEqual(game.random_encounter(), "victory")
        monster = battle.call_args.args[0]
        self.assertEqual(monster["name"], "Rogue Arcanist")
        self.assertEqual(monster["level"], 10)
        self.assertGreater(monster["hp"], original["hp"])
        self.assertGreater(monster["atk"], original["atk"])
        self.assertGreater(monster["reward"], original["reward"])
        self.assertEqual(battle.call_args.kwargs, {"spellbook_drop": True})
        self.assertEqual(arcanist, original)

    def test_ranked_encounters_unlock_and_roll_at_one_in_four(self):
        template = game.MONSTERS[0]
        for level, roll, rank in ((4, None, None), (5, 0.2499, "Veteran"),
                                  (9, 0.25, None), (10, 0, "Elite"),
                                  (20, 0, "Champion")):
            with self.subTest(level=level, roll=roll):
                game.mage.level = level
                rolls = [0] if roll is None else [0, roll]
                with patch.object(game.random, "random", side_effect=rolls) as random_roll, \
                     patch.object(game.random, "choice", return_value=template), \
                     patch.object(game, "battle", return_value="victory") as battle:
                    self.assertEqual(game.random_encounter(), "victory")
                monster = battle.call_args.args[0]
                regular = game.scale_hallway_monster(template, level)
                self.assertEqual(random_roll.call_count, len(rolls))
                self.assertEqual(monster["name"], template["name"])
                self.assertEqual(monster.get("display_name"), f"{rank} {template['name']}" if rank else None)
                if rank:
                    self.assertGreater(monster["hp"], regular["hp"])
                    self.assertGreater(monster["atk"], regular["atk"])
                    self.assertGreater(monster["reward"], regular["reward"])
                else:
                    self.assertEqual(monster, regular)

    def test_hallway_monsters_can_be_defeated_with_starting_spell_at_full_health(self):
        for level in (1, 5, 10, 20, 50, 100):
            for template in game.MONSTERS:
                with self.subTest(level=level, monster=template["name"]):
                    game.reset_game()
                    game.mage.level = level
                    game.mage.exp_to_next_level = level * 10
                    game.mage.max_hp = game.mage.hp = 10 + 3 * (level - 1)
                    game.mage.max_mana = game.mage.mana = 10 + 2 * (level - 1)
                    monster = game.scale_hallway_monster(template, level, ranked=True)
                    with patch.object(game, "ask", return_value="1"), \
                         patch.object(game.random, "randint", side_effect=lambda low, high: low), \
                         patch.object(game.random, "random", return_value=0.9):
                        self.assertEqual(game.battle(monster), "victory")

    def test_scaled_encounters_remain_dangerous_when_player_has_not_rested(self):
        game.mage.hp = 1
        monster = game.scale_hallway_monster(game.MONSTERS[0], game.mage.level)
        with patch.object(game, "ask", return_value="1"), \
             patch.object(game.random, "randint", side_effect=lambda low, high: low):
            self.assertEqual(game.battle(monster), "defeat")

    def test_ranked_arcanist_can_drop_minor_potion(self):
        arcanist = next(monster for monster in game.MONSTERS if monster["name"] == "Rogue Arcanist")
        monster = game.scale_hallway_monster(arcanist, 5, ranked=True)
        game.spellbook_state = "used"
        game.rare_scrolls_found[:] = game.RARE_SCROLLS
        with patch.object(game.random, "random", return_value=0):
            game.award_victory(monster, spellbook_drop=True)
        self.assertEqual(game.player["inventory"]["minor_mana_potions"], 1)
        self.assertIn("Veteran Rogue Arcanist", " ".join(self.output.getvalue().split()))


class SaveTests(BaseGameTest):
    def setUp(self):
        super().setUp()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.save_path = os.path.join(self.directory.name, "save.json")
        self.path_patch = patch.object(game, "SAVE_FILE", self.save_path)
        self.path_patch.start()
        self.addCleanup(self.path_patch.stop)
        self.autosave_path = os.path.join(self.directory.name, "autosave.json")
        self.auto_patch = patch.object(game, "AUTOSAVE_FILE", self.autosave_path)
        self.auto_patch.start()
        self.addCleanup(self.auto_patch.stop)
        self.tournament_path = os.path.join(self.directory.name, "tournament.json")
        self.tournament_patch = patch.object(game, "TOURNAMENT_SAVE_FILE", self.tournament_path)
        self.tournament_patch.start()
        self.addCleanup(self.tournament_patch.stop)

    @staticmethod
    def winning_battle(enemy, **kwargs):
        kwargs["recap"].update(result="victory", damage=enemy["hp"],
                               reward=enemy["reward"], achievements_before=set())
        return "victory"

    def test_boss_autosave_preserves_manual_save_and_loads_rewards(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as file:
            manual = file.read()
        game.bosses_defeated = 2
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.winning_battle):
            self.assertEqual(game.boss_battle(), "victory")
        with open(self.save_path, encoding="utf-8") as file:
            self.assertEqual(file.read(), manual)
        with open(self.autosave_path, encoding="utf-8") as file:
            data = json.load(file)
        self.assertEqual(data["bosses_defeated"], 3)
        self.assertTrue(data["achievements"]["first_boss"])
        self.assertEqual(data["player"]["inventory"]["potions"], 1)
        self.assertIn("First Boss Defeated", " ".join(self.output.getvalue().split()))
        game.reset_game()
        with patch.object(game, "ask", side_effect=["2", "yes"]):
            game.load_game()
        self.assertEqual(game.bosses_defeated, 3)
        self.assertTrue(game.achievements["first_boss"])

    def test_real_boss_victory_recaps_and_saves_progress(self):
        boss = {"number": 1, "name": "Target", "hp": 1, "atk": 1,
                "reward": 4, "special": "heavy"}
        with patch.object(game, "next_boss_details", return_value=boss), \
             patch.object(game, "ask", side_effect=["yes", "2"]), \
             patch.object(game.random, "randint", return_value=2), \
             patch.object(game.random, "random", return_value=0.5):
            self.assertEqual(game.boss_battle(), "victory")
        with open(self.autosave_path, encoding="utf-8") as file:
            data = json.load(file)
        self.assertEqual(data["player"]["gems"], 4)
        self.assertEqual(data["bosses_defeated"], 1)
        self.assertTrue(data["achievements"]["first_boss"])
        self.assertIn("Achievements earned: First Boss Defeated",
                      " ".join(self.output.getvalue().split()))

    def test_final_boss_autosave_can_resume_and_offer_endless(self):
        game.bosses_defeated = 14
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.winning_battle):
            self.assertEqual(game.boss_battle(), "campaign_victory")
        with open(self.autosave_path, encoding="utf-8") as file:
            data = json.load(file)
        game.validate_save(data)
        self.assertTrue(data["achievements"]["campaign_complete"])
        game.reset_game()
        with patch.object(game, "ask", side_effect=["9", "yes", "yes", "7"]):
            game.main_hall()
        self.assertTrue(game.endless_mode)
        self.assertEqual(game.bosses_defeated, 15)

    def test_autosave_failure_is_reported_without_touching_manual_save(self):
        game.save_game()
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=self.winning_battle), \
             patch.object(game.os, "replace", side_effect=OSError("disk full")):
            game.boss_battle()
        self.assertIn("disk full", self.output.getvalue())
        with open(self.save_path, encoding="utf-8") as file:
            self.assertEqual(json.load(file)["bosses_defeated"], 0)

    def test_old_saves_default_missing_achievements_and_new_saves_keep_them(self):
        game.achievements["first_critical"] = True
        game.save_game()
        game.reset_game()
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertTrue(game.achievements["first_critical"])
        with open(self.save_path, encoding="utf-8") as file:
            data = json.load(file)
        del data["achievements"]
        with open(self.save_path, "w", encoding="utf-8") as file:
            json.dump(data, file)
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertFalse(any(game.achievements.values()))

    def test_round_trip_restores_campaign_and_endless_progress(self):
        for endless, bosses in ((False, 4), (True, 16)):
            game.reset_game()
            game.player.update(name="Luna", gems=42, inventory={
                "potions": 2,
                "mana_potions": 1,
                "minor_mana_potions": 2,
                "scrolls": ["Scroll of Frost"],
            })
            game.mage.level, game.mage.exp, game.mage.exp_to_next_level = 3, 5, 30
            game.mage.max_hp, game.mage.hp = 30, 17
            game.mage.max_mana, game.mage.mana = 20, 9
            game.mage.spells = ["Spark", "Fireball"]
            game.spell_upgrades["Fireball"] = {"low": 2, "high": 2}
            game.spell_training["Fireball"] = 3
            game.bosses_defeated, game.endless_mode = bosses, endless
            with patch.object(game, "ask", return_value="yes"):
                game.save_game()
                game.reset_game()
                game.player["name"] = "Other"
                game.load_game()
            self.assertEqual(game.player, {
                "name": "Luna",
                "gems": 42,
                "inventory": {
                    "potions": 2,
                    "mana_potions": 1,
                    "minor_mana_potions": 2,
                    "scrolls": ["Scroll of Frost"],
                },
            })
            self.assertEqual((game.mage.level, game.mage.exp, game.mage.exp_to_next_level), (3, 5, 30))
            self.assertEqual((game.mage.hp, game.mage.max_hp, game.mage.mana, game.mage.max_mana), (17, 30, 9, 20))
            self.assertEqual(game.mage.spells, ["Spark", "Fireball"])
            self.assertEqual(game.spell_upgrades["Fireball"], {"low": 2, "high": 2})
            self.assertEqual(game.spell_training["Fireball"], 3)
            self.assertEqual((game.bosses_defeated, game.endless_mode), (bosses, endless))

    def test_old_saves_default_missing_mana_potions(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        del data["player"]["inventory"]["mana_potions"]
        del data["player"]["inventory"]["minor_mana_potions"]
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.player["inventory"]["mana_potions"], 0)
        self.assertEqual(game.player["inventory"]["minor_mana_potions"], 0)

    def test_tournament_unlock_and_opponent_mix(self):
        with patch.object(game, "battle") as battle, patch.object(game, "ask") as ask:
            game.tournament()
        battle.assert_not_called()
        ask.assert_not_called()
        with patch.object(game.random, "choice", side_effect=lambda choices: choices[0]):
            medium, first = game.tournament_opponent(1)
            difficult, third = game.tournament_opponent(3)
            _, later = game.tournament_opponent(11)
        self.assertEqual((medium, difficult), ("medium", "difficult"))
        self.assertGreater(third["hp"], first["hp"])
        self.assertGreater(third["atk"], first["atk"])
        self.assertGreater(later["hp"], first["hp"])
        self.assertGreater(later["atk"], first["atk"])
        third["atk"] += 2
        self.assertEqual(game.TOURNAMENT_MONSTERS["difficult"][0]["atk"], 12)

    def test_tournament_opponents_scale_with_legacy_spell_power_and_streak(self):
        game.mage.max_hp = 127
        game.mage.spells = ["Spark", "Fireball"]
        game.spell_upgrades["Fireball"] = {"low": 651, "high": 651}
        with patch.object(game.random, "choice", side_effect=lambda choices: choices[0]):
            _, first = game.tournament_opponent(1)
            _, later = game.tournament_opponent(11)
        self.assertGreaterEqual(first["hp"], 4 * 658)
        self.assertGreaterEqual(first["atk"], 13)
        self.assertGreater(later["hp"], first["hp"])
        self.assertGreater(later["atk"], first["atk"])

    def test_tournament_rewards_best_once_and_autosaves_after_retiring(self):
        game.endless_mode, game.bosses_defeated = True, len(game.BOSS_NAMES)
        game.save_game()
        game.save_game(game.AUTOSAVE_FILE, autosave=True)
        with open(self.save_path, encoding="utf-8") as save:
            manual_before = save.read()
        with open(self.autosave_path, encoding="utf-8") as save:
            boss_before = save.read()
        with patch.object(game, "ask", side_effect=["yes"] + ["yes"] * 9 + ["no"]), \
             patch.object(game, "battle", return_value="victory") as battle:
            game.tournament()
        self.assertEqual(battle.call_count, 10)
        self.assertTrue(all(call.kwargs["can_flee"] is False for call in battle.call_args_list))
        self.assertEqual((game.tournament_best, game.player["gems"]), (10, 100))
        with open(self.tournament_path, encoding="utf-8") as save:
            self.assertEqual(json.load(save)["tournament_best"], 10)
        with open(self.save_path, encoding="utf-8") as save:
            self.assertEqual(save.read(), manual_before)
        with open(self.autosave_path, encoding="utf-8") as save:
            self.assertEqual(save.read(), boss_before)
        with patch.object(game, "ask", side_effect=["yes", "no"]), \
             patch.object(game, "battle", return_value="victory"):
            game.tournament()
        self.assertEqual((game.tournament_best, game.player["gems"]), (10, 100))
        game.reset_game()
        with patch.object(game, "ask", side_effect=["4", "yes"]):
            game.load_game()
        self.assertEqual(game.tournament_best, 10)
        self.assertEqual(game.bosses_defeated, len(game.BOSS_NAMES))

    def test_tournament_all_milestones_and_recovery(self):
        game.endless_mode, game.bosses_defeated = True, len(game.BOSS_NAMES)
        game.mage.max_hp, game.mage.hp = 100, 1
        game.mage.max_mana, game.mage.mana = 50, 0
        def victory(*args, **kwargs):
            return "victory"
        with patch.object(game, "ask", side_effect=["yes"] + ["yes"] * 49 + ["no"]), \
             patch.object(game, "battle", side_effect=victory):
            game.tournament()
        self.assertEqual((game.tournament_best, game.player["gems"]), (50, 850))
        self.assertEqual((game.mage.hp, game.mage.mana), (100, 50))

    def test_tournament_uses_combat_rewards_and_saves_them(self):
        game.endless_mode, game.bosses_defeated = True, len(game.BOSS_NAMES)
        enemy = {"name": "Target", "hp": 1, "atk": 1, "reward": 5}
        with patch.object(game, "ask", side_effect=["yes", "2", "no"]), \
             patch.object(game, "tournament_opponent", return_value=("medium", enemy)), \
             patch.object(game.random, "randint", return_value=1):
            game.tournament()
        with open(self.tournament_path, encoding="utf-8") as save:
            data = json.load(save)
        self.assertEqual((data["tournament_best"], data["player"]["gems"]), (1, 5))
        self.assertEqual(data["mage"]["exp"], 5)

    def test_tournament_defeat_returns_safely_and_saves_existing_best(self):
        game.endless_mode, game.bosses_defeated = True, len(game.BOSS_NAMES)
        game.tournament_best = 12
        def defeat(*args, **kwargs):
            game.mage.hp = -5
            return "defeat"
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game, "battle", side_effect=defeat):
            game.tournament()
        self.assertEqual(game.mage.hp, 1)
        self.assertEqual(game.tournament_best, 12)
        self.assertIn("Train harder and try again", self.output.getvalue())
        with open(self.tournament_path, encoding="utf-8") as save:
            data = json.load(save)
        game.validate_save(data)
        self.assertEqual(data["tournament_best"], 12)

    def test_tournament_migrates_old_saves_and_rejects_invalid_best(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        data["version"] = 2
        del data["tournament_best"]
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        game.tournament_best = 42
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.tournament_best, 0)
        for invalid in (-1, True, None, "10"):
            data["version"], data["tournament_best"] = 3, invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                game.validate_save(data)

    def test_interrupted_tournament_does_not_save_mid_run(self):
        game.endless_mode, game.bosses_defeated = True, len(game.BOSS_NAMES)
        with patch.object(game, "ask", side_effect=["yes", EOFError]), \
             patch.object(game, "battle", return_value="victory"):
            with self.assertRaises(EOFError):
                game.tournament()
        self.assertFalse(os.path.exists(self.tournament_path))

    def test_current_version_save_without_tournament_best_remains_valid(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        del data["tournament_best"]
        game.validate_save(data)
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        game.tournament_best = 10
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.tournament_best, 0)

    def test_invalid_or_missing_save_does_not_change_progress(self):
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
            self.assertIn("Could not load game", self.output.getvalue())
            game.save_game()
            with open(self.save_path, encoding="utf-8") as save:
                data = json.load(save)
            data["mage"]["spells"] = ["Unknown spell"]
            with open(self.save_path, "w", encoding="utf-8") as save:
                json.dump(data, save)
            game.player["name"] = "Keep current progress"
            game.load_game()
            with open(self.save_path, "w", encoding="utf-8") as save:
                save.write("{")
            game.load_game()
        self.assertEqual(game.player["name"], "Keep current progress")
        self.assertIn("Invalid spells", self.output.getvalue())
        self.assertIn("Expecting property name", " ".join(self.output.getvalue().split()))
        self.assertNotIn("Welcome back", self.output.getvalue())

    def test_declined_overwrite_and_load_keep_progress(self):
        game.save_game()
        game.player["name"] = "New progress"
        with patch.object(game, "ask", return_value="no"):
            game.save_game()
            game.load_game()
        self.assertEqual(game.player["name"], "New progress")
        self.assertNotIn("Welcome back", self.output.getvalue())
        with open(self.save_path, encoding="utf-8") as save:
            self.assertEqual(json.load(save)["player"]["name"], "Apprentice")

    def test_failed_save_preserves_previous_slot(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            original = save.read()
        game.player["name"] = "New progress"
        with patch.object(game, "ask", return_value="yes"), \
             patch.object(game.os, "replace", side_effect=OSError("disk error")):
            game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            self.assertEqual(save.read(), original)
        self.assertIn("Could not save game", self.output.getvalue())
        self.assertEqual(os.listdir(self.directory.name), ["save.json"])

    def test_save_and_load_from_game_menus(self):
        script = os.path.abspath(game.__file__)
        def run_game(inputs):
            return subprocess.run(
                [sys.executable, "-B", script], input=inputs, text=True,
                cwd=self.directory.name, capture_output=True, timeout=10, check=True,
            ).stdout

        self.assertIn("Game saved", run_game("2\n\n\n\n\nSaved Apprentice\n\nno\n8\n7\n"))
        output = run_game("2\n\n\n\n\nNew Apprentice\n\nno\n9\nyes\n6\n7\n")
        self.assertIn("Game loaded", output)
        self.assertIn("Name: Saved Apprentice", output)
        self.assertIn("Welcome back, Saved Apprentice!", output)

    def test_load_greets_unnamed_apprentice(self):
        game.player["name"] = ""
        game.save_game()
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertIn("Welcome back, Unnamed Apprentice!", self.output.getvalue())

    def test_load_after_defeat_and_restart(self):
        game.player["gems"] = 20
        game.save_game()
        with patch.object(game, "ask", side_effect=["1", "yes", "9", "yes", "7"]), \
             patch.object(game, "random_encounter", return_value="defeat"):
            game.main_hall()
        self.assertEqual(game.player["gems"], 20)
        self.assertIn("Game loaded", self.output.getvalue())

    def test_spellbook_state_round_trips_and_old_saves_migrate(self):
        for state in ("held", "used"):
            game.spellbook_state = state
            with patch.object(game, "ask", return_value="yes"):
                game.save_game()
                game.reset_game()
                game.load_game()
            self.assertEqual(game.spellbook_state, state)
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        data["version"] = 1
        del data["spellbook_state"]
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.spellbook_state, "unfound")

    def test_legacy_spell_names_and_upgrades_migrate(self):
        game.mage.spells = ["Spark", "Inferno", "Absolute Zero"]
        game.spell_upgrades["Inferno"] = {"low": 2, "high": 3}
        game.spell_upgrades["Absolute Zero"] = {"low": 1, "high": 1}
        game.spell_training["Fireball"] = 2
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        data["version"] = 2
        del data["rare_scrolls_found"]
        reverse = {new: old for old, new in game.LEGACY_SPELL_NAMES.items()}
        data["mage"]["spells"] = [reverse.get(s, s) for s in data["mage"]["spells"]]
        data["spell_upgrades"] = {reverse.get(s, s): value for s, value in data["spell_upgrades"].items()}
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        game.reset_game()
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.mage.spells, ["Spark", "Inferno", "Absolute Zero"])
        self.assertEqual(game.spell_upgrades["Inferno"], {"low": 2, "high": 3})
        self.assertEqual(game.spell_upgrades["Absolute Zero"], {"low": 1, "high": 1})
        self.assertEqual(game.spell_upgrade_cost("Inferno"), 21)
        self.assertEqual(game.spell_training["Fireball"], 2)
        self.assertEqual(game.rare_scrolls_found, [])

    def test_rare_scroll_discoveries_survive_consumption_and_save(self):
        game.rare_scrolls_found[:] = game.RARE_SCROLLS
        game.player["inventory"]["scrolls"] = ["Scroll of Blizzard"]
        game.save_game()
        game.reset_game()
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.rare_scrolls_found, list(game.RARE_SCROLLS))
        self.assertEqual(game.player["inventory"]["scrolls"], ["Scroll of Blizzard"])
        with patch.object(game, "ask", side_effect=["4", "1"]), \
             patch.object(game.random, "randint", return_value=12):
            game.use_item()
        with patch.object(game, "ask", return_value="yes"):
            game.save_game()
            game.reset_game()
            game.load_game()
        self.assertEqual(game.rare_scrolls_found, list(game.RARE_SCROLLS))
        self.assertEqual(game.player["inventory"]["scrolls"], [])

    def test_invalid_rare_scroll_state_is_rejected(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        data["player"]["inventory"]["scrolls"] = ["Scroll of Meteor"]
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        game.player["name"] = "Current"
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.player["name"], "Current")
        self.assertIn("Invalid rare scroll inventory", " ".join(self.output.getvalue().split()))

    def test_invalid_spellbook_save_is_rejected(self):
        game.save_game()
        with open(self.save_path, encoding="utf-8") as save:
            data = json.load(save)
        data["spellbook_state"] = "invalid"
        with open(self.save_path, "w", encoding="utf-8") as save:
            json.dump(data, save)
        game.player["name"] = "Current"
        with patch.object(game, "ask", return_value="yes"):
            game.load_game()
        self.assertEqual(game.player["name"], "Current")
        self.assertIn("Invalid spellbook state", " ".join(self.output.getvalue().split()))


if __name__ == "__main__":
    unittest.main()
