(() => {
  "use strict";
  const $ = s => document.querySelector(s);
  const data = JSON.parse($("#project").textContent);
  const exporting = window.loomixExport === true;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const end = data.duration_ms, scenes = data.scenes, captions = data.captions || [];
  const audio = $("audio"), slider = $("#seek"), dial = $("#watch"), svg = $("#graphics");
  const pad = n => String(n).padStart(2, "0");
  const stamp = ms => pad(Math.floor(ms / 60000)) + ":" + pad(Math.floor(ms / 1000) % 60);
  const palette = [["#bc3814","#ff6735","orange"],["#006c64","#68ecc5","teal"],["#4449bb","#afbaff","indigo"]];
  let time = 0, scene = -1, playing = false, origin = 0, generation = 0, request, color = 0;
  let cc = captions.length > 0, custom = false;
  function accent(index) {
    color = index;
    document.documentElement.style.setProperty("--accent",palette[color][0]);
    $("#color").title = "Change accent color (currently " + palette[color][2] + ")";
    $("#color").setAttribute("aria-label", $("#color").title);
  }
  if (exporting) document.documentElement.classList.add("export");
  $("#brand").textContent = data.title;
  slider.max = end;
  const icon = (name, path) => {
    const button = $("#" + name);
    const s = document.createElementNS(svg.namespaceURI, "svg");
    s.setAttribute("width", 22);
    s.setAttribute("height", 22);
    s.setAttribute("viewBox","0 0 24 24");
    s.setAttribute("aria-hidden","true");
    const line = document.createElementNS(svg.namespaceURI,"path");
    line.setAttribute("d", path);
    line.setAttribute("stroke","currentColor");
    line.setAttribute("stroke-width","2");
    line.setAttribute("stroke-linecap","round");
    line.setAttribute("stroke-linejoin","round");
    line.setAttribute("fill", name === "play" ? "currentColor" : "none");
    s.appendChild(line);
    button.replaceChildren(s);
  };
  icon("previous","M15 5l-7 7 7 7");
  icon("next","M9 5l7 7-7 7");
  icon("text","M4 5h16M4 12h16M4 19h11");
  for (const b of document.querySelectorAll("button[aria-label]")) b.title = b.getAttribute("aria-label");
  $("#cc").hidden = !cc;
  $("#cc").setAttribute("aria-pressed", String(cc));
  const transcript = $("dialog");
  for (const item of scenes.concat(captions).sort((a,b) => a.start_ms - b.start_ms)) {
    const line = document.createElement("p");
    line.dir = "auto";
    line.textContent = stamp(item.start_ms) + "   " + (item.text || item.title + " " + item.body);
    transcript.appendChild(line);
  }

  // Interpolate the outgoing curve in time, solving the x coordinate first.
  const cubic = (u,a,b) => 3*u*(1-u)*((1-u)*a+u*b) + u*u*u;
  function sample(keys,t) {
    if (t <= keys[0].ms) return keys[0].value;
    const i = keys.findIndex(k => k.ms >= t);
    if (i === -1) return keys[keys.length-1].value;
    const a = keys[i-1], b = keys[i];
    if (b.ms === t) return b.value;
    let u = (t-a.ms) / (b.ms-a.ms);
    if (a.ease !== "linear") {
      let low = 0, high = 1;
      for (let n = 0; n < 20; n++) {
        const mid = (low + high)/2;
        if (cubic(mid,a.ease === "smooth" ? .42 : 0,.58) < u) low = mid;
        else high = mid;
      }
      u = cubic((low + high)/2,0,1);
    }
    return a.value + (b.value-a.value)*u;
  }
  function pose(layer,t) {
    const v = {x:0,y:0,scale:1,rotation:0,rotateY:0,opacity:1};
    for (const track of data.tracks || []) {
      if (track.layer === layer) v[track.property] = sample(track.keys,t);
    }
    return v;
  }
  const transform = (v,ratio) => "translate("+v.x*ratio+"px,"+v.y*ratio+"px) rotateY("+
    v.rotateY+"deg) rotate("+v.rotation+"deg) scale("+v.scale+")";
  const shapes = (data.shapes || []).map(shape => {
    const node = document.createElementNS(svg.namespaceURI,shape.kind);
    if (shape.kind === "circle") {
      node.setAttribute("cx",shape.x); node.setAttribute("cy",shape.y); node.setAttribute("r",shape.r);
    } else if (shape.kind === "rect") {
      node.setAttribute("width",shape.width); node.setAttribute("height",shape.height);
      node.setAttribute("x",shape.x-shape.width/2); node.setAttribute("y",shape.y-shape.height/2);
    } else {
      node.setAttribute("x",shape.x); node.setAttribute("y",shape.y);
      node.setAttribute("font-size",shape.size);
      node.setAttribute("text-anchor","middle"); node.setAttribute("dominant-baseline","central");
      node.textContent = shape.text;
    }
    node.setAttribute("fill",shape.fill === "accent" ? "var(--accent)" : shape.fill);
    node.style.transformOrigin = shape.x+"px "+shape.y+"px";
    svg.appendChild(node);
    return {node,layer:shape.layer};
  });

  const ctx = dial.getContext("2d"), rad = Math.PI/180;
  const circle = (r,fill) => {
    ctx.beginPath(); ctx.arc(0,0,r,0,Math.PI*2); ctx.fillStyle=fill; ctx.fill();
  };
  const line = (x,y,w,h,fill) => {ctx.fillStyle = fill; ctx.fillRect(x,y,w,h);};
  function metal(colors) {
    const gradient = ctx.createLinearGradient(-340,-360,340,360);
    colors.forEach((value,i) => gradient.addColorStop(i/(colors.length-1),value));
    return gradient;
  }
  function drawWatch(t) {
    const tick = palette[color][1], white = "#f0eee3";
    ctx.setTransform(1.2,0,0,1.2,600,600);
    ctx.clearRect(-500,-500,1000,1000);
    const move = layer => {
      const v = pose(layer,t);
      ctx.translate(v.x,v.y); ctx.scale(v.scale,v.scale);
      ctx.rotate(v.rotation*rad); ctx.globalAlpha *= v.opacity;
    };
    ctx.save(); move("dial");
    circle(480,metal(["#fafafa","#7a7972","#d9d5c6","#453f39","#bac2c4","#292a29"]));
    circle(475,metal(["#373d3f","#949695","#f5f5ea","#6c7274","#b6b9b6","#686b6b","#fafafa","#666"]));
    circle(454,metal(["#171819","#383834","#aaa9a6","#494949","#15191a"]));
    circle(447,"#080b0b");
    const face = ctx.createRadialGradient(-150,-260,12,30,80,525);
    face.addColorStop(0,"#353d3e"); face.addColorStop(.74,"#1a2022"); face.addColorStop(1,"#101416");
    circle(435,face);
    for(let i=0; i<120; i++){
      const major = i%10===0;
      line(major?-6:-1,-411,major?12:2,major?46:i%2?10:21,major?white:i%2?"#838b89":"#bdc2ba");
      ctx.rotate(3*rad);
    }
    ctx.textAlign="center"; ctx.textBaseline="middle";
    ctx.font = "bold 52px Arial";
    for(let i=1; i<=12; i++){
      ctx.fillStyle = i%3 ? white : tick;
      ctx.fillText(String(i),318*Math.sin(i*30*rad),3-318*Math.cos(i*30*rad));
    }
    ctx.save();ctx.translate(0,-185);
    ctx.fillStyle=white;ctx.font="bold 24px Arial";ctx.fillText(data.title.toUpperCase(),0,0,188);
    ctx.restore();
    ctx.save();ctx.translate(190,0);
    line(-42,-29,84,58,"#070c0f");ctx.fillStyle=tick;ctx.font="bold 39px Courier New";ctx.fillText("24",0,2);
    ctx.restore();
    ctx.save();ctx.translate(0,171);
    circle(91,"#434b4a");circle(88,"#101617");
    for(let i=0;i<24;i++){line(-1,-79,2,i%6?8:16,i%6?"#939690":white);ctx.rotate(15*rad);}
    ctx.font="18px Arial";ctx.fillStyle=white;ctx.fillText("24",0,-42);
    ctx.rotate(152.5*rad);line(-2,-62,4,78,tick);circle(7,white);ctx.restore();
    function hand(angle,length,width) {
      ctx.save();ctx.rotate(angle*rad);ctx.shadowColor="#000b";ctx.shadowBlur=10;ctx.shadowOffsetY=7;
      line(-width/2,-length,width,length+42,"#a7afa9");
      ctx.shadowColor="transparent";line(-width/2,-length,width*.53,length+42,white);
      line(-width*.28,-length+8,width*.56,length*.65,"#fffef2");ctx.restore();
    }
    hand(305,240,31);hand(60,337,21);
    ctx.restore();
    ctx.save(); move("marker");
    line(-3,-398,6,508,tick);line(-7,60,14,67,tick);
    circle(22,tick);circle(10,"#1a1e1f");circle(5,white);ctx.restore();
  }

  function drawSolid(t) {
    // Rotate a convex octahedron before perspective projection. Shade in view space.
    const pose3 = pose("solid",t), a = pose3.rotateY*rad;
    const co = Math.cos(a), si = Math.sin(a), tilt = .32;
    const rotate = ([x,y,z]) => {
      const depth = z*co-x*si;
      return [x*co+z*si, y*Math.cos(tilt)-depth*Math.sin(tilt), y*Math.sin(tilt)+depth*Math.cos(tilt)];
    };
    const points = [[355,0,0],[0,0,355],[-355,0,0],[0,0,-355],[0,434,0],[0,-434,0]].map(rotate);
    const faces = [];
    for (const tip of [4,5]) for (let i=0;i<4;i++) {
      const vertices = [points[tip],points[i],points[(i+1)%4]];
      const normal = rotate([i === 0 || i === 3 ? 1 : -1,(tip === 4 ? 1 : -1)*355/434,i < 2 ? 1 : -1]);
      if (normal[2]*1800 < 355) continue;
      const light = (-normal[0]*.46-normal[1]*.75+normal[2]*.48)/Math.hypot(...normal);
      faces.push({vertices,light});
    }
    ctx.setTransform(1.2,0,0,1.2,600,600);
    ctx.clearRect(-500,-500,1000,1000);
    ctx.save();ctx.translate(pose3.x,pose3.y);ctx.rotate(pose3.rotation*rad);
    ctx.scale(pose3.scale,pose3.scale);ctx.globalAlpha = pose3.opacity;
    for (const face of faces) {
      ctx.beginPath();
      for (const [x,y,z] of face.vertices) ctx.lineTo(x*1800/(1800-z),y*1800/(1800-z));
      ctx.closePath();
      ctx.fillStyle = "hsl("+[14,172,236][color]+" 72% "+(36+face.light*32)+"%)";
      ctx.fill();ctx.strokeStyle = "#ffffff80";ctx.lineWidth=1.4;ctx.stroke();
    }
    ctx.restore();
  }

  function draw(ms) {
    time = Math.min(end,Math.max(0,ms));
    let index = 0;
    while (index+1 < scenes.length && scenes[index+1].start_ms <= time) index++;
    if (scene !== index) {
      scene = index;
      const s = scenes[index];
      $("small").textContent = s.id.replace(/[-_]/g," ");
      $("h1").textContent = s.title;
      $("p").textContent = s.body;
      $("#chapter").textContent = pad(index+1)+" / "+pad(scenes.length);
      $("#next").disabled = index === scenes.length-1;
      if (!custom) accent(s.accent || 0);
      dial.hidden = s.visual === "graphics";
      svg.toggleAttribute("hidden",!dial.hidden);
    }
    $("#previous").disabled = index === 0 && time === 0;
    const t = reduced.matches && !exporting ? (scenes[index+1]?.start_ms ?? end)-.001 : time;
    const art = pose("art",t);
    $("#art").style.transform = transform(art,Math.min(innerWidth/data.width,innerHeight/data.height));
    $("#art").style.opacity = art.opacity;
    if (scenes[index].visual === "solid") drawSolid(t);
    else if (!dial.hidden) drawWatch(t);
    else for (const {node,layer} of shapes) {
      const v = pose(layer,t);
      node.style.transform = transform(v,1);
      node.style.opacity = v.opacity;
    }
    const cue = cc && captions.find(c => c.start_ms <= time && time < c.end_ms);
    const caption = cue ? cue.text : "";
    if ($("#caption").textContent !== caption) $("#caption").textContent = caption;
    slider.value = time;
    slider.style.setProperty("--done",100*time/end+"%");
    const clock = stamp(time)+" / "+stamp(end);
    if ($("#clock").textContent !== clock) {
      slider.setAttribute("aria-valuetext", stamp(time) + " of " + stamp(end));
      $("#clock").textContent = clock;
    }
    if (exporting && (document.querySelector("main").scrollHeight > innerHeight + 1 ||
        document.querySelector("main").scrollWidth > innerWidth + 1)) throw Error("Scene overflows frame");
  }
  function state(active) {
    playing = active;
    $("#play").title = active ? "Pause" : time === end ? "Replay" : "Play";
    $("#play").setAttribute("aria-label",$("#play").title);
    icon("play",active ? "M7 5h3v14H7zM14 5h3v14h-3z" : "M6 4l13 8-13 8z");
  }
  function stop() {
    generation++;
    cancelAnimationFrame(request);
    if (audio) audio.pause();
    state(false);
  }
  function seek(ms) {
    draw(ms);
    origin = performance.now()-time;
    if (audio) audio.currentTime = time/1000;
    if (!playing || time === end) stop();
  }
  function advance() {
    if (!playing) return;
    draw(audio ? audio.currentTime*1000 : performance.now()-origin);
    if (time >= end || audio?.ended) { draw(end); stop(); }
    else request = requestAnimationFrame(advance);
  }
  async function toggle() {
    if (playing) return stop();
    if (time === end) seek(0);
    const token = ++generation;
    state(true);
    $("#notice").textContent = "";
    try {
      if (audio) await audio.play();
      if (token !== generation) return;
      origin = performance.now()-time;
      advance();
    } catch {
      if (token === generation) { stop(); $("#notice").textContent="Audio unavailable. Use the transcript or scrub the timeline."; }
    }
  }
  window.loomixSeek = seconds => {
    if (!Number.isFinite(seconds)) throw Error("Invalid time");
    if (!exporting) { stop(); seek(seconds*1000); }
    else draw(Math.round(seconds*1000000)/1000);
  };
  draw(0);
  if (exporting) return;
  state(false);
  $("#play").onclick = toggle;
  $("#previous").onclick = () => seek(scenes[Math.max(0,scene-1)].start_ms);
  $("#next").onclick = () => seek(scenes[Math.min(scenes.length-1,scene+1)].start_ms);
  $("#cc").onclick = () => {cc=!cc;$("#cc").setAttribute("aria-pressed",String(cc));draw(time);};
  $("#color").onclick = () => {
    custom = true;
    accent((color+1)%palette.length);draw(time);
  };
  $("#text").onclick = () => {stop();transcript.showModal();};
  $("#close").onclick = () => transcript.close();
  slider.oninput = () => seek(Number(slider.value));
  slider.onkeydown = e => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const direction = {ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1};
    if (Object.hasOwn(direction,e.key)) {
      e.preventDefault();
      seek(time + 1000*direction[e.key]);
    }
  };
  document.addEventListener("keydown", e => {
    if (e.altKey || e.ctrlKey || e.metaKey || transcript.open || e.target.matches("button,input")) return;
    const actions = {" ":toggle,ArrowLeft:$("#previous").onclick,ArrowRight:$("#next").onclick,
      Home:()=>seek(0),End:()=>seek(end)};
    if (Object.hasOwn(actions,e.key)) {e.preventDefault();actions[e.key]();}
  });
  document.addEventListener("visibilitychange",()=>{if (document.hidden) stop();});
  if (audio) audio.onended = () => {if (playing && audio.ended) {draw(end);stop();}};
  addEventListener("resize",()=>draw(time));
  reduced.addEventListener("change",()=>draw(time));
})();
