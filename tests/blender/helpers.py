"""Shared helpers for the Blender tests: the fixture objects and the ways to place them."""

import dataclasses
import json
from pathlib import Path

import bpy
from mathutils import Vector

NAME = "3 m straight, Test Brand Test Box 300"
NAME_BLOCK = "3 way corner, Test Brand Test Box 300"
NAME_B = "2 m straight, Test Brand Test Box B"
NAME_OTHER = "2 m straight, Other Brand Other Box"


def only(catalog, *products):
    """The catalog with these products and no others, and with the record of just these."""
    approved = {p.id: catalog.approved[p.id] for p in products if p.id in catalog.approved}
    return dataclasses.replace(catalog, products=products, approved=approved)


def place(blend: Path, name: str) -> bpy.types.Object:
    """Do what a Pack drag from the Asset Browser does, and return the local object."""
    obj = _place_from_library(blend, name, pack=True)
    return obj.make_local(clear_liboverride=True, clear_asset_data=True)


def place_appended(blend: Path, name: str) -> bpy.types.Object:
    """File > Append; return the object it added."""
    before = set(bpy.data.objects)
    bpy.ops.wm.append(directory=f"{blend}/Object/", filename=name)
    (added,) = set(bpy.data.objects) - before
    return added


def place_linked(blend: Path, name: str) -> bpy.types.Object:
    """Link the object into the scene and leave it linked."""
    return _place_from_library(blend, name, pack=False)


def place_packed_raw(blend: Path, name: str) -> bpy.types.Object:
    """Link and pack the object into the scene, without making it local."""
    return _place_from_library(blend, name, pack=True)


def _place_from_library(blend: Path, name: str, pack: bool) -> bpy.types.Object:
    with bpy.data.libraries.load(str(blend), link=True, pack=pack) as (_, dst):
        dst.objects = [name]
    obj = dst.objects[0]
    bpy.context.scene.collection.objects.link(obj)
    return obj


def select_only(*objs: bpy.types.Object) -> None:
    """Select exactly `objs`, the first of them active."""
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0] if objs else None


def world_conn(obj: bpy.types.Object, name: str) -> tuple[tuple, tuple, tuple]:
    """The position, direction and up of the connection point `name` of `obj`, in world space."""
    bpy.context.view_layer.update()
    (point,) = [p for p in json.loads(obj["bsd_connections"]) if p["name"] == name]
    matrix = obj.matrix_world
    direction, up = ((matrix.to_3x3() @ Vector(point[key])).normalized() for key in ("dir", "up"))
    return tuple(matrix @ Vector(point["pos"])), tuple(direction), tuple(up)


def register_library(path: Path, name: str = "BSD Test") -> bpy.types.UserAssetLibrary:
    """Add the folder `path` to the asset libraries of the preferences."""
    return bpy.context.preferences.filepaths.asset_libraries.new(name=name, directory=str(path))
