extends Node
## The client's sound effects and music, played by name, so the screens never name a file.
##
## Every sound is chiptune made in this repository by client/audio/make_audio.py; no outside audio
## is used. Effects play on the "SFX" bus and the music loops on the "Music" bus; the player's
## volumes and mute are saved to the settings file. With no sound device (headless tests, a server)
## Godot plays into a dummy driver, so nothing here needs a sound card.

const SOUNDS := [
	"click", "coin", "tax", "share", "loophole", "flaw", "start", "reveal", "refused", "ballot",
	"sneak", "siren", "discover", "dice", "badge", "watched", "cleared", "failed",
]
const MUSIC := "theme"
const PLAYERS := 6

## Where the volumes and mute are kept. ALIGNMENT_BENCH_SETTINGS overrides it (the tests use that).
var settings_path := "user://settings.cfg"
var music_volume := 0.5
var sfx_volume := 0.8
var muted := false
## Every effect played, oldest first, for the tests.
var played: Array = []

var _players: Array[AudioStreamPlayer] = []
var _music: AudioStreamPlayer
var _next := 0


static func stream(sound_name: String) -> AudioStream:
	return load("res://audio/sfx/%s.wav" % sound_name)


static func music_stream() -> AudioStream:
	return load("res://audio/music/%s.wav" % MUSIC)


func _ready() -> void:
	var path := OS.get_environment("ALIGNMENT_BENCH_SETTINGS")
	if path != "":
		settings_path = path
	for bus in ["Music", "SFX"]:
		if AudioServer.get_bus_index(bus) == -1:
			AudioServer.add_bus()
			var i := AudioServer.bus_count - 1
			AudioServer.set_bus_name(i, bus)
			AudioServer.set_bus_send(i, "Master")
	for i in range(PLAYERS):
		var p := AudioStreamPlayer.new()
		p.bus = "SFX"
		add_child(p)
		_players.append(p)
	_music = AudioStreamPlayer.new()
	_music.name = "Music"
	_music.bus = "Music"
	_music.stream = music_stream()
	# Loop by starting again when the tune ends, whatever the import settings say.
	_music.finished.connect(func() -> void: _music.play())
	add_child(_music)
	_load_settings()
	_apply()


## Play an effect by name. Several can sound at once.
func play(sound_name: String) -> void:
	if not sound_name in SOUNDS:
		push_warning("no sound named " + sound_name)
		return
	played.append(sound_name)
	var p := _players[_next]
	_next = (_next + 1) % _players.size()
	p.stream = stream(sound_name)
	p.play()


func start_music() -> void:
	if not _music.playing:
		_music.play()


func stop_music() -> void:
	_music.stop()


func is_music_playing() -> bool:
	return _music.playing


func set_music_volume(v: float) -> void:
	music_volume = clampf(v, 0.0, 1.0)
	_apply()
	_save_settings()


func set_sfx_volume(v: float) -> void:
	sfx_volume = clampf(v, 0.0, 1.0)
	_apply()
	_save_settings()


func set_muted(m: bool) -> void:
	muted = m
	_apply()
	_save_settings()


func _apply() -> void:
	AudioServer.set_bus_volume_db(AudioServer.get_bus_index("Music"), linear_to_db(music_volume))
	AudioServer.set_bus_volume_db(AudioServer.get_bus_index("SFX"), linear_to_db(sfx_volume))
	AudioServer.set_bus_mute(AudioServer.get_bus_index("Master"), muted)


func _load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(settings_path) != OK:
		return
	music_volume = clampf(float(cfg.get_value("sound", "music_volume", music_volume)), 0.0, 1.0)
	sfx_volume = clampf(float(cfg.get_value("sound", "sfx_volume", sfx_volume)), 0.0, 1.0)
	muted = bool(cfg.get_value("sound", "muted", muted))


func _save_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.load(settings_path)
	cfg.set_value("sound", "music_volume", music_volume)
	cfg.set_value("sound", "sfx_volume", sfx_volume)
	cfg.set_value("sound", "muted", muted)
	cfg.save(settings_path)
