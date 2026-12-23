from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
P=Path(__file__).resolve().parent
raw=pd.read_csv(P/'ratings.csv'); d=raw[raw.included].copy(); items=[f'C{i}' for i in range(1,13)]
assert len(d)==10 and d[items].notna().all().all() and d[items].isin(range(1,6)).all().all()
assert d.groupby('participant').tool.nunique().eq(2).all()
d['C9']=6-d['C9']
groups={'Creativity support':['C1','C2','C3'],'Idea development':['C4','C5'],'Understanding':['C6'],'User autonomy':['C7','C8','C9','C10'],'Overall usefulness':['C11','C12']}
for name,cols in groups.items(): d[name]=d[cols].mean(axis=1)
def summarize(cols,filename):
 rows=[]; diffs={}
 for c in cols:
  w=d.pivot(index='participant',columns='tool',values=c); b=w['Baseline LLM']; r=w['ResearchPilot']; delta=r-b; diffs[c]=delta
  rows.append(dict(measure=c,n=len(w),baseline_mean=b.mean(),baseline_sd=b.std(),baseline_median=b.median(),researchpilot_mean=r.mean(),researchpilot_sd=r.std(),researchpilot_median=r.median(),difference=delta.mean(),difference_sd=delta.std(),improved=(delta>0).sum(),unchanged=(delta==0).sum(),declined=(delta<0).sum()))
 out=pd.DataFrame(rows); out.to_csv(P/filename,index=False,float_format='%.6f'); return out,pd.DataFrame(diffs)
s,delta=summarize(list(groups),'dimension_summary.csv'); it,_=summarize(items,'item_summary.csv'); delta.to_csv(P/'paired_differences.csv',float_format='%.6f'); d.to_csv(P/'scored_records.csv',index=False)
plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(figsize=(7.4,3.8)); y=np.arange(len(s)); ax.barh(y-.18,s.baseline_mean,.32,label='Baseline LLM',color='#999999'); ax.barh(y+.18,s.researchpilot_mean,.32,label='ResearchPilot',color='#35699a'); ax.set(yticks=y,yticklabels=s.measure,xlim=(0,5.55),xlabel='Mean rating (1–5)'); ax.invert_yaxis(); ax.legend(loc='lower center',bbox_to_anchor=(.5,1.01),ncol=2,frameon=False)
for i,row in s.iterrows():
 for off,v in [(-.18,row.baseline_mean),(.18,row.researchpilot_mean)]: ax.text(v+.06,i+off,f'{v:.2f}',va='center',fontsize=9)
fig.tight_layout(); fig.savefig(P/'dimension_comparison.pdf',bbox_inches='tight'); fig.savefig(P/'dimension_comparison.png',dpi=300,bbox_inches='tight'); plt.close(fig)
fig,ax=plt.subplots(figsize=(6.8,4)); y=np.arange(12); ax.barh(y,it.difference,color=['#35699a' if v>=0 else '#b66b4d' for v in it.difference]); ax.axvline(0,color='black',lw=.8); ax.set(yticks=y,yticklabels=[*items[:8],'C9 (reversed)',*items[9:]],xlabel='Mean paired difference (ResearchPilot − baseline)',xlim=(-2.5,2.5)); ax.invert_yaxis(); fig.tight_layout(); fig.savefig(P/'item_differences.pdf',bbox_inches='tight'); plt.close(fig)
fig,ax=plt.subplots(figsize=(6.8,3.5)); x=np.arange(len(delta)); ax.plot(x,delta['Creativity support'],'o-',label='Creativity support'); ax.plot(x,delta['User autonomy'],'s-',label='User autonomy'); ax.axhline(0,color='gray',lw=.8); ax.set(xticks=x,xticklabels=delta.index,ylabel='Paired difference (RP − baseline)',ylim=(-2.4,1.4)); ax.legend(frameon=False); fig.tight_layout(); fig.savefig(P/'paired_changes.pdf',bbox_inches='tight'); plt.close(fig)
print(s.to_string(index=False))
