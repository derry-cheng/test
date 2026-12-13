"""Editable vector diagrams using the retained serif/blue/teal/amber design system.

No numerical experiments are run. The PPTX sources are the authoritative diagram
objects; LibreOffice exports those same objects to the included vector PDFs.
"""
from pathlib import Path
import json, hashlib, shutil
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'paper/figures'
FONT='Nimbus Roman'
BLUE='2E5F91'; TEAL='118377'; AMBER='A57016'; INK='21364B'; GREY='647383'
PALE={'blue':'EDF3FA','teal':'EDF7F3','amber':'FBF5E8'}
boxes=[]
TEMPLATES=ROOT/'code/publication/templates/r7'
REPORT=ROOT/'reports/revision_r8'
def rgb(s): return RGBColor.from_string(s)
def shape(sl,x,y,w,h,fill='FFFFFF',line=GREY,round=True):
 s=sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if round else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
 if round:
  try:s.adjustments[0]=.045
  except Exception: pass
 s.fill.solid();s.fill.fore_color.rgb=rgb(fill)
 if line:s.line.color.rgb=rgb(line);s.line.width=Pt(1.05)
 else:s.line.fill.background()
 return s

def text(sl,x,y,w,h,txt,size=16,color=INK,bold=False,align=PP_ALIGN.LEFT):
 s=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=s.text_frame
 tf.clear();tf.margin_left=tf.margin_right=0;tf.margin_top=tf.margin_bottom=0
 tf.word_wrap=True;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
 for i,ln in enumerate(txt.split('\n')):
  p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.alignment=align;p.space_before=Pt(0);p.space_after=Pt(0)
  p.line_spacing=1.0;r=p.add_run();r.text=ln;r.font.name=FONT;r.font.size=Pt(size);r.font.bold=bold;r.font.color.rgb=rgb(color)
 boxes.append({'text':txt,'x':x,'y':y,'w':w,'h':h,'size':size})
 return s

def line(sl,x1,y1,x2,y2,col=GREY,width=1.25,arrow=False,dash=False):
 s=sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Inches(x1),Inches(y1),Inches(x2),Inches(y2));s.line.color.rgb=rgb(col);s.line.width=Pt(width)
 if arrow:
  end=OxmlElement('a:tailEnd');end.set('type','triangle');end.set('w','sm');end.set('len','sm');s._element.spPr.get_or_add_ln().append(end)
 if dash:
  from pptx.enum.dml import MSO_LINE_DASH_STYLE
  s.line.dash_style=MSO_LINE_DASH_STYLE.DASH
 return s

