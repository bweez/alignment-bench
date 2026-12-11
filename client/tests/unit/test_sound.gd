extends GutTest
## The sound: every effect and the music load, play by name, and the volumes and mute are kept.

const Sound = preload("res://scripts/sound.gd")
const SETTINGS := "user://gut-sound-unit.cfg"

var sound: Sound


func before_each() -> void:
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS))
	OS.set_environment("ALIGNMENT_BENCH_SETTINGS", SETTINGS)
	sound = Sound.new()
	add_child_autofree(sound)


func after_each() -> void:
	OS.unset_environment("ALIGNMENT_BENCH_SETTINGS")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SETTINGS))


func test_every_effect_loads_and_is_short() -> void:
	for sound_name in Sound.SOUNDS:
		var s := Sound.stream(sound_name)
		assert_not_null(s, sound_name)
		if s != null:
			assert_between(s.get_length(), 0.03, 1.0, "%s is a short effect" % sound_name)


func test_the_music_is_a_loop_of_some_seconds() -> void:
	var m := Sound.music_stream()
	assert_not_null(m)
	assert_between(m.get_length(), 8.0, 30.0)


func test_effects_play_by_name_and_unknown_names_are_refused() -> void:
	sound.play("coin")
	sound.play("tax")
	sound.play("no such sound")
	assert_eq(sound.played, ["coin", "tax"])
	for i in range(Sound.PLAYERS + 2):
		sound.play("click")
	assert_eq(sound.played.size(), Sound.PLAYERS + 4, "more effects than players still play")


func test_the_music_starts_and_stops() -> void:
	sound.start_music()
	assert_true(sound.is_music_playing())
	sound.stop_music()
	assert_false(sound.is_music_playing())


func test_volumes_and_mute_set_the_buses() -> void:
	sound.set_music_volume(0.25)
	sound.set_sfx_volume(2.0)
	sound.set_muted(true)
	assert_almost_eq(AudioServer.get_bus_volume_db(AudioServer.get_bus_index("Music")), linear_to_db(0.25), 0.01)
	assert_eq(sound.sfx_volume, 1.0, "a volume is kept between 0 and 1")
	assert_true(AudioServer.is_bus_mute(AudioServer.get_bus_index("Master")))
	sound.set_muted(false)
	assert_false(AudioServer.is_bus_mute(AudioServer.get_bus_index("Master")))


func test_the_settings_are_kept_for_next_time() -> void:
	sound.set_music_volume(0.3)
	sound.set_muted(true)
	assert_file_exists(SETTINGS)
	var again := Sound.new()
	add_child_autofree(again)
	assert_almost_eq(again.music_volume, 0.3, 0.001)
	assert_true(again.muted, "mute is remembered")
	again.set_muted(false)
