import streamlit as st
import pandas as pd
import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re

st.set_page_config(page_title='Hawks Analytics Lab',page_icon='🏀',layout='wide')
st.markdown("""<style>[data-testid="stMetric"]{border:1px solid #8885;border-radius:12px;padding:12px} h1{border-bottom:3px solid #e03a3e;padding-bottom:12px}</style>""",unsafe_allow_html=True)
st.title('🏀 Hawks Analytics Lab')
st.caption('V4 • Atlanta basketball intelligence • Actual data only')
BASE='https://site.api.espn.com/apis/site/v2/sports/basketball/nba'
@st.cache_data(ttl=1800,show_spinner=False)
def get(path,params):
    r=requests.get(BASE+path,params=params,timeout=(5,12),headers={'Accept':'application/json','User-Agent':'HawksAnalyticsLab/3.0'}); r.raise_for_status(); return r.json()
def num(v):
    try:return float(v)
    except (ValueError,TypeError):return None
def ratio(a,b):return a/b if a is not None and b else None
def stats(items):
    d={x.get('name'):x.get('displayValue',x.get('value')) for x in items}
    def pair(k):
        m=re.fullmatch(r'(\d+)-(\d+)',str(d.get(k,''))); return tuple(map(int,m.groups())) if m else (None,None)
    fg,fga=pair('fieldGoalsMade-fieldGoalsAttempted'); th,tha=pair('threePointFieldGoalsMade-threePointFieldGoalsAttempted'); ft,fta=pair('freeThrowsMade-freeThrowsAttempted')
    return dict(FGM=fg,FGA=fga,FG3M=th,FG3A=tha,FTM=ft,FTA=fta,OREB=num(d.get('offensiveRebounds')),DREB=num(d.get('defensiveRebounds')),TOV=num(d.get('totalTurnovers',d.get('turnovers'))))
def poss(d):
    a=[d.get(k) for k in ['FGA','FTA','OREB','TOV']];return a[0]+.44*a[1]-a[2]+a[3] if all(x is not None for x in a) else None
@st.cache_data(ttl=3600,show_spinner=False)
def summary(gid):return get('/summary',{'event':gid})
def parse_game(e,s):
    c=e['competitions'][0]; teams=c['competitors']; a=next(x for x in teams if str(x['team']['id'])=='1'); b=next(x for x in teams if str(x['team']['id'])!='1'); p=float(a['score']['value'] if isinstance(a['score'],dict) else a['score']); q=float(b['score']['value'] if isinstance(b['score'],dict) else b['score']); row={'Date':e['date'][:10],'Opponent':b['team']['abbreviation'],'Venue':a['homeAway'],'PTS':p,'OPP':q,'Margin':p-q,'Result':'W' if p>q else 'L'}
    if s:
        ts={str(t['team']['id']):stats(t.get('statistics',[])) for t in s.get('boxscore',{}).get('teams',[])}; x=ts.get('1',{}); y=ts.get(str(b['team']['id']),{}); row.update(x); row.update({'Opp '+k:v for k,v in y.items()}); u,v=poss(x),poss(y); n=(u+v)/2 if u is not None and v is not None else None; row['Poss']=n
    return row

def player_rows(s, team_id="1"):
    out=[]
    for team in s.get('boxscore',{}).get('players',[]):
        if team_id is not None and str(team.get('team',{}).get('id'))!=team_id:continue
        for group in team.get('statistics',[]):
            labels=group.get('labels',[])
            for a in group.get('athletes',[]):
                if a.get('didNotPlay') or not a.get('stats'):continue
                d=dict(zip(labels,a['stats'])); r={'Player':a['athlete']['displayName'],'ID':str(a['athlete'].get('id',a['athlete']['displayName'])),'Team':team.get('team',{}).get('abbreviation','')}
                for k in ['PTS','REB','AST','STL','BLK','TO','OREB','DREB','MIN','+/-','PF']:
                    val=d.get(k); r[k]=num(val.split(':')[0])+num(val.split(':')[1])/60 if k=='MIN' and isinstance(val,str) and ':' in val else num(val)
                for k,m,n in [('FG','FGM','FGA'),('3PT','3PM','3PA'),('FT','FTM','FTA')]:
                    match=re.fullmatch(r'(\d+)-(\d+)',str(d.get(k,'')));r[m],r[n]=tuple(map(int,match.groups())) if match else (None,None)
                out.append(r)
    return out

