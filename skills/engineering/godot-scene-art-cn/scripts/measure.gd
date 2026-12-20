extends SceneTree
## -- /absolute/bounds.json [res://directory ...]
## Each value is [min.x, min.y, min.z, size.x, size.y, size.z] in Godot units.

const DEFAULT_DIRS := ["res://art/packs", "res://art/kit", "res://art/prefabs"]
const EXTENSIONS := ["glb", "gltf", "fbx", "tscn", "scn", "obj", "mesh", "res"]

var measurements := {}
var bounds := AABB()
var has_geometry := false


func _visit(node: Node, parent_transform: Transform3D) -> void:
	var placement := Transform3D.IDENTITY
	if node is Node3D:
		placement = node.transform if node.top_level else parent_transform * node.transform
	if (node is MeshInstance3D and node.mesh != null) or (node is MultiMeshInstance3D and node.multimesh != null):
		var box: AABB = placement * node.get_aabb()
		bounds = bounds.merge(box) if has_geometry else box
		has_geometry = true
	for child in node.get_children():
		_visit(child, placement)


func _measure(path: String) -> bool:
	var resource := ResourceLoader.load(path)
	if resource == null:
		printerr("measure: could not load ", path)
		return false
	if resource is Mesh:
		bounds = resource.get_aabb()
	elif resource is PackedScene:
		# Keep the hierarchy outside the active SceneTree to avoid running _ready.
		var instance: Node = resource.instantiate()
		if instance == null:
			printerr("measure: could not instantiate ", path)
			return false
		has_geometry = false
		_visit(instance, Transform3D.IDENTITY)
		instance.free()
		if not has_geometry:
			return true
	else:
		return true  # A .res file may also be a material or other non-mesh resource.
	var p := bounds.position
	var s := bounds.size
	measurements[path] = [p.x, p.y, p.z, s.x, s.y, s.z].map(func(v): return snappedf(v, 0.001))
	return true


func _scan(path: String) -> bool:
	var directory := DirAccess.open(path)
	if directory == null:
		printerr("measure: cannot open ", path, " (", error_string(DirAccess.get_open_error()), ")")
		return false
	for file in directory.get_files():
		var asset := path.path_join(file)
		if file.get_extension().to_lower() in EXTENSIONS and not measurements.has(asset):
			if not _measure(asset):
				return false
	for child in directory.get_directories():
		if not directory.is_link(child) and not _scan(path.path_join(child)):
			return false
	return true


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.is_empty() or not args[0].is_absolute_path() or "://" in args[0] or args[0].get_extension().to_lower() != "json":
		printerr("measure: expected -- /absolute/bounds.json [res://directory ...]")
		quit(1)
		return
	var output := args[0]
	var directories := args.slice(1) if args.size() > 1 else PackedStringArray(DEFAULT_DIRS)
	for path in directories:
		if not path.begins_with("res://") or ".." in path.split("/"):
			printerr("measure: expected a project directory, got ", path)
			quit(1)
			return
		if not _scan(path.simplify_path()):
			quit(1)
			return
	if measurements.is_empty():
		printerr("measure: found no measurable 3D assets in ", directories)
		quit(1)
		return
	var result := DirAccess.make_dir_recursive_absolute(output.get_base_dir())
	if result != OK:
		printerr("measure: cannot create directory for ", output, " (", error_string(result), ")")
		quit(1)
		return
	var file := FileAccess.open(output, FileAccess.WRITE)
	if file == null:
		printerr("measure: cannot open ", output, " (", error_string(FileAccess.get_open_error()), ")")
		quit(1)
		return
	var written := file.store_string(JSON.stringify(measurements, "\t") + "\n")
	file.close()
	if not written:
		printerr("measure: failed to write ", output)
		quit(1)
		return
	print("Measured %d assets in %s" % [measurements.size(), output])
	quit(0)
