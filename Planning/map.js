const el = id => document.getElementById(id);
const canvas = el("map");
const context = canvas.getContext("2d");
const numbers = new Intl.NumberFormat("ar", {maximumFractionDigits: 1});
const state = {background: [], features: [], selection: null, bbox: null, mode: "point", previous: null, distance: 500};
const styles = {
  boundary: ["#edf5e7", "#47746a"], gap: ["#d27c52", "#a14320"],
  school: ["#4d83d4", "#203f7d"], result: ["#79b6a7", "#136552"]
};
const latitudeScale = 1 / Math.cos(32.22 * Math.PI / 180);

function coordinates(geometry) {
  if (geometry.type === "Point") return [geometry.coordinates];
  if (geometry.type === "Polygon") return geometry.coordinates.flat();
  if (geometry.type === "MultiPolygon") return geometry.coordinates.flat(2);
  if (geometry.type === "GeometryCollection") return geometry.geometries.flatMap(coordinates);
  return [];
}

function bounds(features) {
  const points = features.flatMap(feature => coordinates(feature.geometry));
  if (!points.length) return null;
  return points.reduce(([w,s,e,n],[x,y]) => [Math.min(w,x),Math.min(s,y),Math.max(e,x),Math.max(n,y)],
                      [Infinity,Infinity,-Infinity,-Infinity]);
}

function mapScale() {
  const [w,s,e,n] = state.extent ?? [35.18,32.18,35.30,32.27];
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = Math.min((width - 40) / Math.max(e - w, .002),
                         (height - 40) / Math.max((n - s) * latitudeScale, .002));
  const cx = (w + e) / 2;
  const cy = (s + n) / 2;
  return {
    to: ([x,y]) => [width / 2 + (x-cx)*scale, height / 2 - (y-cy)*scale*latitudeScale],
    from: ([x,y]) => [cx+(x-width/2)/scale, cy-(y-height/2)/(scale*latitudeScale)]
  };
}

function drawGeometry(geometry, color, project) {
  if (geometry.type === "GeometryCollection") {
    geometry.geometries.forEach(part => drawGeometry(part, color, project));
    return;
  }
  context.fillStyle = color[0];
  context.strokeStyle = color[1];
  if (geometry.type === "Point") {
    const [x,y] = project(geometry.coordinates);
    context.beginPath();
    context.arc(x, y, 4, 0, Math.PI * 2);
    context.fill();
    context.stroke();
    return;
  }
  const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
  context.beginPath();
  for (const polygon of polygons) {
    for (const ring of polygon) {
      ring.forEach((point,index) => {
        if (index) context.lineTo(...project(point));
        else context.moveTo(...project(point));
      });
      context.closePath();
    }
  }
  context.fill("evenodd");
  context.stroke();
}

function paint() {
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(canvas.clientWidth * ratio);
  canvas.height = Math.round(canvas.clientHeight * ratio);
  context.setTransform(ratio,0,0,ratio,0,0);
  const project = mapScale().to;
  const features = [...state.background, ...state.features];
  for (const feature of features) {
    const layer = feature.properties.layer ?? "result";
    if (layer === "boundary" && features.length > 1 && feature !== features[0]) continue;
    drawGeometry(feature.geometry, styles[layer] ?? styles.result, project);
  }
  const box = state.drag ? rectangle(state.drag.start, state.drag.current) : state.bbox;
  if (box) {
    const [x,y] = project([box[0],box[3]]);
    const [endX,endY] = project([box[2],box[1]]);
    context.strokeStyle = "#285caa";
    context.setLineDash([5,4]);
    context.strokeRect(x,y,endX-x,endY-y);
    context.setLineDash([]);
  }
  if (state.selection) drawGeometry({type:"Point",coordinates:state.selection},["#fff","#27222a"],project);
}

function rectangle(first, last) {
  return [Math.min(first[0],last[0]),Math.min(first[1],last[1]),
          Math.max(first[0],last[0]),Math.max(first[1],last[1])];
}

function position(event) {
  const surface = canvas.getBoundingClientRect();
  return mapScale().from([event.clientX-surface.left,event.clientY-surface.top]);
}