@st.cache_data(ttl=3600,show_spinner=False)
def league_sample(start,end):
    games={}
    for day in pd.date_range(start,end):
        try:
            data=get('/scoreboard',{'dates':day.strftime('%Y%m%d'),'limit':100})
            for e in data.get('events',[]):
                if e.get('status',{}).get('type',{}).get('completed') and e.get('season',{}).get('type',2)==2:games[e['id']]=e
        except Exception:pass
    def fetch(gid):
        try:return [dict(r,Game=gid) for r in player_rows(summary(gid),None)]
        except Exception:return []
    with ThreadPoolExecutor(max_workers=5) as pool: batches=list(pool.map(fetch,games))
    return [r for batch in batches for r in batch],len(games),sum(bool(b) for b in batches)

def aggregate_league(p):
    p=p[p.MIN>0].copy();p['Game Score']=p.PTS+.4*p.FGM-.7*p.FGA-.4*(p.FTA-p.FTM)+.7*p.OREB+.3*p.DREB+p.STL+.7*p.AST+.7*p.BLK-.4*p.PF-p.TO
    g=p.groupby('ID'); t=g.sum(numeric_only=True,min_count=1); a=g[['MIN','PTS','Game Score']].mean();a['Player']=g.Player.last();a['Team']=g.Team.last();a['GP']=g.Game.nunique();a['TS%']=100*t.PTS/(2*(t.FGA+.44*t.FTA)).replace(0,float('nan'));a['eFG%']=100*(t.FGM+.5*t['3PM'])/t.FGA.replace(0,float('nan'))
    for k in ['PTS','REB','AST','STL','BLK','TO']:a[k+'/36']=36*t[k]/t.MIN.replace(0,float('nan'))
    a['Game Score/36']=36*t['Game Score']/t.MIN.replace(0,float('nan'));return a

now=datetime.now(); default=now.year+1 if now.month>=9 else now.year
season=st.selectbox('Season ending',[default-i for i in range(5)],format_func=lambda x:f'{x-1}–{str(x)[-2:]}')
page=st.radio('Explore',['Team','Players','Impact lab','Trends','On/off','League percentiles','Games','Scouting','Ratings sources'],horizontal=True)
if st.button('Refresh data'):st.cache_data.clear()
if page=='Ratings sources':
    st.subheader('Independent impact models')
    st.info('These ratings are not imported or estimated by this app. Open the original providers for their actual values.')
    st.markdown('[BPM, OBPM, DBPM, VORP and Win Shares — Basketball Reference](https://www.basketball-reference.com/teams/ATL/)')
    st.markdown('[EPM — Dunks & Threes](https://dunksandthrees.com/epm) · [LEBRON — BBall Index](https://www.bball-index.com/) · [DARKO](https://darko.app/)')
    st.markdown('[Lineups and on/off — PBP Stats](https://www.pbpstats.com/) · [Official NBA advanced stats](https://www.nba.com/stats)')
    st.stop()
try:
    schedule=get('/teams/atl/schedule',{'season':season,'seasontype':2})
    events=schedule.get('events',[])
except Exception as e:
    st.warning('ESPN schedule unavailable. Retry later or use the source links.');st.caption(str(e));st.markdown('[ESPN Hawks schedule](https://www.espn.com/nba/team/schedule/_/name/atl) · [NBA Stats](https://www.nba.com/stats)');st.stop()
