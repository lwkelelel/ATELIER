"""Lab 5: CSV step durations, session summaries and GOMS comparison.
Usage: python analyze_logs.py
No synthetic participants: exports only events actually present in logs/events.jsonl.
"""
from __future__ import annotations
import csv,json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent
LOG=ROOT/'logs'/'events.jsonl'
RESULTS=ROOT/'results';RESULTS.mkdir(exist_ok=True)
SCENARIOS=json.loads((ROOT/'scenario_goms.json').read_text(encoding='utf-8'))

def parse_time(s):
    try:return datetime.fromisoformat(s.replace('Z','+00:00'))
    except (ValueError,AttributeError):return None

def goms(step):
    n=step['clicks'];return round(1.2+0.4+n*(1.1+0.4)+step['characters']*0.28+step.get('scrolls',0)*0.4,2)

def analyze():
    if not LOG.exists() or not LOG.stat().st_size:
        print('Нет реальных событий. Проведите тестирование через /testing.');return
    events=[]
    for line in LOG.read_text(encoding='utf-8').splitlines():
        try:
            x=json.loads(line);x['_t']=parse_time(x.get('timestamp',''))
            if x['_t']:events.append(x)
        except (json.JSONDecodeError,TypeError):continue
    groups=defaultdict(list)
    for x in events:
        if x.get('scenario_id') in SCENARIOS and x.get('session_id'):
            groups[(x['session_id'],x.get('participant_id',''),x['scenario_id'])].append(x)
    details=[];summaries=[]
    for (session,participant,scenario),items in groups.items():
        items.sort(key=lambda x:x['_t'])
        run=[]
        for x in items:
            if x.get('action')=='test_start':run=[x]
            elif run:
                run.append(x)
                if x.get('action')=='test_finish':
                    summarize_run(run,session,participant,scenario,details,summaries)
                    run=[]
        if run:
            summarize_run(run,session,participant,scenario,details,summaries)
    if not summaries:
        print('Нет запущенных сценариев с test_start.');return
    for filename,data in [('steps.csv',details),('sessions.csv',summaries)]:
        path=RESULTS/filename
        with path.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=data[0]);writer.writeheader();writer.writerows(data)
        print('Сформирован:',path)
    print('Сеансов:',len(summaries),' Завершённых:',sum(x['completed']=='да' for x in summaries))

def summarize_run(run,session,participant,scenario,details,summaries):
    stages=SCENARIOS[scenario]['steps'];start=run[0]['_t'];finished=next((x for x in reversed(run) if x['action']=='test_finish'),None)
    end=(finished or run[-1])['_t'];event_index={}
    for ev in run[1:]:
        st=ev.get('step_id','')
        if st and st not in event_index and ev.get('result')=='success':event_index[st]=ev
    previous=start;actual_count=0
    for idx,st in enumerate(stages,1):
        key=f'{scenario}.{idx}';ev=event_index.get(key)
        actual=round((ev['_t']-previous).total_seconds(),2) if ev and ev['_t']>=previous else None
        if ev and actual is not None:previous=ev['_t'];actual_count+=1
        theoretical=goms(st)
        details.append({'participant_id':participant,'session_id':session,'scenario_id':scenario,'step_id':key,'step_description':st['description'],'goms_seconds':theoretical,'actual_seconds':actual if actual is not None else '', 'difference_seconds':round(actual-theoretical,2) if actual is not None else '', 'event':ev.get('action','') if ev else '', 'state':'измерен' if ev and actual is not None else 'нет события'})
    total_goms=round(sum(goms(x) for x in stages),2)
    total_actual=round((end-start).total_seconds(),2)
    summaries.append({'participant_id':participant,'session_id':session,'scenario_id':scenario,'completed':'да' if finished else 'нет','steps_logged':actual_count,'steps_total':len(stages),'goms_seconds':total_goms,'actual_seconds':total_actual,'difference_seconds':round(total_actual-total_goms,2) if finished else '', 'started':start.isoformat(),'finished':end.isoformat() if finished else ''})
if __name__=='__main__':analyze()
