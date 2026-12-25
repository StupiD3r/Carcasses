extends StaticBody3D
## Something at a mission site you can look at and use.

var missions
var what := ""
var index := 0


func get_prompt() -> String:
	return missions.prompt_for(self)


func interact(_player: Node) -> void:
	missions.use(self)
