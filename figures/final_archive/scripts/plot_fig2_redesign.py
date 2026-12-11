"""Revised journal-ready Fig. 2 and supplementary Fig. S1.
Uses archived final 7x4 scheme data, no model-generated quantitative geometry.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

BASE=Path(__file__).resolve().parents[1]
SRC=BASE/'source/annual_credit_schemes.csv'
OUT=BASE/'regenerated'
OUT.mkdir(exist_ok=True)
x=pd.read_csv(SRC)
assert len(x)==28 and not x.duplicated(['year','scheme']).any()
assert set(x.year)==set(range(2018,2025)) and set(x.scheme)==set('ABCD')
wide={col:x.pivot(index='year',columns='scheme',values=col).sort_index() for col in ['top10_share','gini']}
years=np.arange(2018,2025)
for col in wide: assert np.isfinite(wide[col].to_numpy()).all()
NAVY='#24455B'; RUST='#C06D43'; INK='#202A32'; MUTED='#61717B'; RULE='#D9E0E4'; LINK='#A7B4BC'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.3,'axes.linewidth':.7,
 'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','figure.facecolor':'white','axes.facecolor':'white'})

def clean(ax, xmin, xmax, ticks, ticklabels):
    ax.set_xlim(xmin,xmax)
    ax.set_xticks(ticks,ticklabels)
    ax.tick_params(axis='x',length=3,width=.65,pad=6,color='#9AA7AD',labelsize=8, labelcolor=MUTED)
    ax.tick_params(axis='y',length=0,pad=10,labelsize=8.5,labelcolor=INK)
    ax.spines[['top','left','right']].set_visible(False)
    ax.spines['bottom'].set_color('#A9B5BB')
    ax.set_axisbelow(True)
    ax.grid(axis='x',color=RULE,lw=.5,alpha=.8)
    ax.set_ylim(-.6,6.55)
    ax.invert_yaxis()

# Main: one row per year, paired dots. Fixed panels and proper units.
fig=plt.figure(figsize=(7.22,3.58))
gs=fig.add_gridspec(1,2,width_ratios=[1.04,1],left=.105,right=.966,bottom=.19,top=.79,wspace=.25)
ax1,ax2=(fig.add_subplot(gs[0,i]) for i in range(2))
pos=np.arange(7)
for ax,kind in [(ax1,'top10_share'),(ax2,'gini')]:
    d=wide[kind]
    aval=d.A.to_numpy()*(100 if kind=='top10_share' else 1)
    bval=d.B.to_numpy()*(100 if kind=='top10_share' else 1)
    for i,(a,b) in enumerate(zip(aval,bval)):
        ax.plot([a,b],[i,i],color=LINK,lw=1.35,zorder=2,solid_capstyle='round')
    ax.scatter(aval,pos,s=32,marker='o',color=NAVY,edgecolor='white',lw=.65,zorder=4)
    ax.scatter(bval,pos,s=39,marker='s',color=RUST,edgecolor='white',lw=.65,zorder=4)
    ax.set_yticks(pos,[str(y) for y in years] if kind=='top10_share' else ['']*7)
    if kind=='top10_share':
        clean(ax,24,45,[25,30,35,40,45],['25','30','35','40','45'])
        ax.set_xlabel('Top-decile credit share (%)',labelpad=8,fontsize=8.5,color=INK)
    else:
        clean(ax,.33,.60,[.35,.40,.45,.50,.55,.60],['0.35','0.40','0.45','0.50','0.55','0.60'])
        ax.set_xlabel('Gini coefficient',labelpad=8,fontsize=8.5,color=INK)
    ax.text(0,1.085,'a  Top-decile share' if kind=='top10_share' else 'b  Gini coefficient',
            transform=ax.transAxes,ha='left',va='bottom',fontsize=10.3,color=INK,weight='semibold')
# tiny annotation outside plot for meaning
# Figure-level title omitted: caption carries title; prevents a redundant header
# Pairing is clear from the connected dots and caption
handles=[Line2D([0],[0],color=NAVY,marker='o',linestyle='None',markersize=6.5,label='Equal fractional'),
         Line2D([0],[0],color=RUST,marker='s',linestyle='None',markersize=6.5,label='Harmonic')]
fig.legend(handles=handles,loc='upper right',bbox_to_anchor=(.964,.987),ncol=2,frameon=False,
           fontsize=8.4,handletextpad=.5,columnspacing=1.5,borderpad=0)
for ext in ['png','pdf','svg']:
    fig.savefig(OUT/f'Fig2_publication_credit_redesign.{ext}',dpi=360,facecolor='white')
plt.close(fig)

# Supplemental: paired harmonics-minus-equal gaps, both matched conventions.
fig=plt.figure(figsize=(7.22,3.85))
gs=fig.add_gridspec(1,2,left=.10,right=.97,bottom=.20,top=.78,wspace=.25)
ax1,ax2=(fig.add_subplot(gs[0,i]) for i in range(2))
for ax,kind in [(ax1,'top10_share'),(ax2,'gini')]:
    d=wide[kind]
    scale=100 if kind=='top10_share' else 1
    raw=(d.B-d.C).to_numpy()*scale
    mapped=(d.D-d.A).to_numpy()*scale
    for i,(a,b) in enumerate(zip(raw,mapped)):
        ax.plot([a,b],[i,i],color=LINK,lw=1.5,zorder=2)
    ax.scatter(raw,pos,s=44,color=RUST,marker='o',edgecolor='white',lw=.5,zorder=3)
    ax.scatter(mapped,pos,s=43,color=NAVY,marker='D',edgecolor='white',lw=.5,zorder=4)
    ax.set_yticks(pos,[str(y) for y in years] if kind=='top10_share' else ['']*7)
    if kind=='top10_share':
        clean(ax,6.5,12,[7,8,9,10,11,12],['7','8','9','10','11','12'])
        ax.set_xlabel('Harmonic − equal (percentage points)',labelpad=8,fontsize=8.4)
    else:
        clean(ax,.13,.18,[.13,.14,.15,.16,.17,.18],['.13','.14','.15','.16','.17','.18'])
        ax.set_xlabel('Harmonic − equal (Gini units)',labelpad=8,fontsize=8.4)
    ax.text(0,1.085,'a  Top-decile-share difference' if kind=='top10_share' else 'b  Gini difference',
            transform=ax.transAxes,ha='left',va='bottom',fontsize=10.2,color=INK,weight='semibold')
# Use concise panel headings with legend above
# Positive-value interpretation belongs in caption
fig.legend(handles=[Line2D([0],[0],marker='o',color=RUST,linestyle='None',markersize=6,label='Original byline (B − C)'),
                    Line2D([0],[0],marker='D',color=NAVY,linestyle='None',markersize=5.8,label='Mapped authors (D − A)')],
           loc='upper right',bbox_to_anchor=(.966,.990),ncol=2,frameon=False,fontsize=8,handletextpad=.5,columnspacing=1.3)
for ext in ['png','pdf','svg']:
    fig.savefig(OUT/f'FigS1_credit_sensitivity_redesign.{ext}',dpi=360,facecolor='white')
plt.close(fig)
# Source copy to make bundle self-contained
x.to_csv(OUT/'source_annual_credit_schemes.csv',index=False)
print('Created revised figures from 28 observed year-scheme records')
