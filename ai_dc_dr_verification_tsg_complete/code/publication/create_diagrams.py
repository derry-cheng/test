"""Editable vector diagrams using the retained serif/blue/teal/amber design system.

No numerical experiments are run. The PPTX sources are the authoritative diagram
objects; LibreOffice exports those same objects to the included vector PDFs.
"""
from pathlib import Path
import json, subprocess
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

def presentation(w,h):
 p=Presentation();p.slide_width=Inches(w);p.slide_height=Inches(h)
 sl=p.slides.add_slide(p.slide_layouts[6]);sl.background.fill.solid();sl.background.fill.fore_color.rgb=rgb('FFFFFF')
 return p,sl

def framework():
 p,sl=presentation(12.5,4.65)
 text(sl,.13,.03,12.2,.38,'MCC  |  Accepted tasks, fixed reference, and declared grid conditions',18.5,INK,True)
 panels=[(.12,BLUE,PALE['blue'],'Contract-directed\nmetering', [('clock','Shared task-age power','Reference and response maps'),('meter','Exact meter design','Contract ambiguity and cost'),('balance','Safe response limits','Cell credit and net event energy')]),
 (4.30,TEAL,PALE['teal'],'Exact executable\ncontract', [('task','Destination--start decision','One uninterrupted block per task'),('move','Verified assignment search','Dual bounds and exact exclusions'),('check','Accepted commitment','Tasks, reference, and quantity')]),
 (8.48,AMBER,PALE['amber'],'Shared-task AC\nvalue', [('grid','Continuous power envelope','Reference, response, and recovery'),('power','Quadratic state enclosure','Voltage, flow, and ramp limits'),('check','Common-task cost margin','Reference lower / response upper')])]
 for x,col,bg,title,rows in panels:
  shape(sl,x,.50,3.90,2.96,bg,col)
  icon(sl,x+.16,.65,'document' if col==BLUE else 'server' if col==TEAL else 'grid',col,.48)
  text(sl,x+.78,.58,2.99,.57,title,17.1,col,True)
  for k,(sym,ttl,sub) in enumerate(rows):
   yy=1.27+.70*k
   shape(sl,x+.14,yy,3.62,.59,'FFFFFF',col)
   icon(sl,x+.27,yy+.09,sym,col,.39)
   text(sl,x+.79,yy+.035,2.83,.27,ttl,16.8,INK,True)
   text(sl,x+.79,yy+.30,2.83,.23,sub,14.2,GREY)
 line(sl,4.03,2.23,4.27,2.23,BLUE,1.45,True)
 line(sl,8.21,2.23,8.45,2.23,TEAL,1.45,True)
 # A dedicated lower route keeps the grid-to-master feedback away from all card text.
 line(sl,10.70,3.46,10.70,3.74,AMBER)
 line(sl,10.70,3.74,6.25,3.74,AMBER)
 line(sl,6.25,3.74,6.25,3.47,AMBER,1.25,True)
 text(sl,7.05,3.49,3.2,.22,'Cost cuts and verified bounds',13.7,AMBER)
 line(sl,.13,3.89,12.35,3.89,'B4BEC7',.9,dash=True)
 text(sl,.15,3.60,4.1,.23,'Final measurements and settlement',14.4,GREY,True)
 for x,col,txt,ico in [(.12,BLUE,'Closed meters and energy','meter'),(4.30,BLUE,'Condition the shared task set','set'),(8.48,AMBER,'Allocate safe payment','check')]:
  shape(sl,x,4.04,3.90,.48,'FFFFFF',col)
  icon(sl,x+.15,4.11,ico,col,.30)
  text(sl,x+.59,4.07,3.15,.37,txt,16.5,col,True)
 line(sl,4.03,4.28,4.27,4.28,BLUE,1.3,True)
 line(sl,8.21,4.28,8.45,4.28,BLUE,1.3,True)
 # A frozen assignment and grid acceptance accompany the post-event payment.
 line(sl,5.0,3.46,5.0,4.02,TEAL,1.1,True,True)
 line(sl,11.95,3.46,11.95,4.02,AMBER,1.1,True,True)
 
 for x,col,_,_,_ in panels:
  for yy in [1.86,2.56]:line(sl,x+2.02,yy+.015,x+2.02,yy+.095,col,.85,True)
 remove_effects(sl)
 p.save(OUT/'fig0_framework.pptx')

def detail():
 p,sl=presentation(6.2,4.65)
 text(sl,.10,.02,6.0,.32,'Measurements identify the contracted response',18.0,BLUE,True)
 shape(sl,.12,.44,5.96,.57,PALE['blue'],BLUE)
 icon(sl,.28,.54,'server',BLUE,.37)
 text(sl,.86,.48,5.02,.27,'Shared task-age power  w',17.4,INK,True)
 text(sl,.86,.77,5.02,.20,'Equipment box and accepted task identities',14.3,GREY)
 for xx in [1.58,4.63]:line(sl,xx,1.02,xx,1.22,BLUE,1.25,True)
 for x,col,ttl,sub in [(.12,BLUE,'Reference  A⁰w','No-event task assignment'),(3.20,TEAL,'Response  Aᶻw','Migrated + unchanged work')]:
  shape(sl,x,1.25,2.88,.62,'FFFFFF',col)
  icon(sl,x+.13,1.40,'task' if col==BLUE else 'move',col,.34)
  text(sl,x+.61,1.29,2.17,.25,ttl,16.3,col,True)
  text(sl,x+.61,1.61,2.17,.20,sub,13.9,GREY)
 for xx in [1.58,4.63]:line(sl,xx,1.88,xx,2.06,BLUE,1.25,True)
 shape(sl,.46,2.09,5.28,.50,PALE['blue'],BLUE)
 text(sl,.65,2.13,4.92,.36,'Credited difference  D w = (A⁰ − Aᶻ)w',17.1,BLUE,True,PP_ALIGN.CENTER)
 for xx in [1.58,4.63]:line(sl,xx,2.60,xx,2.79,BLUE,1.25,True)
 for x,col,ttl,sub in [(.12,BLUE,'Existing site rows','Mixed task measurements'),(3.20,TEAL,'Candidate group rows','Separate migrated work')]:
  shape(sl,x,2.82,2.88,.64,'FFFFFF',col)
  icon(sl,x+.12,2.98,'meter',col,.34)
  text(sl,x+.59,2.85,2.21,.26,ttl,16.0,col,True)
  text(sl,x+.59,3.17,2.21,.23,sub,12.9,GREY)
 for xx in [1.58,4.63]:line(sl,xx,3.47,xx,3.66,BLUE,1.25,True)
 shape(sl,.12,3.69,5.96,.66,PALE['blue'],BLUE)
 icon(sl,.28,3.85,'balance',BLUE,.36)
 text(sl,.86,3.73,4.98,.27,'Minimum cost subject to response-diameter limits',15.4,INK,True)
 text(sl,.86,4.06,4.98,.21,'Closed readings → conditioned task set → safe payment',14.2,GREY)
 text(sl,.15,4.44,5.9,.17,'Design uses geometry and error limits; settlement uses readings',13.3,GREY,False,PP_ALIGN.CENTER)
 remove_effects(sl);p.save(OUT/'fig_method_detail.pptx')

def main():
 OUT.mkdir(exist_ok=True);framework();detail()
 (ROOT/'reports/revision_r7/diagram_text_geometry.json').write_text(json.dumps(boxes,indent=2)+'\n')
 print('Saved two editable PPTX diagrams; export these exact sources to PDF.')
if __name__=='__main__':main()
