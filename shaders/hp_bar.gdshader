shader_type spatial;
// Enemy health bar: always faces you. The pale part is what the last hits took, and drains after.
render_mode unshaded, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

instance uniform float fill = 1.0;
instance uniform float trail = 1.0;
instance uniform float fade = 1.0;
instance uniform float elite = 0.0;

void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
}

void fragment() {
	vec2 edge = vec2(0.018, 0.16);
	float x = (UV.x - edge.x) / (1.0 - edge.x * 2.0);
	bool inside = x >= 0.0 && x <= 1.0 && UV.y > edge.y && UV.y < 1.0 - edge.y;
	vec3 c = vec3(0.015);
	float a = 0.75;
	if (inside) {
		if (x < fill) {
			c = mix(vec3(0.55, 0.045, 0.03), vec3(0.75, 0.42, 0.05), elite) * (UV.y < 0.45 ? 1.25 : 0.9);
			a = 1.0;
		} else if (x < trail) {
			c = vec3(0.85, 0.78, 0.65);
			a = 1.0;
		} else {
			c = vec3(0.05);
		}
	}
	ALBEDO = c;
	ALPHA = a * fade;
}
