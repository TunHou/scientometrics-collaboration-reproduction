from pathlib import Path
OUT=Path(__file__).resolve().parents[1]/"regenerated"
OUT.mkdir(exist_ok=True)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib import rcParams
rcParams.update({'font.family':'DejaVu Sans','pdf.fonttype':42,'svg.fonttype':'none','font.size':9})
fig,ax=plt.subplots(figsize=(10.2,6.0));fig.patch.set_facecolor('white');ax.set(xlim=(0,10.2),ylim=(0,6));ax.axis('off')
navy='#21394a';blue='#315d78';pale='#f2f6f8';gray='#56636b';stroke='#b3c3cb'
def box(x,y,w,h,top,sub='',fill=pale,fs=10):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.015,rounding_size=0.09',facecolor=fill,edgecolor=stroke,linewidth=1))
    ax.text(x+w/2,y+h*.66,top,ha='center',va='center',fontsize=fs,fontweight='bold',color=navy)
    if sub:ax.text(x+w/2,y+h*.28,sub,ha='center',va='center',fontsize=8,color=gray)
def arrow(x1,y1,x2,y2):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle='-|>',mutation_scale=10,linewidth=1.05,color=blue,connectionstyle='arc3'))
box(0.35,4.8,4.1,.82,'3,965 selected publications','OpenAlex · 2018–2024 · China/US affiliation')
box(5.6,4.8,4.1,.82,'3,945 analytical publications','Mapped candidate-author identities')
arrow(4.5,5.21,5.56,5.21)
ax.text(5.03,5.46,'20 excluded',ha='center',fontsize=8,color='#9b543c')
ax.text(5.03,4.88,'No usable author IDs',ha='center',fontsize=7,color=gray)
box(2.15,3.31,2.7,.79,'36,545 author–paper links','Distinct mapped relations')
box(5.35,3.31,2.7,.79,'26,781 candidate authors','Identity-resolved entities')
arrow(7.65,4.78,6.7,4.13);arrow(5.85,4.78,3.5,4.13)
box(3.45,2.18,3.3,.81,'33,051 active author–years','Authors observed on ≥1 sampled paper')
arrow(3.5,3.29,4.23,3.02);arrow(6.7,3.29,5.96,3.02)
ax.plot([5.1,5.1],[2.99,2.98],color=blue)
box(.28,.53,2.89,1.01,'RQ1 · Credit concentration','Equal fractional vs harmonic',fs=9.5)
box(3.65,.53,2.89,1.01,'RQ2 · Partner groups','6,115 eligible author–years',fs=9.5)
box(6.99,.53,2.93,1.01,'RQ3 · NIH-linked comparison','4,579 linked / 28,472 no observed link',fs=9.5)
for x in (1.72,5.1,8.44):arrow(5.1,2.16,x,1.59)
ax.text(5.1,.13,'Counts refer to this selected publication sample; author–year records are not independent researchers.',ha='center',fontsize=8,color=gray)
plt.subplots_adjust(left=.025,right=.975,top=.98,bottom=.03)
for ext in ('png','pdf','svg'):fig.savefig(OUT/('scientometrics_fig1_sample_framework.'+ext),dpi=300,bbox_inches='tight',facecolor='white')
plt.close(fig)
