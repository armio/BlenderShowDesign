"""BlenderShowDesign Gear: inspect, total and connect the gear placed from the open library."""


# Blender's modules are imported in these two only, so that `core` imports without Blender.
def register():
    from . import ops_connect, ops_detail, ops_refresh, panel

    ops_connect.register()
    ops_detail.register()
    ops_refresh.register()
    panel.register()


def unregister():
    from . import library, ops_connect, ops_detail, ops_refresh, panel

    panel.unregister()
    ops_refresh.unregister()
    ops_detail.unregister()
    ops_connect.unregister()
    library.clear_cache()
