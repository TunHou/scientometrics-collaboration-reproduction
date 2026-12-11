"""Fig. 4 revision: retain 3+1 bar-panel design; clarify group-only legend and move notes into caption.
All numerical input is the archived frozen figure-source CSV; no experimental refitting.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE=Path(__file__).resolve().parents[1]
OUT=BASE/'regenerated'
OUT.mkdir(parents=True,exist_ok=True)
DATA=BASE/'source/fig4_source_data.csv'
rq3 = pd.read_csv(DATA)
assert len(rq3)==4
assert np.allclose(rq3.standardized_difference, rq3.standardized_mean_linked-rq3.standardized_mean_unlinked, atol=1e-12)
NAVY='#244A63'; RUST='#C47D5C'; SLATE='#243746'; GRAY='#6D7B87'; GRID='#E8ECEF'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.titlesize':10.7,'axes.titleweight':'bold','axes.labelsize':8.6,'axes.edgecolor':'#BFC8CD','axes.linewidth':.6,'xtick.labelsize':8,'ytick.labelsize':8,'text.color':SLATE,'axes.labelcolor':SLATE,'xtick.color':GRAY,'ytick.color':SLATE,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white'})

def panel(ax,label,title,subtitle=None):
    ax.text(-.02,1.14,label,transform=ax.transAxes,weight='bold',fontsize=11,color=NAVY,va='top')
    ax.text(.07,1.14,title,transform=ax.transAxes,weight='bold',fontsize=10,color=SLATE,va='top')
    if subtitle: ax.text(.07,1.035,subtitle,transform=ax.transAxes,color=GRAY,fontsize=7.9,va='top')

def groupbars(ax, group1, group0, fmt, unit):
    x=np.arange(2); w=.28
    bars1=ax.bar(x-w/2,group1,width=w,color=NAVY,zorder=3)
    bars0=ax.bar(x+w/2,group0,width=w,color=RUST,zorder=3)
    ax.set_xticks(x,['Direct','Standardized'])
    vmax=max([*group1,*group0]); ax.set_ylim(0,vmax*1.38)
    for bars in (bars1,bars0):
        for b in bars:
            val=b.get_height()
            ax.text(b.get_x()+b.get_width()/2,val+vmax*.037,fmt.format(val),ha='center',va='bottom',fontsize=8.4,color=SLATE)
    ax.set_ylabel(unit,labelpad=8)
    for sp in ['top','right','left']:ax.spines[sp].set_visible(False)
    ax.spines['bottom'].set_color('#B6C1C7');ax.tick_params(length=0,pad=6)
    ax.set_axisbelow(True);ax.grid(axis='y',color=GRID,lw=.65)

measures={
    'Publication count':([1.2057217733129504,1.1833769591489618],[1.0896319190783927,1.0929605866088052],'{:.2f}','Publications per author–year'),
    'Collaborator count':([25.503385018563005,16.67702820207596],[13.543200337173364,14.775561303048804],'{:.1f}','Distinct collaborators'),
    'Harmonic credit':([.09147615536261162,.1299716904960485],[.12222703290359306,.11686708998936039],'{:.3f}','Mean credit per author–year')
}
assert np.isclose(measures['Harmonic credit'][0][1],rq3.standardized_mean_linked.iloc[0])
assert np.isclose(measures['Harmonic credit'][1][1],rq3.standardized_mean_unlinked.iloc[0])
fig=plt.figure(figsize=(11.5,7.9),facecolor='white')
gs=fig.add_gridspec(2,3,left=.105,right=.89,top=.81,bottom=.11,wspace=.43,hspace=.79,height_ratios=[.95,1.05])
axes=[fig.add_subplot(gs[0,i]) for i in range(3)]
low=fig.add_subplot(gs[1,:])
for ax,(name,(v1,v0,fmt,unit)),letter in zip(axes,measures.items(),['a','b','c']):
    panel(ax,letter,name,'Same 33,051 author–years')
    groupbars(ax,v1,v0,fmt,unit)
legend_handles=[plt.Rectangle((0,0),1,1,color=NAVY),plt.Rectangle((0,0),1,1,color=RUST)]
fig.legend(legend_handles,['NIH-linked','No observed qualifying link'],loc='upper center',bbox_to_anchor=(.52,.987),ncol=2,frameon=False,fontsize=9,handlelength=1.5,title='Groups (panels a–c)',title_fontsize=9)
panel(low,'d','Conditional harmonic-credit differences','Pooled year × team-size weights · ±1-year NIH linkage')
y=np.arange(4)
vals=rq3.standardized_difference.to_numpy()
# All positive: keep warm positive-difference color, independent of upper-panel group legend.
low.barh(y,vals,color=[RUST,'#CE9375','#D7A88F','#DFBDA8'],height=.5,zorder=3)
low.set_yticks(y,['All · broad','All · narrow','One paper · narrow','One paper · exact']);low.invert_yaxis();low.set_xlim(0,.019)
for i,v in enumerate(vals):
    low.text(v+.00035,i,f'+{v:.4f}',ha='left',va='center',fontsize=9,weight='bold',color=SLATE)
    low.text(1.028,i,f'n = {int(rq3.retained_author_years.iloc[i]):,}',transform=low.get_yaxis_transform(),va='center',color=GRAY,fontsize=8.8,clip_on=False)
low.set_xlabel('NIH-linked − no observed qualifying link · harmonic credit',labelpad=9)
low.grid(axis='x',color=GRID,lw=.7);low.set_axisbelow(True)
for sp in ['top','right','left']:low.spines[sp].set_visible(False)
low.spines['bottom'].set_color('#B6C1C7');low.tick_params(length=0,pad=7)
for ext in ['png','pdf','svg']:
    fig.savefig(OUT/f'Fig4_nih_bar_v2.{ext}',dpi=360,bbox_inches='tight',pad_inches=.21)
plt.close(fig)
rq3.to_csv(OUT/'fig4_frozen_source.csv',index=False)
print(OUT)
