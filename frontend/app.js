/* SVG charts use only values returned by the analysis endpoint. */
"use strict";
const $ = id => document.getElementById(id);
const colors = ["#26745d", "#edac57", "#7c9fb2", "#ac8cb3", "#a4b65b"];
const dietColors = {dash: colors[0], keto: colors[1], mediterranean: colors[2], paleo: colors[3], vegan: colors[4]};
const label = name => name === "dash" ? "DASH" : name.charAt(0).toUpperCase() + name.slice(1);
const fmt = value => Number(value).toLocaleString(undefined, {maximumFractionDigits: 2});
let currentPage = 1, lastResult = null, loading = false;
function svg(tag, attrs = {}, content = "") {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, value));
  if (content !== "") el.textContent = content;
  return el;
}
function chart(id) {
  const root = svg("svg", {viewBox: "0 0 540 270", "aria-hidden": "true"});
  $(id).replaceChildren(root); return root;
}
function text(root, x, y, value, attrs = {}) { root.append(svg("text", {x,y,...attrs}, value)); }
function title(node, value) { node.append(svg("title", {}, value)); return node; }
function empty(id) { $(id).replaceChildren(); $(id).textContent = "No matching recipes"; }
function renderBar(rows) {
  if (!rows.length) return empty("barChart");
  const root = chart("barChart"), max = Math.ceil(Math.max(...rows.flatMap(r => [r.protein,r.carbs,r.fat])) / 50) * 50 || 50;
  for (let i=0;i<=4;i++) {
    const y = 222-i*48;
    root.append(svg("line", {x1:43,y1:y,x2:525,y2:y,stroke:"#e7ece6"}));
    text(root,35,y+4,fmt(max*i/4),{"text-anchor":"end"});
  }
  const group = 480/rows.length, width = Math.min(22,group/5);
  rows.forEach((row,i) => {
    const center = 44+group*(i+.5);
    ["protein","carbs","fat"].forEach((key,j) => {
      const height=row[key]/max*192;
      root.append(title(svg("rect",{x:center+(j-1.5)*width,y:222-height,width:width-2,height,rx:2,fill:colors[j]}),`${label(row.diet)} ${key}: ${fmt(row[key])} g`));
    });
    text(root,center,244,label(row.diet),{"text-anchor":"middle","font-size":rows.length>4?10:11});
  });
}
function renderPie(rows) {
  $("pieLegend").replaceChildren();
  if (!rows.length) return empty("pieChart");
  const root=chart("pieChart"),total=rows.reduce((sum,r)=>sum+r.count,0),cx=270,cy=128,radius=100;
  let angle=-Math.PI/2;
  rows.forEach(row=>{
    const fraction=row.count/total,next=angle+fraction*Math.PI*2,color=dietColors[row.diet]||colors[0];
    let piece;
    if (fraction>.99999) piece=svg("circle",{cx,cy,r:radius,fill:color});
    else piece=svg("path",{d:`M ${cx} ${cy} L ${cx+radius*Math.cos(angle)} ${cy+radius*Math.sin(angle)} A ${radius} ${radius} 0 ${fraction>.5?1:0} 1 ${cx+radius*Math.cos(next)} ${cy+radius*Math.sin(next)} Z`,fill:color,stroke:"white","stroke-width":3});
    root.append(title(piece,`${label(row.diet)}: ${row.count} recipes (${fmt(fraction*100)}%)`));
    const entry=document.createElement("span"),swatch=document.createElement("i");swatch.style.background=color;entry.append(swatch,document.createTextNode(`${label(row.diet)} ${fmt(fraction*100)}%`));$("pieLegend").append(entry);
    angle=next;
  });
}
function renderHeatmap(rows) {
  if (!rows.length) return empty("heatmap");
  const root=chart("heatmap"),keys=["protein","carbs","fat"],max=Math.max(...rows.flatMap(r=>keys.map(k=>r[k])))||1;
  const height=Math.min(43,210/rows.length);
  keys.forEach((key,i)=>text(root,190+i*123,24,label(key),{"text-anchor":"middle"}));
  rows.forEach((row,i)=>{
    const y=42+i*height;
    text(root,121,y+height/2+4,label(row.diet),{"text-anchor":"end"});
    keys.forEach((key,j)=>{
      const intensity=row[key]/max;
      const cell=svg("rect",{x:130+j*123,y,width:120,height:height-3,rx:4,fill:`rgb(${Math.round(233-206*intensity)},${Math.round(243-136*intensity)},${Math.round(228-145*intensity)})`});
      root.append(title(cell,`${row.diet}: ${key} ${fmt(row[key])} g`));
      text(root,190+j*123,y+height/2+4,fmt(row[key]),{"text-anchor":"middle",style:`fill:${intensity>.65?'white':'#193b37'}`});
    });
  });
}
function renderScatter(rows) {
  if (!rows.length) return empty("scatterPlot");
  const root=chart("scatterPlot"),maxX=Math.max(...rows.map(r=>r.carbs))*1.1||1,maxY=Math.max(...rows.map(r=>r.protein))*1.1||1;
  for(let i=0;i<=4;i++){
    const y=220-i*47;
    root.append(svg("line",{x1:52,y1:y,x2:520,y2:y,stroke:"#e7ece6"}));
    text(root,44,y+4,Math.round(maxY*i/4),{"text-anchor":"end"});
    text(root,52+i*117,241,Math.round(maxX*i/4),{"text-anchor":"middle"});
  }
  text(root,290,263,"Carbohydrates (g)",{"text-anchor":"middle"});
  text(root,13,126,"Protein (g)",{transform:"rotate(-90 13 126)","text-anchor":"middle"});
  rows.forEach(row=>root.append(title(svg("circle",{cx:52+row.carbs/maxX*468,cy:220-row.protein/maxY*188,r:5.5,fill:dietColors[row.diet]||colors[0],opacity:.85,stroke:"white","stroke-width":1.2}),`${row.name} · ${label(row.diet)} · ${row.cuisine}\nProtein ${fmt(row.protein)} g / carbs ${fmt(row.carbs)} g`)));
}
function renderRecipes(data) {
  $("recipes").replaceChildren();
  data.recipes.forEach(recipe=>{
    const row=document.createElement("tr");
    [recipe.name,label(recipe.diet),label(recipe.cuisine),`${fmt(recipe.protein)} g`,`${fmt(recipe.carbs)} g`,`${fmt(recipe.fat)} g`].forEach(value=>{const cell=document.createElement("td");cell.textContent=value;row.append(cell);});
    $("recipes").append(row);
  });
  if(!data.recipes.length){const row=document.createElement("tr"),cell=document.createElement("td");cell.colSpan=6;cell.textContent="No recipes match these filters.";row.append(cell);$("recipes").append(row);}
  currentPage=data.pagination.page;
  $("pageLabel").textContent=`Page ${currentPage} of ${data.pagination.pages} · ${fmt(data.pagination.total)} recipes`;
  $("previous").disabled=currentPage<=1;$("next").disabled=currentPage>=data.pagination.pages;
}
function render(data) {
  $("totalRecipes").textContent=fmt(data.summary.total_recipes);
  $("matchingRecipes").textContent=fmt(data.summary.matching_recipes);
  $("dietCount").textContent=data.summary.diet_count;
  $("execution").textContent=`${fmt(data.metadata.execution_ms)} ms`;
  renderBar(data.charts.averages);renderPie(data.charts.distribution);renderHeatmap(data.charts.averages);renderScatter(data.charts.top_protein);renderRecipes(data);
  $("sourceMetadata").textContent=`${data.metadata.source} · ${data.metadata.blob} · Updated ${new Date(data.metadata.generated_at).toLocaleString()} · ${fmt(data.metadata.download_bytes)} bytes downloaded`;
  const description=`${fmt(data.summary.matching_recipes)} matching recipes. Nutrients in grams per complete recipe.`;
  ["barChart","pieChart","heatmap","scatterPlot"].forEach(id=>$(id).setAttribute("aria-label",`${$(id).getAttribute("aria-label").split('. ')[0]}. ${description}`));
}
async function load(page=1) {
  if(loading)return;
  loading=true;$("status").className="";$("status").textContent="Loading and analyzing the dataset…";
  document.querySelectorAll("button").forEach(b=>b.disabled=true);
  $("diet").disabled=true;$("search").disabled=true;
  $("connectionLabel").textContent="Connecting…";
  try {
    const base=(window.APP_CONFIG?.apiBaseUrl||"").replace(/\/$/,"");
    const params=new URLSearchParams({diet:$("diet").value,search:$("search").value.trim(),page:String(page),page_size:"10"});
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),90000);
    let response;
    try { response=await fetch(`${base}/api/insights?${params}`,{signal:controller.signal,cache:"no-store"}); } finally { clearTimeout(timeout); }
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||`Request failed (${response.status})`);
    if(!data.charts||!data.summary||!data.pagination||!data.metadata)throw new Error("The API returned an unexpected response.");
    lastResult=data;render(data);
    $("status").textContent=`${fmt(data.summary.matching_recipes)} recipes loaded. All charts use the selected filters.`;
    $("connectionLabel").textContent=data.metadata.source==="Local development dataset"?"Local preview":"Azure connected";
    $("connectionLabel").parentElement.classList.add("connected");
  } catch(error) {
    $("status").className="error";
    $("status").textContent=(lastResult?"Could not refresh. Previous results are still displayed. ":"")+(error.name==="AbortError"?"The request timed out. Please try again.":error.message);
    $("connectionLabel").textContent="Connection unavailable";$("connectionLabel").parentElement.classList.remove("connected");
  } finally {
    loading=false;document.querySelectorAll("button").forEach(b=>b.disabled=false);
    $("diet").disabled=false;$("search").disabled=false;
    $("previous").disabled=!lastResult||currentPage<=1;$("next").disabled=!lastResult||currentPage>=lastResult.pagination.pages;
  }
}
$("filters").addEventListener("submit",event=>{event.preventDefault();load(1);});
$("diet").addEventListener("change",()=>load(1));
$("refresh").addEventListener("click",()=>load(currentPage));
$("getRecipes").addEventListener("click",()=>load(1));
$("previous").addEventListener("click",()=>load(currentPage-1));
$("next").addEventListener("click",()=>load(currentPage+1));
load();
