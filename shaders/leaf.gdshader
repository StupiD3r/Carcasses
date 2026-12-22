shader_type spatial;
// Foliage: vertex colours, soft normals on both sides, light showing through, and wind.
render_mode cull_disabled;

varying vec3 soft_normal;

void vertex() {
	vec3 w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float bend = 0.012 * max(VERTEX.y, 0.0);
	float t = TIME * 1.3;
	VERTEX.x += sin(t + w.x * 0.35 + w.z * 0.2) * bend + sin(t * 3.1 + w.y * 2.0 + w.x * 1.7) * 0.012;
	VERTEX.z += cos(t * 0.8 + w.z * 0.3) * bend * 0.7;
	soft_normal = normalize((MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	// Anti-aliasing can push edge values just outside 0..1, and negatives turn into glowing specks.
	vec3 c = clamp(COLOR.rgb, 0.0, 1.0);
	ALBEDO = c;
	NORMAL = normalize(soft_normal + vec3(0.0, 0.0, 0.0001));
	BACKLIGHT = c * 0.5;
	ROUGHNESS = 1.0;
	SPECULAR = 0.05;
}
