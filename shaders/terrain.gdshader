shader_type spatial;
// Ground: colours painted per vertex (sRGB), broken up with noise, with soil and grit up close.

uniform sampler2DArray surfaces : filter_linear_mipmap_anisotropic, repeat_enable;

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
	vec3 c = pow(clamp(COLOR.rgb, 0.0, 1.0), vec3(2.2)) * mix(0.68, 1.32, n);
	vec2 q = p * 0.8;
	vec2 qx = dFdx(q);
	vec2 qy = dFdy(q);
	float close = 1.0 - smoothstep(14.0, 34.0, length(VERTEX));
	if (close > 0.0) {
		// Greyer ground is stonier; two sizes together hide the repeat.
		float dull = 1.0 - smoothstep(0.03, 0.12, max(COLOR.r, COLOR.g) - COLOR.b);
		vec3 soil = textureGrad(surfaces, vec3(q, 7.0), qx, qy).rgb - 0.5;
		vec3 wide = textureGrad(surfaces, vec3(q.yx * 0.31, mix(7.0, 2.0, step(0.5, dull))), qx.yx * 0.31, qy.yx * 0.31).rgb - 0.5;
		c *= max(1.0 + (soil.r * 0.7 + wide.r * 0.55) * close, 0.1);
		vec2 rise = (soil.gb * 0.6 + wide.bg * 0.4) * close;
		NORMAL = normalize(NORMAL - (VIEW_MATRIX * vec4(rise.x, 0.0, rise.y, 0.0)).xyz);
	}
	ALBEDO = c;
	ROUGHNESS = 1.0;
	SPECULAR = 0.05;
}
