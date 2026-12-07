#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform Uniforms {
    mat4 qt_Matrix;
    float qt_Opacity;
    float phase;
    float bandRadius;
} u;
layout(binding = 1) uniform sampler2D source;

void main() {
    vec4 glyph = texture(source, qt_TexCoord0);
    float center = mix(-u.bandRadius, 1.0 + u.bandRadius, u.phase);
    float light = 1.0 - smoothstep(0.0, u.bandRadius, abs(qt_TexCoord0.x - center));
    vec3 gold = vec3(1.0, 0.94, 0.76) * glyph.a;
    fragColor = vec4(mix(glyph.rgb, gold, 0.85 * light), glyph.a) * u.qt_Opacity;
}
