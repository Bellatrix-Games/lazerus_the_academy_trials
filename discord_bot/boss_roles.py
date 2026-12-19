import asyncio
import json
import logging
import os
from pathlib import Path
import tempfile

import discord
from discord import app_commands

import lazerus_the_academy_trials as game


MAX_SAVE_BYTES = 64 * 1024
ROLE_FILE = Path("discord_boss_roles.json")
ROLE_NAMES = tuple(f"Boss {number:02}: {name}" for number, name in enumerate(game.BOSS_NAMES, 1))
TOURNAMENT_ROLE_NAMES = {wins: f"Tournament: {wins} wins" for wins in game.TOURNAMENT_MILESTONES}
ALL_ROLE_NAMES = set(ROLE_NAMES) | set(TOURNAMENT_ROLE_NAMES.values())
log = logging.getLogger(__name__)


def load_role_ids(guild_id):
    if not ROLE_FILE.exists():
        return {}
    with ROLE_FILE.open(encoding="utf-8") as file:
        data = json.load(file)
    if (not isinstance(data, dict) or data.get("guild_id") != guild_id
            or not isinstance(data.get("roles"), dict)
            or any(key not in ALL_ROLE_NAMES or type(value) is not int or value <= 0
                   for key, value in data["roles"].items())
            or len(set(data["roles"].values())) != len(data["roles"])):
        raise ValueError("Invalid role configuration or wrong Discord server.")
    return data["roles"]


def save_role_ids(guild_id, roles):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROLE_FILE.parent,
                                         delete=False) as file:
            temporary_path = file.name
            json.dump({"guild_id": guild_id, "roles": roles}, file, indent=2)
            file.write("\n")
        os.replace(temporary_path, ROLE_FILE)
        temporary_path = None
    finally:
        if temporary_path is not None:
            os.unlink(temporary_path)


def read_save(content):
    if len(content) > MAX_SAVE_BYTES:
        raise ValueError("The save file is too large.")
    try:
        data = json.loads(content.decode("utf-8"))
        game.validate_save(data)
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ValueError(f"Invalid game save: {error}") from error
    return data


def completed_bosses(content):
    return min(read_save(content)["bosses_defeated"], len(ROLE_NAMES))


class BossBot(discord.Client):
    def __init__(self, guild_id):
        super().__init__(intents=discord.Intents.default())
        self.guild_id = guild_id
        self.tree = app_commands.CommandTree(self)
        self.role_lock = asyncio.Lock()
        self.tree.add_command(setup_boss_roles, guild=discord.Object(id=guild_id))
        self.tree.add_command(claim_boss_roles, guild=discord.Object(id=guild_id))
        self.tree.add_command(setup_tournament_roles, guild=discord.Object(id=guild_id))
        self.tree.add_command(claim_tournament_roles, guild=discord.Object(id=guild_id))

    async def setup_hook(self):
        await self.tree.sync(guild=discord.Object(id=self.guild_id))


