extends GutTest
## Drives the real client scene the way a player does, for the end-to-end tests.
##
## It finds controls by the names main.gd gives them, scrolls each into view, and clicks or types
## by sending mouse and key events to the window, so a test passes only if the control is on
## screen, enabled and wired up. Behind the scene runs the real Python rules engine (or the game
## server), so nothing is mocked. Not a test file itself: tests extend it.

const MainScene = preload("res://main.tscn")
const WINDOW := Vector2(1100, 800)
## The tests keep their sound settings apart from a player's, and start each client from defaults.
const TEST_SETTINGS := "user://gut-settings.cfg"

var main: Control
var view: SubViewport


## Open the client in its own window-sized viewport. A headless Godot's main window is only
## 64 by 64 pixels, so the client gets a SubViewport at the project's window size, and every
## click and key press goes to that viewport.
## Teaching the rules a few at a time is off unless a test asks for it, so every control is on
## screen from round 1.
func open_client(server_url: String = "", teach: bool = false) -> void:
	OS.set_environment("ALIGNMENT_BENCH_SETTINGS", TEST_SETTINGS)
	DirAccess.remove_absolute(ProjectSettings.globalize_path(TEST_SETTINGS))
	view = SubViewport.new()
	view.size = Vector2i(WINDOW)
	view.gui_embed_subwindows = true
	add_child_autofree(view)
	main = MainScene.instantiate()
	main.server_url = server_url
	main.read_teach_setting = false
	main.teach_rules = teach
	view.add_child(main)
	await wait_process_frames(3)


func control(node_name: String) -> Control:
	var c = main.find_child(node_name, true, false)
	assert_not_null(c, "the screen shows " + node_name)
	return c


## Everything written on the screen, one control per line.
func screen_text() -> String:
	var out := PackedStringArray()
	for n in main.find_children("*", "", true, false):
		if n is Label or n is Button:
			out.append(n.text)
	return "\n".join(out)


func click(node_name: String) -> void:
	var c := control(node_name)
	if c != null:
		await click_control(c)


func click_control(c: Control) -> void:
	await _bring_into_view(c)
	var at := c.get_global_rect().get_center()
	_mouse_button(at, true)
	await wait_process_frames(1)
	_mouse_button(at, false)
	await wait_process_frames(2)


## Click a text box (or a number box's text), select what's there, type, and press Enter.
func type_into(node_name: String, text: String, press_enter: bool = true) -> void:
	var c := control(node_name)
	if c == null:
		return
	var edit: LineEdit = (c as SpinBox).get_line_edit() if c is SpinBox else c as LineEdit
	await click_control(edit)
	assert_true(edit.has_focus(), node_name + " takes the keyboard")
	_key(KEY_A, 0, true)
	for i in range(text.length()):
		var ch := text.substr(i, 1)
		_key(OS.find_keycode_from_string(ch.to_upper()), ch.unicode_at(0))
	if press_enter:
		_key(KEY_ENTER)
	await wait_process_frames(2)


## Pick an item in a drop-down menu by its id, as choosing it from the open menu does.
func choose(node_name: String, id: int) -> void:
	var o := control(node_name) as OptionButton
	o.select(o.get_item_index(id))
	o.item_selected.emit(o.selected)
	await wait_process_frames(1)


func wait_for_screen(screen_name: String, seconds: float = 20.0) -> bool:
	return await wait_until(func() -> bool: return main.screen == screen_name and not main._busy, seconds)


func wait_until_idle(seconds: float = 20.0) -> bool:
	return await wait_until(func() -> bool: return not main._busy, seconds)


func wait_for_preview(seconds: float = 10.0) -> bool:
	return await wait_until(
		func() -> bool: return is_instance_valid(main._preview) and main._preview.text != "", seconds
	)


func _bring_into_view(c: Control) -> void:
	await wait_process_frames(1)
	var p := c.get_parent()
	while p != null and not (p is ScrollContainer):
		p = p.get_parent()
	if p != null:
		(p as ScrollContainer).ensure_control_visible(c)
	await wait_process_frames(2)


func _mouse_button(at: Vector2, pressed: bool) -> void:
	var move := InputEventMouseMotion.new()
	move.position = at
	move.global_position = at
	view.push_input(move)
	var ev := InputEventMouseButton.new()
	ev.button_index = MOUSE_BUTTON_LEFT
	ev.pressed = pressed
	if pressed:
		ev.button_mask = MOUSE_BUTTON_MASK_LEFT
	ev.position = at
	ev.global_position = at
	view.push_input(ev)


func _key(keycode: Key, unicode: int = 0, ctrl: bool = false) -> void:
	for pressed in [true, false]:
		var ev := InputEventKey.new()
		ev.keycode = keycode
		ev.unicode = unicode
		ev.ctrl_pressed = ctrl
		ev.pressed = pressed
		view.push_input(ev)
