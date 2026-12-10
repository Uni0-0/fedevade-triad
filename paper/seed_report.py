"""Per-seed / per-insider AS and RES tables (the input of Figure 2; the paper's Tables 3-5 are written by tables.py).

Reads s8/summary_all.csv (written by stage s8) and writes one Markdown report per condition.
The "seed 0-4 summary" section at the end of the IID report is what paper/prepare/p5_result_tables.py copies.

Usage (run from a folder that holds s8/summary_all.csv, e.g. results/):
    python ../paper/seed_report.py ../paper/outputs/seed_report_iid.md iid
    (compare the output with the shipped results/seed_report_iid.md)
    (env: iid | a1.0 | a0.5 | a0.1)"""
import pandas as pd, numpy as np, sys, json
d=pd.read_csv('s8/summary_all.csv')
M6=['M1','M2','M3','M1F','M2F','M3F']
A8=['Bot','SSH-Patator','DoS slowloris','DoS Slowhttptest','FTP-Patator','DoS GoldenEye','DoS Hulk','DDoS']
ROWS=A8+['합계']
NAME={'M1':'M1 (같은 포트 정상 평균)','M2':'M2 (놓친 같은 공격 = 앵커)','M3':'M3 (모델이 정상으로 보는 가장 가까운 정상)',
'M1F':'M1F (M1 + 기능 규칙으로 목표점 거름)','M2F':'M2F (M2 + 기능 규칙으로 앵커 거름)','M3F':'M3F (M3 + 기능 규칙으로 목표점 거름)'}
KN={'mlp':'MLP (L2_W128)','cnn':'1D-CNN (C3_F32)'}; KS={'mlp':'MLP','cnn':'CNN'}
ENVN={'iid':'IID','a1.0':'α1.0','a0.5':'α0.5','a0.1':'α0.1'}
OUT,env=sys.argv[1],sys.argv[2]
x=d[(d.env==env)&d.method.isin(M6)]
def fa(e,t):
    if e==0: return '0.0'
    v=e/t*100
    if v>=0.1: return f'{v:.2f}' if abs(round(v,1)-v)/v>0.2 else f'{v:.1f}'
    return f'{v:.2f}' if round(v,2)>0 else f'{v:.3f}'
def fr(v,e):
    if e==0: return '—'
    r=v/e*100
    return '100' if r==100 else f'{r:.1f}'
def f(v):
    if v==0: return '0.0'
    if abs(v)>=0.1: return f'{v:.1f}'
    return f'{v:.2f}' if round(v,2)>0 else f'{v:.3f}'
def ms(vals,full=5):
    vals=[v for v in vals if v is not None]
    if not vals: return '—'
    m=np.mean(vals)
    t=f'{f(m)} ± {f(np.std(vals,ddof=1))}' if len(vals)>1 else f(m)
    return t+('' if len(vals)==full else f' (n={len(vals)})')
def val(z,key):
    t,e,v=z.caught.sum(),z.success.sum(),z.true_success.sum()
    return e/t*100 if key=='AS' else (v/e*100 if e>0 else None)
