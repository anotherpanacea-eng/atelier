---
name: pele-teaching-animation
description: Make a hand-drawn diagram that draws itself step by step (Pele layout, pencil strokes) for teaching: click-to-advance HTML, slide-build SVGs, optional MP4.
---

# Pele teaching animation

Turn a Mermaid flowchart and a list of steps into a pencil-drawn diagram that draws itself one step at a
time, with a caption per step. Built for teaching (argument maps, decision trees, concept chains, "how X
leads to Y" diagrams for a course) and for drawn how-tos.

Pele (Obsidian's MIT Mermaid renderer, pinned 1.10.0) lays the diagram out at authoring time. The script
then redraws every box, arrow and label as seeded pencil strokes and Hershey single-stroke letters, so the
output is plain SVG path data: no fonts, no runtime libraries, byte-identical on rebuild. This is the same
method as learning-garden's `scripts/drawn-howtos/build.mjs` (PR #136), generalized for classroom use.

## What it produces

From `diagram.json` the script writes, next to it or into `--out DIR`:

| File | Use |
| --- | --- |
| `<id>.html` | Self-contained player. Click, Space, Right arrow, PageDown or a presentation clicker draws the next step; Left/PageUp goes back; Home resets; End shows all; `c` toggles captions; `f` fullscreen. URL options `?autoplay`, `?step=N`, `?nocap`. Works offline, in an LMS (Canvas "upload file" or an iframe), or opened from a slide. Honors reduced motion. |
| `<id>.svg` | The finished still, with literal colours, for slides, handouts or printing. |
| `<id>-steps/01.svg ...` | Cumulative builds, all on the same canvas, so pasting them onto successive slides gives a PowerPoint/Keynote/Google Slides build without animation settings. |
| `<id>.mp4` | With `--mp4`: a narrated-length video of the play-through, captions burned in (needs Playwright and ffmpeg). |

## Workflow

1. **Set up once** in a working folder (cloud scratchpad, or a folder on Code-PC). Write the script below to
   `pele-draw.mjs`, then:
   ```bash
   npm init -y >/dev/null && npm i --save-exact pele@=1.10.0 hersheytext@=2.0.0
   ```
   For MP4 you also need `ffmpeg` and Playwright with Chromium. Cloud containers have both preinstalled
   (`require('playwright')` works; never run `playwright install`). The script loads Playwright with
   `createRequire`, so a global install is found.
2. **Draft the diagram with the owner's content.** Ask for (or draft from their course materials) the claims,
   then write `diagram.json` (format below). Keep each box to one claim of about 15 words or fewer, and
   each caption to one sentence. Six to eight steps is a good ceiling for one diagram; split bigger
   arguments into two.
3. **Build:** `node pele-draw.mjs diagram.json --out out` (add `--mp4`, `--size 1920x1080`, `--fps 30`).
   The script fails loudly on a step that names an unknown node or edge, on a node drawn twice, and on a
   label character the stroke font cannot draw; it warns about anything never drawn.
4. **Look at it before delivering.** Screenshot the HTML at the last step (Playwright, `?step=N`) and read
   the PNG, and pull one mid-step frame from the MP4 with `ffmpeg -ss T -i out/x.mp4 -frames:v 1 f.png`.
   Check that labels are legible, the layout reads in the intended direction, and the mark circles the
   right box. Pele chooses node order to reduce crossings, so sibling premises may not appear in source
   order; reword or regroup if the order matters.
5. **Deliver** the HTML (the main teaching object), the still SVG and the step SVGs, plus the MP4 if asked.
   In a project thread, save under `/mnt/project-files/<topic>/` and attach. File a copy beside the
   lecture's materials when the owner asks for it.

## diagram.json

```json
{
  "title": "Singer: Famine, Affluence, and Morality",
  "alt": "Argument map. Three premises lead to the conclusion that we ought to give to famine relief. A demandingness objection attacks premise two, and a reply answers the objection.",
  "theme": "paper",
  "mermaid": [
    "flowchart TD",
    "  P1[Suffering and death from lack of food are bad]",
    "  P2[If we can prevent something bad without sacrificing anything of comparable moral importance, we ought to]",
    "  P3[We can prevent famine deaths by giving, at little cost]",
    "  C([So we ought to give to famine relief]):::blue",
    "  O[/Too demanding: morality cannot ask that much/]:::red",
    "  R[/Singer: our intuitions track custom, not morality/]:::green",
    "  P1 --> C",
    "  P2 --> C",
    "  P3 --> C",
    "  O -.->|objects to| P2",
    "  R -.->|replies| O",
    "  classDef blue fill:#cfe0f5",
    "  classDef red fill:#f6d2cc",
    "  classDef green fill:#d6ecd2"
  ],
  "steps": [
    {"caption": "Premise 1: suffering and death from lack of food are bad.", "draws": ["P1"]},
    {"caption": "Premise 2, the principle: prevent bad things when the cost is not comparable.", "draws": ["P2"]},
    {"caption": "Premise 3, the fact: giving can prevent famine deaths at little cost.", "draws": ["P3"]},
    {"caption": "Together the premises yield the conclusion: we ought to give.", "draws": ["P1>C", "P2>C", "P3>C", "C"]},
    {"caption": "The demandingness objection targets Premise 2.", "draws": ["O", "O>P2", "!P2"], "hold": 2},
    {"caption": "Singer replies that the objection mistakes custom for morality.", "draws": ["R", "R>O"]}
  ]
}
```

- `mermaid`: a Mermaid **flowchart** (`TD`, `LR`, `BT`, `RL`), as one string or an array of lines.
  Supported node shapes: `[box]`, `(rounded)`, `([stadium])`, `{diamond}`, `{{hexagon}}`, `[/lean/]`,
  `((circle))`. Edges: `-->`, `---` (no head), `-.->` (dashed), with `|labels|`. Other Mermaid diagram
  types are rejected.
- **Colour tones** come from class names: `:::blue`, `:::red`, `:::green`, `:::gold`, `:::gray` (or
  `class X red`). An edge takes its source node's tone, so a red objection draws a red arrow. A
  `classDef` line is optional; the theme supplies the pencil colours. Argument-map convention used in the
  example: premises plain, conclusion blue, objections red and dashed, replies green and dashed.
- `steps[].draws`: what appears at that step, in drawing order.
  - a node id: `"P1"`
  - an edge: `"P1>C"` (Mermaid's second edge between the same pair is `"P1>C#1"`)
  - a mark: `"!P2"` hand-circles node P2 in the accent colour (red on paper, yellow on chalk); use it for
    "this is the premise under attack" or "this is the equivocation".
- `steps[].caption`: shown under the drawing as real text (any characters). `steps[].hold`: seconds the MP4
  rests after this step (default `rest`, 1.2 s); raise it where the teacher will talk over the video.
- Optional top level: `id` (defaults to the file name; letters, digits, `-`, `_` and `.` only, since it names the output files), `title`, `alt` (describe the finished picture for
  screen readers), `theme` (`paper` default, `chalk` for a dark chalkboard), `seed`, `fontSize` (24),
  `wrap` (label wrap width, 260), `maxWidth` (diagram width Pele may use, 1600; lower it to force a more
  compact, taller layout), `nodeSpacing`, `rankSpacing`, `speed` (pencil px per ms, 0.9), `rest`, `leadIn`,
  `tail`, `videoCaptions` (false burns no captions into the MP4).
- **Labels inside the drawing must be plain ASCII** (Hershey futural). Curly quotes, dashes, `...`, `->`
  and `~` are folded automatically; anything else (accents, Greek, logic symbols) errors. Put those in the
  caption instead, or spell them out ("not-P", "therefore").

## Teaching patterns that fit

- **Argument map**: premises first (one per step), then the inference arrows and conclusion together,
  then objection plus `!` mark on its target, then the reply.
- **Dialectic chain** (LR): thesis, objection, reply, counter-reply as a left-to-right chain.
- **Decision tree / thought experiment** (trolley, veil of ignorance): question diamond, branches with
  labels, mark the branch where intuitions split.
- **Concept genealogy or causal chain**: a TD chain with an optional side box for a common confusion.
- For a class handout, the still SVG plus the numbered captions is the review copy; for a lecture, open
  the HTML fullscreen and advance with the clicker.

## Licensing and attribution

Pele 1.10.0 is MIT (Obsidian, kepano); `hersheytext` 2.0.0 is MIT (James T), carrying A. V. Hershey's
1967 public letterforms. Both run at authoring time only; outputs contain only generated path data. If an
output ships inside a public repo, add a NOTICE line naming both.

The script below adapts code from Learning Garden's drawn how-to builder
(`scripts/drawn-howtos/build.mjs`), which carries this notice:

> MIT License. Copyright (c) 2026 The Learning Garden contributors. Permission is hereby granted, free
> of charge, to any person obtaining a copy of this software and associated documentation files (the
> "Software"), to deal in the Software without restriction, including without limitation the rights to
> use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
> permit persons to whom the Software is furnished to do so, subject to the following conditions: The
> above copyright notice and this permission notice shall be included in all copies or substantial
> portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
> PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
> CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## The script (`pele-draw.mjs`)

Write this file exactly; do not retype it from memory. Example inputs (the Singer argument map above and a
trolley decision tree on the chalk theme) are in this skill's `examples/` folder.

```js
#!/usr/bin/env node
// pele-draw: turn a Mermaid flowchart plus a list of steps into a hand-drawn diagram that draws itself
// step by step. Pele (MIT, Obsidian) lays the diagram out; every shape is redrawn as seeded pencil strokes
// and every label as Hershey single-stroke letters, so the output is plain SVG path data with no fonts.
// Usage: node pele-draw.mjs diagram.json [--out DIR] [--mp4] [--fps 30] [--size 1920x1080]
// Writes DIR/<id>.html (click-to-advance player), <id>.svg (finished still), <id>-steps/NN.svg (builds),
// and with --mp4, <id>.mp4 (needs Playwright + ffmpeg).
import {render} from 'pele';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import path from 'node:path';

const args=process.argv.slice(2),flag=(n,d)=>{const i=args.indexOf(n);return i<0?d:args[i+1];};
const src=args.find(a=>a.endsWith('.json'));if(!src){console.error('Usage: node pele-draw.mjs diagram.json [--out DIR] [--mp4]');process.exit(2);}
const spec=JSON.parse(await readFile(src,'utf8'));
const id=spec.id||path.basename(src,'.json'),outDir=flag('--out',path.dirname(src));
if(!/^[\w.-]+$/.test(id)||id.startsWith('.'))throw new Error(`id "${id}" must be a plain file name (letters, digits, - _ .)`);
const mermaid=Array.isArray(spec.mermaid)?spec.mermaid.join('\n'):spec.mermaid;

// Pencil colours by Mermaid class name. `class X red` tints a node; edges take their source node's tone.
const THEMES={
 paper:{bg:'#fbf8f1',ink:'#2b2a28',caption:'#2b2a28',muted:'#6d685f',tones:{n:'#e9e2d0',blue:'#cfe0f5',red:'#f6d2cc',green:'#d6ecd2',gold:'#f5e5b5',gray:'#e2e0dc'},lines:{n:'#2b2a28',blue:'#2c5d9e',red:'#b23a2e',green:'#2f7a3a',gold:'#8a6512',gray:'#6d685f'},mark:'#c0392b'},
 chalk:{bg:'#25302b',ink:'#f1efe6',caption:'#f1efe6',muted:'#b9c2bb',tones:{n:'#34413a',blue:'#2e4660',red:'#5a3330',green:'#2f5236',gold:'#5a4d2a',gray:'#3b423e'},lines:{n:'#f1efe6',blue:'#a9cdf5',red:'#f5a99e',green:'#b4e3a9',gold:'#f3d98a',gray:'#c8cdc9'},mark:'#ffd166'}};
const theme=THEMES[spec.theme||'paper'];if(!theme)throw new Error(`Unknown theme ${spec.theme}; use ${Object.keys(THEMES)}`);

const glyphs=createRequire(import.meta.url)('hersheytext/hersheytext.json').futural.chars;
const SIZE=spec.fontSize||24,CAP=21,BASE=22,SPACE=12,LINE=1.25;
const scale=size=>size*.68/CAP;
// Hershey futural covers printable ASCII only, so typographic punctuation is folded first.
const fold=s=>s.replace(/[‘’]/g,"'").replace(/[“”]/g,'"').replace(/[–—]/g,'-').replace(/…/g,'...').replace(/→/g,'->').replace(/¬/g,'~');
const glyph=c=>c===' '?null:glyphs[c.charCodeAt(0)-33];
const advance=c=>c===' '?SPACE:glyph(c)?.o*2??SPACE;
const measurer={width:(text,size)=>[...text].reduce((w,c)=>w+advance(c),0)*scale(size)};
for(const c of fold(mermaid))if(c>' '&&!glyph(c)&&c!=='\n')throw new Error(`No single-stroke letter for "${c}" in the diagram text. Use plain ASCII in labels; captions may use anything.`);

function rng(seed){let a=seed>>>0;return()=>{a=a+0x6D2B79F5>>>0;let t=a;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return((t^t>>>14)>>>0)/4294967296;};}
const hash=s=>[...s].reduce((h,c)=>Math.imul(h^c.charCodeAt(0),16777619)>>>0,2166136261);
const r1=n=>Math.round(n*10)/10;
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const length=lines=>lines.reduce((n,l)=>n+l.slice(1).reduce((m,p,i)=>m+dist(p,l[i]),0),0);

// Parse Pele's absolute M/L/C path data into polylines.
function polylines(d){const out=[];let cur=null,pen=[0,0];const nums=s=>s.trim().split(/[\s,]+/).filter(Boolean).map(Number);
 for(const [,cmd,a] of d.matchAll(/([MLCZ])([^MLCZ]*)/g)){const v=nums(a);
  if(cmd==='M'){cur=[[v[0],v[1]]];out.push(cur);pen=[v[0],v[1]];for(let i=2;i<v.length;i+=2){cur.push([v[i],v[i+1]]);pen=[v[i],v[i+1]];}}
  else if(cmd==='L')for(let i=0;i<v.length;i+=2){cur.push([v[i],v[i+1]]);pen=[v[i],v[i+1]];}
  else if(cmd==='C')for(let i=0;i<v.length;i+=6){const [p0,c1,c2,p]=[pen,[v[i],v[i+1]],[v[i+2],v[i+3]],[v[i+4],v[i+5]]];for(let k=1;k<=12;k++){const t=k/12,u=1-t;cur.push([0,1].map(j=>u*u*u*p0[j]+3*u*u*t*c1[j]+3*u*t*t*c2[j]+t*t*t*p[j]));}pen=p;}}
 return out;}
// A pencil line: resample, wobble gently sideways and overshoot the ends a little.
function pencil(line,rand,wobble=.9,over=1.6){const pts=[];for(let i=1;i<line.length;i++){const [a,b]=[line[i-1],line[i]],n=Math.max(1,Math.ceil(dist(a,b)/7));for(let k=i===1?0:1;k<=n;k++)pts.push([a[0]+(b[0]-a[0])*k/n,a[1]+(b[1]-a[1])*k/n]);}
 if(pts.length<2)return pts;const phase=rand()*6.28,f=.05+rand()*.05;
 const moved=pts.map((p,i)=>{const q=pts[Math.min(i+1,pts.length-1)],o=pts[Math.max(i-1,0)],dx=q[0]-o[0],dy=q[1]-o[1],m=Math.hypot(dx,dy)||1,w=Math.sin(phase+i*7*f)*wobble*(.6+rand()*.4);return [p[0]-dy/m*w,p[1]+dx/m*w];});
 const ext=(a,b)=>{const m=dist(a,b)||1;return [a[0]+(a[0]-b[0])/m*over,a[1]+(a[1]-b[1])/m*over];};
 return [ext(moved[0],moved[1]),...moved,ext(moved.at(-1),moved.at(-2))];}
const pathOf=lines=>lines.filter(l=>l.length>1).map(l=>'M'+l.map(p=>`${r1(p[0])} ${r1(p[1])}`).join('L')).join('');
// A stroke is [kind, tone, path, length]: l line, t letters, m mark, w wash, bg label paper.
// One stroke per pen line, because a dash pattern restarts at every subpath and would draw all letters at once.
const stroke=(kind,tone,lines)=>lines.filter(l=>l.length>1).map(l=>[kind,tone,pathOf([l]),Math.ceil(length([l]))]);
const fillOf=(kind,tone,pts)=>[kind,tone,'M'+pts.map(p=>`${r1(p[0])} ${r1(p[1])}`).join('L')+'Z',0];

function letters(text,x,y,size,rand){const s=scale(size),w=measurer.width(text,size);let left=x-w/2;const lines=[];
 for(const c of text){const g=glyph(c);if(g)for(const part of g.d.split('M').filter(Boolean)){const pts=part.replace('L',' ').trim().split(/\s+/).map(p=>p.split(',').map(Number));lines.push(pts.map(([gx,gy])=>[left+gx*s+(rand()-.5)*.35,y+(gy-BASE)*s+(rand()-.5)*.35]));}left+=advance(c)*s;}
 return lines;}
const labelLines=(rows,x,y,size,rand)=>rows.flatMap((row,i)=>letters(row,x,y+(i-(rows.length-1)/2)*size*LINE+size*.34,size,rand));
const rectPts=(x,y,w,h)=>[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]];
function roundPts(x,y,w,h,r){r=Math.min(r,h/2,w/2);const pts=[],arc=(cx,cy,a0)=>{for(let k=0;k<=6;k++){const a=a0+Math.PI/2*k/6;pts.push([cx+Math.cos(a)*r,cy+Math.sin(a)*r]);}};
 arc(x+w-r,y+r,-Math.PI/2);arc(x+w-r,y+h-r,0);arc(x+r,y+h-r,Math.PI/2);arc(x+r,y+r,Math.PI);pts.push(pts[0]);return pts;}
const ellipsePts=(cx,cy,rx,ry,n=40,a0=0,turn=1)=>Array.from({length:n+1},(_,k)=>{const a=a0+Math.PI*2*turn*k/n;return [cx+Math.cos(a)*rx,cy+Math.sin(a)*ry];});
function head(tip,from,rand,size=11){const m=dist(tip,from)||1,ux=(tip[0]-from[0])/m,uy=(tip[1]-from[1])/m;return [-1,1].map(side=>pencil([[tip[0]-ux*size-uy*side*size*.55,tip[1]-uy*size+ux*side*size*.55],tip],rand,.3,.6));}
function dashes(line){const pts=pencil(line,()=>.5,0,0),out=[];let run=[pts[0]],on=true,acc=0;for(let i=1;i<pts.length;i++){acc+=dist(pts[i],pts[i-1]);if(on)run.push(pts[i]);if(acc>=(on?9:7)){if(on)out.push(run);on=!on;acc=0;run=[pts[i]];}}if(on&&run.length>1)out.push(run);return out;}
const unescape=s=>s.replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'");

// Lay out with Pele, then redraw every node, edge and edge label by hand.
const {svg}=render(fold(mermaid),{fontSize:SIZE,measurer,maxWidth:spec.maxWidth||1600,config:{flowchart:{wrappingWidth:spec.wrap||260,nodeSpacing:spec.nodeSpacing||30,rankSpacing:spec.rankSpacing||50}}});
if(!/pele-flowchart/.test(svg))throw new Error('pele-draw handles Mermaid flowcharts (flowchart TD/LR/BT/RL) only.');
const [,vw,vh]=svg.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/),rand=rng(spec.seed??hash(id)),parts={},boxes={},toneOf={};
const toneFor=cls=>cls.split(/\s+/).find(c=>theme.lines[c])||'n';
for(const [,shape,cls,nid,tx,ty,body] of svg.matchAll(/<g class="pele-node pele-shape-([\w-]+)\s*([^"]*)" data-id="([^"]+)" transform="translate\(([-\d.]+),([-\d.]+)\)">(.*?)<\/g>/g)){
 const cx=+tx,cy=+ty,tone=toneFor(cls);let pts;toneOf[nid]=tone;
 const rect=body.match(/<rect x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"([^>]*)>/),poly=body.match(/<polygon points="([^"]+)"/),circ=body.match(/<(?:circle|ellipse)[^>]*?(?:r|rx)="([\d.]+)"(?:[^>]*?ry="([\d.]+)")?/);
 if(rect){const [x,y,w,h]=rect.slice(1,5).map(Number),rx=+(rect[5].match(/ rx="([\d.]+)"/)?.[1]||0);pts=rx>2?roundPts(cx+x,cy+y,w,h,rx):rectPts(cx+x,cy+y,w,h);}
 else if(poly){pts=poly[1].trim().split(/\s+/).map(p=>p.split(',').map(Number)).map(([x,y])=>[cx+x,cy+y]);pts.push(pts[0]);}
 else if(circ){pts=ellipsePts(cx,cy,+circ[1],+(circ[2]||circ[1]),48,-Math.PI/2);}
 else throw new Error(`Node ${nid}: Pele shape "${shape}" is not supported yet; use [], (), ([]), {}, {{}}, [//] or (())`);
 const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]);boxes[nid]=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
 const rows=[...body.matchAll(/<tspan[^>]*>([^<]*)<\/tspan>/g)].map(m=>unescape(m[1]));if(!rows.length){const t=body.match(/<text[^>]*>([^<]*)<\/text>/);if(t)rows.push(unescape(t[1]));}
 parts[nid]=[fillOf('w',tone,pts),...stroke('l',tone,[pencil(pts,rand,.7,3)]),...stroke('t','n',labelLines(rows,cx,cy,SIZE,rand))];}
const edgeIds=[];
for(const [,eid,body] of svg.matchAll(/<g class="pele-edge(?: [^"]*)?" data-id="([^"]+)">(.*?)<\/g>/g)){
 const d=body.match(/<path d="([^"]+)"([^>]*)\/>/),marker=body.match(/<path class="pele-marker" d="([^"]+)"/),line=polylines(d[1])[0],dashed=/stroke-dasharray/.test(d[2]);
 const [,a,b]=eid.match(/^L_(.+)_(.+)_\d+$/)||[],tone=toneOf[a]||'n',drawn=dashed?dashes(line):[pencil(line,rand)];
 if(marker)drawn.push(...head(polylines(marker[1])[0][0],line.at(-1),rand));
 parts[eid]=stroke('l',tone,drawn);edgeIds.push(eid);}
for(const [,eid,x,y,w,h,text] of svg.matchAll(/<g class="pele-edge-label" data-id="([^"]+)"><rect x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*\/><text[^>]*>([^<]*)<\/text>/g))
 parts[eid].push(fillOf('bg','n',rectPts(+x,+y,+w,+h)),...stroke('t',toneOf[eid.match(/^L_(.+)_.+_\d+$/)?.[1]]||'n',labelLines([unescape(text)],+x+ +w/2,+y+ +h/2,SIZE*.875,rand)));

// Step ids: a node id; an edge as "A>B" (add "#1" for a second A to B edge); "!A" circles node A in the mark colour.
function partsFor(ref){
 if(ref.startsWith('!')){const b=boxes[ref.slice(1)];if(!b)throw new Error(`Mark ${ref}: no node ${ref.slice(1)}`);const cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2,rx=(b[2]-b[0])/2+13,ry=(b[3]-b[1])/2+11;
  // A squared-off loop (superellipse) hugs a box the way a quick pen circle does; it laps past its start.
  const loop=Array.from({length:65},(_,k)=>{const a=-2.2+Math.PI*2*1.1*k/64,c=Math.cos(a),s=Math.sin(a),grow=1+k*.0012;return [cx+Math.sign(c)*Math.abs(c)**.5*rx*grow,cy+Math.sign(s)*Math.abs(s)**.5*ry*grow];});
  return stroke('m','mark',[pencil(loop,rand,1.4,2)]);}
 const e=ref.match(/^(.+?)>(.+?)(?:#(\d+))?$/);if(e){const eid=`L_${e[1]}_${e[2]}_${e[3]||0}`;if(!parts[eid])throw new Error(`Edge ${ref}: no edge ${e[1]} to ${e[2]}. Edges here: ${edgeIds.join(', ')}`);return parts[eid];}
 if(!parts[ref])throw new Error(`Step draws unknown node ${ref}. Nodes: ${Object.keys(boxes).join(', ')}`);return parts[ref];}
const used=new Set(),steps=spec.steps.map((s,i)=>{for(const r of s.draws){if(!r.startsWith('!')){const k=r.includes('>')?r.replace(/^(.+?)>(.+?)(?:#(\d+))?$/,(_,a,b,n)=>`L_${a}_${b}_${n||0}`):r;if(used.has(k))throw new Error(`Step ${i+1} draws ${r} again`);used.add(k);}}
 return {caption:s.caption||'',hold:s.hold,strokes:s.draws.flatMap(partsFor)};});
const missed=[...Object.keys(boxes),...edgeIds].filter(k=>!used.has(k));
if(missed.length)console.warn(`Note: never drawn: ${missed.map(k=>k.replace(/^L_(.+)_(.+)_(\d+)$/,(_,a,b,n)=>`${a}>${b}${n>0?'#'+n:''}`)).join(', ')}`);
const art={width:Math.ceil(+vw),height:Math.ceil(+vh),steps};

// Static SVG with literal colours, so it pastes into PowerPoint, Keynote, Google Slides or an LMS page.
const colour=(kind,tone)=>kind==='w'?theme.tones[tone]:kind==='bg'?theme.bg:kind==='m'?theme.mark:kind==='t'&&tone==='n'?theme.ink:theme.lines[tone];
const pathSvg=([kind,tone,d])=>kind==='w'||kind==='bg'?`<path d="${d}" fill="${colour(kind,tone)}"${kind==='w'?' fill-opacity=".85"':''}/>`:`<path d="${d}" fill="none" stroke="${colour(kind,tone)}" stroke-width="${kind==='t'?1.5:kind==='m'?2.6:1.9}" stroke-linecap="round" stroke-linejoin="round"/>`;
const stillSvg=upto=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -12 ${art.width+24} ${art.height+24}" width="${art.width+24}" height="${art.height+24}"><rect x="-12" y="-12" width="${art.width+24}" height="${art.height+24}" fill="${theme.bg}"/>${art.steps.slice(0,upto).map(s=>`<g>${s.strokes.map(pathSvg).join('')}</g>`).join('')}</svg>\n`;
await mkdir(path.join(outDir,`${id}-steps`),{recursive:true});
await writeFile(path.join(outDir,`${id}.svg`),stillSvg(art.steps.length));
for(let i=1;i<=art.steps.length;i++)await writeFile(path.join(outDir,`${id}-steps`,`${String(i).padStart(2,'0')}.svg`),stillSvg(i));

// The player: one self-contained HTML file. The timeline is a pure function of time, so the
// MP4 export seeks it frame by frame and gets exactly what a viewer sees.
const esc=x=>String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const html=`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(spec.title||id)}</title><style>
:root{--bg:${theme.bg};--ink:${theme.caption};--muted:${theme.muted}}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);font:clamp(17px,2.4vw,30px)/1.35 Georgia,'Iowan Old Style',serif}
main{height:100%;display:grid;grid-template-rows:auto 1fr auto auto;gap:.4em;padding:clamp(12px,2.5vw,36px)}
h1{margin:0;font-size:1.05em;font-weight:600}h1:empty{display:none}
.stage{min-height:0;display:flex;align-items:center;justify-content:center;cursor:pointer}
.stage svg{width:100%;height:100%}
.cap{min-height:2.7em;margin:0;text-align:center}.nocap .cap{visibility:hidden}
nav{display:flex;gap:.5em;align-items:center;justify-content:center;font-size:.6em;color:var(--muted)}
nav button{font:inherit;color:inherit;background:none;border:1px solid currentColor;border-radius:6px;padding:.35em .9em;min-height:44px;min-width:44px;cursor:pointer}
nav button:focus-visible{outline:3px solid var(--ink);outline-offset:2px}.video nav{display:none}.video h1{display:none}
</style></head><body><main id="m"><h1>${esc(spec.title||'')}</h1>
<div class="stage" id="stage">${`<svg viewBox="-12 -12 ${art.width+24} ${art.height+24}" role="img" aria-label="${esc(spec.alt||spec.title||'Diagram')}">${art.steps.map((s,i)=>`<g data-step="${i}" visibility="hidden">${s.strokes.map(st=>{const p=pathSvg(st);return st[0]==='w'||st[0]==='bg'?p.replace('<path','<path data-fill="1"'):p.replace('<path',`<path data-len="${st[3]}"`);}).join('')}</g>`).join('')}</svg>`}</div>
<p class="cap" id="cap" aria-live="polite"></p>
<nav><button id="back" aria-label="Back">&larr;</button><button id="next">Start</button><span id="count"></span><button id="capbtn" aria-pressed="true">Captions</button></nav></main>
<script>
const STEPS=${JSON.stringify(art.steps.map(s=>({caption:s.caption,hold:s.hold,len:s.strokes.reduce((n,x)=>n+x[3],0)}))).replace(/</g,'\\u003c')};
const DRAW_PX_PER_MS=${spec.speed||0.9},REST=${spec.rest??1.2};
// Draw time per step scales with pencil length, clamped so tiny and huge steps both read well.
const drawMs=i=>Math.min(4000,Math.max(700,STEPS[i].len/DRAW_PX_PER_MS));
const groups=[...document.querySelectorAll('[data-step]')],cap=document.getElementById('cap'),count=document.getElementById('count'),nextBtn=document.getElementById('next');
for(const p of document.querySelectorAll('[data-len]')){const L=+p.dataset.len+4;p.style.strokeDasharray=L+' '+L;}
const offsets=groups.map(g=>{let at=0;return [...g.querySelectorAll('path')].map(p=>{const len=+(p.dataset.len||0),o=at;at+=len;return [p,o,len];});});
// Show step i at progress f (0..1): earlier steps whole, later hidden, strokes in drawing order.
function paint(i,f){groups.forEach((g,k)=>g.setAttribute('visibility',k<=i?'visible':'hidden'));
 groups.forEach((g,k)=>{if(k>i)return;const total=STEPS[k].len||1,head=(k<i?1:f)*total;
  for(const [p,o,len] of offsets[k]){if(!len){p.style.opacity=k<i?1:Math.min(1,f*3);continue;}const on=head>o;p.style.opacity=on?1:0;p.style.strokeDashoffset=on?Math.max(0,len-(head-o)):len+2;}});
 cap.textContent=i<0?'':STEPS[i].caption;count.textContent=i<0?'':'Step '+(i+1)+' of '+STEPS.length;
 nextBtn.textContent=i<0?'Start':i>=STEPS.length-1&&f>=1?'Again':'Next';document.getElementById('back').disabled=i<=0;}
let cur=-1,raf=0;const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
function go(i,animate=true){cancelAnimationFrame(raf);cur=i;if(i<0||!animate||reduced)return paint(i,1);const t0=performance.now(),ms=drawMs(i);
 const tick=t=>{const f=Math.min(1,(t-t0)/ms);paint(i,f);if(f<1)raf=requestAnimationFrame(tick);else{raf=0;if(auto&&cur<STEPS.length-1)setTimeout(()=>{if(auto&&cur===i)go(i+1);},(STEPS[i].hold??REST)*1000);}};raf=requestAnimationFrame(tick);}
// Next finishes a step that is still drawing before moving on, so a clicker never skips a step.
function next(){if(raf){cancelAnimationFrame(raf);raf=0;return paint(cur,1);}if(cur>=STEPS.length-1)return go(0);go(cur+1);}
function back(){auto=false;if(cur>0)go(cur-1,false);}
const q=new URLSearchParams(location.search);let auto=q.has('autoplay');
document.getElementById('stage').onclick=()=>{auto=false;next();};nextBtn.onclick=()=>{auto=false;next();};document.getElementById('back').onclick=back;
document.getElementById('capbtn').onclick=e=>{const on=document.getElementById('m').classList.toggle('nocap');e.target.setAttribute('aria-pressed',String(!on));};
addEventListener('keydown',e=>{if(e.target.closest&&e.target.closest('button')&&(e.key===' '||e.key==='Enter'))return;
 if(['ArrowRight','PageDown',' ','Enter','n'].includes(e.key)){e.preventDefault();auto=false;next();}
 else if(['ArrowLeft','PageUp','Backspace','p'].includes(e.key)){e.preventDefault();back();}
 else if(e.key==='Home'){auto=false;go(-1);}else if(e.key==='End'){auto=false;go(STEPS.length-1,false);}
 else if(e.key==='c')document.getElementById('capbtn').click();else if(e.key==='f')document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen?.();});
if(q.has('nocap'))document.getElementById('m').classList.add('nocap');
if(q.has('step'))go(Math.min(STEPS.length,+q.get('step'))-1,false);else if(auto)go(0);else paint(-1,1);
// Video export: a fixed timeline of lead-in, then for each step its draw time and its hold.
window.__timeline=()=>{let t=${spec.leadIn??0.6};const segs=STEPS.map((s,i)=>{const seg={i,start:t,draw:drawMs(i)/1000,hold:s.hold??REST};t+=seg.draw+seg.hold;return seg;});return {segs,total:t+${spec.tail??1.5}};};
window.__seek=sec=>{const {segs}=window.__timeline();let i=-1,f=1;for(const s of segs){if(sec>=s.start){i=s.i;f=Math.min(1,(sec-s.start)/s.draw);}}paint(i,f);};
if(q.has('video'))document.getElementById('m').classList.add('video');
</script></body></html>
`;
await writeFile(path.join(outDir,`${id}.html`),html);
console.log(`Wrote ${id}.html, ${id}.svg and ${art.steps.length} build SVGs to ${outDir} (${art.width}x${art.height}, ${(html.length/1024).toFixed(0)} KiB player).`);

if(args.includes('--mp4')){
 const {chromium}=createRequire(import.meta.url)('playwright');const {spawn}=await import('node:child_process');
 const [W,H]=flag('--size','1920x1080').split('x').map(Number),fps=+flag('--fps',30);
 const browser=await chromium.launch(),page=await browser.newPage({viewport:{width:W,height:H}});
 const url=pathToFileURL(path.resolve(outDir,`${id}.html`));url.search=spec.videoCaptions===false?'video&nocap':'video';await page.goto(url.href);
 const {total}=await page.evaluate(()=>window.__timeline());
 const out=path.join(outDir,`${id}.mp4`),ff=spawn('ffmpeg',['-y','-loglevel','error','-f','image2pipe','-framerate',String(fps),'-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-movflags','+faststart',out],{stdio:['pipe','inherit','inherit']});
 const done=new Promise((res,rej)=>ff.on('close',c=>c?rej(new Error('ffmpeg failed '+c)):res()));
 const frames=Math.ceil(total*fps);for(let k=0;k<frames;k++){await page.evaluate(t=>window.__seek(t),k/fps);const png=await page.screenshot({type:'png'});if(!ff.stdin.write(png))await new Promise(r=>ff.stdin.once('drain',r));}
 ff.stdin.end();await done;await browser.close();console.log(`Wrote ${id}.mp4: ${frames} frames, ${total.toFixed(1)} s at ${W}x${H}.`);}
```