finished=sorted([e for e in events if e.get('competitions') and e['competitions'][0].get('status',{}).get('type',{}).get('completed') and e.get('season',{}).get('type',2)==2],key=lambda e:e['date'])
upcoming=[e for e in events if e.get('competitions') and not e['competitions'][0].get('status',{}).get('type',{}).get('completed')]
if page=='League percentiles':
    st.subheader('League-wide percentile profiles')
    st.caption('Same calendar window for every team. Recent regular-season games, not full-season rankings. Loads automatically and caches for one hour.')
    if not finished:st.info('No completed games.');st.stop()
    end=pd.Timestamp(finished[-1]['date'][:10]); days=st.selectbox('Comparison window (days)',[7,14],index=0);start=end-pd.Timedelta(days=days-1)
    with st.spinner('Loading league box scores; first load may take a minute…'): raw,expected,loaded=league_sample(start,end)
    st.caption(f'{start.date()} through {end.date()} • {loaded}/{expected} discovered games loaded. Missing games or dates can bias ranks.')
    if not raw:st.warning('League box scores unavailable.');st.stop()
    a=aggregate_league(pd.DataFrame(raw).drop_duplicates(['ID','Game'])); mpg=st.slider('Minimum minutes per game',0,35,15); gp=st.slider('Minimum games',1,7,2); a=a[(a.MIN>=mpg)&(a.GP>=gp)]
    hawks=a[a.Team=='ATL'];st.caption(f'{len(a)} qualified league players • {a.Team.nunique()} teams represented')
    if hawks.empty:st.info('No Hawks qualify.');st.stop()
    who=st.selectbox('Hawks player',hawks.index,format_func=lambda x:hawks.loc[x,'Player']); metrics=['Game Score','Game Score/36','TS%','eFG%','PTS/36','REB/36','AST/36','STL/36','BLK/36','TO/36']; results=[]
    for m in metrics:
        v=a[m].dropna();value=a.loc[who,m]
        if pd.isna(value) or v.empty:continue
        if m=='TO/36':v=-v;value=-value
        pct=100*((v<value).sum()+.5*(v==value).sum())/len(v);rank=1+int((v>value).sum());results.append({'Metric':m,'Value':a.loc[who,m],'Percentile':pct,'Rank':f'{rank}/{len(v)}'})
        st.write(f'{m} — {pct:.0f}th percentile • #{rank} of {len(v)}');st.progress(float(pct/100))
    st.dataframe(pd.DataFrame(results).round(2),hide_index=True);st.caption('Lower turnovers per 36 ranks higher; all other metrics rank higher for larger values. Ties use midpoint percentiles. Shooting percentages have no separate attempt minimum.');st.stop()
if page=='Scouting':
    st.subheader('Upcoming opponents');st.dataframe(pd.DataFrame([{'Date':e['date'][:10],'Matchup':e.get('name','')} for e in upcoming[:10]]),hide_index=True);st.markdown('[Opponent team ratings and league comparisons](https://www.nba.com/stats/teams/advanced)');st.caption('Opponent efficiency comparison requires a separate verified league-wide feed.');st.stop()
if not finished:st.info('No completed regular-season games returned for this season.');st.stop()
options=sorted(set([min(x,len(finished)) for x in [5,10,20,len(finished)]])); n=st.selectbox('Game sample',options,index=min(1,len(options)-1),format_func=lambda x:f'Last {x} games' if x!=len(finished) else f'Full available season ({x})'); selected=finished[-n:]
def safe(e):
    try:return summary(e['id'])
    except Exception:return None
with st.spinner('Loading ESPN box scores…'):
    with ThreadPoolExecutor(max_workers=5) as pool: details=list(pool.map(safe,selected))
rows=[]; players=[]
for e,s in zip(selected,details):
    try:rows.append(parse_game(e,s))
    except (KeyError,ValueError,TypeError,StopIteration):continue
    if s:
        try:players.extend(dict(r, Date=e['date'][:10], Game=str(e['id']), Result=rows[-1]['Result'] if rows and rows[-1]['Date']==e['date'][:10] else None) for r in player_rows(s))
        except (KeyError,ValueError,TypeError):pass
d=pd.DataFrame(rows)
if d.empty:st.warning('No usable game results returned.');st.stop()
st.caption(f'ESPN • {len(d)} usable game results • {sum(s is not None for s in details)} of {len(selected)} box scores retrieved • dates UTC')
if page=='On/off':
    st.subheader('On/off scoring margin')
    st.caption('Actual on-court scoring differential from box-score plus/minus; off-court differential = final team margin minus player plus/minus. Rates per 48 minutes, NOT per 100 possessions.')
    records=[]
    for e,detail in zip(selected,details):
        if not detail:continue
        try:
            game=parse_game(e,detail); pr=player_rows(detail); duration=round(sum(r['MIN'] or 0 for r in pr)/5); duration=48+5*max(0,round((duration-48)/5))
            if abs(sum(r['MIN'] or 0 for r in pr)-5*duration)>3:continue
            for r in pr:
                if r['MIN'] is None or r['MIN']<=0 or r['MIN']>duration or r['+/-'] is None:continue
                records.append({'Player':r['Player'],'On minutes':r['MIN'],'Off minutes':duration-r['MIN'],'On margin':r['+/-'],'Off margin':game['Margin']-r['+/-'],'GP':1})
        except (KeyError,ValueError,TypeError,StopIteration):continue
    if not records:st.warning('Complete minutes and plus/minus unavailable.');st.stop()
    a=pd.DataFrame(records).groupby('Player').sum();a['On /48']=48*a['On margin']/a['On minutes'].replace(0,float('nan'));a['Off /48']=48*a['Off margin']/a['Off minutes'].replace(0,float('nan'));a['On-off /48']=a['On /48']-a['Off /48'];minimum=st.slider('Minimum on AND off minutes',0,200,30);a=a[(a['On minutes']>=minimum)&(a['Off minutes']>=minimum)];st.dataframe(a.sort_values('On-off /48',ascending=False).round(2));
    if not a.empty:
        who=st.selectbox('Player',a.index);r=a.loc[who];c1,c2,c3=st.columns(3);c1.metric('On /48',f"{r['On /48']:+.1f}");c2.metric('Off /48',f"{r['Off /48']:+.1f}");c3.metric('Difference',f"{r['On-off /48']:+.1f}");st.bar_chart(r[['On /48','Off /48']])
    st.caption('Only games the player appeared in are included. Overtime inferred from total team minutes; rounded minutes may affect rates. Does not adjust for teammates, opponents or pace. Separate offensive/defensive ratings and lineup combinations require validated play-by-play.');st.stop()
