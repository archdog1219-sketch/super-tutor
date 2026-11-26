// @ts-nocheck
/* Otto, the corner mascot, drawn as pixel art from shapes. Ported from design/mascot/otto.html (the design page is the
   place to try changes). Pure drawing: no timers, no DOM except the canvas passed to paint(). */

export type Mood = 'idle' | 'happy' | 'sad' | 'think' | 'sleep' | 'poke' | 'play'

const C={k:'#1b1f2a',body:'#9b6bd6',shade:'#7048b0',light:'#cdb0f5',spot:'#b58ae6',gold:'#f2b441',lens:'#f4fbff',tear:'#6fb7ff',floor:'#d9deea',star:'#ffd23f'};

export function frame(t: number, o: { state: Mood; air?: number; squash?: number; hang?: number; rise?: number }, N: number, hopUntil: number) {
  const state=o.state, air=o.air||0, squash=o.squash||0;
  const s=N/32, px=new Map(), fx=new Map(), front=new Map(), back=new Map();
  const put=(m,x,y,c)=>{x=Math.round(x);y=Math.round(y);if(x>=0&&y>=0&&x<N&&y<N)m.set(x+','+y,c)};
  const circle=(m,cx,cy,r,c)=>{put(m,Math.floor(cx*s),Math.floor(cy*s),c);const R=Math.ceil(r*s)+1;for(let y=Math.floor(cy*s-R);y<=cy*s+R;y++)for(let x=Math.floor(cx*s-R);x<=cx*s+R;x++){const dx=(x+.5)/s-cx,dy=(y+.5)/s-cy;if(dx*dx+dy*dy<=r*r)put(m,x,y,c)}};
  const ell=(m,cx,cy,rx,ry,c)=>{for(let y=Math.floor((cy-ry)*s);y<=(cy+ry)*s;y++)for(let x=Math.floor((cx-rx)*s);x<=(cx+rx)*s;x++){const dx=((x+.5)/s-cx)/rx,dy=((y+.5)/s-cy)/ry;if(dx*dx+dy*dy<=1)put(m,x,y,c)}};
  const bez=(m,P,w0,w1,c)=>{for(let i=0;i<=100;i++){const u=i/100,v=1-u;const x=v*v*v*P[0][0]+3*v*v*u*P[1][0]+3*v*u*u*P[2][0]+u*u*u*P[3][0];const y=v*v*v*P[0][1]+3*v*v*u*P[1][1]+3*v*u*u*P[2][1]+u*u*u*P[3][1];circle(m,x,y,(w0+(w1-w0)*u)/2,c)}};
  const line=(m,x0,y0,x1,y1,c,w=1)=>{for(let i=0;i<=40;i++){const u=i/40;circle(m,x0+(x1-x0)*u,y0+(y1-y0)*u,w/2,c)}};

  const GY=31.4;                                              // the ground: the bottom edge of the screen
  const hop = t<hopUntil ? 3.0*Math.sin((hopUntil-t)/350*Math.PI) : 0;
  const hang = o.hang||0;
  const rise = o.rise ?? 1, up = rise<1;                        // getting back on his feet after a toss: 0 = flat out, 1 = standing
  const e = up ? 1-Math.pow(1-rise,3) : 1;
  const stretch = up && rise>0.72 ? Math.sin((rise-0.72)/0.28*Math.PI)*1.0 : 0;   // a little stretch as he straightens
  const cheer = state==='happy' ? Math.abs(Math.sin(t/250)) : state==='poke' ? 0.7*Math.abs(Math.sin(t/110)) : 0;
  const swing = hang ? Math.sin(t/820)*1.7 : 0;                 // a pendulum swing while he hangs
  const lift = hop + cheer*2.6;                               // how far his whole body is off the ground
  const breath = Math.sin(t/(state==='sleep'?1500:950));
  const squat = (state==='sad'?2.2:state==='sleep'?1.4:0) + squash*2.2 + (up?(1-e)*4.6-stretch:0);   // knees bend
  const sway = (state==='idle'||state==='think' ? Math.sin(t/2600)*0.8 : 0) + (up?Math.sin(t/70)*(1-rise)*1.3 - (1-rise)*1.8:0); // weight shifting side to side
  const my = (hang?9.2:11.0) + squat*0.9 - lift + breath*0.15;            // head centre
  const baseY = (hang?17.2:21.0) + squat - lift*0.95;                     // where the arms leave the body
  const bx = 16 + sway*0.6;

  // ----- eight arms hang from the body in a tight bunch and rest on the ground, tips curling on the floor
  const feetX=[8.8,6.7,4.8,2.9];                              // outer .. inner, distance from the centre line
  const legs=[];
  let paddle=null;
  [-1,1].forEach(d=>[0,1,2,3].forEach(k=>{
    const i=(d<0?0:4)+k, near=3-k;
    let lifted=0;
    if(state==='idle'||state==='think'){lifted=Math.max(0,Math.sin(t/1300+i*1.9)-0.82)*9}               // now and then one tip lifts and curls, then plants again
    if(state==='think'&&d<0&&k===3)lifted=Math.max(0,Math.sin(t/330))*1.3;                                // tapping while he waits
    let footX=16+d*feetX[k]*(1+(up?(1-e)*0.55:0)), footY=GY-lifted-(lift>0?lift:0), hook=k<=1&&state!=='sad'&&!(up&&rise<0.5);
    if(state==='sad'){footX=16+d*(feetX[k]+1.0);hook=false}
    if(air>0){footY=baseY+6.4+k*0.6;footX=16+d*(2.2+k*0.9);hook=false}
    let P0=[16+d*(0.9+near*0.5)+sway*0.5,baseY+0.6];
    let P1=[P0[0]+d*(1.2+near*0.9),P0[1]+2.8], P2=[footX+d*(0.8+near*0.2),footY-5.8+squat*0.5];
    let P3=[footX,footY];
    if((state==='happy'||state==='poke')&&k===0){const w=Math.sin(t/140+d)*1.2;P1=[P0[0]+d*4,P0[1]-3];P2=[16+d*(10.5+w*0.3),6.5+w*0.4];P3=[16+d*(10.8+w*0.5),2.6+w*0.5];hook=false}
    if(state==='think'&&d>0&&k===3){const b=Math.sin(t/520)*0.3;P1=[P0[0]+4.6,P0[1]-0.6];P2=[19.6+3.0,my+9.4];P3=[19.6+sway*0.4,my+5.6+b];legs.push({d,k,P:[P0,P1,P2,P3],front:true});return}
    if(hang){            // hanging from the edge of a button: two arms grip it, the others dangle and swing
      const sw=swing*(1+k*0.15);
      if(k===0){P1=[16+d*5.8,baseY-3.4];P2=[16+d*5.4,5.2];P3=[16+d*3.4+swing*0.2,1.4];hook=false}
      else {P1=[P0[0]+d*(1.6+k*0.4),P0[1]+3.4];P2=[P0[0]+d*(2.2+k*1.0)+sw*0.5,P0[1]+7.4];P3=[16+d*(2.0+k*1.3)+sw,baseY+11.2+k*0.5];hook=false}
    }
    if(state==='play'&&!hang&&d>0&&k===0){      // right outer arm holds a paddle
      const ph=(t%900)/900, dip=ph<0.12?1.6*(1-ph/0.12):0, tx=16+10.6, ty=15.2+dip;
      P1=[P0[0]+4.4,P0[1]-1.4];P2=[tx-0.4,ty+4.6];P3=[tx,ty];hook=false;
      paddle={tx,ty,ph,n:Math.floor(t/900)};
    }
    legs.push({d,k,P:[P0,P1,P2,P3],hook,planted:!hang&&P3[1]>=GY-0.05});
  }));
  legs.filter(l=>!l.front).sort((a,b)=>a.k-b.k).forEach(l=>{
    const m=new Map();
    bez(m,l.P,2.9,1.5,C.body);
    const [fx_,fy_]=l.P[3];
    if(l.planted){ell(m,fx_+l.d*0.5,fy_-0.3,l.hook?2.0:1.7,0.9,C.body);put(m,Math.floor((fx_-0.3)*s),Math.floor((fy_-0.9)*s),C.light)}   // a flat pad where it touches the ground
    if(l.hook)bez(m,[[fx_,fy_-0.4],[fx_+l.d*1.8,fy_-0.2],[fx_+l.d*3.0,fy_-1.0],[fx_+l.d*3.6,fy_-2.5]],1.4,0.8,C.body);          // the tip curls outward off the floor
    // every arm gets its own dark edge, so neighbouring arms stay separate instead of merging into one shape
    const edge=[];m.forEach((c,k)=>{const [x,y]=k.split(',').map(Number);[[1,0],[-1,0],[0,1],[0,-1]].forEach(([dx,dy])=>{const kk=(x+dx)+','+(y+dy);if(!m.has(kk)&&x+dx>=0&&y+dy>=0&&x+dx<N&&y+dy<N)edge.push(kk)})});
    edge.forEach(kk=>px.set(kk,C.k));m.forEach((c,k)=>px.set(k,c));
  });
  legs.filter(l=>l.front).forEach(l=>{bez(front,l.P,2.6,1.4,C.body);circle(front,l.P[3][0],l.P[3][1],0.7,C.light)});

  // ----- body: round head tapering into a narrow neck that the arms grow from
  const hx=16+sway*0.6+swing*0.5, rx=6.4*(1+breath*0.012), ry=7.0*(1-breath*0.01)*(1-squash*0.05);
  ell(px,hx,my,rx,ry,C.body);
  const neckTop=my+ry-1.4, neckBot=baseY+1.2;
  for(let y=Math.floor(neckTop*s);y<=neckBot*s;y++){const u=((y+.5)/s-neckTop)/(neckBot-neckTop);const w=(rx*0.7)*(1-u)+(2.5+0.9*u*u)*u;
    for(let x=Math.floor((bx*u+hx*(1-u)-w)*s);x<=(bx*u+hx*(1-u)+w)*s;x++)put(px,x,y,C.body)}
  for(let y=0;y<N;y++)for(let x=0;x<N;x++){const k=x+','+y;if(px.get(k)!==C.body)continue;const X=(x+.5)/s,Y=(y+.5)/s;if((X-hx)/7.3+(Y-my)/7.5>0.85||(Y>my+ry&&X>hx))px.set(k,C.shade)}
  ell(px,hx-2.5,my-3.4,1.6,2.3,C.light);circle(px,hx-3.1,my-4.6,0.7,'#ffffff');
  circle(px,hx+2.9,my-1.7,0.7,C.spot);circle(px,hx-0.6,my+0.5,0.5,C.spot);

  // ----- small gold glasses and eyes
  const gy=my+2.0, off=3.4, gr=2.7, lx=hx-off, rxx=hx+off;
  const ring=cx=>{for(let y=Math.floor((gy-gr-1)*s);y<=(gy+gr+1)*s;y++)for(let x=Math.floor((cx-gr-1)*s);x<=(cx+gr+1)*s;x++){const d=Math.hypot((x+.5)/s-cx,(y+.5)/s-gy);if(d<=gr&&d>gr-0.95)put(px,x,y,C.gold);else if(d<=gr-0.95)put(px,x,y,C.lens)}};
  ring(lx);ring(rxx);line(px,lx+gr-0.3,gy-0.4,rxx-gr+0.3,gy-0.4,C.gold,0.9);
  line(px,lx-gr+0.3,gy-0.8,lx-gr-1.5,gy-1.5,C.gold,0.9);line(px,rxx+gr-0.3,gy-0.8,rxx+gr+1.5,gy-1.5,C.gold,0.9);
  const blink=(t%3300)<120||state==='sleep'||(up&&rise<0.3);
  let lookX=[0,0.8,0,-0.8][Math.floor(t/2600)%4],lookY=0;
  if(state==='think'){lookX=0.8;lookY=-0.8}if(state==='sad'){lookX=0;lookY=0.7}
  [lx,rxx].forEach(cx=>{
    if(blink)line(px,cx-1.2,gy+0.5,cx+1.2,gy+0.5,C.k,0.9);
    else if(state==='happy'){line(px,cx-1.4,gy+0.9,cx,gy-0.6,C.k,0.9);line(px,cx,gy-0.6,cx+1.4,gy+0.9,C.k,0.9)}
    else if(state==='poke'||(up&&rise<0.7)){circle(px,cx,gy,0.7,C.k)}
    else ell(px,cx+lookX,gy+lookY,0.8,1.3,C.k)});
  if(state==='sad'){line(px,lx-2.4,gy-3.8,lx+0.8,gy-3.1,C.k,0.9);line(px,rxx-0.8,gy-3.1,rxx+2.4,gy-3.8,C.k,0.9);circle(px,lx-1.1,gy+3.4,0.6,C.tear)}
  front.forEach((c,k)=>px.set(k,c));
  if(paddle){          // a small table-tennis paddle and a ball he keeps in the air
    const {tx,ty,ph,n}=paddle, hx2=tx+0.8, hy2=ty-3.2;
    line(px,tx,ty,hx2,hy2+1.6,'#c58a4a',1.3);circle(px,hx2,hy2,2.4,'#a3262b');circle(px,hx2,hy2,1.9,'#e5484d');
    const xo=[0,2.6,-1.8,3.4][n%4], bx=hx2-0.6+xo*Math.sin(Math.PI*ph), by=hy2-2.4-10.0*Math.sin(Math.PI*ph);
    circle(px,bx,by,0.95,'#ffffff');
  }

  // back arms go behind everything: only keep their pixels where the body has none
  const all=new Map(back);px.forEach((c,k)=>all.set(k,c));
  const out=new Map(),has=(x,y)=>all.has(x+','+y);
  all.forEach((c,k)=>{const [x,y]=k.split(',').map(Number);[[1,0],[-1,0],[0,1],[0,-1]].forEach(([dx,dy])=>{if(!has(x+dx,y+dy)){const X=x+dx,Y=y+dy;if(X>=0&&Y>=0&&X<N&&Y<N)out.set(X+','+Y,C.k)}})});
  if(state==='happy'&&Math.floor(t/220)%2){[[2.5,6],[29.5,5],[1.5,14],[30.5,13]].forEach(([x,y])=>{line(fx,x-1,y,x+1,y,C.star,0.8);line(fx,x,y-1,x,y+1,C.star,0.8)})}
  return {out,px:all,fx};
}