@app_commands.command(name="setup-boss-roles", description="Create the Academy boss roles.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def setup_boss_roles(interaction: discord.Interaction):
    await setup_roles(interaction, ROLE_NAMES, "boss")


async def setup_roles(interaction, role_names, category):
    if not interaction.permissions.manage_guild:
        await interaction.response.send_message("You need Manage Server permission.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    bot = interaction.client
    guild = interaction.guild
    async with bot.role_lock:
        try:
            roles = load_role_ids(guild.id)
            for name in role_names:
                if name in roles and guild.get_role(roles[name]) is not None:
                    continue
                role = await guild.create_role(
                    name=name, permissions=discord.Permissions.none(),
                    reason=f"Lazerus {category} achievement roles")
                roles[name] = role.id
                save_role_ids(guild.id, roles)
        except (discord.HTTPException, OSError, ValueError) as error:
            log.exception("Could not set up %s roles", category)
            await interaction.followup.send(
                f"Could not finish setting up roles: {error}. Some roles may already have been created; "
                "check the bot's permissions and logs, then retry.", ephemeral=True)
            return
    await interaction.followup.send(f"All {len(role_names)} {category} roles are ready.", ephemeral=True)


@app_commands.command(name="setup-tournament-roles", description="Create tournament milestone roles.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def setup_tournament_roles(interaction: discord.Interaction):
    await setup_roles(interaction, TOURNAMENT_ROLE_NAMES.values(), "tournament")


@app_commands.command(name="claim-boss-roles", description="Claim boss roles using your saved game.")
@app_commands.describe(save="Upload your manual or boss autosave JSON file")
@app_commands.guild_only()
async def claim_boss_roles(interaction: discord.Interaction, save: discord.Attachment):
    await interaction.response.defer(ephemeral=True, thinking=True)
    if save.size > MAX_SAVE_BYTES:
        await interaction.followup.send("The save file is too large (maximum 64 KiB).", ephemeral=True)
        return
    try:
        count = completed_bosses(await save.read())
    except (discord.HTTPException, ValueError) as error:
        await interaction.followup.send(f"Could not read the save: {error}", ephemeral=True)
        return

    bot = interaction.client
    guild = interaction.guild
    async with bot.role_lock:
        try:
            role_ids = load_role_ids(guild.id)
            roles = [guild.get_role(role_ids.get(name, 0)) for name in ROLE_NAMES[:count]]
            if any(role is None for role in roles):
                raise ValueError("Boss roles are missing. Ask a server manager to run /setup-boss-roles.")
            missing = [role for role in roles if role not in interaction.user.roles]
            if missing:
                await interaction.user.add_roles(*missing, reason="Lazerus boss progress claim")
        except (discord.HTTPException, OSError, ValueError) as error:
            log.exception("Could not award boss roles")
            await interaction.followup.send(
                f"Could not award all roles: {error}. Some may have been awarded; "
                "check the bot's permissions and retry.", ephemeral=True)
            return
    await interaction.followup.send(
        f"Your save reports {count} campaign boss{'es' if count != 1 else ''} defeated. "
        f"Added {len(missing)} role{'s' if len(missing) != 1 else ''}.", ephemeral=True)


@app_commands.command(name="claim-tournament-roles", description="Claim tournament roles using your saved game.")
@app_commands.describe(save="Upload your tournament save JSON file")
@app_commands.guild_only()
async def claim_tournament_roles(interaction: discord.Interaction, save: discord.Attachment):
    await interaction.response.defer(ephemeral=True, thinking=True)
    if save.size > MAX_SAVE_BYTES:
        await interaction.followup.send("The save file is too large (maximum 64 KiB).", ephemeral=True)
        return
    try:
        data = read_save(await save.read())
    except (discord.HTTPException, ValueError) as error:
        await interaction.followup.send(f"Could not read the save: {error}", ephemeral=True)
        return
    best = data.get("tournament_best", 0)
    names = [name for wins, name in TOURNAMENT_ROLE_NAMES.items() if best >= wins]
    async with interaction.client.role_lock:
        try:
            role_ids = load_role_ids(interaction.guild.id)
            roles = [interaction.guild.get_role(role_ids.get(name, 0)) for name in names]
            if any(role is None for role in roles):
                raise ValueError("Tournament roles are missing. Ask a server manager to run /setup-tournament-roles.")
            missing = [role for role in roles if role not in interaction.user.roles]
            if missing:
                await interaction.user.add_roles(*missing, reason="Lazerus tournament progress claim")
        except (discord.HTTPException, OSError, ValueError) as error:
            log.exception("Could not award tournament roles")
            await interaction.followup.send(
                f"Could not award all roles: {error}. Some may have been awarded; "
                "check the bot's permissions and retry.", ephemeral=True)
            return
    await interaction.followup.send(
        f"Your save reports a tournament best of {best} wins. "
        f"Added {len(missing)} role{'s' if len(missing) != 1 else ''}.", ephemeral=True)


def main():
    token = os.environ.get("DISCORD_BOT_TOKEN")
    guild_id = os.environ.get("DISCORD_GUILD_ID", "")
    if not token or not guild_id.isdecimal() or int(guild_id) <= 0:
        raise SystemExit("Set DISCORD_BOT_TOKEN and a numeric DISCORD_GUILD_ID.")
    logging.basicConfig(level=logging.INFO)
    BossBot(int(guild_id)).run(token)


if __name__ == "__main__":
    main()
