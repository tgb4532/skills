extends SceneTree
## Reads worldkit.Mesh.dump() in a fresh, minimal project. No demo scenes or autoloads.

func _initialize() -> void:
	var f := FileAccess.open("res://meshes.bin", FileAccess.READ)
	if f == null:
		push_error("Missing meshes.bin")
		quit(1)
		return
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.albedo_color = Color(0.81, 0.81, 0.84)
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.roughness = 0.87
	mat.metallic_specular = 0.23
	var count := f.get_32()
	for i in count:
		var path := f.get_pascal_string()
		if not path.begins_with("res://") or path.simplify_path() != path or not path.ends_with(".res"):
			push_error("Invalid mesh path " + path)
			quit(1)
			return
		var mesh := ArrayMesh.new()
		var a := []
		a.resize(Mesh.ARRAY_MAX)
		var n := f.get_32()
		a[Mesh.ARRAY_VERTEX] = f.get_buffer(12 * n).to_vector3_array()
		a[Mesh.ARRAY_NORMAL] = f.get_buffer(12 * n).to_vector3_array()
		a[Mesh.ARRAY_COLOR] = f.get_buffer(16 * n).to_color_array()
		a[Mesh.ARRAY_INDEX] = f.get_buffer(f.get_32() * 4).to_int32_array()
		if f.get_error() != OK or n == 0 or a[Mesh.ARRAY_INDEX].is_empty():
			push_error("Empty or incomplete mesh " + path)
			quit(1)
			return
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
		if mesh.get_surface_count() != 1:
			push_error("Cannot build surface " + path)
			quit(1)
			return
		mesh.surface_set_material(0, mat)
		if ResourceSaver.save(mesh, path, ResourceSaver.FLAG_COMPRESS) != OK:
			push_error("Cannot write " + path)
			quit(1)
			return
	print("Baked ", count, " meshes")
	quit()
