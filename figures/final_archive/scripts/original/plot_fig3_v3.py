"""Redraw Scientometrics Fig 3 and Fig 4 from frozen comparison CSVs. No experimental recomputation."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

BASE=Path('/mnt/data')
OUT=BASE/'fig3_fig4_bar_redesign_v3'
OUT.mkdir(exist_ok=True)
RQ2_MEANS=BASE/'scientometrics_fig3/fig3_means_source.csv'
RQ2_COND=BASE/'scientometrics_fig3/fig3_main_source.csv'
RQ2_FIXED=BASE/'scientometrics_fig3/figS2_fixed_source.csv'
RQ3=BASE/'fig4_final/fig4_source_data.csv'
NAVY='#244A63'; RUST='#C47D5C'; SLATE='#243746'; GRAY='#6D7B87'; PALE='#E4EAED'; GRID='#E8ECEF'; NEG='#527A98'; POS='#C47D5C'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.titlesize':10.7,'axes.titleweight':'bold','axes.labelsize':8.6,'axes.edgecolor':'#BFC8CD','axes.linewidth':.6,'xtick.labelsize':8,'ytick.labelsize':8,'text.color':SLATE,'axes.labelcolor':SLATE,'xtick.color':GRAY,'ytick.color':SLATE,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white'})

def tidy(ax,gridaxis='y'):
    for sp in ['top','right','left']: ax.spines[sp].set_visible(False)
    ax.spines['bottom'].set_color('#B6C1C7')
    ax.tick_params(axis='both',length=0,pad=6)
    ax.set_axisbelow(True)
    if gridaxis:ax.grid(axis=gridaxis,color=GRID,lw=.65)

def panel(ax,label,title,subtitle=None):
    ax.text(-.02,1.14,label,transform=ax.transAxes,weight='bold',fontsize=11,color=NAVY,va='top')
    ax.text(.07,1.14,title,transform=ax.transAxes,weight='bold',fontsize=10,color=SLATE,va='top')
    if subtitle:ax.text(.07,1.035,subtitle,transform=ax.transAxes,color=GRAY,fontsize=7.9,va='top')

def groupbars(ax,labels,vals1,vals2,fmt,ylabel=None,ylim=None,legend=False):
    x=np.arange(len(labels)); w=.28
    b1=ax.bar(x-w/2,vals1,width=w,color=NAVY,zorder=3)
    b2=ax.bar(x+w/2,vals2,width=w,color=RUST,zorder=3)
    ax.set_xticks(x,labels)
    maxv=max([*vals1,*vals2]);ax.set_ylim(0,ylim or maxv*1.38)
    for bars in [b1,b2]:
        for b in bars:
            y=b.get_height();ax.text(b.get_x()+b.get_width()/2,y+maxv*.037,fmt.format(y),ha='center',va='bottom',fontsize=8.4,color=SLATE)
    if ylabel:ax.set_ylabel(ylabel,labelpad=8)
    tidy(ax)
    if legend:ax.legend([b1,b2],['Mixed partners','Newly observed only'],frameon=False,ncol=2,loc='upper center',bbox_to_anchor=(.5,1.05),fontsize=8)

def diverging_h(ax, names, values, ns=None, lim=None, fmt='{:+.4f}', annot_prefix='n = '):
    yy=np.arange(len(names));m=max(abs(np.asarray(values)));bound=lim or m*1.26
    ax.axvline(0,color='#9AA9B2',lw=.95,zorder=2)
    # In panels c and d, orange signals positive differences; blue signals negative differences.
    # This is distinct from the group-color legend, which applies to panels a and b only.
    colors=[RUST if v>=0 else NEG for v in values]
    bars=ax.barh(yy,values,color=colors,height=.48,zorder=3)
    ax.set_yticks(yy,names); ax.invert_yaxis();ax.set_xlim(-bound,bound)
    ax.grid(axis='x',color=GRID,lw=.65);ax.set_axisbelow(True)
    for i,(b,v) in enumerate(zip(bars,values)):
        # Use value in bar area when possible; separate label avoids collision at 0.
        xx=v+(.00045 if v>=0 else -.00045)
        ha='left' if v>=0 else 'right'
        
        if v < -.007 and bound < .015:
            ax.text(v*.56,i,fmt.format(v),ha='center',va='center',fontsize=8.4,weight='bold',color='white')
        else:
            ax.text(xx,i,fmt.format(v),ha=ha,va='center',fontsize=8.4,weight='bold',color=SLATE)
        if ns is not None:
            ax.text(1.03,i,annot_prefix+f'{int(ns[i]):,}',transform=ax.get_yaxis_transform(),fontsize=8,color=GRAY,va='center',ha='left',clip_on=False)
    ax.spines[['top','right','left']].set_visible(False)
    ax.spines['bottom'].set_color('#B6C1C7');ax.tick_params(length=0,pad=7)
    ax.xaxis.set_major_locator(MaxNLocator(5));ax.set_xlabel('Mixed − newly observed only · harmonic credit',labelpad=8)

# Fig 3
means=pd.read_csv(RQ2_MEANS);cond=pd.read_csv(RQ2_COND);fixed=pd.read_csv(RQ2_FIXED)
assert len(means)==4 and len(cond)==4 and len(fixed)==4
assert np.isclose(cond.delta.iloc[-1],fixed.delta.iloc[-1])
fig=plt.figure(figsize=(11.5,8.05),facecolor='white')
gs=fig.add_gridspec(2,2,left=.115,right=.92,top=.82,bottom=.10,wspace=.50,hspace=.68,height_ratios=[.93,1.05])
a=fig.add_subplot(gs[0,0]);b=fig.add_subplot(gs[0,1]);c=fig.add_subplot(gs[1,0]);d=fig.add_subplot(gs[1,1])
for ax,label,ttl,sub in [(a,'a','Publication participation','Same 6,115 author–years'),(b,'b','Authorship credit','Same 6,115 author–years'),(c,'c','Changing eligible populations','Stratum-standardized differences'),(d,'d','Fixed-population check','Same 718 author–years · 694 authors')]:panel(ax,label,ttl,sub)
for ax,met,fmt,y in [(a,'publication_count','{:.2f}','Publications per author–year'),(b,'harmonic_credit','{:.3f}','Mean harmonic credit')]:
    s=means[means.metric.eq(met)].set_index('comparison').loc[['direct','standardized']]
    groupbars(ax,['Direct','Standardized'],s.mixed.values,s.newly_observed_only.values,fmt,y)
fig.legend([plt.Rectangle((0,0),1,1,color=NAVY),plt.Rectangle((0,0),1,1,color=RUST)],['Mixed partners','Newly observed only'],loc='upper center',bbox_to_anchor=(.52,.987),ncol=2,frameon=False,fontsize=9,handlelength=1.5,title='Groups (panels a–b)',title_fontsize=9)
diverging_h(c,[f'{name}  (n={int(n):,})' for name,n in zip(['All · broad','One paper · broad','One paper · narrow','One paper · exact'],cond.n.values)],cond.delta.values,lim=.022)
diverging_h(d,['Direct','Broad strata','Narrow strata','Exact team size'],fixed.delta.values,lim=.0112)
d.set_xlabel('Mixed − newly observed only · harmonic credit',labelpad=8)
# Figure notes moved to the manuscript caption; no note inside the artwork.
for ext in ['png','pdf','svg']:
    fig.savefig(OUT/f'Fig3_bar_redesign_v3.{ext}',dpi=360,bbox_inches='tight',pad_inches=.21)
plt.close(fig)

