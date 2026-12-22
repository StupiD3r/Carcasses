shader_type spatial;
// Ground: colours painted per vertex (sRGB), broken up with fine noise.

varying vec3 world;

float hash(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = world.xz + world.y * 0.6;
	float near = 1.0 - smoothstep(10.0, 45.0, length(VERTEX));
	float n = noise(p * 0.7) * 0.5 + noise(p * 2.9) * 0.3 + mix(0.5, noise(p * 13.0), near) * 0.2;
	// Anti-aliasing can push edge values just outside 0..1, and negatives turn into glowing specks.
	ALBEDO = pow(clamp(COLOR.rgb, 0.0, 1.0), vec3(2.2)) * mix(0.68, 1.32, n);
	ROUGHNESS = 1.0;
	SPECULAR = 0.05;
}