canvas.addEventListener("pointerdown", event => {
  const at = position(event);
  if (state.mode === "point") {
    state.selection = at;
    el("selection").textContent = `النقطة المحددة: ${at[1].toFixed(5)}°، ${at[0].toFixed(5)}°`;
  } else {
    canvas.setPointerCapture(event.pointerId);
    state.drag = {start: at, current: at};
  }
  paint();
});
canvas.addEventListener("pointermove", event => {
  if (!state.drag) return;
  state.drag.current = position(event);
  paint();
});
canvas.addEventListener("pointerup", event => {
  if (!state.drag) return;
  const bbox = rectangle(state.drag.start, position(event));
  state.drag = null;
  if (bbox[2]-bbox[0] > .00005 && bbox[3]-bbox[1] > .00005) {
    state.bbox = bbox;
    el("selection").textContent = "سيُستخدم النطاق المحدد في السؤال التالي.";
  }
  paint();
});
canvas.addEventListener("pointercancel", () => { state.drag = null; paint(); });
new ResizeObserver(paint).observe(canvas);
for (const mode of ["point", "box"]) el(mode).addEventListener("click", () => {
  state.mode = mode;
  for (const id of ["point","box"]) el(id).setAttribute("aria-pressed", String(id === mode));
  el("selection").textContent = mode === "box" ? "اسحب لرسم مستطيل فوق منطقة الدراسة." : "انقر على الخريطة لاختيار نقطة.";
});
el("zoom").addEventListener("click", () => {
  state.extent = bounds(state.features.filter(feature => !["boundary","school"].includes(feature.properties.layer)))
    ?? bounds(state.features) ?? bounds(state.background);
  paint();
});
el("reset").addEventListener("click", () => {
  state.extent = bounds(state.background);
  state.bbox = null;
  state.selection = null;
  el("selection").textContent = "تمت إعادة العرض إلى نطاق تجمع نابلس.";
  paint();
});
el("export").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify({type:"FeatureCollection",features:state.features})],
    {type:"application/geo+json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = state.previous === "gap" ? `Nablus-school-gaps-${state.distance}m.geojson` : "Nablus-map.geojson";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
});

