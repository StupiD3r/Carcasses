// What things are made of. The colour comes from the model as before; on top go grain, weave and grit
// from one stack of eight textures. art/surfaces.py gives every corner its place on its own part (the
// third number runs along the grain) and which of the eight it is.

uniform vec3 tint = vec3(1.0);         // linear, times the corner's colour
uniform float roughness = 0.95;
uniform float metallic = 0.0;
uniform vec3 glow = vec3(0.0);
uniform float fine = 1.0;              // more than 1 for things held up close
uniform sampler2DArray surfaces : filter_linear_mipmap_anisotropic, repeat_enable;

//                             plain bark wood stone metal cloth skin leather ground
const float TILES[9] = float[](1.0, 1.1, 1.3, 0.9, 1.4, 5.0, 3.6, 6.0, 0.8);        // to the metre
const float TONE[9] = float[](0.0, 1.25, 0.95, 0.85, 0.5, 0.75, 0.6, 0.55, 0.8);   // how much it shades the colour
const float RELIEF[9] = float[](0.0, 1.0, 0.45, 0.8, 0.3, 0.55, 0.3, 0.5, 0.8);      // how much it catches the light
const float SHINE[9] = float[](0.0, 0.0, 0.1, 0.1, 0.45, 0.0, 0.15, 0.3, 0.0);      // how much that varies

varying vec3 spot;
varying flat int kind;

void vertex() {
	spot = CUSTOM0.xyz;
	kind = clamp(int(CUSTOM0.w + 0.5), 0, 8);
}

void fragment() {
	// Anti-aliasing can push edge values just outside 0..1, and negatives turn into glowing specks.
	vec3 c = clamp(COLOR.rgb, 0.0, 1.0) * tint;
	float rough = roughness;
	float near = 1.0 - smoothstep(16.0, 32.0, length(VERTEX));
	vec3 px = dFdx(spot);
	vec3 py = dFdy(spot);
	if (kind > 0 && near > 0.0) {
		float tiles = TILES[kind] * fine;
		vec3 p = spot * tiles;
		vec3 dx = px * tiles;
		vec3 dy = py * tiles;
		float layer = float(kind - 1);
		vec3 side = abs(cross(px, py));
		side = pow(side / max(max(side.x, side.y), max(side.z, 1e-12)), vec3(6.0));
		side /= side.x + side.y + side.z;
		float tone = 0.0;
		vec3 rise = vec3(0.0);
		if (side.x > 0.02) {
			vec3 t = textureGrad(surfaces, vec3(p.yz, layer), dx.yz, dy.yz).rgb - 0.5;
			tone += t.r * side.x;
			rise.yz += t.gb * side.x;
		}
		if (side.y > 0.02) {
			vec3 t = textureGrad(surfaces, vec3(p.xz, layer), dx.xz, dy.xz).rgb - 0.5;
			tone += t.r * side.y;
			rise.xz += t.gb * side.y;
		}
		if (side.z > 0.02) {
			vec3 t = textureGrad(surfaces, vec3(p.xy, layer), dx.xy, dy.xy).rgb - 0.5;
			tone += t.r * side.z;
			rise.xy += t.gb * side.z;
		}
		c *= max(1.0 + tone * 2.0 * TONE[kind] * near, 0.1);
		rough = clamp(rough - tone * SHINE[kind] * near, 0.15, 1.0);
		// Tilt the light by how the surface rises across the screen.
		vec3 vx = dFdx(VERTEX);
		vec3 vy = dFdy(VERTEX);
		vec3 r1 = cross(vy, NORMAL);
		vec3 r2 = cross(NORMAL, vx);
		float det = dot(vx, r1);
		vec3 lean = sign(det) * (dot(rise, px) * r1 + dot(rise, py) * r2) * RELIEF[kind] * near * 1.6;
		vec3 n = abs(det) * NORMAL - lean;
		if (dot(n, n) > 1e-20) {
			NORMAL = normalize(n);
		}
	}
	ALBEDO = c;
	ROUGHNESS = rough;
	METALLIC = metallic;
	EMISSION = glow;
}
