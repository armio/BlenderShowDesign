"""BlenderShowDesign Gear: inspect, total and connect the gear placed from the open library."""


# Blender's modules are imported in these two only, so that `core` imports without Blender.
def register():
    from . import ops_connect, panel

    ops_connect.register()
    panel.register()


def unregister():
    from . import library, ops_connect, panel

    panel.unregister()
    ops_connect.unregister()
    library.clear_cache()
