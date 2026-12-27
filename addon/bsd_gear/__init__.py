"""BlenderShowDesign Gear: inspect and total the gear placed from the open library."""


# Blender's modules are imported in these two only, so that `core` imports without Blender.
def register():
    from . import panel

    panel.register()


def unregister():
    from . import library, panel

    panel.unregister()
    library.clear_cache()