export function paint(canvas: HTMLCanvasElement, t: number, o: { state: Mood; air?: number; squash?: number; hang?: number; rise?: number }, N = 48, hopUntil = 0) {
  const f = frame(t, o, N, hopUntil), g = canvas.getContext('2d')
  if (!g) return
  if (canvas.width !== N) canvas.width = canvas.height = N
  g.clearRect(0, 0, N, N)
  ;[f.out, f.px, f.fx].forEach(layer => layer.forEach((c, k) => { const [x, y] = k.split(',').map(Number); g.fillStyle = c; g.fillRect(x, y, 1, 1) }))
}

// ---------------------------------------------------------------------------------------------------------------------
// Rag-doll drawing: the same octopus, but placed from simulated points. Coordinates are in "units" (the 32-unit sprite
// grid scaled up to the larger canvas), already converted by the caller.

export interface RagPose {
  base: [number, number]
  head: [number, number]
  arms: [number, number][][]          // eight chains of points, root first
  impact: boolean                       // squint for a moment after a bump
  held: boolean
}

export function frameRagdoll(t: number, rag: RagPose, N: number, U = 64) {
  const s = N / U
  const px = new Map<string, string>()
  const put = (x: number, y: number, c: string) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && y >= 0 && x < N && y < N) px.set(x + ',' + y, c) }
  const circle = (cx: number, cy: number, r: number, c: string) => {
    put(Math.floor(cx * s), Math.floor(cy * s), c)
    const R = Math.ceil(r * s) + 1
    for (let y = Math.floor(cy * s - R); y <= cy * s + R; y++) for (let x = Math.floor(cx * s - R); x <= cx * s + R; x++) { const dx = (x + .5) / s - cx, dy = (y + .5) / s - cy; if (dx * dx + dy * dy <= r * r) put(x, y, c) }
  }
  const line = (x0: number, y0: number, x1: number, y1: number, c: string, w0: number, w1 = w0) => {
    const n = Math.max(8, Math.ceil(Math.hypot(x1 - x0, y1 - y0) * s * 1.5))
    for (let i = 0; i <= n; i++) { const u = i / n; circle(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, (w0 + (w1 - w0) * u) / 2, c) }
  }
  const [bx, by] = rag.base, [hx, hy] = rag.head
  const up = Math.hypot(hx - bx, hy - by) || 1, th = Math.atan2((hx - bx) / up, -(hy - by) / up)
  const cs = Math.cos(th), sn = Math.sin(th)
  const toWorld = (lx: number, ly: number): [number, number] => [hx + cs * lx - sn * ly, hy + sn * lx + cs * ly]

  // arms (thick at the root, thin at the tip), each with its own dark edge
  rag.arms.forEach(chain => {
    const m = new Map<string, string>()
    const save = new Map(px); px.clear()
    let prev: [number, number] = [bx, by]
    chain.forEach((pt, i) => { line(prev[0], prev[1], pt[0], pt[1], C.body, 2.9 - i * 0.45, 2.9 - (i + 1) * 0.45); prev = pt })
    circle(prev[0], prev[1], 0.5, C.light)
    px.forEach((c, k) => m.set(k, c))
    px.clear(); save.forEach((c, k) => px.set(k, c))
    const edge: string[] = []
    m.forEach((c, k) => { const [x, y] = k.split(',').map(Number); ;[[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([dx, dy]) => { const kk = (x + dx) + ',' + (y + dy); if (!m.has(kk) && x + dx >= 0 && y + dy >= 0 && x + dx < N && y + dy < N) edge.push(kk) }) })
    edge.forEach(kk => px.set(kk, C.k)); m.forEach((c, k) => px.set(k, c))
  })
  // neck and head
  line(bx, by, hx, hy + 3, C.body, 5.0, 9.5)
  const R = 6.5, RY = 7.0
  for (let y = Math.floor((hy - 10) * s); y <= (hy + 10) * s; y++) for (let x = Math.floor((hx - 10) * s); x <= (hx + 10) * s; x++) {
    const dx = (x + .5) / s - hx, dy = (y + .5) / s - hy
    const lx = cs * dx + sn * dy, ly = -sn * dx + cs * dy
    if ((lx / R) ** 2 + (ly / RY) ** 2 <= 1) put(x, y, (lx / 7.3 + ly / 7.5 > 0.85) ? C.shade : C.body)
  }
  const [lx2, ly2] = toWorld(-2.5, -3.4); circle(lx2, ly2, 1.4, C.light); circle(...toWorld(-3.1, -4.6), 0.6, '#ffffff')
  // glasses and eyes, turning with his head
  const eyes = [toWorld(-3.4, 2.0), toWorld(3.4, 2.0)]
  eyes.forEach(([ex, ey]) => {
    for (let y = Math.floor((ey - 4) * s); y <= (ey + 4) * s; y++) for (let x = Math.floor((ex - 4) * s); x <= (ex + 4) * s; x++) {
      const d = Math.hypot((x + .5) / s - ex, (y + .5) / s - ey)
      if (d <= 2.7 && d > 1.75) put(x, y, C.gold); else if (d <= 1.75) put(x, y, C.lens)
    }
  })
  line(eyes[0][0], eyes[0][1], eyes[1][0], eyes[1][1], C.gold, 0.9)
  eyes.forEach(([ex, ey], i) => {
    if (rag.impact) { const a = toWorld(i ? 2.4 : -2.4, 1.2), b = toWorld(i ? 4.4 : -4.4, 2.0), c2 = toWorld(i ? 2.4 : -2.4, 2.8); line(a[0], a[1], b[0], b[1], C.k, 0.9); line(b[0], b[1], c2[0], c2[1], C.k, 0.9) }
    else circle(ex, ey, rag.held ? 0.8 : 0.65, C.k)
  })
  const out = new Map<string, string>()
  px.forEach((c, k) => { const [x, y] = k.split(',').map(Number); ;[[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([dx, dy]) => { const kk = (x + dx) + ',' + (y + dy); if (!px.has(kk) && x + dx >= 0 && y + dy >= 0 && x + dx < N && y + dy < N) out.set(kk, C.k) }) })
  return { out, px, fx: new Map<string, string>() }
}

export function paintRagdoll(canvas: HTMLCanvasElement, t: number, rag: RagPose, N = 96) {
  const f = frameRagdoll(t, rag, N), g = canvas.getContext('2d')
  if (!g) return
  if (canvas.width !== N) canvas.width = canvas.height = N
  g.clearRect(0, 0, N, N)
  ;[f.out, f.px].forEach(layer => layer.forEach((c, k) => { const [x, y] = k.split(',').map(Number); g.fillStyle = c; g.fillRect(x, y, 1, 1) }))
}
