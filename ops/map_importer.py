# GTA DragonFF - Blender scripts to edit basic GTA formats
# Copyright (C) 2019  Parik

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import bpy
import os
import time
import tempfile
from ..gtaLib import map as map_utilites
from ..gtaLib.data import map_data as map_definitions
from ..ops import dff_importer, col_importer, txd_importer
from .cull_importer import cull_importer
from .importer_common import hide_object

#######################################################
class map_importer:

    model_cache = {}
    object_data = []
    object_instances = []
    cull_instances = []
    col_files = []
    collision_collection = None
    object_instances_collection = None
    mesh_collection = None
    cull_collection = None
    map_section = ""
    settings = None
    dff_folder = ""
    col_index = {}
    dff_collections = {}
    debug_col_stats = {}
    debug_log_path = ""
    debug_missing_models = {}
    debug_embedded = {}

    #######################################################
    @staticmethod
    def init_debug_log(title):
        self = map_importer
        self.debug_col_stats = {
            'instances': 0, 'placed_objs': 0, 'inst_with_col': 0,
            'inst_without_col': 0, 'dff_not_found': 0, 'errors': 0,
            'logged_placements': 0,
        }
        self.debug_missing_models = {}
        self.debug_embedded = {}

        base = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else tempfile.gettempdir()
        self.debug_log_path = os.path.join(base, "dragonff_collision_debug.log")
        try:
            with open(self.debug_log_path, "w", encoding="utf-8") as f:
                f.write("DragonFF collision debug - %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                f.write("BUILD: parented-v2 (colisoes filhas da instancia)\n")
                f.write("%s\n" % title)
                f.write("=" * 60 + "\n")
        except OSError:
            self.debug_log_path = ""
        print("[DragonFF] Log de debug:", self.debug_log_path)

    #######################################################
    @staticmethod
    def debug_log(msg):
        path = map_importer.debug_log_path
        if not path:
            return
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except OSError:
            pass

    #######################################################
    @staticmethod
    def write_debug_summary():
        self = map_importer
        st = self.debug_col_stats
        if not st:
            return
        log = self.debug_log
        log("")
        log("=" * 60)
        log("RESUMO FINAL")
        log("  instancias processadas ......: %d" % st['instances'])
        log("  instancias COM colisao ......: %d" % st['inst_with_col'])
        log("  instancias SEM colisao ......: %d" % st['inst_without_col'])
        log("  objetos de colisao colocados : %d" % st['placed_objs'])
        log("  DFFs nao encontrados ........: %d" % st['dff_not_found'])
        log("  erros em instancias .........: %d" % st['errors'])
        log("  modelos no col_index ........: %d" % len(self.col_index))
        log("  DFFs com colisao embutida ...: %d" % len(self.debug_embedded))
        if self.debug_missing_models:
            top = sorted(self.debug_missing_models.items(), key=lambda kv: -kv[1])[:30]
            log("")
            log("Modelos SEM colisao (top 30, modelo: qtd de instancias):")
            for name, count in top:
                log("  %s: %d" % (name, count))
            sample = list(self.col_index.keys())[:10]
            log("Exemplo de chaves do col_index: %s" % sample)
        if self.debug_embedded:
            log("")
            log("DFFs com colisao embutida (nao recebem transformacao!):")
            for name, count in list(self.debug_embedded.items())[:20]:
                log("  %s: %d objetos" % (name, count))

    #######################################################
    @staticmethod
    def import_object_instance(context, inst):
        self = map_importer
        self.debug_col_stats['instances'] = self.debug_col_stats.get('instances', 0) + 1
        instance_root = None

        # Skip LODs if user selects this
        if hasattr(inst, 'lod') and int(inst.lod) == -1 and self.settings.skip_lod:
            return

        # Deleted objects that Rockstar forgot to remove?
        if inst.id not in self.object_data:
            return

        model = self.object_data[inst.id].modelName
        txd = self.object_data[inst.id].txdName

        if inst.id in self.model_cache:

            # Get model from memory
            new_objects = {}
            model_cache = self.model_cache[inst.id]

            cached_objects = [obj for obj in model_cache if obj.dff.type == "OBJ"]
            for obj in cached_objects:
                new_obj = bpy.data.objects.new(model, obj.data)
                new_obj.location = obj.location
                new_obj.rotation_quaternion = obj.rotation_quaternion
                new_obj.scale = obj.scale

                if not self.settings.create_backfaces:
                    modifier = new_obj.modifiers.new("EdgeSplit", 'EDGE_SPLIT')
                    # When added to some objects (empties?), returned modifier is None
                    if modifier is not None:
                        modifier.use_edge_angle = False

                if '{}.dff'.format(model) in bpy.data.collections:
                    bpy.data.collections['{}.dff'.format(model)].objects.link(
                        new_obj
                    )
                else:
                    context.collection.objects.link(new_obj)
                new_objects[obj] = new_obj

            # Parenting
            for obj in cached_objects:
                if obj.parent in cached_objects:
                    new_objects[obj].parent = new_objects[obj.parent]

            # Position root object
            for obj in new_objects.values():
                if not obj.parent:
                    self.apply_transformation_to_object(
                        obj, inst
                    )
                    if instance_root is None:
                        instance_root = obj

            cached_2dfx = [obj for obj in model_cache if obj.dff.type == "2DFX"]
            for obj in cached_2dfx:
                new_obj = bpy.data.objects.new(obj.name, obj.data)
                new_obj.location = obj.location
                new_obj.rotation_mode = obj.rotation_mode
                new_obj.lock_rotation = obj.lock_rotation
                new_obj.rotation_quaternion = obj.rotation_quaternion
                new_obj.rotation_euler = obj.rotation_euler
                new_obj.scale = obj.scale

                if obj.parent:
                    new_obj.parent = new_objects[obj.parent]

                for prop in obj.dff.keys():
                    new_obj.dff[prop] = obj.dff[prop]

                if '{}.dff'.format(model) in bpy.data.collections:
                    bpy.data.collections['{}.dff'.format(model)].objects.link(
                        new_obj
                    )
                else:
                    context.collection.objects.link(new_obj)
                new_objects[obj] = new_obj

            print(str(inst.id), 'loaded from cache')
        else:

            dff_filename = "%s.dff" % model
            txd_filename = "%s.txd" % txd

            dff_filepath = map_utilites.MapDataUtility.find_path_case_insensitive(self.dff_folder, dff_filename)
            txd_filepath = map_utilites.MapDataUtility.find_path_case_insensitive(self.dff_folder, txd_filename)

            # Import dff from a file if file exists
            if not dff_filepath:
                print("DFF not found:", os.path.join(self.dff_folder, dff_filename))
                self.debug_col_stats['dff_not_found'] = self.debug_col_stats.get('dff_not_found', 0) + 1
                return

            txd_images = {}
            if self.settings.load_txd:
                if txd_filepath:
                    txd_images = txd_importer.import_txd(
                        {
                            'file_name'      : txd_filepath,
                            'skip_mipmaps'   : True,
                            'pack'           : self.settings.txd_pack,
                        }
                    ).images
                else:
                    print("TXD not found:", os.path.join(self.dff_folder, txd_filename))

            importer = dff_importer.import_dff(
                {
                    'file_name'      : dff_filepath,
                    'txd_images'       : txd_images,
                    'image_ext'        : 'PNG',
                    'connect_bones'    : False,
                    'use_mat_split'    : self.settings.read_mat_split,
                    'remove_doubles'   : not self.settings.create_backfaces,
                    'create_backfaces' : self.settings.create_backfaces,
                    'group_materials'  : True,
                    'import_normals'   : True,
                    'materials_naming' : "DEF",
                    'import_breakable' : self.settings.import_breakable,
                }
            )

            collection_objects = list(importer.current_collection.objects)
            root_objects = [obj for obj in collection_objects if obj.dff.type == "OBJ" and not obj.parent]

            for obj in root_objects:
                map_importer.apply_transformation_to_object(
                    obj, inst
                )
            if root_objects:
                instance_root = root_objects[0]

            # Set root object as 2DFX parent
            if root_objects:
                for obj in collection_objects:
                    # Skip Road Signs
                    if obj.dff.type == "2DFX" and obj.dff.ext_2dfx.effect != '7':
                        obj.parent = root_objects[0]

            # Move dff collection to a top collection named for the file it came from
            if not self.object_instances_collection:
                self.create_object_instances_collection(context)

            context.scene.collection.children.unlink(importer.current_collection)
            self.object_instances_collection.children.link(importer.current_collection)

            # Save into buffer
            self.dff_collections[inst.id] = importer.current_collection
            self.model_cache[inst.id] = collection_objects
            embedded_count = sum(
                1 for c in importer.current_collection.children_recursive
                for o in c.objects if o.dff.type == 'COL'
            )
            if embedded_count:
                self.debug_embedded[model] = embedded_count
            print(str(inst.id), 'loaded new')

        # Place collision objects (mesh, boxes and spheres) for this instance
        self.place_instance_collisions(context, inst, model, instance_root)

    #######################################################
    @staticmethod
    def place_instance_collisions(context, inst, model, instance_root=None):
        self = map_importer

        stats = self.debug_col_stats
        originals = self.col_index.get(model.lower())
        if not originals:
            stats['inst_without_col'] += 1
            self.debug_missing_models[model] = self.debug_missing_models.get(model, 0) + 1
            return
        stats['inst_with_col'] += 1

        target = self.dff_collections.get(inst.id)
        if target is None:
            target = bpy.data.collections.get('{}.dff'.format(model))
        if target is None:
            target = context.collection

        for obj in originals:
            new_obj = bpy.data.objects.new(obj.name, obj.data)
            new_obj.dff.type = 'COL'
            for prop in obj.dff.keys():
                new_obj.dff[prop] = obj.dff[prop]
            if obj.type == 'EMPTY':
                new_obj.empty_display_type = obj.empty_display_type

            target.objects.link(new_obj)

            local = obj.matrix_basis.copy()
            if instance_root is not None:
                # Child of the instance: keeps the local transform of the
                # collision shape and follows the instance when moved
                new_obj.parent = instance_root
                new_obj.matrix_parent_inverse.identity()
                new_obj.matrix_basis = local
            else:
                # No root object available: bake the instance transform
                inst_obj = bpy.data.objects.new("_tmp_inst", None)
                map_importer.apply_transformation_to_object(inst_obj, inst)
                inst_matrix = inst_obj.matrix_basis.copy()
                bpy.data.objects.remove(inst_obj)
                new_obj.matrix_basis = inst_matrix @ local

            hide_object(new_obj)

            stats['placed_objs'] += 1
            if stats['logged_placements'] < 10:
                stats['logged_placements'] += 1
                self.debug_log("PLACED '%s' -> pai '%s' | colecao '%s' | inst=(%s, %s, %s)" % (
                    new_obj.name,
                    new_obj.parent.name if new_obj.parent else None,
                    target.name, inst.posX, inst.posY, inst.posZ))

    #######################################################
    @staticmethod
    def import_collision(context, filename):
        self = map_importer

        if not self.collision_collection:
            self.create_collisions_collection(context)

        collection = bpy.data.collections.new(filename)
        self.collision_collection.children.link(collection)
        col_list = col_importer.import_col_file(os.path.join(self.dff_folder, filename), filename)

        # Move all collisions to a top collection named for the file they came from
        for c in col_list:
            context.scene.collection.children.unlink(c)
            collection.children.link(c)

            # Index the original collision objects by model name so each
            # instance can find its own collision quickly
            model_name = c.name[len(filename) + 1:].lower()
            bucket = self.col_index.setdefault(model_name, [])
            for obj in c.objects:
                if obj.dff.type == 'COL':
                    bucket.append(obj)

        self.debug_log("COL importado: %s | %d modelos | col_index total=%d" % (
            filename, len(col_list), len(self.col_index)))

    #######################################################
    @staticmethod
    def import_cull(context, cull):
        self = map_importer

        if not self.cull_collection:
            self.create_cull_collection(context)

        obj = cull_importer.import_cull(cull)

        self.cull_collection.objects.link(obj)

    #######################################################
    @staticmethod
    def create_object_instances_collection(context):
        self = map_importer

        coll_name = '%s Meshes' % self.settings.game_version_dropdown
        self.mesh_collection = bpy.data.collections.get(coll_name)

        if not self.mesh_collection:
            self.mesh_collection = bpy.data.collections.new(coll_name)
            context.scene.collection.children.link(self.mesh_collection)

        # Create a new collection in Mesh to hold all the subsequent dffs loaded from this map section
        coll_name = self.map_section
        if os.path.isabs(coll_name):
            coll_name = os.path.basename(coll_name)
        self.object_instances_collection = bpy.data.collections.new(coll_name)
        self.mesh_collection.children.link(self.object_instances_collection)

    #######################################################
    @staticmethod
    def create_collisions_collection(context):
        self = map_importer

        coll_name = '%s Collisions' % self.settings.game_version_dropdown
        self.collision_collection = bpy.data.collections.get(coll_name)

        if not self.collision_collection:
            self.collision_collection = bpy.data.collections.new(coll_name)
            context.scene.collection.children.link(self.collision_collection)

            # Hide collection
            context.view_layer.active_layer_collection = context.view_layer.layer_collection.children[coll_name]
            context.view_layer.active_layer_collection.hide_viewport = True

    #######################################################
    @staticmethod
    def create_cull_collection(context):
        self = map_importer

        coll_name = '%s CULL' % self.settings.game_version_dropdown
        self.cull_collection = bpy.data.collections.get(coll_name)

        if not self.cull_collection:
            self.cull_collection = bpy.data.collections.new(coll_name)
            context.scene.collection.children.link(self.cull_collection)

            # Hide collection
            context.view_layer.active_layer_collection = context.view_layer.layer_collection.children[coll_name]
            context.view_layer.active_layer_collection.hide_viewport = True

    #######################################################
    @staticmethod
    def load_map(settings):
        self = map_importer

        self.model_cache = {}
        self.col_index = {}
        self.dff_collections = {}
        self.col_files = []
        self.object_instances_collection = None
        self.mesh_collection = None
        self.collision_collection = None
        self.cull_collection = None
        self.settings = settings
        self.dff_folder = bpy.path.abspath(settings.dff_folder)
        txd_importer.export_directory = ""

        if self.settings.use_custom_map_section:
            self.map_section = self.settings.custom_ipl_path
        else:
            self.map_section = self.settings.map_sections

        # Get all the necessary IDE and IPL data
        map_data = map_utilites.MapDataUtility.load_map_data(
            self.settings.game_version_dropdown,
            self.settings.game_root,
            self.map_section,
            self.settings.use_custom_map_section)

        self.object_instances = map_data.object_instances
        self.object_data = map_data.object_data
        self.init_debug_log("Map section: %s" % self.map_section)

        if self.settings.load_cull:
            self.cull_instances = map_data.cull_instances
        else:
            self.cull_instances = []

        if self.settings.load_collisions:

            # Get a list of the .col files available
            col_files_all = set()
            for filename in os.listdir(self.dff_folder):
                if filename.lower().endswith(".col"):
                    col_files_all.add(filename)

            # Run through all instances and determine which .col files to load
            for i in range(len(self.object_instances)):
                id = self.object_instances[i].id
                # Deleted objects that Rockstar forgot to remove?
                if id not in self.object_data:
                    continue

                objdata = self.object_data[id]
                if not hasattr(objdata, 'filename'):
                    continue

                prefix = objdata.filename.split('/')[-1][:-4].lower()
                for filename in col_files_all:
                    if filename.startswith(prefix):
                        if not bpy.data.collections.get(filename) and filename not in self.col_files:
                            self.col_files.append(filename)

    #######################################################
    @staticmethod
    def load_full_map(settings, ipl_folder, game_root=""):
        """Load all IPL files from a folder and merge their instances."""
        self = map_importer

        ipl_files = []
        for root, _, files in os.walk(ipl_folder):
            for filename in files:
                if filename.lower().endswith(".ipl"):
                    ipl_files.append(os.path.join(root, filename))
        ipl_files.sort(key=lambda path: path.lower())

        if not ipl_files:
            raise RuntimeError("No IPL files were found in the selected folder")

        game_root = bpy.path.abspath(game_root) if game_root else ""
        ide_root = game_root if game_root and os.path.isdir(game_root) else ipl_folder
        ide_search = os.path.join(ide_root, "data", "maps") if game_root else ide_root
        ide_paths = []
        if os.path.isdir(ide_search):
            for root, _, files in os.walk(ide_search):
                for filename in files:
                    if filename.lower().endswith(".ide"):
                        ide_paths.append(os.path.join(root, filename))

        definitions = map_definitions.data[settings.game_version_dropdown].copy()
        ide = {}
        for ide_path in sorted(ide_paths, key=lambda path: path.lower()):
            print("[Full Map] Reading IDE:", ide_path)
            sections = map_utilites.MapDataUtility.read_file(
                ide_path, definitions['structures'], definitions['IDE_aliases']
            )
            ide = map_utilites.MapDataUtility.merge_dols(ide, sections)

        object_data = {}
        for section_name in ('objs', 'tobj'):
            for entry in ide.get(section_name, []):
                object_data[entry.id] = entry

        if not object_data:
            raise RuntimeError(
                "No IDE model definitions were found. Select the GTA game folder "
                "or choose a folder that also contains the map IDE files."
            )

        object_instances = []
        cull_instances = []
        for ipl_path in ipl_files:
            print("[Full Map] Reading IPL:", ipl_path)
            sections = map_utilites.MapDataUtility.read_file(
                ipl_path, definitions['structures'], definitions['IPL_aliases']
            )
            object_instances.extend(sections.get('inst', []))
            cull_instances.extend(sections.get('cull', []))

        self.model_cache = {}
        self.col_index = {}
        self.dff_collections = {}
        self.col_files = []
        self.object_instances_collection = None
        self.mesh_collection = None
        self.collision_collection = None
        self.cull_collection = None
        self.settings = settings
        self.dff_folder = bpy.path.abspath(settings.full_dff_folder)
        txd_importer.export_directory = os.path.join(
            os.path.dirname(bpy.data.filepath) if bpy.data.filepath else self.dff_folder,
            "Textures"
        )
        self.map_section = os.path.basename(os.path.normpath(ipl_folder)) + " - Full Map"
        self.object_instances = object_instances
        self.object_data = object_data
        self.cull_instances = cull_instances if settings.load_cull else []

        if settings.load_collisions and os.path.isdir(self.dff_folder):
            col_files_all = [name for name in os.listdir(self.dff_folder)
                             if name.lower().endswith('.col')]
            for instance in object_instances:
                obj_data = object_data.get(instance.id)
                if obj_data is None or not hasattr(obj_data, 'filename'):
                    continue
                prefix = obj_data.filename.split('/')[-1][:-4].lower()
                for filename in col_files_all:
                    if filename.lower().startswith(prefix) and filename not in self.col_files:
                        if not bpy.data.collections.get(filename):
                            self.col_files.append(filename)

        self.init_debug_log("Full Map: %s" % ipl_folder)
        self.debug_log("load_collisions = %s" % settings.load_collisions)
        self.debug_log("dff_folder      = %s" % self.dff_folder)
        self.debug_log("instancias IPL  = %d" % len(object_instances))
        self.debug_log(".col a importar = %d %s" % (len(self.col_files), self.col_files[:5]))
        print("[Full Map] IPL files:", len(ipl_files))
        print("[Full Map] IDE files:", len(ide_paths))
        print("[Full Map] Instances:", len(object_instances))
        return self

    @staticmethod
    def apply_transformation_to_object(obj, inst):
        obj.location.x = float(inst.posX)
        obj.location.y = float(inst.posY)
        obj.location.z = float(inst.posZ)

        obj.rotation_mode = 'QUATERNION'
        obj.rotation_quaternion.w = -float(inst.rotW)
        obj.rotation_quaternion.x = float(inst.rotX)
        obj.rotation_quaternion.y = float(inst.rotY)
        obj.rotation_quaternion.z = float(inst.rotZ)

        if hasattr(inst, 'scaleX'):
            obj.scale.x = float(inst.scaleX)
        if hasattr(inst, 'scaleY'):
            obj.scale.y = float(inst.scaleY)
        if hasattr(inst, 'scaleZ'):
            obj.scale.z = float(inst.scaleZ)

#######################################################
def load_map(settings):
    map_importer.load_map(settings)

    return map_importer
