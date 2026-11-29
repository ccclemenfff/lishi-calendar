"use strict";

// Each material shades the full painting in its original coordinates. Input polygons
// belong to hit testing only. The fragment program never receives their geometry.
const paintingMaterials = {
  4: `
    vec2 quill = vec2(.838,.814);
    vec2 d = uv-quill;
    float tail = bell(uv,vec2(.906,.746),vec2(.060,.075));
    float wind = sin(t*PI)*sin(t*PI*1.15+.24);
    float turn = .20*wind*tail;
    vec2 blown = quill + mat2(cos(turn),-sin(turn),sin(turn),cos(turn))*d;
    vec3 ink = pigment(blown);
    float gold = ease(.04,.27,ink.r-ink.b);
    float eyes = tail*ease(.13,.55,ink.g);
    float sweep = exp(-8.*abs(atan(d.y,d.x)+2.0-t*3.4-angle*.2));
    return ink + gold*eyes*(.10+.46*sweep)*pulse*vec3(.55,.48,.08);
  `,
  5: `
    float travel = ease(.025,.39,t);
    float lip = clamp(camera.x+camera.z*.91,.54,.87);
    float drop = ease(.39,.47,t);
    float beadY = .543-.072*sin(travel*1.7);
    vec2 bead = vec2(mix(.33,lip,travel) + .04*drop, mix(beadY,.63,drop*drop));
    float scale = ease(0.,.065,t)*(1.-ease(.458,.477,t));
    vec2 ground = vec2(lip+.04,.63);
    float age = clamp((t-.47)/.50,0.,1.);
    vec2 delta = (uv-ground)*vec2(1.,2.9);
    float dist = length(delta);
    float ring = sin(145.*(dist-age*.48))*exp(-15.*abs(dist-age*.48))
                * sin(PI*age)*ease(.43,.67,uv.y);
    vec2 refractWater = ring*normalize(delta+vec2(.0001))*.007;
    float load=bell(uv,bead,vec2(.14,.09))*sin(travel*PI)*pulse;
    vec3 ink = pigment(uv+refractWater-vec2(.0015,.008)*load);
    {
      vec2 ball = (uv-bead)*aspect;
      float r = .013*scale;
      float shell = 1.-ease(r*.87,r+.00001,length(ball));
      vec3 lens = pigment(bead+(uv-bead)*.55);
      float gleam = exp(-length(ball+vec2(r*.32,r*.4))/max(.0001,r*.19));
      ink = mix(ink,lens*vec3(.86,1.02,.98)+.85*gleam,shell*ease(0.,.09,scale));
    }
    return ink + ring*.085*vec3(.77,1.,.87);
  `,
  6: `
    vec3 glass = pigment(uv);
    float angleOfLight = .74 + .10*angle;
    float sun = exp(-5.5*pow((uv.x+angleOfLight*uv.y)-(-.35+t*2.22),2.))*pulse;
    float lead = ease(.12,.53,luma(glass));
    vec3 transmission = glass*glass;
    vec3 adjacent = pigment(uv+vec2(-.017,.020)*sun);
    return glass*(1.-.16*pulse*(1.-sun)) +
      sun*lead*(vec3(.27,.20,.085)+transmission*.32+adjacent*.11);
  `,
  7: `
    vec2 wick=vec2(.809,.112);
    float flame=ease(.10,.39,t);
    float flicker=.93+.045*sin(t*45.)+.025*sin(t*71.);
    vec3 oil=pigment(uv);
    float book=bell(uv,vec2(.485,.457),vec2(.45,.24));
    float falloff=1./(1.+10.*dot((uv-wick)*aspect,(uv-wick)*aspect));
    float ridges=luma(pigment(uv+texel*1.8))-luma(pigment(uv-texel*1.8));
    float gild=ease(.28,.88,luma(oil))*(.75+2.8*max(0.,ridges));
    float spine=uv.x-(.40+.47*(uv.y-.25));
    float shade=exp(-abs(spine+.012)*52.)*book;
    float illumination=(.12+.87*falloff+.52*book*gild)*(1.-.63*shade);
    oil *= vec3(1.)-flame*vec3(.055,.108,.17);
    oil += vec3(.48,.236,.060)*illumination*flame*flicker;
    oil += vec3(.19,.10,.025)*bell(uv,vec2(.74,.80),vec2(.26,.10))*flame;
    vec2 f=(uv-wick)*aspect;
    f.x += (.0025*sin(t*39.)+.002*angle)*clamp(-f.y/.041,0.,1.);
    float height=(.035+.004*sin(t*29.))*flame;
    float a=clamp(-f.y/max(.0001,height),0.,1.);
    float width=.0085*pow(max(0.,sin(PI*pow(a,.67))),.78)*flame;
    float body=(1.-ease(width*.55,width+.0006,abs(f.x)))*step(0.,-f.y)*step(-f.y,height);
    float halo=exp(-length(f+vec2(0.,.013*flame))*37.);
    oil+=flame*halo*vec3(.47,.20,.045);
    return mix(oil,mix(vec3(1.,.57,.13),vec3(1.,.96,.70),1.-a),body*flame);
  `,

};