E=ENVN[env]
out=[f'# v6 기관·시드별 결과 — {E} · 시드 0~4\n',
'구성: 시드(겹) 0~4 묶음마다 기관 0~4 표(기관당 16개) + 기관 종합 4개 → 맨 아래 시드 종합 4개.',
'AS = E ÷ T × 100, RES = V ÷ E × 100. AS 의 "—" = T 가 0 (모델이 그 공격을 하나도 못 잡음), RES 의 "—" = E 가 0. 종합 칸 = 평균 ± 표본 표준편차(n−1), "—" 는 빼고 계산해 (n=○) 표시.']
seedmean={}   # (k,key,row,m) -> list over seeds of institution-mean (None if all —)
for s in range(5):
    out.append(f'\n---\n\n## 시드 {s}\n')
    for c in range(5):
        out.append(f'\n### 시드 {s} · 기관 {c}\n')
        summ=[]
        for k in ['mlp','cnn']:
            y=x[(x.kind==k)&(x.fold==s)&(x.client==c)].set_index(['method','attack'])
            assert len(y)==48,(s,c,k,len(y))
            out.append(f'\n#### 시드 {s} · 기관 {c} · {KN[k]} — 방법별 표 6개\n')
            tot={}
            for i,m in enumerate(M6,1):
                out.append(f'\n**시드 {s} · 기관 {c} · {KS[k]}-{i}. {NAME[m]}**\n\n| 공격 | T | E | V | AS (%) | RES (%) |\n|---|---|---|---|---|---|')
                T=Ee=V=0
                for a in A8:
                    r=y.loc[(m,a)]; t,e,v=int(r.caught),int(r.success),int(r.true_success)
                    T+=t;Ee+=e;V+=v
                    out.append(f'| {a} | {t:,} | {e:,} | {v:,} | {fa(e,t)} | {fr(v,e)} |')
                tot[m]=(T,Ee,V)
                out.append(f'| **합계** | **{T:,}** | **{Ee:,}** | **{V:,}** | **{Ee/T*100:.2f}** | **{fr(V,Ee)}** |')
            for lab,key in [('공격성공률 AS (%)','AS'),('진짜 회피성공률 RES (%)','RES')]:
                summ.append(f'\n**시드 {s} · 기관 {c} · {KN[k]} — {lab}**\n\n| 공격 | '+' | '.join(M6)+' |\n|---|'+'---|'*6)
                for a in A8:
                    cells=[]
                    for m in M6:
                        r=y.loc[(m,a)]; t,e,v=int(r.caught),int(r.success),int(r.true_success)
                        cells.append(fa(e,t) if key=='AS' else fr(v,e))
                    summ.append(f'| {a} | '+' | '.join(cells)+' |')
                cells=[f'**{tot[m][1]/tot[m][0]*100:.2f}**' if key=='AS' else f'**{fr(tot[m][2],tot[m][1])}**' for m in M6]
                summ.append('| **합계** | '+' | '.join(cells)+' |')
        out.append(f'\n#### 시드 {s} · 기관 {c} — 모음 표 (AS·RES)\n')
        out+=summ
    out.append(f'\n### 시드 {s} · 기관 0~4 종합 — 평균 ± 표준편차\n')
    for k in ['mlp','cnn']:
        for lab,key in [('공격성공률 AS (%)','AS'),('진짜 회피성공률 RES (%)','RES')]:
            out.append(f'\n**시드 {s} · 기관 종합 · {KN[k]} — {lab}**\n\n| 공격 | '+' | '.join(M6)+' |\n|---|'+'---|'*6)
            for a in ROWS:
                cells=[]
                for m in M6:
                    vals=[]
                    for c in range(5):
                        z=x[(x.kind==k)&(x.fold==s)&(x.client==c)&(x.method==m)]
                        if a!='합계': z=z[z.attack==a]
                        vals.append(val(z,key))
                    cells.append(ms(vals))
                    ok=[v for v in vals if v is not None]
                    seedmean.setdefault((k,key,a,m),[]).append(np.mean(ok) if ok else None)
                out.append(f'| {"**합계**" if a=="합계" else a} | '+' | '.join(cells)+' |')
out.append(f'\n---\n\n## 시드 0~4 종합 — 시드별 "기관 종합 평균" 5개의 평균 ± 표준편차\n')
out.append('- 칸 = 각 시드의 기관 평균(기관 종합 표의 ± 앞 값) 5개를 다시 평균 ± 표본 표준편차. 표준편차 = **시드 사이** 흩어짐.')
out.append('- 어떤 시드에서 그 칸의 기관이 모두 "—" 이면 그 시드는 빼고 (n=○) 표시.')
out.append('- 계산 순서(기관 평균 → 시드 평균)는 공식 표 1·2 와 같다. 단 공식 표 2 는 "—" 를 0% 로 세므로 RES 는 다를 수 있다.')
res={}
for k in ['mlp','cnn']:
    for lab,key in [('공격성공률 AS (%)','AS'),('진짜 회피성공률 RES (%)','RES')]:
        out.append(f'\n**시드 종합 · {KN[k]} — {lab}**\n\n| 공격 | '+' | '.join(M6)+' |\n|---|'+'---|'*6)
        for a in ROWS:
            cells=[ms(seedmean[(k,key,a,m)]) for m in M6]
            out.append(f'| {"**합계**" if a=="합계" else a} | '+' | '.join(cells)+' |')
        for m in M6:
            v=[q for q in seedmean[(k,key,'합계',m)] if q is not None]; res[f'{k}|{key}|{m}']=float(np.mean(v)) if v else None
open(OUT,'w',encoding='utf-8').write('\n'.join(out)+'\n')
print(json.dumps(res))