if page in ['Players','Impact lab','Trends']:
    if not players:st.warning('Player box scores unavailable.');st.stop()
    p=pd.DataFrame(players).drop_duplicates(['Player','Game']); p=p[p.MIN>0].copy()
    if p.empty:st.info('No player minutes available.');st.stop()
    p['Game Score']=p.PTS+.4*p.FGM-.7*p.FGA-.4*(p.FTA-p.FTM)+.7*p.OREB+.3*p.DREB+p.STL+.7*p.AST+.7*p.BLK-.4*p.PF-p.TO
    p['TS%']=100*p.PTS/(2*(p.FGA+.44*p.FTA)).replace(0,float('nan'))
    g=p.groupby('Player'); totals=g.sum(numeric_only=True,min_count=1); counts=g.size()
    out=totals[['MIN','PTS','REB','AST','STL','BLK','TO']].div(counts,axis=0);out['GP']=counts
    out['TS%']=100*totals.PTS/(2*(totals.FGA+.44*totals.FTA)).replace(0,float('nan'))
    out['eFG%']=100*(totals.FGM+.5*totals['3PM'])/totals.FGA.replace(0,float('nan'))
    out['AST/TO']=totals.AST/totals.TO.replace(0,float('nan'))
    out['3P%']=100*totals['3PM']/totals['3PA'].replace(0,float('nan'))
    out['3PA rate']=100*totals['3PA']/totals.FGA.replace(0,float('nan'))
    out['FT rate']=100*totals.FTA/totals.FGA.replace(0,float('nan'))
    for k in ['PTS','REB','AST','STL','BLK','TO']:out[k+'/36']=36*totals[k]/totals.MIN.replace(0,float('nan'))
    out['Game Score']=g['Game Score'].mean();out['GS volatility']=g['Game Score'].std();out['Avg +/-']=g['+/-'].mean()
    out['Scoring share %']=100*totals.PTS/d.PTS.sum() if len(details)==sum(x is not None for x in details) else float('nan')
    minimum=st.slider('Minimum minutes per game',0,35,10); eligible=out[out.MIN>=minimum]
    if eligible.empty:st.info('No players meet this filter.');st.stop()
    if page=='Players':
        order=st.selectbox('Sort by',list(eligible.columns),index=1);st.dataframe(eligible.sort_values(order,ascending=False).round(2),use_container_width=True)
        st.caption('Per-game averages unless labeled otherwise. Shooting rates use total attempts; per-36 uses total minutes. Scoring share is share of selected team points, not usage.')
    elif page=='Impact lab':
        st.subheader('Production and efficiency')
        st.caption('Game Score is a box-score production measure, not BPM, EPM, LEBRON or causal impact. Raw plus/minus is not on/off.')
        cols=['GP','MIN','Game Score','GS volatility','Avg +/-','TS%','PTS/36','AST/36','Scoring share %']
        st.dataframe(eligible[cols].sort_values('Game Score',ascending=False).round(2))
        chart=eligible.reset_index().dropna(subset=['TS%','PTS/36']);
        if not chart.empty:st.scatter_chart(chart,x='PTS/36',y='TS%',color='Player')
        st.caption('Efficiency vs scoring volume. Lower Game Score volatility means less game-to-game variation, not necessarily better performance.')
        st.subheader('Wins versus losses')
        splits=p[p.Player.isin(eligible.index)].pivot_table(index='Player',columns='Result',values='Game Score',aggfunc='mean'); sample=p[p.Player.isin(eligible.index)].groupby(['Player','Result']).size().unstack()
        st.dataframe(splits.round(2));st.caption('Game Score averages by result; sample counts below. Differences are descriptive, not causal.');st.dataframe(sample)
    else:
        player=st.selectbox('Player',eligible.index.tolist()); q=p[p.Player==player].sort_values('Date').copy(); metric=st.selectbox('Trend metric',['Game Score','PTS','TS%','REB','AST','+/-','MIN']); q['Rolling 5']=q[metric].rolling(5,min_periods=3).mean()
        if metric=='TS%':q['Rolling 5']=100*q.PTS.rolling(5,min_periods=3).sum()/(2*(q.FGA.rolling(5,min_periods=3).sum()+.44*q.FTA.rolling(5,min_periods=3).sum())).replace(0,float('nan'))
        st.line_chart(q.set_index('Date')[[metric,'Rolling 5']]);st.caption('Rolling window uses player appearances, not team games. At least three valid appearances required.')
        if len(q)>=10:
            recent=q.tail(5); prior=q.iloc[:-5]; a=recent[metric].mean();b=prior[metric].mean()
            if metric=='TS%':
                def ts(x):return 100*x.PTS.sum()/(2*(x.FGA.sum()+.44*x.FTA.sum())) if x.FGA.sum()+.44*x.FTA.sum()>0 else float('nan')
                a,b=ts(recent),ts(prior)
            st.metric('Last 5 vs earlier selected games',f'{a:.2f}',f'{a-b:+.2f}');st.caption(f'Earlier comparison: {len(prior)} appearances; descriptive only.')
        st.dataframe(q[['Date','Result','MIN','PTS','REB','AST','TS%','Game Score','+/-']].iloc[::-1].round(2),hide_index=True)
    st.stop()