def icon(sl,x,y,kind,col=BLUE,s=.43):
 # All icons are native editable vector shapes. No emoji or raster font dependency.
 def rect(a,b,w,h,solid=False): return shape(sl,x+a*s,y+b*s,w*s,h*s,col if solid else 'FFFFFF',col,False)
 def seg(a,b,c,d): return line(sl,x+a*s,y+b*s,x+c*s,y+d*s,col,1.4)
 if kind in ('task','server'):
  for k in range(3):rect(.06,.04+k*.32,.87,.23);rect(.15,.10+k*.32,.10,.09,True)
 elif kind=='meter':
  oval=sl.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x+.04*s),Inches(y+.04*s),Inches(.90*s),Inches(.90*s));oval.fill.solid();oval.fill.fore_color.rgb=rgb('FFFFFF');oval.line.color.rgb=rgb(col);oval.line.width=Pt(1.4)
  seg(.50,.52,.75,.29);seg(.21,.73,.77,.73)
 elif kind=='grid':
  seg(.5,.15,.16,.8);seg(.5,.15,.85,.8);seg(.16,.8,.85,.8)
  for a,b in [(.38,.02),(.02,.70),(.73,.70)]:rect(a,b,.22,.22)
 elif kind=='check':
  rect(.04,.05,.88,.88);seg(.20,.49,.42,.72);seg(.42,.72,.80,.25)
 elif kind=='clock':
  oval=sl.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x+.04*s),Inches(y+.04*s),Inches(.90*s),Inches(.90*s));oval.fill.solid();oval.fill.fore_color.rgb=rgb('FFFFFF');oval.line.color.rgb=rgb(col);oval.line.width=Pt(1.4)
  seg(.50,.18,.50,.53);seg(.50,.53,.76,.67)
 elif kind=='move':
  rect(.02,.08,.28,.28);rect(.68,.62,.28,.28);seg(.25,.29,.78,.75);seg(.47,.73,.78,.75);seg(.78,.75,.76,.45)
 elif kind=='plot':
  seg(.08,.08,.08,.91);seg(.08,.91,.95,.91);seg(.16,.70,.38,.42);seg(.38,.42,.60,.57);seg(.60,.57,.88,.12)
 elif kind=='power':
  rect(.08,.60,.16,.31);rect(.41,.32,.16,.59);rect(.74,.08,.16,.83)
 elif kind=='document':
  rect(.12,.03,.72,.92)
  for yy in [.25,.48,.71]:seg(.26,yy,.70,yy)
 elif kind=='set':
  rect(.02,.03,.94,.91);rect(.19,.22,.19,.21,True);rect(.58,.53,.19,.21,True)
 elif kind=='balance':
  seg(.5,.05,.5,.9);seg(.14,.32,.85,.32);seg(.14,.32,.03,.65);seg(.14,.32,.29,.65);seg(.03,.65,.29,.65);seg(.85,.32,.70,.65);seg(.85,.32,.98,.65);seg(.70,.65,.98,.65);seg(.25,.92,.78,.92)
 else:rect(.05,.05,.85,.85)

def remove_effects(sl):
 # Clear both explicit and inherited theme effects (including default shadows).
 for sh in sl.shapes:
  sp=getattr(sh._element,'spPr',None)
  if sp is not None:
   for item in list(sp):
    if item.tag.endswith('}effectLst') or item.tag.endswith('}effectDag'):sp.remove(item)
   sp.append(OxmlElement('a:effectLst'))
  for effect in sh._element.xpath('.//a:effectRef'):effect.set('idx','0')


def presentation(name,w,h):
 # Retain the supplied R7 PowerPoint theme, layouts and native vector style.
 path=TEMPLATES/(name+'.pptx')
 if not path.exists():
  TEMPLATES.mkdir(parents=True,exist_ok=True)
  shutil.copy2(OUT/(name+'.pptx'),path)
 p=Presentation(path);p.slide_width=Inches(w);p.slide_height=Inches(h)
 sl=p.slides[0]
 # Reflow diagram objects within the retained deck; no raster replacements.
 for sh in list(sl.shapes):
  el=sh._element;el.getparent().remove(el)
 sl.background.fill.solid();sl.background.fill.fore_color.rgb=rgb('FFFFFF')
 return p,sl

def math_label(sl,x,y,w,h,parts,size=17,color=BLUE,bold=False):
 s=text(sl,x,y,w,h,'',size,color,bold,PP_ALIGN.CENTER)
 p=s.text_frame.paragraphs[0]
 for val,baseline,italic in parts:
  r=p.add_run();r.text=val;r.font.name=FONT;r.font.size=Pt(size)
  r.font.color.rgb=rgb(color);r.font.bold=bold;r.font.italic=italic
  if baseline:r._r.get_or_add_rPr().set('baseline',str(baseline))
 boxes.append({'text':''.join(v for v,_,_ in parts),'x':x,'y':y,'w':w,'h':h,'size':size,'math':True})
 return s