function add(parent, tag, text, className) {
  const child = document.createElement(tag);
  if (text != null) child.textContent = text;
  if (className) child.className = className;
  parent.append(child);
  return child;
}
function source(parent, text, url) {
  const link = add(parent,"a",text);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener";
}
function table(parent, headings, rows, emphasize = () => false) {
  const wrapper = add(parent,"div",null,"table-scroll");
  const grid = add(wrapper,"table");
  const header = add(add(grid,"thead"),"tr");
  headings.forEach(label => add(header,"th",label));
  const body = add(grid,"tbody");
  rows.forEach((values,index) => {
    const row = add(body,"tr",null,emphasize(index) ? "highlight" : "");
    values.forEach(value => add(row,"td",value));
  });
}
function ranking(panel, growth) {
  add(panel,"h2",`النمو السكاني المتوقع · ${growth.start_year}–${growth.end_year}`);
  table(panel,["التجمع","بداية الفترة","نهاية الفترة","التغير","النسبة"],growth.rows.map(row =>
    [row.name,numbers.format(row.start),numbers.format(row.end),numbers.format(row.growth),numbers.format(row.growth_pct)+"٪"]),
    index => growth.rows[index].mapped_pilot);
  add(panel,"p","هذه إسقاطات لجميع السكان على مستوى التجمع. الخريطة تعرض نابلس فقط؛ لا توزَّع الأعداد على المضلعات.","notice");
  source(add(panel,"p",null,"source"),"الجهاز المركزي للإحصاء الفلسطيني · الجدول ٦٩٨",growth.source);
}
function documentResults(panel, documents) {
  add(panel,"h2","مراجع التخطيط");
  add(panel,"p",documents.note,"notice");
  if (documents.generated_summary) add(panel,"p",documents.generated_summary);
  if (!documents.passages.length) add(panel,"p","لم يُعثر على نص مطابق في الفهرس.");
  for (const [index, passage] of documents.passages.entries()) {
    const details = add(panel,"details");
    add(details,"summary",`[${index+1}] ${passage.title} · ${passage.reference}`);
    add(details,"p",passage.summary);
    source(details,"المصدر الرسمي",passage.url);
  }
}
function render(packet) {
  const panel = el("result");
  panel.replaceChildren();
  const {intent,result} = packet;
  if (result.features) {
    state.features = result.features;
    el("export").disabled = !state.features.length;
    paint();
  }
  if (intent === "gap") {
    state.distance = result.distance_m;
    add(panel,"h2",`مناطق سكنية خارج نطاق ${numbers.format(result.distance_m)} متر`);
    const metrics = add(panel,"div",null,"metrics");
    add(metrics,"span",`${numbers.format(result.gap_m2 / 1000)} دونم`,"metric");
    add(metrics,"span",`${numbers.format(result.gap_parts)} جزءاً`,"metric");
    add(metrics,"span",`${numbers.format(result.schools_used)} موقع مدرسة مستخدم`,"metric");
    add(panel,"p",`مسافة مباشرة إلى المدارس المرسومة. خارج تغطية المخطط: ${numbers.format(result.plan_uncovered_m2 / 1000)} دونم. قد تغيب مدارس عن OpenStreetMap.`,"notice");
    const largest = result.features.filter(feature => feature.properties.layer === "gap")
      .sort((a,b) => b.properties.area_m2 - a.properties.area_m2).slice(0,8);
    if (largest.length) {
      const details = add(panel,"details");
      add(details,"summary","تكبير أكبر الأجزاء السكنية");
      const actions = add(details,"div",null,"actions");
      for (const feature of largest) {
        const p = feature.properties;
        const button = add(actions,"button",`${p.designation} · ${numbers.format(p.area_m2/1000)} دونم`);
        button.addEventListener("click", () => { state.extent = bounds([feature]); paint(); });
      }
    }
    ranking(panel,packet.growth);
    documentResults(panel,packet.documents);
    if (/كب|zoom|المضلعات/i.test(el("question").value)) el("zoom").click();
  } else if (intent === "growth") {
    ranking(panel,result);
  } else if (intent === "documents") {
    documentResults(panel,result);
  } else if (intent === "population") {
    add(panel,"h2",`${result.locality} · ${result.period}`);
    add(panel,"p",`${numbers.format(result.value)} شخصاً، إسقاط سكاني على مستوى التجمع.`);
    source(panel,"الجدول المنشور",result.source);
  } else if (intent === "areas") {
    add(panel,"h2","مساحات استعمالات الأراضي");
    table(panel,["التصنيف","م²","٪"],result.rows.map(row =>
      [row.designation,numbers.format(row.area_m2),numbers.format(row.share_pct)]));
    add(panel,"p",`مساحة خارج التغطية: ${numbers.format(result.uncovered_m2)} م². ${result.note}`);
  } else if (intent === "point") {
    add(panel,"h2","استعمال الأرض عند النقطة");
    const messages = {outside_locality:"النقطة خارج تجمع نابلس.", uncovered:"لا يغطي المخطط هذه النقطة."};
    if (messages[result.status]) add(panel,"p",messages[result.status]);
    else table(panel,["الاستعمال","المخطط","السنة"],result.features.map(({properties:p}) => [p.designation,p.plan,p.year]));
  } else if (intent === "nearby") {
    add(panel,"h2","المدارس القريبة");
    if (!result.features.length) add(panel,"p","لا توجد مدارس مرسومة ضمن المسافة المطلوبة.");
    else table(panel,["المدرسة","المسافة (م)"],result.features.map(({properties:p}) => [p.name,p.distance_m]));
  } else if (intent === "layers") {
    table(panel,["الطبقة","التغطية","الإصدار"],result.layers.map(row => [row.layer,row.coverage,row.version]));
  }
  const info = add(panel,"details");
  add(info,"summary","أدوات MCP المستخدمة");
  add(info,"p",packet.tools.join(" · ")).dir = "ltr";
}

async function ask(event) {
  event.preventDefault();
  const submit = el("submit");
  submit.disabled = true;
  el("status").className = "";
  el("status").textContent = "جارٍ تشغيل أدوات التحليل…";
  try {
    const response = await fetch("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question:el("question").value,previous:state.previous,distance:state.distance,
                           point:state.selection,bbox:state.bbox})});
    const packet = await response.json();
    if (!response.ok) throw new Error(packet.error);
    render(packet);
    state.previous = packet.intent;
    el("status").textContent = "";
  } catch (error) {
    el("status").textContent = error.message;
    el("status").className = "err";
  } finally {
    submit.disabled = false;
  }
}
el("ask").addEventListener("submit",ask);
document.querySelectorAll("[data-prompt]").forEach(button => button.addEventListener("click", () => {
  if (el("submit").disabled) return;
  el("question").value = button.dataset.prompt;
  el("ask").requestSubmit();
}));
fetch("/api/boundary").then(response => response.json()).then(feature => {
  state.background = [feature];
  state.extent = bounds(state.background);
  paint();
}).catch(() => { el("selection").textContent = "تعذر تحميل حدود منطقة الدراسة."; });
