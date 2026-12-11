"""One R5 result chart and style-preserving edits of the retained PPT diagrams."""
from pathlib import Path
import hashlib,json
import pandas as pd
P=Path(__file__).resolve().parents[1];F=P/'paper/figures';R=P/'results/revision_r5'
def numerical():
    import matplotlib
    matplotlib.use('pgf')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'serif','font.size':9,'pgf.texsystem':'pdflatex','pgf.rcfonts':False,'pgf.preamble':r'\pdfmapfile{=ps2pk35.map}\usepackage{mathptmx}'})
    m=pd.read_csv(R/'meter_conditioned_credit/summary.csv');m=m[m.tolerance==.05]
    fig,ax=plt.subplots(figsize=(3.42,2.28))
    for domain,label,mark in [('single','Single task','o'),('mixed4','Four-task cohort','s')]:
        d=m[(m.domain==domain)&(m.method=='site_meter')].sort_values('meter_width_slots')
        ax.plot(15*d.meter_width_slots,100*d.certified_fraction,marker=mark,label=label,linewidth=1.25,markersize=4)
    task=m[(m.domain=='mixed4')&(~m.method.isin(['site_meter','energy_only']))].iloc[0]
    ax.axhline(100*task.certified_fraction,linestyle='--',linewidth=1,label='Task-group control (15 min)')
    ax.set(xlim=(12,63),ylim=(-3,104),xticks=[15,30,60],yticks=[0,25,50,75,100],xlabel='Site-meter period (minutes)',ylabel=r'Certified energy (\%)')
    ax.legend(loc='upper right',bbox_to_anchor=(1.,.88),frameon=False,fontsize=7.6)
    ax.grid(axis='y',alpha=.25)
    fig.tight_layout(pad=.35);fig.savefig(F/'fig_meter_resolution.pdf');plt.close(fig)
    manifest={'source':'results/revision_r5/meter_conditioned_credit/summary.csv','source_sha256':hashlib.sha256((R/'meter_conditioned_credit/summary.csv').read_bytes()).hexdigest(),'chart_sha256':hashlib.sha256((F/'fig_meter_resolution.pdf').read_bytes()).hexdigest(),'style':'retained serif/mathptmx, no explicit color overrides','script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (R/'asset_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Generated the meter-resolution figure from all measured GPU cohorts.')
def diagrams():
    from pptx import Presentation
    replacements={'fig0_framework':{2:'Measurement-conditioned\nphysical credit',28:'Shared-task support',29:'Credit / signed delivery',64:'Meter-conditioned payment',66:'Closed meters and energy',67:'Frozen tasks, reference and quote'},
                  'fig_method_detail':{0:'Task-age execution and observable credit',71:'Shared task-age power; site and task-group meter rows'}}
    for name,mapping in replacements.items():
        prs=Presentation(F/(name+'.pptx'))
        for idx,text in mapping.items():
            shape=prs.slides[0].shapes[idx];para=shape.text_frame.paragraphs[0]
            # Preserve the original run style, fill, font, frame and geometry.
            lines=text.split('\n');runs=para.runs
            if runs:runs[0].text=text
            else:para.add_run().text=text
            for run in list(para.runs)[1:]:run.text=''
            for extra in list(shape.text_frame.paragraphs)[1:]:
                el=extra._p;el.getparent().remove(el)
        prs.save(F/(name+'.pptx'))
    print('Updated the two retained editable diagrams without changing the design system.')
if __name__=='__main__':numerical();diagrams()
