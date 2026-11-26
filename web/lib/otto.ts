// @ts-nocheck
/* Otto, the corner mascot, drawn as pixel art from shapes. Ported from design/mascot/otto.html (the design page is the
   place to try changes). Pure drawing: no timers, no DOM except the canvas passed to paint(). */

export type Mood = 'idle' | 'happy' | 'sad' | 'think' | 'sleep'

const C={k:'#1b1f2a',body:'#9b6bd6',shade:'#7048b0',light:'#cdb0f5',spot:'#b58ae6',gold:'#f2b441',lens:'#f4fbff',tear:'#6fb7ff',floor:'#d9deea',star:'#ffd23f'};

export function frame(t: number, o: { state: Mood; air?: number; squash?: number }, N: number, hopUntil: number) {
  const state=o.state, air=o.air||0, squash=o.squash||0;
  const s=N/32, px=new Map(), fx=new Map(), front=new Map(), back=new Map();
  const put=(m,x,y,c)=>{x=Math.round(x);y=Math.round(y);if(x>=0&&y>=0&&x<N&&y<N)m.set(x+','+y,c)};
  const circle=(m,cx,cy,r,c)=>{put(m,Math.floor(cx*s),Math.floor(cy*s),c);const R=Math.ceil(r*s)+1;for(let y=Math.floor(cy*s-R);y<=cy*s+R;y++)for(let x=Math.floor(cx*s-R);x<=cx*s+R;x++){const dx=(x+.5)/s-cx,dy=(y+.5)/s-cy;if(dx*dx+dy*dy<=r*r)put(m,x,y,c)}};
  const ell=(m,cx,cy,rx,ry,c)=>{for(let y=Math.floor((cy-ry)*s);y<=(cy+ry)*s;y++)for(let x=Math.floor((cx-rx)*s);x<=(cx+rx)*s;x++){const dx=((x+.5)/s-cx)/rx,dy=((y+.5)/s-cy)/ry;if(dx*dx+dy*dy<=1)put(m,x,y,c)}};
  const bez=(m,P,w0,w1,c)=>{for(let i=0;i<=100;i++){const u=i/100,v=1-u;const x=v*v*v*P[0][0]+3*v*v*u*P[1][0]+3*v*u*u*P[2][0]+u*u*u*P[3][0];const y=v*v*v*P[0][1]+3*v*v*u*P[1][1]+3*v*u*u*P[2][1]+u*u*u*P[3][1];circle(m,x,y,(w0+(w1-w0)*u)/2,c)}};
  const line=(m,x0,y0,x1,y1,c,w=1)=>{for(let i=0;i<=40;i++){const u=i/40;circle(m,x0+(x1-x0)*u,y0+(y1-y0)*u,w/2,c)}};

  const GY=31.4;                                              // the ground: the bottom edge of the screen
  const hop = t<hopUntil ? 3.0*Math.sin((hopUntil-t)/350*Math.PI) : 0;
  const cheer = state==='happy' ? Math.abs(Math.sin(t/250)) : 0;
  const lift = hop + cheer*2.6;                               // how far his whole body is off the ground
  const breath = Math.sin(t/(state==='sleep'?1500:950));
  const squat = (state==='sad'?2.2:state==='sleep'?1.4:0) + squash*2.2;   // knees bend
  const sway = state==='idle'||state==='think' ? Math.sin(t/2600)*0.8 : 0; // weight shifting side to side
  const my = 11.0 + squat*0.9 - lift + breath*0.15;            // head centre
  const baseY = 21.0 + squat - lift*0.95;                     // where the arms leave the body
  const bx = 16 + sway*0.6;

  // ----- eight arms hang from the body in a tight bunch and rest on the ground, tips curling on the floor
  const feetX=[8.8,6.7,4.8,2.9];                              // outer .. inner, distance from the centre line
  const legs=[];
  [-1,1].forEach(d=>[0,1,2,3].forEach(k=>{
    const i=(d<0?0:4)+k, near=3-k;
    let lifted=0;
    if(state==='idle'||state==='think'){lifted=Math.max(0,Math.sin(t/1300+i*1.9)-0.82)*9}               // now and then one tip lifts and curls, then plants again
    if(state==='think'&&d<0&&k===3)lifted=Math.max(0,Math.sin(t/330))*1.3;                                // tapping while he waits
    let footX=16+d*feetX[k], footY=GY-lifted-(lift>0?lift:0), hook=k<=1&&state!=='sad';
    if(state==='sad'){footX=16+d*(feetX[k]+1.0);hook=false}
    if(air>0){footY=baseY+6.4+k*0.6;footX=16+d*(2.2+k*0.9);hook=false}
    let P0=[16+d*(0.9+near*0.5)+sway*0.5,baseY+0.6];
    let P1=[P0[0]+d*(1.2+near*0.9),P0[1]+2.8], P2=[footX+d*(0.8+near*0.2),footY-5.8+squat*0.5];
    let P3=[footX,footY];
    if(state==='happy'&&k===0){const w=Math.sin(t/140+d)*1.2;P1=[P0[0]+d*4,P0[1]-3];P2=[16+d*(10.5+w*0.3),6.5+w*0.4];P3=[16+d*(10.8+w*0.5),2.6+w*0.5];hook=false}
    if(state==='think'&&d>0&&k===3){const b=Math.sin(t/520)*0.3;P1=[P0[0]+4.6,P0[1]-0.6];P2=[19.6+3.0,my+9.4];P3=[19.6+sway*0.4,my+5.6+b];legs.push({d,k,P:[P0,P1,P2,P3],front:true});return}
    legs.push({d,k,P:[P0,P1,P2,P3],hook,planted:P3[1]>=GY-0.05});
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
  const hx=16+sway*0.6, rx=6.4*(1+breath*0.012), ry=7.0*(1-breath*0.01)*(1-squash*0.05);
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
  const blink=(t%3300)<120||state==='sleep';
  let lookX=[0,0.8,0,-0.8][Math.floor(t/2600)%4],lookY=0;
  if(state==='think'){lookX=0.8;lookY=-0.8}if(state==='sad'){lookX=0;lookY=0.7}
  [lx,rxx].forEach(cx=>{
    if(blink)line(px,cx-1.2,gy+0.5,cx+1.2,gy+0.5,C.k,0.9);
    else if(state==='happy'){line(px,cx-1.4,gy+0.9,cx,gy-0.6,C.k,0.9);line(px,cx,gy-0.6,cx+1.4,gy+0.9,C.k,0.9)}
    else ell(px,cx+lookX,gy+lookY,0.8,1.3,C.k)});
  if(state==='sad'){line(px,lx-2.4,gy-3.8,lx+0.8,gy-3.1,C.k,0.9);line(px,rxx-0.8,gy-3.1,rxx+2.4,gy-3.8,C.k,0.9);circle(px,lx-1.1,gy+3.4,0.6,C.tear)}
  front.forEach((c,k)=>px.set(k,c));

  // back arms go behind everything: only keep their pixels where the body has none
  const all=new Map(back);px.forEach((c,k)=>all.set(k,c));
  const out=new Map(),has=(x,y)=>all.has(x+','+y);
  all.forEach((c,k)=>{const [x,y]=k.split(',').map(Number);[[1,0],[-1,0],[0,1],[0,-1]].forEach(([dx,dy])=>{if(!has(x+dx,y+dy)){const X=x+dx,Y=y+dy;if(X>=0&&Y>=0&&X<N&&Y<N)out.set(X+','+Y,C.k)}})});
  if(state==='happy'&&Math.floor(t/220)%2){[[2.5,6],[29.5,5],[1.5,14],[30.5,13]].forEach(([x,y])=>{line(fx,x-1,y,x+1,y,C.star,0.8);line(fx,x,y-1,x,y+1,C.star,0.8)})}
  return {out,px:all,fx};
}

export function paint(canvas: HTMLCanvasElement, t: number, o: { state: Mood; air?: number; squash?: number }, N = 48, hopUntil = 0) {
  const f = frame(t, o, N, hopUntil), g = canvas.getContext('2d')
  if (!g) return
  if (canvas.width !== N) canvas.width = canvas.height = N
  g.clearRect(0, 0, N, N)
  ;[f.out, f.px, f.fx].forEach(layer => layer.forEach((c, k) => { const [x, y] = k.split(',').map(Number); g.fillStyle = c; g.fillRect(x, y, 1, 1) }))
}
