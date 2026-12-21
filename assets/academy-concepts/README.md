# Lazerus Academy concept art

`backgrounds/` contains six generated, character-free environments inspired by
Concept 2: the academy exterior, main hall, classroom, shop, exploration area,
and boss arena. HP and MP are not painted into these backgrounds, so game UI
can be placed independently. The images have different native dimensions and
aspect ratios; adapt them to the game's viewport before use.

`boss-battle-concepts/` contains the first five campaign boss illustrations
inspired by Concept 3. Each image pairs a Phase 2 concept with a fight scene.
These are flattened reference illustrations, not separate characters, visual
effects, or animation frames. The remaining ten boss concepts have not been
generated. Roaming monsters and the training target are excluded.

`props/` contains individual spellbook, purple potion, soul vial, robe, and
relic-ring concepts. `spell-effects/` contains separate sigil, bolt, light
column, crystal burst, and spectral-skull concepts. Each is a single generated
still image with an alpha channel, not an animation. Some effects have visible
edge artifacts or reach the canvas edge; inspect and clean their transparency
before production use. They have not been standardized to a common canvas or
animation anchor.

`characters/` contains separate generated full-body concepts for Lazerus and
two exploratory apprentice designs, based on the supplied Concept 2 board.
The dark-haired apprentice is the base reference; the silver-haired image is
an alternate concept, not a playable variant.

`characters/apprentice-variants/` contains twelve still concepts combining
black, brown, blond, silver, red, or blue hair with dark or light robes. Each
uses the dark-robe concept's alpha channel so the background is transparent.
The light robe is a generated edit, and its silhouette can differ slightly
from the shared alpha mask; inspect the edges before use. The PNGs are flat,
not independent hair and robe layers, and do not implement customization in
the game. These are not animation frames or production-aligned sprites.
Originality and release rights have not been independently verified.

These are visual concepts for further art and animation work, not integrated
game assets. Movable HP and MP overlays still need to be designed and
implemented separately.
