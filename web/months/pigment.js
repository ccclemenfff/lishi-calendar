"use strict";

// Each material shades the full painting in its original coordinates. Input polygons
// belong to hit testing only. The fragment program never receives their geometry.
const paintingMaterials = {
  1: `
    float dusk = ease(.02,.8,t);
    float river = bell(uv,vec2(.49,.531),vec2(.63,.053));
    float wake = sin((uv.x*3.0+uv.y*52.0-t*4.0)*TAU);
    vec2 offset = vec2(.0014*wake,.0025*sin(uv.x*61.0-t*8.0))*river*pulse;
    vec3 ink = pigment(uv+offset);
    float sky = 1.0-ease(.26,.52,uv.y);
    ink *= vec3(1.) - dusk*(sky+.20*river)*vec3(.19,.095,.016);
    return ink + vec3(.25,.23,.17)*river*max(0.,wake)*pulse*(role==1?.55:.20);
  `,
  2: `
    float dist = distance(uv*aspect, origin*aspect);
    float contact = exp(-100.0*abs(dist-.66*t))*pulse;
    vec3 ink = pigment(uv);
    float graphite = pow(1.0-luma(ink),1.2);
    return ink*(1.0-graphite*(.10*ease(0.,.72,t)+.19*contact))
      + vec3(.045,.045,.018)*contact*(1.0-graphite);
  `,
  3: `
    float grain = noise(uv*26.)*.13 + noise(uv*74.)*.024;
    float spread = distance((uv-origin)*vec2(.88,.70),vec2(0.));
    float wet = ease(-.12,.12,t*1.23-spread-grain);
    float bath = max(0.,1.0-abs(t*1.23-spread-grain)*5.8)*wet;
    float water = ease(.67,.83,uv.y);
    vec2 bend = vec2(.0028*cos(uv.y*170.-t*10.),.002*sin(uv.x*34.+t*7.))*water*pulse;
    vec3 ink = pigment(uv+bend);
    float paper = ease(.12,.83,luma(ink));
    vec3 indigo = mix(vec3(.045,.185,.31),vec3(.90,.94,.89),pow(paper,1.3));
    vec3 wash = mix(ink,indigo,.84*wet);
    // A contact shadow changes the exposure of the fence as the branch sways above it.
    float fence=bell(uv,vec2(.51,.63),vec2(.43,.055));
    vec2 above=vec2(uv.x+.015*sin(uv.y*18.+t*7.),uv.y-.265);
    float bough=ease(.065,.30,luma(pigment(above+vec2(.007,.002)))-luma(pigment(above)));
    wash*=1.-fence*bough*wet*(role==2?.12:.44);
    return mix(wash,vec3(.65,.77,.62),bath*(.11+.28*paper));
  `,
  4: `
    vec2 quill = vec2(.838,.814);
    vec2 d = uv-quill;
    float tail = bell(uv,vec2(.906,.746),vec2(.060,.075));
    float wind = sin(t*PI)*sin(t*PI*1.15+.24);
    float turn = (role==0?.20:.088)*wind*tail;
    vec2 blown = quill + mat2(cos(turn),-sin(turn),sin(turn),cos(turn))*d;
    vec3 ink = pigment(blown);
    float gold = ease(.04,.27,ink.r-ink.b);
    float eyes = tail*ease(.13,.55,ink.g);
    float sweep = exp(-8.*abs(atan(d.y,d.x)+2.0-t*3.4-angle*.2));
    return ink + gold*eyes*(.10+.46*sweep)*pulse*vec3(.55,.48,.08);
  `,
  5: `
    float travel = ease(.04,.72,t);
    float lip = clamp(camera.x+camera.z*.91,.54,.87);
    vec2 bead = vec2(mix(.33,lip,travel),.543-.072*sin(travel*1.7));
    if(t>.72) bead += vec2(.014,-.015)*ease(.72,.78,t)
                       + vec2(.026,.17)*pow(ease(.76,.87,t),2.);
    float scale = sin(PI*ease(0.,.89,t));
    vec2 ground = role==0?vec2(lip+.04,.626):origin;
    float age = role==0?ease(.79,1.,t):t;
    vec2 delta = (uv-ground)*vec2(1.,2.9);
    float dist = length(delta);
    float ring = sin(145.*(dist-age*.48))*exp(-15.*abs(dist-age*.48))
                * sin(PI*age)*ease(.43,.67,uv.y);
    vec2 refractWater = ring*normalize(delta+vec2(.0001))*.007;
    float load=bell(uv,bead,vec2(.14,.09))*sin(travel*PI)*pulse;
    vec3 ink = pigment(uv+refractWater-vec2(.0015,.008)*load);
    if(role==0) {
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
  8: `
    float gust=sin(t*PI)*(1.+.22*sin(t*TAU*1.7));
    vec2 v=uv;
    float sail=bell(uv,vec2(.793,.456),vec2(.113,.118));
    float flag=bell(uv,vec2(.516,.306),vec2(.018,.057));
    float pinned=ease(.012,.16,abs(uv.x-.62))*ease(.0,.13,abs(uv.x-.93));
    float billow=sail*pinned*gust*(.80+.20*sin(uv.y*25.-t*10.));
    v+=vec2(-.014,.037)*billow;
    v.x-=flag*.015*sin(t*15.-uv.y*16.)*gust;
    float water=ease(.64,.79,uv.y);
    float swell=sin(PI*ease(.12,1.,t));
    float roll=.023*swell*bell(uv,vec2(.62,.58),vec2(.30,.23));
    v+=vec2(-(uv.y-.66),uv.x-.63)*roll;
    float wave=sin(uv.y*119.+uv.x*17.-t*13.)+.36*sin(uv.y*196.-t*17.);
    v+=water*vec2(.009*wave,.005*cos(uv.x*21.+uv.y*79.-t*11.))*swell;
    vec3 paint=pigment(v);
    paint*=1.0+.12*billow*sin(v.x*30.+v.y*11.);
    return paint+vec3(.09,.10,.105)*max(wave-.55,0.)*water*gust;
  `,
  9: `
    // The inks have independent density. The paper fibres stay registered throughout the pull.
    float sweep=ease(-.20,.20,t*1.65-(uv.x*.59+uv.y*.41));
    float pressure=sin(PI*sweep)*pulse;
    vec2 delta=vec2(.007+.003*angle,-.005)*pressure;
    vec3 print=pigment(uv);
    vec3 red=pigment(uv+delta), blue=pigment(uv-delta*.76);
    float vermilion=ease(.03,.48,red.r-red.g);
    float oldRed=ease(.03,.48,print.r-print.g);
    float navy=1.-ease(.12,.46,luma(blue));
    float oldKey=1.-ease(.12,.46,luma(print));
    vec3 ink=print+(vermilion-oldRed)*vec3(.05,-.41,-.37)
                  +(navy-oldKey)*vec3(-.69,-.57,-.42);
    float tooth=noise(uv*600.);
    if(role==1) {
      float swing=sin(t*42.)*exp(-3.4*t)*ease(0.,.07,t);
      float receiver=bell(uv,vec2(.186,.239),vec2(.035,.060));
      float cord=bell(uv,vec2(.192,.31),vec2(.022,.074));
      vec2 tug=vec2(.016*swing*(uv.y-.158)*10.*receiver,.005*swing*cord);
      return pigment(uv-tug)+vec3(.14,.09,.025)*receiver*abs(swing);
    }
    // The paper briefly carries the key ink alone, then takes the vermilion impression.
    vec3 key=mix(vec3(.93,.83,.64),vec3(.16,.23,.24),oldKey);
    ink=mix(ink,key,pressure*(.54+.30*oldRed));
    return ink*(1.-sweep*(.04+.07*oldRed)) + pressure*vec3(.15,.10,.05)*(.55+.45*tooth);
  `,
  10: `
    float dist=distance((uv-origin)*aspect,vec2(0.));
    float pull=sin(PI*t)*exp(-3.8*dist);
    vec2 warp=vec2(.005,-.008)*sin(uv.y*27.-uv.x*23.-t*7.)*pull;
    vec3 silk=pigment(uv+warp);
    float nap=luma(pigment(uv+warp+texel*2.))-luma(pigment(uv+warp-texel*2.));
    float sheen=exp(-7.*abs(uv.x*.55+uv.y*.45-t))*pulse;
    return silk + vec3(.34,.20,.066)*(max(nap,0.)*2.8+.03)*sheen;
  `,
  12: `
    vec3 paint=pigment(uv);
    float gold=ease(.022,.17,paint.r-paint.b)*ease(.20,.56,luma(paint));
    float grain=luma(pigment(uv+texel*2.))-luma(pigment(uv-texel*2.));
    float front=uv.x*.70+.30*(1.-uv.y)+.029*sin(uv.y*12.);
    float glint=exp(-35.*abs(front-(t*1.18-.065+angle*.04)));
    float sheet=ease(0.,.30,t);
    return paint*(1.-.09*sheet*(1.-gold))
           +gold*(glint+.06*sheet)*(.44+max(0.,grain)*3.4)*vec3(.93,.68,.25);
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
    uniform vec2 origin, aspect, texel;
    uniform vec4 plate;
    uniform float t, angle;
    uniform int role;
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
      ["camera", "origin", "aspect", "texel", "plate", "t", "role", "angle"].map((key) => [
        key,
        gl.getUniformLocation(program, key),
      ]),
    );
    const { left, top, width, height } = scene.surround;
    gl.uniform4f(uniforms.plate, left / 100, top / 100, width / 100, height / 100);
    gl.uniform2f(uniforms.aspect, scene.size[0] / scene.size[1], 1);
    gl.uniform2f(uniforms.texel, 1 / scene.size[0], 1 / scene.size[1]);
  }
  function draw(view, role, at, t, angle) {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform4f(uniforms.camera, view.x / 100, view.y / 100, view.w / 100, view.h / 100);
    gl.uniform2f(uniforms.origin, at[0] / 100, at[1] / 100);
    gl.uniform1i(uniforms.role, role);
    gl.uniform1f(uniforms.t, t);
    gl.uniform1f(uniforms.angle, angle);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  return { load, draw, clear };
}
