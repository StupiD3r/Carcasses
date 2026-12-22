shader_type spatial;
// Sea: clear at the shore, darker with depth, a thin line of foam where it meets land.
render_mode specular_schlick_ggx;

uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform vec3 shallow : source_color = vec3(0.36, 0.46, 0.43);
uniform vec3 deep : source_color = vec3(0.11, 0.19, 0.22);

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float d = texture(depth_tex, SCREEN_UV).r;
	vec4 v = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, d, 1.0);
	float depth = max(VERTEX.z - v.z / v.w, 0.0);
	vec2 p = world.xz;
	float calm = 1.0 - smoothstep(30.0, 160.0, length(VERTEX));
	vec2 slope = vec2(cos(p.x * 0.9 + TIME * 1.1 + sin(p.y * 0.5)) + 0.6 * cos(p.x * 2.3 - p.y * 1.7 + TIME * 1.9),
			cos(p.y * 1.1 - TIME * 0.9 + sin(p.x * 0.6)) + 0.6 * cos(p.y * 2.7 + p.x * 1.3 - TIME * 1.7));
	NORMAL = normalize((VIEW_MATRIX * vec4(normalize(vec3(slope.x * 0.045 * calm, 1.0, slope.y * 0.045 * calm)), 0.0)).xyz);
	float foam = smoothstep(0.55, 0.0, depth + 0.16 * sin(p.x * 1.4 + p.y * 1.1 + TIME * 1.4));
	ALBEDO = mix(mix(shallow, deep, clamp(depth / 7.0, 0.0, 1.0)), vec3(0.72, 0.72, 0.66), foam * 0.7);
	ALPHA = clamp(0.45 + depth * 0.16 + foam * 0.3, 0.0, 0.96);
	ROUGHNESS = mix(0.16, 0.8, foam);
	SPECULAR = 0.45;
}
