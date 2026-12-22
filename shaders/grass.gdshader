shader_type spatial;
// Meadow grass. Each tuft takes the colour of the ground under it, and sinks away with distance.
render_mode cull_disabled;

uniform float fade_start = 34.0;
uniform float fade_end = 58.0;

varying float up;

void vertex() {
	vec3 root = MODEL_MATRIX[3].xyz;
	float keep = 1.0 - smoothstep(fade_start, fade_end, distance(root, CAMERA_POSITION_WORLD));
	up = UV.y;
	float gust = sin(TIME * 1.6 + root.x * 0.25 + root.z * 0.18) + 0.5 * sin(TIME * 3.7 + root.x * 1.3);
	VERTEX.xz += vec2(0.07, 0.045) * gust * up * up;
	VERTEX.y *= keep;
	NORMAL = vec3(0.0, 1.0, 0.0);
}

void fragment() {
	// Anti-aliasing can push edge values just outside 0..1, and negatives turn into glowing specks.
	vec3 c = clamp(COLOR.rgb, 0.0, 1.0);
	float tip = clamp(up, 0.0, 1.0);
	ALBEDO = c * mix(0.72, 1.35, tip);
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	BACKLIGHT = c * 0.35 * tip;
	ROUGHNESS = 1.0;
	SPECULAR = 0.05;
}
