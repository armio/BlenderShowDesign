def test_supported_blender(bpy):
    assert (5, 2, 0) <= bpy.app.version < (5, 4, 0)
    assert bpy.app.background
    assert len(bpy.data.objects) == 0
