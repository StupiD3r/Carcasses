shader_type spatial;
// Glowing outline: gold for elites, a faint moonlit edge for everyone else. Strongest at the silhouette, clear in the middle.
render_mode unshaded, blend_add, depth_draw_never, shadows_disabled;

uniform vec3 color : source_color = vec3(1.0, 0.6, 0.12);
uniform float pulse = 0.15;

void fragment() {
	float edge = pow(1.0 - clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), 2.5);
	ALBEDO = color * (edge * 1.6 + 0.02) * (1.0 - pulse + pulse * sin(TIME * 4.0));
}
