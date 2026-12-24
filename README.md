# Lazerus: The Academy Trials

## Download the Game

**[Download the game from the main branch (ZIP)](https://github.com/Bellatrix-Games/lazerus_the_academy_trials/archive/refs/heads/main.zip)**

Extract the ZIP and follow the [Download and Play](#download-and-play)
instructions below. Other branches are for development and may contain
unfinished changes.

## About the Game

**Lazerus: The Academy Trials** is a text-based RPG where you play as the
apprentice of Lazerus, a warlock who has returned from death. Explore the
Academy, learn and upgrade spells, fight monsters, and face 15 campaign bosses
as Lazerus seeks vengeance. After the campaign, you can continue into the
optional Endless Ascendant Mode.

Play by choosing numbered options in a terminal; no graphics or third-party
Python packages are required.

## Features

- 15-boss campaign with escalating encounters
- Optional Endless Ascendant Mode after completing the campaign
- Turn-based combat with spells, items, status effects, bosses, and phase-two attacks
- A purchasable mana-regeneration potion and Minor Mana Potion drops from hallway Rogue Arcanists
- Monster exploration encounters and random rewards
- Spell learning, upgrades, family training, potions, and combat scrolls
- Leveling, EXP, gems, HP, and mana progression
- A manual save slot and a separate boss-victory autosave
- Achievements, critical hits, and combat recaps
- An optional tutorial and adjustable animation speed
- Lazerus's opening story, robe-related mishap, and companion banter throughout the campaign
- Rebranded title, dialogue, and closing credits
- Choice of Standard or Compact display mode when starting the game

The Academy's roaming monsters include weaker Animated Quills, Dust Sprites, and Runaway Homunculi alongside Grimoire Gremlins, Soul-Vat Skeletons, Hexfang Wolves, Cinderhide Orcs, and Rogue Arcanists.
Each hallway exploration has a 65% chance of an encounter. Hallway monsters
match the apprentice's level, with HP, attack, and rewards increasing as the
apprentice levels. Roamers gain a small additional HP bonus at levels 5 and 9.
Starting at level 5, each monster encounter
has a 25% chance to be a stronger ranked variant with extra rewards: Veteran at
level 5, Elite at level 10, and Champion at level 20. Ranked Rogue Arcanists can
still drop Minor Mana Potions. Campaign and Endless bosses have their own
scaling: their HP and attack never fall below their normal values, but can
increase with the apprentice's strongest damage spell and maximum HP. The boss
preview shows the resulting stats before you decide to fight.

## Requirements

- Python 3
- A terminal or command prompt

No third-party packages are required for the terminal version. The optional
desktop version requires Pygame.

## Download and Play

There are no packaged releases yet. Download the source code and run it with
Python:

### Windows PowerShell

Install Python 3 if needed, then run these commands in PowerShell. The ZIP
extracts into a `lazerus_the_academy_trials-main` subfolder, so change into
that folder before starting the game:

```powershell
$zip = "$env:TEMP\lazerus.zip"
$dest = "$HOME\Downloads\Lazerus"
Invoke-WebRequest "https://github.com/Bellatrix-Games/lazerus_the_academy_trials/archive/refs/heads/main.zip" -OutFile $zip
Expand-Archive $zip -DestinationPath $dest -Force
Set-Location "$dest\lazerus_the_academy_trials-main"
python --version
python .\lazerus_the_academy_trials.py
```

The ZIP is a snapshot and does not update automatically. To get future updates,
download and extract the ZIP again using the same destination; `-Force`
replaces the game files. Your `lazerus_save.json` is not included in the ZIP
and stays in the game folder when you update it this way. If you extract to a
different folder, copy your save file there before playing.

1. [Download the repository as a ZIP](https://github.com/Bellatrix-Games/lazerus_the_academy_trials/archive/refs/heads/main.zip)
   and extract it, or clone it with Git:

   ```bash
   git clone https://github.com/Bellatrix-Games/lazerus_the_academy_trials.git
   ```

2. Open a terminal in the extracted or cloned folder.
3. Run:

```bash
python3 lazerus_the_academy_trials.py
```

On Windows, use `py lazerus_the_academy_trials.py` if `python3` is not
available. On a mobile Python app, open and run
`lazerus_the_academy_trials.py` from the extracted folder.

The game asks which display mode to use:

- **Standard** — animated text, spell effects, boss warnings, and full-size status bars;
  choose normal, fast, or instant animation speed
- **Compact** — mobile-friendly wrapped text and shorter status bars; the opening story appears gradually in short sections you advance with Enter, and spell and boss animations are skipped

After naming your apprentice, you can choose to view or skip a quick tutorial.
Combat recaps show damage dealt, rewards, and achievements earned during the battle.
Each apprentice level grants 3 maximum HP and 2 maximum mana, and restores both
resources to full. There is no game-defined level cap; EXP required for the
next level increases as you progress.
Damage is capped at the enemy's remaining HP, including damage from burn and reflected attacks.
The classroom groups attack, defense, healing, and training choices, and shows
the gems available. Replacement spells list any shop or training damage bonuses
they keep; those bonuses are already included in the displayed damage range.

The hall, shop, and classroom have distinct section headers. Victories and
level-ups are highlighted in green, and phase-two warnings in yellow, on
supported terminals. HP bars are red and mana bars are blue. Output without
terminal color support stays uncolored; set `NO_COLOR=1` to disable color.
On Windows, the game enables color in supported Command Prompt and PowerShell
consoles automatically. If colors still do not appear, use Windows Terminal
and check that the `NO_COLOR` environment variable is not set.
After a combat choice, the game names the chosen action. Supported interactive
terminals replace the numeric prompt with that message.

### Optional Animated Desktop Version

From the extracted game folder, install the desktop dependency and launch:

```powershell
py -m pip install -r .\requirements-desktop.txt
py .\desktop_game.py
```

On macOS or Linux, use `python3` instead of `py` and forward slashes in paths.
The desktop version uses the same gameplay and saves as the terminal version;
save files are stored in the folder from which you run the game. Click choices
or click the text box to type them and press Enter. Choose Boy or Girl after
entering your name, then visit the Academy's magic mirror to choose black,
brown, blond, silver, red, or blue hair and dark or light robes. Preview each
choice, choose **Perfect!** to confirm it, or **Try another look** to go back.
Your confirmed appearance stays selected for the session; it is not stored in
saves.
Press Space to skip an animation, or F2 to toggle reduced motion.
The apprentice and Lazerus stay still while idle across scenes; spell and combat
actions remain animated. F2 also disables those animations and effects.
For menus with more than five choices, use Previous/Next or Page Up/Page Down
to see the remaining choices; typing a choice number also works.
Hover over an item or shortened choice, or use Tab to focus it, to see details.
Press Enter to select a focused choice.
Click or press Enter to advance dialogue. In the opening introduction, Lazerus
greets the apprentice with a speech bubble; later dialogue uses banners.
His dialogue uses a decorative serif font, with system font fallbacks.
Both characters stay still while idle to avoid repetitive back-and-forth movement.
The **Tome of Knowledge** appears when you reach the main hall. Introduction
choices and updates remain available before then.
The apprentice initially uses the boy design until you choose a design.
The health and mana bars appear when you first reach the main hall and remain
visible during play.
The side panel shows updates for the
current choice rather than a running journal; scroll with the mouse wheel or
Up/Down keys when updates extend beyond the panel.
During encounters, a bestiary card in the side panel identifies the opponent
and shares a brief description, leaving the battlefield free of name labels.
Spell and scroll effects play over the current scene and characters without
changing the camera. Each elemental scroll appears beside the apprentice's
casting hand, opens, and transforms into its elemental spell. Space skips the
effect and reduced motion disables it.
Full-window ending credits show Lazerus waving, then giving a peace sign;
the cards advance automatically with fades, and the final goodbye waits for a
click or Enter. Click or press Enter to skip earlier cards. Reduced motion keeps
him still and removes fades.

The apprentice and Grimoire Gremlin use animation frames. The other seven
roaming monsters and 15 bosses use portraits with subtle breathing and
attack/hit motion, not full frame-by-frame animations. The desktop version
is a playtest and still needs visual review and playtesting.
When the apprentice falls in combat, their defeat pose remains visible until
the game restarts. Reduced motion shows the final pose without animating it.

## How to Play

Enter the number for the menu option you want and press Enter.

1. **Explore the Hallway** — Encounter monsters or receive Lazerus banter during a quiet moment.
2. **Visit the Shop** — Buy potions and scrolls or upgrade a known spell.
3. **Attend Lessons** — Browse grouped attack, defense, healing, and training choices. Replacement previews show the damage bonuses they keep.
4. **Face the Boss** — Preview the next boss and confirm or return to the hall.
5. **Rest** — Restore all HP and mana.
6. **View Status** — Check your level, EXP, resources, inventory, spells, training, and boss progress.
7. **Quit Game** — Exit and view the closing credits.
8. **Save Game** — Save current progress in the manual slot.
9. **Load Game** — Replace current progress with a manual or boss autosave.

Manual saving is available in the main hall, not during battles. The manual
save is stored as `lazerus_save.json` in the directory where you run the game;
saving again overwrites it after confirmation. Boss victories also save to
`lazerus_autosave.json`, without changing the manual slot. Choose **Load Game**
in the main hall to restore either slot; if only the autosave exists, it is
selected automatically. Quitting or losing a battle does not autosave.

The final boss is autosaved before the Endless Mode prompt. Loading that save
offers the choice again. Achievements are saved with progress; older game saves
remain compatible. Basic attacks have a 10% critical-hit chance with a random
50–80% bonus, rounded to whole damage with at least one extra point. Lazerus
reacts to the first critical hit and occasionally to later ones.

The shop sells a **Mana Regeneration Potion** for 15 gems. In combat, it adds 2
bonus mana to the normal 1-mana end-of-turn recovery for the next 3 turns (3
total per turn). A hallway victory against a Rogue Arcanist has a 25% chance
to award a **Minor Mana Potion**, which adds 1 bonus mana per turn for 2 turns
(2 total per turn).
Mana potions cannot be used at full mana or while another regeneration effect
is active; using one consumes a combat turn.

Combat turns are labeled, with player HP, mana, and enemy HP shown before each choice.
Boss progress remains available in **View Status**.

After a successful load, the game welcomes you back using your saved name.

## Discord Boss Roles

If your Discord server runs the Lazerus boss bot, save your game and use
`/claim-boss-roles` there to upload your manual or boss autosave JSON file. You'll receive one
server role for each campaign boss defeated, including earlier bosses you
haven't claimed yet. The final-boss autosave can be used immediately after winning.

These are Discord **server roles**, not profile badges. Saves are editable, so
roles are for fun rather than verified proof of victory. Your uploaded save is
shared with Discord and the bot operator; the bot does not store it.

<details>
<summary>Set up the self-hosted Discord bot</summary>

The game itself still needs no extra packages. To run the optional bot:

1. Create a bot application in the [Discord Developer Portal](https://discord.com/developers/applications).
   Invite it to your server with the `bot` and `applications.commands` scopes
   and **Manage Roles** permission. Never share or commit its bot token.
2. Enable Discord's Developer Mode and copy your server ID. In Server Settings,
   place the bot's role above the boss roles it will create. Keep the bot
   online whenever players need to claim roles.
3. From the game folder, install the bot dependency and start it (use a
   virtual environment if preferred):

   ```bash
   python3 -m pip install -r discord_bot/requirements.txt
   export DISCORD_BOT_TOKEN="your-bot-token"
   export DISCORD_GUILD_ID="your-server-id"
   python3 -m discord_bot.boss_roles
   ```

   On Windows PowerShell, use `py` instead of `python3`, and set the variables
   with `$env:DISCORD_BOT_TOKEN = "your-bot-token"` and
   `$env:DISCORD_GUILD_ID = "your-server-id"`.
4. A server manager runs `/setup-boss-roles` once. The bot creates 15 roles
   without permissions; check that its role is above them. Players can then
   use `/claim-boss-roles` with their latest save.

The bot serves one server per configuration. Keep `discord_boss_roles.json`
in the game folder across restarts: it records the server and role IDs, not
player saves. If a role is deleted, run `/setup-boss-roles` again to recreate
it. Do not delete the configuration file while the roles still exist, or
setup will create duplicates. Existing roles are never removed when a player
uploads an older save.

</details>

## Spell Progression

The shop increases a damage spell's range by 1. The first upgrade costs 12
gems, and each subsequent upgrade to that spell costs 3 more; the shop shows
the current price before purchase. Retained upgrades also count toward the
price of a replacement spell, including upgrades from older saves. For an older
save with unequal minimum and maximum damage bonuses, the higher bonus sets
the price. Classroom training adds 1 damage to the current spell in the Fireball
or Ice Shard family without replacing it; the price increases as the family
levels up. Alternatively, learn a replacement: Fireball becomes **Inferno**,
then **Hellfire**; Ice Shard becomes **Glacial Spike**, then **Absolute Zero**.
Replacements retain shop upgrades and family training, cost more mana, and
improve the family's burn or attack-weakening effect. The classroom previews
the resulting damage, effect, and mana cost. Old saves automatically migrate
the previous tier names.

Each defeated hallway monster has a 1% chance to drop an old spellbook until you find one. Keep it until you have learned Fireball or Ice Shard, then use it in the classroom for one free training level in a family of your choice. The book is consumed, and no more drop during that playthrough. Paid training after that costs the normal price for the new level. The book and its use are saved with your progress.

Hallway victories also have a separate 0.1% chance to yield a **Scroll of Meteor** or **Scroll of Blizzard**. Each kind can be found only once per playthrough; discoveries are saved even after use. These single-use scrolls deal 12–16 damage with no mana cost and can be saved for any fight. Meteor also burns for 1 damage per turn for 2 turns; Blizzard weakens the next enemy attack. Chilled players deal half direct damage with them.

## Story and Companion Updates

Lazerus is a warlock who died after tripping over his robes and falling into a vat of souls left behind by **The Celestial Devourer**, the Academy's final boss. Returned from death, he intends to cheat death and get vengeance, with the player as his apprentice. He comments during exploration, lessons, victories, and boss encounters.

## Updates Coming Soon

These are planned targets, not guaranteed release dates. Updates will be reviewed before being added to the game.

- **January 4, 2027:** Level 5 specializations: Pyromancer, Cryomancer, and Arcanist.
- **January 18, 2027:** Equipment slots, items, and rare boss drops.
- **February 1, 2027:** Quests with progress tracking and rewards.
- **February 15, 2027:** Dungeons, floors, and unique encounters.
- **March 1, 2027:** Integration, playtesting, balancing, and polish.

## Discord Update Posts

The Discord webhook posts download and launch instructions and the current
Recent Updates section every Monday at 9:00 AM UTC. It can also be run manually
from GitHub Actions. Scheduled posts repeat the section even if it has not
changed. GitHub Actions may delay scheduled runs, and the repository must have
its `DISCORD_WEBHOOK` secret configured. Real-time GitHub integration
notifications are separate and must be managed in Discord or the repository's
webhook settings.

## Recent Updates

- Reworked desktop spell and scroll effects to play in the battle scene, with
  smoother interactions and no spell cutscenes.
- Moved opponent names into side-panel bestiary cards with short descriptions.
- Added an optional animated desktop version alongside the terminal game.
- Added Lazerus's animated greeting, in-scene spell effects, and animated
  ending credits.
- Added an Academy magic-mirror fitting room with two apprentice designs, six
  hair colors, two robe colors, previews, and confirmation. Appearance choices
  last for the current session.
- Added achievements, critical hits, combat recaps, a boss autosave, an optional
  tutorial, and animation speed choices.
- Added a distinct critical-hit flash and a warning animation when bosses enter phase two.
- Added Mana Regeneration Potions for sale and Minor Mana Potion drops from hallway Rogue Arcanists.
- Matched hallway monster levels and rewards to the apprentice's level.
- Added occasional ranked hallway monsters and rising shop spell-upgrade prices.
- Kept campaign and Endless bosses challenging for overpowered apprentices with upward-only scaling.
- Added section headers, clearer victory and level-up highlights, and rare Lazerus milestone remarks.
- Grouped classroom lessons and clarified retained replacement bonuses.
- Grouped the main hall menu, added combat turn labels, and moved boss details to a preview with confirmation.
- Improved compact shop readability and added colored resource bars where supported.
- Added a saving indicator and full save path; saves still use one manual slot.
- Broke the Compact opening story into gradually revealed sections with Enter pauses.
- Cleared stale trailing characters from animated resource bars.
- Added carried-over bonus previews and a rare spellbook for one free family training level.
- Added manual save/load and corrected spell upgrades, burn, freeze, and the Endless Mode prompt.
- Rebranded the game as **Lazerus: The Academy Trials**.
- Added Lazerus's introduction, robe-related origin story, and companion banter.
- Added dialogue during exploration, lessons, victories, and boss milestones.
- Updated the credits and title presentation.
- Combined the game and display-mode startup into `lazerus_the_academy_trials.py`.
- Added startup choices for **Standard** and **Compact** display modes.
- Added mobile-friendly text wrapping and shorter resource bars in Compact mode.
- Preserved the full closing credits in both display modes, with configurable Compact-mode delays.

## Credits

Created by **Bellatrix Games**.