def framework():
 p,sl=presentation('fig0_framework',12.5,5.0)
 text(sl,.12,.03,12.24,.38,'MCC  |  One task population, one uncertainty domain',19.4,INK,True)
 shape(sl,.12,.51,12.25,.54,'F5F7F9','B4BEC7')
 text(sl,.28,.56,11.93,.40,'Accepted tasks   |   Reference policy   |   Task-power envelope   |   Network limits',17.4,INK,False,PP_ALIGN.CENTER)
 panels=[(.12,BLUE,PALE['blue'],'Metering and\nsafe credit','meter',[
  ('clock','Shared-task response','Reference and response maps'),
  ('meter','Minimum-cost observations','Contract ambiguity constraints'),
  ('balance','Safe payment limits','Cell credit and signed delivery')]),
 (4.30,TEAL,PALE['teal'],'Executable\ncontract scheduling','server',[
  ('task','Destination--start blocks','One uninterrupted run per task'),
  ('move','Feasible execution','Resources, transfer, deadlines'),
  ('plot','Bound-preserving search','Verified value intervals')]),
 (8.48,AMBER,PALE['amber'],'Complete-cycle\nAC certificate','grid',[
  ('grid','Shared power envelope','Reference, response, recovery'),
  ('power','State and ramp enclosures','Voltage, generation, line limits'),
  ('check','Net-value lower bound','Cost difference less payment')])]
 for x,col,bg,title,head,rows in panels:
  line(sl,x+1.95,1.06,x+1.95,1.20,col,1.3,True)
  shape(sl,x,1.23,3.90,2.83,bg,col)
  icon(sl,x+.16,1.40,head,col,.51)
  text(sl,x+.81,1.31,2.93,.62,title,18.2,col,True)
  for k,(sym,ttl,sub) in enumerate(rows):
   yy=2.04+.65*k
   shape(sl,x+.13,yy,3.64,.56,'FFFFFF',col)
   icon(sl,x+.25,yy+.08,sym,col,.40)
   text(sl,x+.78,yy+.035,2.85,.245,ttl,16.8,INK,True)
   text(sl,x+.78,yy+.305,2.85,.215,sub,14.8,GREY)
  for yy in [2.60,3.25]:line(sl,x+1.98,yy+.01,x+1.98,yy+.08,col,1.0,True)
 # Two separated exchange routes: assignment geometry/loads and returned bounds.
 line(sl,4.28,2.31,4.04,2.31,TEAL,1.45,True)
 line(sl,4.04,3.62,4.28,3.62,BLUE,1.45,True)
 line(sl,8.22,2.31,8.46,2.31,TEAL,1.45,True)
 line(sl,8.46,3.62,8.22,3.62,AMBER,1.45,True)
 text(sl,.14,4.12,8.5,.24,'After execution: selected observations determine attributable payment',15.0,GREY,True)
 line(sl,.12,4.43,12.37,4.43,'B4BEC7',.9,dash=True)
 for x,col,ttl,ico in [(.12,BLUE,'Closed energy and meters','meter'),(4.30,BLUE,'Conditioned tasks','set'),(8.48,AMBER,'Safe credited energy','check')]:
  shape(sl,x,4.54,3.90,.39,'FFFFFF',col)
  icon(sl,x+.16,4.595,ico,col,.28)
  text(sl,x+.59,4.565,3.15,.32,ttl,16.7,col,True)
 line(sl,4.04,4.735,4.28,4.735,BLUE,1.35,True)
 line(sl,8.22,4.735,8.46,4.735,BLUE,1.35,True)
 remove_effects(sl);p.save(OUT/'fig0_framework.pptx')

