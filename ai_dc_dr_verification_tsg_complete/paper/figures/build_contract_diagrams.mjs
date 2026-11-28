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
function rect(sl,name,x,y,w,h,fill,stroke=C.ink,rad=false){return sl.shapes.add({name,geometry:rad?'roundRect':'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:stroke,width:1.5}});}
function text(sl,name,txt,x,y,w,h,size=24,bold=false,color=C.ink,align='left'){
 const s=sl.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});
 s.text=txt;s.text.style={typeface:font,fontSize:size,bold,color,alignment:align,verticalAlignment:'middle',insets:0,wrap:'word'};return s;
}
function line(sl,name,x,y,w,h,color=C.ink,arrow=false){return sl.shapes.add({name,geometry:'connector',kind:'straight',position:{left:x,top:y,width:w,height:h},line:{style:'solid',fill:color,width:2},tail:arrow?{type:'triangle',width:'med',length:'med'}:undefined});}
function icon(sl,kind,x,y,color){
 if(kind==='ledger'){rect(sl,'ledger-sheet',x+7,y,38,49,'#FFFFFF',color);[12,22,32].forEach(t=>line(sl,'ledger-rule-'+t,x+14,y+t,22,0,color));}
 if(kind==='server'){[0,18,36].forEach((t,i)=>{rect(sl,'server-'+i,x,y+t,53,13,'#FFFFFF',color,true);rect(sl,'server-status-'+i,x+7,y+t+4,5,5,color,color);line(sl,'server-slot-'+i,x+21,y+t+6,22,0,color);});}
 if(kind==='grid'){line(sl,'grid-trunk',x+27,y+14,0,12,color);line(sl,'grid-bus',x+9,y+26,38,0,color);line(sl,'grid-feed-left',x+9,y+26,0,12,color);line(sl,'grid-feed-right',x+47,y+26,0,12,color);rect(sl,'grid-source',x+18,y,18,14,'#FFFFFF',color);rect(sl,'grid-left',x,y+38,18,14,'#FFFFFF',color);rect(sl,'grid-right',x+38,y+38,18,14,'#FFFFFF',color);}
}
function smallIcon(sl,kind,x,y,c,prefix){
 const r=(n,a,b,w,h,f='#FFFFFF')=>rect(sl,prefix+'-'+n,x+a,y+b,w,h,f,c);
 const l=(n,a,b,w,h)=>line(sl,prefix+'-'+n,x+a,y+b,w,h,c);
 if(kind==='state'){r('chip',3,7,28,23);[0,9,18].forEach((v,i)=>{l('pin-a'+i,0,10+v,3,0);l('pin-b'+i,31,10+v,4,0)});r('power',10,14,14,9,c);}
 if(kind==='curve'){l('axis-y',3,1,0,31);l('axis-x',3,32,32,0);l('plateau',6,8,10,0);l('fall',16,8,0,10);l('plateau2',16,18,11,0);l('fall2',27,18,0,10);l('tail',27,28,7,0);}
 if(kind==='risk'){r('bound',1,1,34,32);l('mean',6,13,24,0);l('tail',6,24,24,0);r('tick1',8,7,4,6,c);r('tick2',22,18,4,6,c);}
 if(kind==='task'){[0,10,20].forEach((v,i)=>{r('row'+i,0,v,33,7,i===1?c:'#FFFFFF');});}
 if(kind==='transfer'){r('source',0,4,11,12);r('dest',24,18,11,12);l('h',10,10,18,0);l('v',28,10,0,8);}
 if(kind==='meter'){r('body',2,0,31,33);r('display',8,7,19,10);l('readout',9,24,17,0);}
 if(kind==='network'){r('n1',12,0,12,10);r('n2',0,24,12,10);r('n3',24,24,12,10);l('stem',18,10,0,8);l('bus',6,18,24,0);l('left',6,18,0,6);l('right',30,18,0,6);}
 if(kind==='value'){l('axis-y',3,0,0,33);l('axis-x',3,33,32,0);r('bar1',9,20,8,13);r('bar2',23,7,8,26,c);}
 if(kind==='pay'){r('sheet',3,0,29,34);l('rule1',8,8,18,0);l('rule2',8,17,18,0);l('rule3',8,26,11,0);}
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
const cols=[{x:12,c:C.blue,f:C.blueFill,title:'Workload\nverification',icon:'ledger'}, {x:418,c:C.teal,f:C.tealFill,title:'Executable\nscheduling',icon:'server'}, {x:824,c:C.gold,f:C.goldFill,title:'Grid checks and\nsettlement',icon:'grid'}];
for(const [i,k] of cols.entries()){
 rect(s,'module-'+i,k.x,10,364,320,k.f,k.c,true);icon(s,k.icon,k.x+18,30,k.c);text(s,'title-'+i,k.title,k.x+88,21,258,66,28,true,k.c);
}
const body=[
 [['state','Jobs and gate state','Identity, resources and deadlines'],['curve','Conditional workload laws','Queue / accepted-start references'],['risk','Accuracy and false credit','Variance floor and credit budgets']],
 [['task','Joint destination and start','Max–min quote; least-cost offer'],['transfer','Execution constraints','Capacity, transfer and service'],['meter','Returned power profile','Same tasks, energy and risk loss']],
 [['network','Security dispatch and AC','Event, destination and recovery'],['value','Native-cost bounds','DC bounds / AC policy value'],['pay','Credit and payment checks','Common meter / frozen ceiling']]
];
for(let i=0;i<3;i++)for(let j=0;j<3;j++){
 const k=cols[i],y=100+j*74,[kind,title,subtitle]=body[i][j];
 rect(s,'node-'+i+'-'+j,k.x+15,y,334,58,'#FFFFFF',k.c,true);
 smallIcon(s,kind,k.x+28,y+12,k.c,'node-icon-'+i+'-'+j);
 text(s,'node-title-'+i+'-'+j,title,k.x+76,y+6,264,25,(i===0&&j===1)||(i===2&&j===2)?22:23,true,C.ink);
 text(s,'node-subtitle-'+i+'-'+j,subtitle,k.x+76,y+31,264,22,19,false,C.muted);
 if(j<2)line(s,'internal-'+i+'-'+j,k.x+182,y+58,0,16,k.c,true);
}
line(s,'workload-to-execution',376,203,42,0,C.blue,true);line(s,'execution-to-value',782,203,42,0,C.teal,true);
text(s,'edge-contract','inputs',376,175,42,24,16,false,C.muted,'center');text(s,'edge-profile','load',782,175,42,24,16,false,C.muted,'center');
rect(s,'meter-gate',824,365,364,61,'#FFFFFF',C.gold,true);text(s,'meter-gate-text','Payment after meter closure',842,374,328,40,25,true,C.gold,'center');
line(s,'value-to-gate',1006,330,0,35,C.gold,true);
rect(s,'execution-meter',418,365,364,61,'#FFFFFF',C.teal,true);text(s,'execution-meter-text','Measured execution and energy',435,374,330,40,24,false,C.teal,'center');
line(s,'execution-to-meter',600,330,0,35,C.teal,true);
// The closed measurement enters only the settlement checks.  It has no
// backward path to the committed workload law or the execution optimizer.
line(s,'measurement-to-checks-out',782,395,22,0,C.teal,false);
line(s,'measurement-to-checks-rise',804,277,0,118,C.teal,false);
line(s,'measurement-to-checks-in',804,277,35,0,C.teal,true);
text(s,'freeze-time','Committed before the event',23,372,342,42,25,true,C.blue,'center');
await save(p,'fig0_framework');
if(process.argv.includes('--framework-only')){
 console.log(JSON.stringify({output:out,figures:1,format:'editable PPTX with PDF/PNG exports',font}));
 process.exit(0);
}
const p2=Presentation.create({slideSize:{width:640,height:340}}),d=p2.slides.add();d.background.fill='#FFFFFF';
text(d,'detail-heading','One destination and start, with reserved capacity',13,8,614,34,25,true,C.ink,'center');
const tx=190,cw=45;
rect(d,'event-window',tx+3*cw,52,2*cw,196,C.goldFill,'#E2CFA7');
text(d,'event-label','Event',tx+3*cw,54,2*cw,26,21,true,C.gold,'center');
text(d,'time-label','Interval',112,82,72,25,20,false,C.muted,'right');
for(let t=0;t<9;t++)text(d,'slot-'+t,String(t),tx+t*cw,82,cw,25,20,false,C.muted,'center');
text(d,'release-label','Release',tx+2*cw-67,51,70,25,19,false,C.blue,'right');
line(d,'release-mark',tx+2*cw,77,0,31,C.blue,false);
text(d,'deadline-label','Deadline',tx+9*cw-90,51,91,25,19,false,C.teal,'right');
line(d,'deadline-mark',tx+9*cw,77,0,166,C.teal,false);
icon(d,'server',19,113,C.blue);text(d,'source-label','Site A',83,107,101,29,23,true,C.blue);
text(d,'source-subtitle','No event',83,137,101,23,20,false,C.blue);
icon(d,'server',19,204,C.teal);text(d,'destination-label','Site B',83,200,101,29,23,true,C.teal);
text(d,'destination-subtitle','Selected',83,230,101,23,20,false,C.teal);
for(let t=0;t<9;t++)for(const [row,y] of [[0,112],[1,205]])rect(d,'slot-box-'+row+'-'+t,tx+t*cw,y,cw,34,'#FFFFFF','#CBD6DF');
rect(d,'reference-reservation',tx+2*cw,109,4*cw,40,C.blueFill,C.blue);
for(let t=2;t<5;t++)rect(d,'no-event-block-'+t,tx+t*cw,112,cw,34,'#D6E5F5',C.blue);
text(d,'reference-runtime','Runtime',tx+2*cw,113,3*cw,31,21,true,C.blue,'center');
rect(d,'transfer-window',tx+3*cw,170,2*cw,23,'#F5E5C4',C.gold);
text(d,'transfer-label','Transfer',tx+3*cw,170,2*cw,23,19,true,C.gold,'center');
line(d,'transfer-to-start',tx+5*cw,181,0,21,C.gold,true);
rect(d,'selected-reservation',tx+5*cw,202,4*cw,40,C.tealFill,C.teal);
for(let t=5;t<8;t++)rect(d,'selected-block-'+t,tx+t*cw,205,cw,34,C.teal,C.teal);
text(d,'selected-runtime','Runtime',tx+5*cw,206,3*cw,31,21,true,'#FFFFFF','center');
line(d,'reservation-bracket',tx+5*cw,250,4*cw,0,C.teal,false);
line(d,'reservation-left',tx+5*cw,243,0,7,C.teal,false);
line(d,'reservation-right',tx+9*cw,243,0,7,C.teal,false);
text(d,'reservation-label','Reservation',tx+5*cw,250,4*cw,25,21,true,C.teal,'center');
rect(d,'detail-contract',16,281,608,47,C.blueFill,C.blue,true);
text(d,'detail-contract-text','Power follows runtime; capacity covers the full reservation',27,287,586,34,22,true,C.blue,'center');
await save(p2,'fig_method_detail');
console.log(JSON.stringify({output:out,figures:2,format:'editable PPTX with PDF/PNG exports',font}));
