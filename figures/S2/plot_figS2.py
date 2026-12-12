"""Reproduce Fig. S2 using the aggregate Stage 6 experiment outputs only."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator, FuncFormatter, StrMethodFormatter
import pandas as pd
import numpy as np
P=Path(__file__).resolve().parent
A=pd.read_csv(P/'threshold_plot_data.csv'); B=pd.read_csv(P/'fixed_sample_plot_data.csv')
T=np.array([5,10,15,20,30]);
assert len(A)==20 and len(B)==20
assert not A.duplicated(['threshold','scenario']).any() and not B.duplicated(['threshold','method']).any()
assert set(A.threshold)==set(B.threshold)==set(T)
assert A.loc[A.status=='NO_COMMON_SUPPORT','standardized_difference'].isna().all()
assert B.loc[B.status=='NO_COMMON_SUPPORT','difference'].isna().all()
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.5,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','axes.labelcolor':'#243747','xtick.color':'#647789','ytick.color':'#243747','text.color':'#243747','axes.edgecolor':'#9DABB7','axes.linewidth':.7,'figure.facecolor':'white','axes.facecolor':'white','savefig.facecolor':'white','axes.unicode_minus':True})
fig=plt.figure(figsize=(7.22,6.28)); gs=fig.add_gridspec(2,2,left=.11,right=.965,bottom=.095,top=.805,wspace=.44,hspace=.67,height_ratios=[1,1.06]); axa=fig.add_subplot(gs[0,0]); axb=fig.add_subplot(gs[0,1]); axc=fig.add_subplot(gs[1,:])
styles={'coarse':('#23485D','o','-'),'fine':('#517C98','s','--'),'exact':('#C47C59','D','-'),'direct':('#727C84','x',':')}
labels={'coarse':'Broad strata','fine':'Narrow strata','exact':'Exact team size','direct':'Direct (panel c)'}
sc={'coarse':'partners/full/one_coarse','fine':'partners/full/one_fine','exact':'partners/full/one_exact'}
def series(ax, x, y, m):
    c,mark,ls=styles[m]; ax.plot(x,y,color=c,marker=mark,linestyle=ls,linewidth=1.35,markersize=4.5,markeredgewidth=.8,markerfacecolor='white' if m!='direct' else c,zorder=3)
def setup(ax, title, subtitle, label):
    ax.set_title(title,loc='left',fontsize=10.1,fontweight='bold',pad=23)
    ax.text(0,1.035,subtitle,transform=ax.transAxes,fontsize=8.0,color='#647789',va='bottom')
    ax.set_xticks(T); ax.set_xlim(3.8,31.4)
    ax.set_xlabel('Minimum within-stratum group size',labelpad=6)
    ax.set_ylabel(label,labelpad=7)
    ax.grid(axis='y',color='#DCE4E9',linewidth=.55,zorder=0)
    ax.axvline(20,color='#9DABB7',linewidth=.8,linestyle=(0,(3,3)),zorder=1)
    ax.spines[['top','right','left']].set_visible(False)
    ax.tick_params(axis='both',length=3,width=.6,pad=4)
for m,s in sc.items():
    r=A[A.scenario==s].sort_values('threshold'); assert np.array_equal(r.threshold,T)
    series(axa,T,r.retained_rows,m); series(axb,T,r.standardized_difference,m)
setup(axa,'a   Retained observations','Single-publication population (N = 4,922)','Retained author–years')
axa.set_ylim(-150,5250); axa.set_yticks([0,1000,2000,3000,4000,5000]); axa.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
axa.annotate('0',xy=(30,0),xytext=(-6,9),textcoords='offset points',ha='right',fontsize=8,color=styles['exact'][0])
setup(axb,'b   Standardized differences','Scenario-specific supported samples','Mean harmonic-credit difference')
axb.axhline(0,color='#9DABB7',linewidth=.8,zorder=2)
axb.set_ylim(-.0082,.0026); axb.set_yticks([-.008,-.006,-.004,-.002,0,.002]); axb.yaxis.set_major_formatter(FuncFormatter(lambda x,_: f'{x:.3f}'))
axb.text(.98,.94,'Exact: NA at 30',transform=axb.transAxes,ha='right',va='top',fontsize=7.7,color='#647789')
for m in ['direct','coarse','fine','exact']:
    r=B[B.method==m].sort_values('threshold'); assert np.array_equal(r.threshold,T)
    series(axc,T,r.difference,m)
setup(axc,'c   Fixed-population comparisons','Same observations across methods within each threshold; membership varies across thresholds','Mean harmonic-credit difference')
axc.axhline(0,color='#9DABB7',linewidth=.8,zorder=2); axc.set_ylim(-.0155,.0045); axc.set_yticks([-.015,-.010,-.005,0,.004]); axc.yaxis.set_major_formatter(FuncFormatter(lambda x,_: f'{x:.3f}'))
axc.text(30,-.0075,'No common\nsupport',ha='center',va='center',color='#647789',fontsize=8)
for t,n in zip(T,B[B.method=='direct'].sort_values('threshold').fixed_sample_size):
    axc.text(t,.0034,f'N = {n:,}',ha='center',va='center',fontsize=7.7,color='#647789')
handles=[Line2D([0],[0],color=styles[m][0],marker=styles[m][1],linestyle=styles[m][2],linewidth=1.35,markersize=4.5,markerfacecolor='white',label=labels[m]) for m in ['coarse','fine','exact','direct']]
fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.53,.965),ncol=4,frameon=False,fontsize=8.5,columnspacing=1.25,handletextpad=.45,handlelength=2.0)
fig.text(.53,.908,'Dashed vertical line: main-analysis threshold (20)',ha='center',fontsize=8,color='#647789')
fig.savefig(P/'FigS2.pdf',metadata={'Title':'Sensitivity to the minimum within-stratum group size','Creator':'Matplotlib; Stage 6 aggregate experiment outputs','CreationDate':None,'ModDate':None})
fig.savefig(P/'FigS2.svg'); fig.savefig(P/'FigS2.png',dpi=300)
