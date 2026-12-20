extends SceneTree
## Run with a graphical rendering driver in an isolated copy of the project.
## -- res://scene.tscn /absolute/preview.png x z size pitch yaw hero [hero_y]

const WORLD := "res://scenes/overworld_root.tscn"
const HERO := "res://art/prefabs/hero_debugger.tscn"


# A scene can still instantiate after a script or shader fails to compile.
class RenderErrors extends Logger:
	var failed := false

	func _log_error(_function: String, _file: String, _line: int, _code: String,
			_reason: String, _notify: bool, kind: int, _traces: Array[ScriptBacktrace]) -> void:
		if kind != ERROR_TYPE_WARNING:
			failed = true


var errors := RenderErrors.new()


func _initialize() -> void:
	OS.add_logger(errors)
	_render.call_deferred()


func _finalize() -> void:
	OS.remove_logger(errors)


func _fail(reason: String) -> void:
	printerr("preview: ", reason)
	quit(1)


func _instantiate(path: String) -> Node:
	if not ResourceLoader.exists(path):
		return null
	var resource := ResourceLoader.load(path)
	if resource is PackedScene and resource.can_instantiate():
		return resource.instantiate()
	if resource is Mesh:
		var model := MeshInstance3D.new()
		model.mesh = resource
		return model
	return null


func _add_world_lighting() -> bool:
	# Extract just the authored lighting without starting the HUD, player or story.
	var world := _instantiate(WORLD)
	if world == null:
		return false
	var environment := world.get_node_or_null("WorldEnvironment") as WorldEnvironment
	var sun := world.get_node_or_null("SunLight") as DirectionalLight3D
	if environment == null or environment.environment == null or sun == null:
		world.free()
		return false
	for light in [environment, sun]:
		light.owner = null
		world.remove_child(light)
		root.add_child(light)
	world.free()
	return true


func _render() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() not in [8, 9]:
		_fail("expected -- res://scene.tscn /absolute/preview.png x z size pitch yaw hero [hero_y]")
		return
	var path := args[0]
	var output := args[1]
	if not path.begins_with("res://") or ".." in path.split("/"):
		_fail("expected a project resource path, got " + path)
		return
	if not output.is_absolute_path() or "://" in output or output.get_extension().to_lower() != "png":
		_fail("expected an absolute PNG file path, got " + output)
		return
	for i in range(2, args.size()):
		if not args[i].is_valid_float() or not is_finite(float(args[i])):
			_fail("invalid numeric argument " + args[i])
			return
	var x := float(args[2])
	var z := float(args[3])
	var size := float(args[4])
	var pitch := float(args[5])
	var yaw := float(args[6])
	var hero_y := float(args[8]) if args.size() > 8 else 0.055
	if size <= 0 or pitch <= 0 or pitch > 90 or args[7] not in ["0", "1"]:
		_fail("expected size > 0, pitch in (0, 90] degrees and hero 0 or 1")
		return
	if DisplayServer.get_name() == "headless":
		_fail("a graphical display is required. Remove --headless")
		return
	if path != WORLD and not _add_world_lighting():
		_fail("missing WorldEnvironment or SunLight in " + WORLD)
		return
	var scene := _instantiate(path)
	if scene == null:
		_fail("could not instantiate scene or mesh " + path)
		return
	root.add_child(scene)
	if args[7] == "1":
		var hero := _instantiate(HERO) as Node3D
		if hero == null:
			_fail("could not load reference model " + HERO)
			return
		hero.position = Vector3(x, hero_y, z)
		hero.rotation_degrees.y = 30.0
		# Only the visual prefab. The group lets the foreground shader see it.
		hero.add_to_group("player")
		root.add_child(hero)

	var camera := Camera3D.new()
	root.add_child(camera)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = size
	camera.rotation_degrees = Vector3(-pitch, yaw, 0)
	var distance := maxf(32.0, size * 1.5)
	camera.position = Vector3(x, hero_y + 0.495, z) + camera.basis.z * distance
	camera.near = 0.1
	camera.far = maxf(200.0, distance * 2.0)
	camera.make_current()
	for i in 14:
		await process_frame
	await RenderingServer.frame_post_draw
	if errors.failed or not camera.is_current():
		_fail("scene or rendering error for " + path)
		return
	var image := root.get_texture().get_image()
	if image == null or image.is_empty():
		_fail("viewport returned no image")
		return
	var result := DirAccess.make_dir_recursive_absolute(output.get_base_dir())
	if result == OK:
		result = image.save_png(output)
	if result != OK:
		_fail("cannot write %s (%s)" % [output, error_string(result)])
		return
	print("Saved %s (%dx%d) draw_calls=%d primitives=%d" % [
		output, image.get_width(), image.get_height(),
		Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
		Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)])
	quit(0)
