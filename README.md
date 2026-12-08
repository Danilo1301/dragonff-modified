# DragonFF (fork) 🐉

This is a personal fork of **[DragonFF](https://github.com/Parik27/DragonFF)** by [Parik27](https://github.com/Parik27), a Blender add-on for importing and exporting GTA files.

For installation, supported formats, features and everything else about the add-on itself, please refer to the **[original repository](https://github.com/Parik27/DragonFF)**. This README only documents what I changed.

Licensed under GPL-3.0-or-later, same as upstream. See [LICENSE](LICENSE).

## What's different in this fork

### Full Map Import

A new panel in *Scene Properties* (**DragonFF - Full Map Import**) that imports a whole map in one go instead of one IPL at a time.

- Reads **every `.ipl`** found in a folder (subfolders included) and merges their instances.
- Reads all `.ide` files from the game folder (`data/maps`) to resolve model and TXD names. If no game folder is set, it searches the IPL folder instead.
- Separate DFF folder setting, so models can live anywhere (for example a folder with every extracted `.dff`/`.txd`).
- Same options as the regular map import: skip LODs, load TXD, pack textures, backfaces, breakables, collisions and CULL zones.
- Runs as a modal operator, so Blender stays responsive. Press `ESC` to cancel.
- Textures are extracted to a `Textures` folder next to the `.blend` file (or next to the DFF folder if the file isn't saved).

Operator: `scene.dragonff_import_full_map`

### Collision import fixes (map importer)

When **Load Collisions** is enabled, collisions are now placed correctly for every instance:

- Each instance gets its own copy of the model's collision (**ColMesh, ColBox and ColSphere**), positioned with the instance transform from the IPL.
- Collision objects are **parented to the instance's root object** (e.g. `mlamppost.010` contains its own `ColBox`/`ColSphere` objects as children), so moving the instance moves its collision with it.
- Collisions are looked up by model name through an index built while importing the `.col` files, which is much faster on large maps than scanning every object in the scene.
- Collision copies are hidden by default, like in the original importer. The original `.col` objects stay in the `<Game> Collisions` collection and act as templates.

Previously the collision objects were left at the origin, untransformed, in the middle of the scene.

### Debug log

Every map import writes `dragonff_collision_debug.log` next to the `.blend` file (or to the system temp folder if the file isn't saved). It's overwritten on each import and contains:

- Import settings and how many `.col` files were found
- The first placed collision objects and the parent each one received
- A final summary: instances with/without collision, collision objects placed, DFFs not found, errors, and the models that had no collision

Useful to see why a model is missing its collision. The log is only written when the import finishes, so don't cancel with `ESC` if you want the summary.

### Texture fix (black textures)

Textures imported from TXDs are now packed into the `.blend` (when **Pack Images** is on) or linked to the exported PNG (when it's off). Before, some images were left as unpacked generated images, which Blender can turn black when it frees their pixel buffer. Images already used by materials are refilled in place instead of being deleted and recreated.

### Batch TXD extraction

Extract every texture from all `.txd` files in a folder to PNG images in an output folder (`scene.dff_txd_extract`).

### Other

Some leftover code from when I was building a map for Unity may still be around. It doesn't affect the normal add-on workflow.

## Installation

Download this repository as a `.zip` and install it from *Blender Preferences → Add-ons → Install from Disk*, then enable **DragonFF**. If you already had DragonFF installed, remove it first (or restart Blender after installing) so the old code isn't kept in memory.

## Credits

All the credit for the add-on goes to the original authors. See the [upstream repository](https://github.com/Parik27/DragonFF) and its contributors, including [swift502](https://github.com/swift502) (map importer) and [Psycrow101](https://github.com/Psycrow101) (delta morphs importer).