if page=='Team':
    a,b=st.columns(2);a.metric('Record',f"{(d.Result=='W').sum()}–{(d.Result=='L').sum()}");b.metric('Avg margin',f'{d.Margin.mean():+.1f}')
    if 'Poss' in d:
        valid=d.dropna(subset=['Poss']);valid=valid[valid.Poss>0]
        if not valid.empty:
            off=100*valid.PTS.sum()/valid.Poss.sum();de=100*valid.OPP.sum()/valid.Poss.sum();a,b=st.columns(2);a.metric('Est. offensive rating',f'{off:.1f}');b.metric('Est. defensive rating',f'{de:.1f}');st.metric('Est. net rating',f'{off-de:+.1f}');st.caption(f'{len(valid)} games with complete possession inputs. Estimated possessions = average of both teams’ FGA + 0.44×FTA − OREB + TOV; not official NBA ratings.')
    if all(k in d for k in ['FGM','FG3M','FGA','FTA','TOV','OREB','Opp DREB']):
        v=d.dropna(subset=['FGM','FG3M','FGA','FTA','TOV','OREB','Opp DREB']);t=v.sum(numeric_only=True)
        if not v.empty:
            st.subheader('Four factors'); factors={'Effective FG%':ratio(t.FGM+.5*t.FG3M,t.FGA),'Turnover %':ratio(t.TOV,t.FGA+.44*t.FTA+t.TOV),'Off. rebound %':ratio(t.OREB,t.OREB+t['Opp DREB']),'FT attempt rate':ratio(t.FTA,t.FGA)}
            for k,val in factors.items():
                if val is not None:st.metric(k,f'{100*val:.1f}%')
            st.caption(f'Calculated from {len(v)} complete box scores; free throw rate uses attempts.')
    if d.OPP.sum()>0:
        expected=d.PTS.sum()**14/(d.PTS.sum()**14+d.OPP.sum()**14);st.metric('Expected win %',f'{100*expected:.1f}%');st.caption('Pythagorean estimate, exponent 14; not a forecast.')
    if 'Poss' in d:
        v=d.dropna(subset=['Poss']).copy();v=v[v.Poss>0]
        if not v.empty:
            rolling=v[['PTS','OPP','Poss']].rolling(5,min_periods=3).sum();v['Net rating']=100*(rolling.PTS-rolling.OPP)/rolling.Poss;st.subheader('Rolling 5-game estimated net rating');st.line_chart(v.set_index('Date')['Net rating']);st.caption('Uses games with complete possession data.')
    st.subheader('Rolling 5-game scoring margin');st.line_chart(d.set_index('Date').Margin.rolling(5,min_periods=1).mean())
st.subheader('Game results');st.dataframe(d[['Date','Opponent','Venue','Result','PTS','OPP','Margin']].iloc[::-1],hide_index=True,use_container_width=True)
st.caption('No fabricated or substituted statistics. ESPN endpoints are unofficial and availability may vary.')
