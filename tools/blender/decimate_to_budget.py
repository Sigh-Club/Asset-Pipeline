import bpy, sys, time
src, out, target = sys.argv[-3], sys.argv[-2], int(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in objs: o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
if len(objs) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
before = sum(len(p.vertices)-2 for p in ob.data.polygons)
t=time.time()
m = ob.modifiers.new("dec", 'DECIMATE'); m.decimate_type='COLLAPSE'
m.ratio = target / max(before, 1)
bpy.ops.object.modifier_apply(modifier=m.name)
after = sum(len(p.vertices)-2 for p in ob.data.polygons)
print(f"DEC before={before} after={after} {time.time()-t:.1f}s")
bpy.ops.wm.save_as_mainfile(filepath=out)
