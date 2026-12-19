import asyncio
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import lazerus_the_academy_trials as game
from discord_bot import boss_roles


class BossRoleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        directory = Path(self.directory.name)
        self.role_patch = patch.object(boss_roles, "ROLE_FILE", directory / "roles.json")
        self.role_patch.start()
        self.addCleanup(self.role_patch.stop)
        self.save_path = directory / "save.json"
        game.reset_game()
        game.player["name"] = "Apprentice"

    def save(self, count, endless=False):
        game.bosses_defeated = count
        game.endless_mode = endless
        with patch.object(game, "SAVE_FILE", str(self.save_path)), \
                patch.object(game, "ask", return_value="yes"), \
                contextlib.redirect_stdout(io.StringIO()), patch.object(game.time, "sleep"):
            game.save_game()
        return self.save_path.read_bytes()

    def interaction(self, guild):
        return SimpleNamespace(
            guild=guild,
            client=SimpleNamespace(role_lock=asyncio.Lock()),
            permissions=SimpleNamespace(manage_guild=True),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
            user=SimpleNamespace(roles=[], add_roles=AsyncMock()),
        )

    def test_valid_saves_and_bad_input(self):
        for count, endless, expected in ((0, False, 0), (3, False, 3), (15, False, 15),
                                         (15, True, 15), (30, True, 15)):
            self.assertEqual(boss_roles.completed_bosses(self.save(count, endless)), expected)
        for content in (b"not json", b"\xff", b"{}", b"x" * (boss_roles.MAX_SAVE_BYTES + 1)):
            with self.assertRaises(ValueError):
                boss_roles.completed_bosses(content)
        data = json.loads(self.save(0))
        data["bosses_defeated"] = True
        with self.assertRaises(ValueError):
            boss_roles.completed_bosses(json.dumps(data).encode())

    async def test_setup_creates_and_reuses_roles(self):
        existing = {}
        guild = SimpleNamespace(id=123)
        guild.get_role = Mock(side_effect=existing.get)

        async def create_role(**kwargs):
            role = SimpleNamespace(id=len(existing) + 1, name=kwargs["name"])
            existing[role.id] = role
            self.assertEqual(kwargs["permissions"].value, 0)
            return role

        guild.create_role = AsyncMock(side_effect=create_role)
        interaction = self.interaction(guild)
        await boss_roles.setup_boss_roles.callback(interaction)
        self.assertEqual(guild.create_role.await_count, 15)
        self.assertEqual(len(boss_roles.load_role_ids(123)), 15)
        await boss_roles.setup_boss_roles.callback(interaction)
        self.assertEqual(guild.create_role.await_count, 15)
        self.assertIn("ready", interaction.followup.send.await_args.args[0])

    async def test_claim_only_awards_missing_unlocked_roles_to_uploader(self):
        role_objects = [SimpleNamespace(id=n) for n in range(1, 16)]
        boss_roles.save_role_ids(123, dict(zip(boss_roles.ROLE_NAMES, range(1, 16))))
        guild = SimpleNamespace(id=123, get_role=lambda role_id: next(
            (role for role in role_objects if role.id == role_id), None))
        interaction = self.interaction(guild)
        interaction.user.roles = [role_objects[0]]
        save = SimpleNamespace(size=100, read=AsyncMock(return_value=self.save(3)))
        await boss_roles.claim_boss_roles.callback(interaction, save)
        interaction.user.add_roles.assert_awaited_once_with(
            role_objects[1], role_objects[2], reason="Lazerus boss progress claim")
        self.assertIn("Added 2 roles", interaction.followup.send.await_args.args[0])

    async def test_claim_rejects_missing_roles_and_oversized_attachment(self):
        guild = SimpleNamespace(id=123, get_role=lambda role_id: None)
        interaction = self.interaction(guild)
        save = SimpleNamespace(size=100, read=AsyncMock(return_value=self.save(1)))
        with self.assertLogs(boss_roles.log, level="ERROR"):
            await boss_roles.claim_boss_roles.callback(interaction, save)
        interaction.user.add_roles.assert_not_awaited()
        self.assertIn("/setup-boss-roles", interaction.followup.send.await_args.args[0])
        save.size = boss_roles.MAX_SAVE_BYTES + 1
        save.read.reset_mock()
        await boss_roles.claim_boss_roles.callback(interaction, save)
        save.read.assert_not_awaited()

    async def test_setup_requires_manage_server(self):
        interaction = self.interaction(SimpleNamespace(id=123))
        interaction.permissions.manage_guild = False
        await boss_roles.setup_boss_roles.callback(interaction)
        self.assertIn("Manage Server", interaction.response.send_message.await_args.args[0])

    async def test_tournament_setup_preserves_boss_roles_and_reuses_roles(self):
        existing = {1: SimpleNamespace(id=1)}
        boss_roles.save_role_ids(123, {boss_roles.ROLE_NAMES[0]: 1})
        guild = SimpleNamespace(id=123, get_role=existing.get)

        async def create_role(**kwargs):
            role = SimpleNamespace(id=len(existing) + 1, name=kwargs["name"])
            existing[role.id] = role
            self.assertEqual(kwargs["permissions"].value, 0)
            return role

        guild.create_role = AsyncMock(side_effect=create_role)
        interaction = self.interaction(guild)
        await boss_roles.setup_tournament_roles.callback(interaction)
        await boss_roles.setup_tournament_roles.callback(interaction)
        self.assertEqual(guild.create_role.await_count, 3)
        self.assertEqual(len(boss_roles.load_role_ids(123)), 4)

    async def test_tournament_claim_awards_only_earned_missing_roles(self):
        roles = [SimpleNamespace(id=n) for n in range(1, 4)]
        boss_roles.save_role_ids(123, dict(zip(boss_roles.TOURNAMENT_ROLE_NAMES.values(), range(1, 4))))
        guild = SimpleNamespace(id=123, get_role=lambda role_id: next(
            (role for role in roles if role.id == role_id), None))
        interaction = self.interaction(guild)
        interaction.user.roles = [roles[0]]
        game.tournament_best = 25
        save = SimpleNamespace(size=100, read=AsyncMock(return_value=self.save(15, True)))
        await boss_roles.claim_tournament_roles.callback(interaction, save)
        interaction.user.add_roles.assert_awaited_once_with(
            roles[1], reason="Lazerus tournament progress claim")
        self.assertIn("25 wins", interaction.followup.send.await_args.args[0])
        old = json.loads(save.read.return_value)
        del old["tournament_best"]
        for version in (2, 3):
            old["version"] = version
            save.read.return_value = json.dumps(old).encode()
            interaction.user.add_roles.reset_mock()
            await boss_roles.claim_tournament_roles.callback(interaction, save)
            interaction.user.add_roles.assert_not_awaited()
            self.assertIn("0 wins", interaction.followup.send.await_args.args[0])

    async def test_tournament_claim_reports_missing_roles_and_invalid_saves(self):
        interaction = self.interaction(SimpleNamespace(id=123, get_role=lambda role_id: None))
        game.tournament_best = 10
        save = SimpleNamespace(size=100, read=AsyncMock(return_value=self.save(15, True)))
        with self.assertLogs(boss_roles.log, level="ERROR"):
            await boss_roles.claim_tournament_roles.callback(interaction, save)
        interaction.user.add_roles.assert_not_awaited()
        self.assertIn("/setup-tournament-roles", interaction.followup.send.await_args.args[0])
        save.read.return_value = b"bad save"
        await boss_roles.claim_tournament_roles.callback(interaction, save)
        self.assertIn("Could not read the save", interaction.followup.send.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
