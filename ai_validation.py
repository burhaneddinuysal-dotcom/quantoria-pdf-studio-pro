"""Evaluate a frozen heuristic threshold against an independently labelled test CSV.
CSV: path,label,group,language. label=human/ai; hybrid/unknown excluded explicitly.
Use only independent test documents; group describes author/model/prompt or source family.
No tuning, no network, no inference of true labels. Results are not calibration.
"""
import argparse,csv,json,math
from pathlib import Path
from ai_detector import analyze_ai_traces

def div(a,b):return a/b if b else None

def metrics(rows):
    tp=sum(y and pred for y,pred in rows);tn=sum(not y and not pred for y,pred in rows)
    fp=sum(not y and pred for y,pred in rows);fn=sum(y and not pred for y,pred in rows)
    return dict(n=len(rows),tp=tp,tn=tn,fp=fp,fn=fn,sensitivity=div(tp,tp+fn),specificity=div(tn,tn+fp),false_positive_rate=div(fp,fp+tn),precision=div(tp,tp+fp),f1=div(2*tp,2*tp+fp+fn))

def main():
    p=argparse.ArgumentParser();p.add_argument('manifest');p.add_argument('--threshold',type=int,default=68);p.add_argument('--output',default='ai_validation_result.json');a=p.parse_args()
    if not 0<=a.threshold<=100: p.error('threshold 0..100')
    manifest=Path(a.manifest).resolve();allrows=[];langs={};groups=set();seen=set();excluded=0;errors=[]
    with manifest.open(encoding='utf-8-sig',newline='') as f:
        for i,r in enumerate(csv.DictReader(f),2):
            label=r['label'].strip().lower()
            if label not in ('human','ai'):excluded+=1;continue
            path=(manifest.parent/r['path']).resolve();group=r['group'].strip();lang=r['language'].strip()
            if not group or not lang or path in seen:raise ValueError(f'Invalid or duplicate manifest row {i}')
            seen.add(path);groups.add(group)
            try: score=analyze_ai_traces(str(path))['overall_score']
            except Exception as e:errors.append({'row':i,'type':type(e).__name__});continue
            pair=(label=='ai',score>=a.threshold);allrows.append(pair);langs.setdefault(lang,[]).append(pair)
    if not allrows or not any(x[0] for x in allrows) or all(x[0] for x in allrows):raise ValueError('Both AI and human test labels required')
    result={'threshold':a.threshold,'metrics':metrics(allrows),'by_language':{k:metrics(v) for k,v in langs.items()},'groups':len(groups),'excluded':excluded,'errors':errors,'limitations':'No calibration or authorship proof. Group independence and labels must be independently verified. Errors and exclusions must be reported.'}
    Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
