/** Editable scientific diagrams. Run with the installed @oai/artifact-tool runtime. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const run=promisify(execFile);
const modules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
if (!modules) throw new Error('CODEX_PRIMARY_RUNTIME_NODE_MODULES is required');
const {Presentation, PresentationFile} = await import(pathToFileURL(path.join(modules,'@oai/artifact-tool/dist/artifact_tool.mjs')).href).catch(async()=>{
  const {createRequire}=await import('node:module');
  const req=createRequire(path.join(modules,'_resolver.cjs'));
  return await import(pathToFileURL(req.resolve('@oai/artifact-tool')).href);
});
const out=path.resolve(process.argv[2]||'paper/figures');
await fs.mkdir(out,{recursive:true});
const C={ink:'#172C3D',blue:'#305C88',blueFill:'#EDF4FC',teal:'#227969',tealFill:'#EDF7F2',gold:'#976B21',goldFill:'#FBF4E6',muted:'#526779'};
const font='Nimbus Roman';
function rect(sl,name,x,y,w,h,fill,stroke=C.ink,rad=false){return sl.shapes.add({name,geometry:rad?'roundRect':'rect',position:{left:x,top:y,width:w,height:h},fill,line:{fill:stroke,width:1.5}});}
function text(sl,name,txt,x,y,w,h,size=24,bold=false,color=C.ink,align='left'){
 const s=sl.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 s.text=txt;s.text.style={typeface:font,fontSize:size,bold,color,alignment:align,verticalAlignment:'middle',insets:0,wrap:'word'};return s;
}
function line(sl,name,x,y,w,h,color=C.ink,arrow=false){return sl.shapes.add({name,geometry:'connector',kind:'straight',position:{left:x,top:y,width:w,height:h},line:{fill:color,width:2},tail:arrow?{type:'triangle',width:'med',length:'med'}:undefined});}
function icon(sl,kind,x,y,color){
 if(kind==='ledger'){rect(sl,'ledger-sheet',x+7,y,38,49,'#FFFFFF',color);[12,22,32].forEach(t=>line(sl,'ledger-rule-'+t,x+14,y+t,22,0,color));}
 if(kind==='server'){[0,18,36].forEach((t,i)=>{rect(sl,'server-'+i,x,y+t,53,13,'#FFFFFF',color,true);rect(sl,'server-status-'+i,x+7,y+t+4,5,5,color,color);line(sl,'server-slot-'+i,x+21,y+t+6,22,0,color);});}
 if(kind==='grid'){line(sl,'grid-trunk',x+27,y+14,0,12,color);line(sl,'grid-bus',x+9,y+26,38,0,color);line(sl,'grid-feed-left',x+9,y+26,0,12,color);line(sl,'grid-feed-right',x+47,y+26,0,12,color);rect(sl,'grid-source',x+18,y,18,14,'#FFFFFF',color);rect(sl,'grid-left',x,y+38,18,14,'#FFFFFF',color);rect(sl,'grid-right',x+38,y+38,18,14,'#FFFFFF',color);}
}
async function save(p,stem){
 const sl=p.slides.items[0];
 const f=await PresentationFile.exportPptx(p);await f.save(path.join(out,stem+'.pptx'));
 const temp=path.resolve(out,'../build_revision/figure_pdf');await fs.mkdir(temp,{recursive:true});
 // LibreOffice embeds the declared serif fonts; the generic PDF backend uses
 // Helvetica fallback. Both publication exports are derived from the PPTX.
 await run('soffice',['--headless','--convert-to','pdf','--outdir',temp,path.join(out,stem+'.pptx')]);
 await fs.copyFile(path.join(temp,stem+'.pdf'),path.join(out,stem+'.pdf'));
 await run('pdftoppm',['-f','1','-singlefile','-scale-to',stem==='fig0_framework'?'2400':'1400','-png',path.join(out,stem+'.pdf'),path.join(out,stem)]);
 const l=await sl.export({format:'layout'});await fs.writeFile(path.join(out,stem+'.layout.json'),new Uint8Array(await l.arrayBuffer()));
}
const p=Presentation.create({slideSize:{width:1200,height:440}}),s=p.slides.add();s.background.fill='#FFFFFF';
const cols=[{x:12,c:C.blue,f:C.blueFill,title:'Workload commitment',icon:'ledger'}, {x:418,c:C.teal,f:C.tealFill,title:'Spatial execution',icon:'server'}, {x:824,c:C.gold,f:C.goldFill,title:'Grid value and settlement',icon:'grid'}];
for(const [i,k] of cols.entries()){
 rect(s,'module-'+i,k.x,10,364,320,k.f,k.c,true);icon(s,k.icon,k.x+16,29,k.c);text(s,'title-'+i,k.title,k.x+82,32,266,47,29,true,k.c);
}
const body=[['Authenticated job identity','Release, resources and deadline','Gate state and historical labels','Frozen baseline and risk budgets'],['Joint site and start selection','Contiguous runtime and transfers','Capacity and network constraints','Positive response commitment'],['Same executable nodal profile','Signed value over the full cycle','Closed-meter credit rule','Contract and value certificates']];
for(let i=0;i<3;i++)for(let j=0;j<4;j++){const k=cols[i];text(s,'body-'+i+'-'+j,body[i][j],k.x+19,100+j*48,328,38,24,false,C.ink);}
line(s,'workload-to-execution',376,170,42,0,C.blue,true);line(s,'execution-to-value',782,170,42,0,C.teal,true);
text(s,'edge-contract','jobs',376,142,42,24,16,false,C.muted,'center');text(s,'edge-profile','load',782,142,42,24,16,false,C.muted,'center');
rect(s,'meter-gate',824,365,364,61,'#FFFFFF',C.gold,true);text(s,'meter-gate-text','Payment after meter closure',842,374,328,40,25,true,C.gold,'center');
line(s,'value-to-gate',1006,330,0,35,C.gold,true);
rect(s,'execution-meter',418,365,364,61,'#FFFFFF',C.teal,true);text(s,'execution-meter-text','Measured execution and energy',435,374,330,40,24,false,C.teal,'center');
line(s,'execution-to-meter',600,330,0,35,C.teal,true);
line(s,'measurement-to-gate',782,395,42,0,C.teal,true);
text(s,'freeze-time','Before the event',27,372,315,42,25,true,C.blue,'center');
await save(p,'fig0_framework');
const p2=Presentation.create({slideSize:{width:640,height:340}}),d=p2.slides.add();d.background.fill='#FFFFFF';
text(d,'detail-heading','One task: choose a destination and a start',18,8,604,34,27,true,C.ink,'center');
const tx=198,cw=44;
rect(d,'event-window',tx+3*cw,57,2*cw,192,C.goldFill,'#E2CFA7');
text(d,'event-label','Event',tx+3*cw,57,2*cw,27,22,true,C.gold,'center');
text(d,'time-label','Interval',121,83,74,25,20,false,C.muted,'right');
for(let t=0;t<9;t++)text(d,'slot-'+t,String(t),tx+t*cw,83,cw,25,20,false,C.muted,'center');
icon(d,'server',20,111,C.blue);text(d,'source-label','Site A',86,112,97,32,24,true,C.blue);
icon(d,'server',20,191,C.teal);text(d,'destination-label','Site B',86,194,97,32,24,true,C.teal);
for(let t=0;t<9;t++)for(const [row,y] of [[0,116],[1,198]])rect(d,'slot-box-'+row+'-'+t,tx+t*cw,y,cw,34,'#FFFFFF','#CBD6DF');
for(let t=2;t<5;t++)rect(d,'no-event-block-'+t,tx+t*cw,116,cw,34,'#D6E5F5',C.blue);
text(d,'no-event-note','No-event start',tx,153,9*cw,28,21,false,C.blue,'center');
for(let t=6;t<9;t++)rect(d,'selected-block-'+t,tx+t*cw,198,cw,34,C.teal,C.teal);
text(d,'selected-block-text','Service',tx+6*cw,199,3*cw,31,23,true,'#FFFFFF','center');
line(d,'transfer-down',168,145,0,41,C.muted,false);line(d,'transfer-over',168,186,294,0,C.muted,true);
text(d,'transfer-label','Transfer completes before start',184,242,425,28,23,false,C.muted,'center');
rect(d,'detail-contract',16,281,608,47,C.blueFill,C.blue,true);
text(d,'detail-contract-text','Same selected task blocks determine risk and grid value',27,287,586,34,23,true,C.blue,'center');
await save(p2,'fig_method_detail');
console.log(JSON.stringify({output:out,figures:2,format:'editable PPTX with PDF/PNG exports',font}));