def detail():
 p,sl=presentation('fig_method_detail',6.2,5.52)
 text(sl,.12,.025,5.96,.32,'Select measurements for the contracted response',17.8,BLUE,True)
 shape(sl,.12,.46,5.96,.56,PALE['blue'],BLUE)
 icon(sl,.27,.56,'server',BLUE,.38)
 text(sl,.84,.49,5.04,.26,'Shared latent task-age power  w',17.2,INK,True)
 text(sl,.84,.79,5.04,.20,'Accepted tasks and equipment limits',14.8,GREY)
 for xx in [1.57,4.63]:line(sl,xx,1.03,xx,1.22,BLUE,1.3,True)
 for x,col,label,sup,sub,sym in [(.12,BLUE,'Reference','0','No-event assignment','task'),(3.20,TEAL,'Response','z','Migrated + unchanged','move')]:
  shape(sl,x,1.25,2.88,.64,'FFFFFF',col)
  icon(sl,x+.13,1.40,sym,col,.35)
  math_label(sl,x+.59,1.28,2.16,.27,[(label+'  ',0,False),('A',0,True),(sup,40000,True),('w',0,True)],16.6,col,True)
  text(sl,x+.59,1.62,2.18,.21,sub,14.2,GREY)
 for xx in [1.57,4.63]:line(sl,xx,1.90,xx,2.08,BLUE,1.25,True)
 shape(sl,.36,2.11,5.48,.44,PALE['blue'],BLUE)
 math_label(sl,.48,2.15,5.24,.34,[('Target response  ',0,False),('Dw',0,True),(' = (',0,False),('A',0,True),('0',40000,True),(' − ',0,False),('A',0,True),('z',40000,True),(')w',0,True)],17.2,BLUE,True)
 line(sl,3.10,2.56,3.10,2.75,BLUE,1.25,True)
 shape(sl,.12,2.78,5.96,1.66,PALE['blue'],BLUE)
 text(sl,.29,2.83,5.61,.25,'Before readings: response rows, meter geometry, error limits',15.2,BLUE,True,PP_ALIGN.CENTER)
 for x,col,ttl,sub,sym in [(.29,BLUE,'Least-cost set','Binary selection','meter'),(3.27,TEAL,'Response ambiguity','Worst-case difference','balance')]:
  shape(sl,x,3.21,2.63,.62,'FFFFFF',col)
  icon(sl,x+.11,3.37,sym,col,.32)
  text(sl,x+.52,3.245,2.00,.255,ttl,15.8,col,True)
  text(sl,x+.52,3.575,2.00,.215,sub,14.1,GREY,False,PP_ALIGN.CENTER)
 line(sl,2.94,3.52,3.25,3.52,BLUE,1.3,True)
 line(sl,4.59,3.85,4.59,4.25,TEAL,1.2)
 line(sl,4.59,4.25,1.60,4.25,TEAL,1.2)
 line(sl,1.60,4.25,1.60,3.85,TEAL,1.2,True)
 text(sl,1.92,3.96,2.35,.22,'Distinguishing cut',14.6,TEAL,False,PP_ALIGN.CENTER)
 line(sl,1.60,4.45,1.60,4.67,BLUE,1.25,True)
 for x,w,col,ttl,sub,ico in [(.12,3.12,BLUE,'Selected measurements','Closed readings','meter'),(3.58,2.50,AMBER,'Safe payment','Conditioned tasks','check')]:
  shape(sl,x,4.70,w,.63,'FFFFFF',col)
  icon(sl,x+.12,4.85,ico,col,.34)
  text(sl,x+.57,4.735,w-.69,.25,ttl,15.8,col,True)
  text(sl,x+.55,5.065,w-.66,.21,sub,14.3,GREY,False,PP_ALIGN.CENTER)
 line(sl,3.26,5.015,3.56,5.015,BLUE,1.3,True)
 remove_effects(sl);p.save(OUT/'fig_method_detail.pptx')

def main():
 OUT.mkdir(exist_ok=True);REPORT.mkdir(parents=True,exist_ok=True)
 framework();detail()
 (REPORT/'diagram_text_geometry.json').write_text(json.dumps(boxes,indent=2)+'\n')
 names=['fig0_framework','fig_method_detail']
 record={'revision':'R8 editorial','source':'R7 editable PowerPoint templates',
 'font':FONT,'palette':{'credit':BLUE,'execution':TEAL,'grid':AMBER},'new_experiments':0,
 'templates':{n:hashlib.sha256((TEMPLATES/(n+'.pptx')).read_bytes()).hexdigest() for n in names},
 'outputs':{n:hashlib.sha256((OUT/(n+'.pptx')).read_bytes()).hexdigest() for n in names},
 'native_vectors':True,'raster_images':False}
 (REPORT/'diagram_manifest.json').write_text(json.dumps(record,indent=2)+'\n')
 print('R8 diagrams saved from retained R7 PowerPoint templates.')
if __name__=='__main__':main()