function createPigmentSurface(canvas) {
  const gl = canvas.getContext("webgl", { alpha: false, antialias: false, depth: false, stencil: false });
  if (!gl) return null;
  const vertex =
    "attribute vec2 point; varying vec2 screen; void main(){screen=vec2(point.x,-point.y)*.5+.5;gl_Position=vec4(point,0.,1.);}";
  const common = `
    precision highp float;
    varying vec2 screen;
    uniform sampler2D original;
    uniform vec4 camera;
    uniform vec2 aspect, texel;
    uniform vec4 plate;
    uniform float t, angle;
    const float PI=3.14159265, TAU=6.28318531;
    float ease(float a,float b,float v){return smoothstep(a,b,v);}
    vec3 pigment(vec2 uv){uv=(uv-plate.xy)/plate.zw;return texture2D(original,clamp(uv,0.,1.)).rgb;}
    float luma(vec3 c){return dot(c,vec3(.299,.587,.114));}
    float bell(vec2 p,vec2 center,vec2 radius){vec2 d=(p-center)/radius;return exp(-dot(d,d));}
    float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
    float noise(vec2 p){vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
      return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
    vec3 develop(vec2 uv){float pulse=sin(t*PI);
  `;
  let program, texture, buffer, uniforms;
  function shader(type, code) {
    const s = gl.createShader(type);
    gl.shaderSource(s, code);
    gl.compileShader(s);
    if (gl.getShaderParameter(s, gl.COMPILE_STATUS)) return s;
    const message = gl.getShaderInfoLog(s);
    gl.deleteShader(s);
    throw new Error(message);
  }
  function clear() {
    if (program) gl.deleteProgram(program);
    if (texture) gl.deleteTexture(texture);
    if (buffer) gl.deleteBuffer(buffer);
    program = texture = buffer = null;
  }
  function load(month, image, scene) {
    clear();
    const body =
      common +
      paintingMaterials[month] +
      "} void main(){gl_FragColor=vec4(develop(camera.xy+screen*camera.zw),1.);}";
    program = gl.createProgram();
    for (const [type, src] of [
      [gl.VERTEX_SHADER, vertex],
      [gl.FRAGMENT_SHADER, body],
    ]) {
      const s = shader(type, src);
      gl.attachShader(program, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const location = gl.getAttribLocation(program, "point");
    gl.enableVertexAttribArray(location);
    gl.vertexAttribPointer(location, 2, gl.FLOAT, false, 0, 0);
    texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    for (const parameter of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
      gl.texParameteri(gl.TEXTURE_2D, parameter, gl.CLAMP_TO_EDGE);
    for (const parameter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
      gl.texParameteri(gl.TEXTURE_2D, parameter, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
    uniforms = Object.fromEntries(
      ["camera", "aspect", "texel", "plate", "t", "angle"].map((key) => [
        key,
        gl.getUniformLocation(program, key),
      ]),
    );
    const { left, top, width, height } = scene.surround;
    gl.uniform4f(uniforms.plate, left / 100, top / 100, width / 100, height / 100);
    gl.uniform2f(uniforms.aspect, scene.size[0] / scene.size[1], 1);
    gl.uniform2f(uniforms.texel, 1 / scene.size[0], 1 / scene.size[1]);
  }
  function draw(view, t, angle) {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform4f(uniforms.camera, view.x / 100, view.y / 100, view.w / 100, view.h / 100);
    gl.uniform1f(uniforms.t, t);
    gl.uniform1f(uniforms.angle, angle);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  return { load, draw, clear };
}
