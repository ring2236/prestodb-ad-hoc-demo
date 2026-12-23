"""Generate the latency/speedup figure directly from verified result CSVs."""
import csv, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from matplotlib import font_manager

directory=Path(__file__).resolve().parent/"results"
sources=sys.argv[1:] or ["main"]
out=directory/sources[0]
samples=[]
for source in sources:
    with (directory/source/"queries.csv").open(encoding="utf-8-sig") as f:
        samples.extend(x for x in csv.DictReader(f) if x["phase"]=="run")
names={s.name for s in font_manager.fontManager.ttflist}
cn=next(s for s in ["Microsoft YaHei","Noto Sans CJK SC","Source Han Sans SC","PingFang SC","SimHei"] if s in names)
plt.rcParams.update({"font.family":cn,"axes.unicode_minus":False,"axes.spines.top":False,
                    "axes.spines.left":False,"axes.spines.right":False,"axes.spines.bottom":False,
                    "xtick.color":"#384F62","ytick.color":"#384F62","svg.fonttype":"path",
                    "xtick.major.size":0,"ytick.major.size":0,"font.size":11})
scales=sorted(set(int(x["SF"]) for x in samples))
workers=sorted(set(int(x["workers"]) for x in samples))
assert scales==[1,10,100] and workers[0]==1
series={}
for s in scales:
    series[s]=np.array([[float(x["elapsed_ms"])/1000 for x in samples if int(x["SF"])==s and int(x["workers"])==n] for n in workers])
    assert series[s].shape==(len(workers),5)
ink="#102F43"; muted="#4A6376"
palette=["#55667D","#007F79","#1954A1"]
fig,axes=plt.subplots(2,3,figsize=(13.4,7.9),gridspec_kw={"height_ratios":[1,1]})
fig.subplots_adjust(left=.067,right=.967,top=.796,bottom=.155,wspace=.245,hspace=.43)
fig.text(.018,.935,"PrestoDB 分组聚合的耗时与加速比",weight="bold",fontsize=20,color=ink)
fig.text(.018,.886,"单机 Docker 实测    /    每个 Worker 限 1 个逻辑 CPU 的计算配额、2 GiB 内存    /    同一批 Parquet 文件",fontsize=11.3,color=muted)
xs=np.arange(len(workers))
peak=max(np.median(a[0])/np.median(a,axis=1).min() for a in series.values())
for j,s in enumerate(scales):
    col=palette[j]; a=series[s]
    med=np.median(a,axis=1)
    ratios=med[0]/med
    ax=axes[0,j]
    ax.set_title(["150 万行     SF1","1,500 万行     SF10","1.5 亿行     SF100"][j],loc="left",fontsize=14,color=col,weight="bold",pad=12)
    for k in range(2):
        p=axes[k,j]
        p.set_axisbelow(True)
        p.grid(axis="y",color="#DFE6EB",lw=.85)
        p.set_xlim(-.34,len(workers)-.66)
        p.set_xticks(xs, [str(w) for w in workers])
        p.yaxis.set_major_locator(MaxNLocator(nbins=4,min_n_ticks=3))
        p.tick_params(axis="both",labelsize=10,pad=5)
        p.axhline(0,color="#A6B8C6",lw=1)
    ax.set_ylim(0,a.max()*1.28)
    ax.errorbar(xs,med,yerr=[med-a.min(axis=1),a.max(axis=1)-med],marker="o",ms=7,
                lw=2.1,capsize=5,capthick=1.3,elinewidth=1.5,ecolor="#829BAD",color=col)
    for i,y in enumerate(med):
        ax.annotate(f"{y:.2f}",(xs[i],a[i].max()),xytext=(0,6),textcoords="offset points",ha="center",
                    color=ink,fontsize=11.3,weight="bold")
    bx=axes[1,j]
    bx.set_ylim(0,peak*1.26)
    bx.axhline(1,ls=(0,(3,3)),lw=1.3,color="#93A4B3")
    bx.bar(xs,ratios,width=.48,color=col)
    for i,y in enumerate(ratios):
        bx.annotate(f"{y:.2f}×",(xs[i],y),xytext=(0,5),textcoords="offset points",ha="center",color=ink,weight="bold",fontsize=11.2)
    bx.set_xlabel("Worker 数",labelpad=7,color=muted)
axes[0,0].set_ylabel("查询耗时（秒）",labelpad=10,color=ink)
axes[1,0].set_ylabel("相对单 Worker 加速比",labelpad=10,color=ink)
fig.text(.02,.039,"上排各图纵轴独立，标记为 5 次正式运行的中位数，误差线表示最小值至最大值。下排虚线为单 Worker 基线。",color=muted,fontsize=10.6)
for ext in ["png","svg"]:
    fig.savefig(out/f"mpp.{ext}",dpi=210,facecolor="white")
plt.close(fig)
