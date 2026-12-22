# Apprentice animation concepts

These are visual references for a future graphical version of the game, not
production-ready sprites. The current game is text-based.

- `short-hair-core-actions.png` and `tied-hair-core-actions.png` explore idle,
  walking, spellcasting, attacks, damage reactions, and defeat.
- `hair-color-guide.png` explores black, brown, blond, silver, red, and blue
  hair for both hairstyles.
- `short-hair-robe-color-guide.png` and `tied-hair-robe-color-guide.png` show
  all six hair colors with both dark and light robes.
- `short-hair-seven-action-draft.png` and `tied-hair-seven-action-draft.png`
  depict four poses each for idle, walk, cast, attack, hit, defeat, and victory,
  in that row order. These newer drafts have transparent backgrounds.

The original core-action sheets have opaque backgrounds, irregular frame
spacing and counts, and inconsistent poses. They cannot be sliced into aligned,
transparent animations without further cleanup and review. Effects are baked
into the figures. The color guides are flat illustrations, not interchangeable
hair or robe layers.

The seven-action drafts also need cleanup: their row spacing is uneven, some
effects and poses cross column boundaries, and the transparency has artifacts.
The hair and robes are flattened into each pose and cannot be changed independently.

For production, create and review consistent transparent frames with aligned
anchors and separate, frame-matched hair and robe layers or masks for each
hairstyle and pose. Apply the selected palettes to their respective layers
rather than recoloring the whole character. The game does not yet support
sprite rendering or appearance selection.
