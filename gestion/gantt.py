"""Génère gantt.png. Modifier T (tâches) et J (jalons) puis : python3 gantt.py"""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
# (tâche, responsable, début en séances, durée en séances)
T=[("1.1 Lire CM2/CM3, cadrer besoin & critères","Tous",0,1),
   ("1.2 État de l'art + bibliographie (BibTeX)","C",0,2),
   ("2.1 Architecture, format overlay, règles","A",1,1),
   ("2.2 XSD p / p+1 + exemple simple (MBCA)","B",1,1),
   ("3.1 Interface XSD + chargement des modèles","B",2,1),
   ("3.2 Moteur : fuite, diff, règles, propagation","A",2,2),
   ("3.3 IHM : rapport console / HTML / JSON","C",2.5,1.5),
   ("3.4 Tests automatisés (pytest)","B",3,1.5),
   ("4.1 Overlay SmokeDetector + exécution M1/M1'/M1''","A",4,1),
   ("4.2 Refactoring du moteur + limites","A",4.5,1),
   ("5.1 Article LNCS sous Overleaf","C",3.5,2.5),
   ("5.2 Slides, script de démo, répétition","Tous",5,1)]
J=[(1,"J1\nProblématique\nvalidée"),(2,"J2\nSpécification\nvalidée"),(4,"J3\nDémo exemple\nsimple"),
   (5,"J4\nRésultats\nCapella"),(6,"J5\nSoutenance\n+ démo")]
col={"A":"#2e86c1","B":"#28b463","C":"#d68910","Tous":"#7d3c98"}
fig,ax=plt.subplots(figsize=(12,6.2))
n=len(T)
for i,(name,r,s,d) in enumerate(T):
    y=n-1-i
    ax.barh(y,d,left=s,color=col[r],edgecolor="white",height=0.6,zorder=3)
    ax.text(s+d+0.05,y,r if r!="Tous" else "A+B+C",va="center",fontsize=8,color="#333",zorder=4)
ax.set_yticks(range(n)); ax.set_yticklabels([t[0] for t in T][::-1],fontsize=9)
for x,l in J:
    ax.vlines(x,-0.7,n-0.2,color="#c0392b",ls="--",lw=1,zorder=2)
    ax.plot([x],[n-0.2],marker="D",color="#c0392b",zorder=5)
    ax.text(x,n+0.05,l,fontsize=7.5,color="#c0392b",ha="center",va="bottom",linespacing=1.1)
ax.set_xlim(0,6.7); ax.set_ylim(-0.7,n+1.6)
ax.set_xticks([i+0.5 for i in range(6)]); ax.set_xticklabels([f"Séance {i+1}" for i in range(6)])
for i in range(7): ax.vlines(i,-0.7,n-0.5,color="#e5e5e5",lw=0.8,zorder=0)
ax.legend(handles=[Patch(color=col[k],label=lab) for k,lab in
          [("A","A – Chef de projet / Moteur"),("B","B – Interface XSD / Modèles / Tests"),
           ("C","C – Article / IHM / Bibliographie"),("Tous","Toute l'équipe")]],
          loc="upper center",bbox_to_anchor=(0.45,-0.07),ncol=4,fontsize=8.5,frameon=False)
ax.set_title("Diagramme de Gantt – Problématique 1 (confidentialité multi-enclaves)",fontsize=11)
for s in ("top","right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("gantt.png",dpi=160)
