import streamlit as st
import pandas as pd
import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re

st.set_page_config(page_title='Hawks Analytics Lab',page_icon='🏀',layout='wide')
st.markdown('''<style>:root{color-scheme:dark}.stApp,[data-testid="stHeader"]{background:#111218;color:#f5f5f5} [data-testid="stMetric"]{background:#20222b;border:1px solid #393b44;border-radius:12px;padding:12px} h1,h2,h3,p,label,[data-testid="stMetricValue"],[data-testid="stMetricLabel"]{color:#f5f5f5!important} h1{border-bottom:3px solid #e03a3e;padding-bottom:12px}</style>''',unsafe_allow_html=True)
st.title('🏀 Hawks Analytics Lab')
st.caption('V2 • Atlanta basketball intelligence • Actual data only')
BASE='https://site.api.espn.com/apis/site/v2/sports/basketball/nba'
@st.cache_data(ttl=1800,show_spinner=False)
def get(path,params):
    r=requests.get(BASE+path,params=params,timeout=(5,12),headers={'Accept':'application/json','User-Agent':'HawksAnalyticsLab/2.0'}); r.raise_for_status(); return r.json()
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

def player_rows(s):
    out=[]
    for team in s.get('boxscore',{}).get('players',[]):
        if str(team.get('team',{}).get('id'))!='1':continue
        for group in team.get('statistics',[]):
            labels=group.get('labels',[])
            for a in group.get('athletes',[]):
                if a.get('didNotPlay') or not a.get('stats'):continue
                d=dict(zip(labels,a['stats'])); r={'Player':a['athlete']['displayName']}
                for k in ['PTS','REB','AST','STL','BLK','TO','OREB','DREB','MIN','+/-']:
                    val=d.get(k); r[k]=num(val.split(':')[0])+num(val.split(':')[1])/60 if k=='MIN' and isinstance(val,str) and ':' in val else num(val)
                for k,m,n in [('FG','FGM','FGA'),('3PT','3PM','3PA'),('FT','FTM','FTA')]:
                    match=re.fullmatch(r'(\d+)-(\d+)',str(d.get(k,'')));r[m],r[n]=tuple(map(int,match.groups())) if match else (None,None)
                out.append(r)
    return out
now=datetime.now(); default=now.year+1 if now.month>=9 else now.year
season=st.selectbox('Season ending',[default-i for i in range(5)],format_func=lambda x:f'{x-1}–{str(x)[-2:]}')
page=st.radio('Explore',['Team','Players','Games','Scouting','Official advanced'],horizontal=True)
if st.button('Refresh data'):st.cache_data.clear()
if page=='Official advanced':
    st.caption('Optional NBA Stats connection. A timeout here does not affect other tabs.')
    kind=st.selectbox('Report',['League team ratings','Five-man lineups','On/off splits','League player ratings'])
    if st.button('Load official NBA Stats'):
        try:
            from nba_api.stats.endpoints import leaguedashteamstats,leaguedashlineups,teamplayeronoffsummary,leaguedashplayerstats
            kw=dict(season=f'{season-1}-{str(season)[-2:]}',season_type_all_star='Regular Season',measure_type_detailed_defense='Advanced',timeout=10)
            f={'League team ratings':lambda:leaguedashteamstats.LeagueDashTeamStats(**kw),'Five-man lineups':lambda:leaguedashlineups.LeagueDashLineups(team_id_nullable=1610612737,**kw),'On/off splits':lambda:teamplayeronoffsummary.TeamPlayerOnOffSummary(team_id=1610612737,**kw),'League player ratings':lambda:leaguedashplayerstats.LeagueDashPlayerStats(**kw)}[kind]()
            for df in f.get_data_frames():st.dataframe(df,hide_index=True)
        except Exception as e:st.warning('Official NBA Stats unavailable. Other tabs remain usable.');st.caption(str(e))
    st.markdown('[NBA Stats](https://www.nba.com/stats) · [PBP Stats](https://www.pbpstats.com/) · [Dunks & Threes](https://dunksandthrees.com/)');st.stop()
try:
    schedule=get('/teams/atl/schedule',{'season':season,'seasontype':2})
    events=schedule.get('events',[])
except Exception as e:
    st.warning('ESPN schedule unavailable. Retry later or use the source links.');st.caption(str(e));st.markdown('[ESPN Hawks schedule](https://www.espn.com/nba/team/schedule/_/name/atl) · [NBA Stats](https://www.nba.com/stats)');st.stop()
finished=sorted([e for e in events if e.get('competitions') and e['competitions'][0].get('status',{}).get('type',{}).get('completed') and e.get('season',{}).get('type',2)==2],key=lambda e:e['date'])
upcoming=[e for e in events if e.get('competitions') and not e['competitions'][0].get('status',{}).get('type',{}).get('completed')]
if page=='Scouting':
    st.subheader('Upcoming opponents');st.dataframe(pd.DataFrame([{'Date':e['date'][:10],'Matchup':e.get('name','')} for e in upcoming[:10]]),hide_index=True);st.markdown('[Opponent team ratings and league comparisons](https://www.nba.com/stats/teams/advanced)');st.caption('Opponent efficiency comparison requires a separate verified league-wide feed.');st.stop()
if not finished:st.info('No completed regular-season games returned for this season.');st.stop()
n=st.selectbox('Game sample',[5,10,20,len(finished)] if len(finished) not in [5,10,20] else [5,10,20],index=1,format_func=lambda x:f'Last {x} games' if x!=len(finished) else f'Full available season ({x})'); selected=finished[-n:]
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
        try:players.extend(player_rows(s))
        except (KeyError,ValueError,TypeError):pass
d=pd.DataFrame(rows)
if d.empty:st.warning('No usable game results returned.');st.stop()
st.caption(f'ESPN • {len(d)} usable game results • {sum(s is not None for s in details)} of {len(selected)} box scores retrieved • dates UTC')
if page=='Players':
    if not players:st.warning('Player box scores unavailable.');st.stop()
    p=pd.DataFrame(players); g=p.groupby('Player'); totals=g.sum(numeric_only=True,min_count=1); counts=g.size(); out=totals[['MIN','PTS','REB','AST','STL','BLK','TO']].div(counts,axis=0);out['GP']=counts;out['TS%']=100*totals.PTS/(2*(totals.FGA+.44*totals.FTA)).replace(0,float('nan'));out['eFG%']=100*(totals.FGM+.5*totals['3PM'])/totals.FGA.replace(0,float('nan'));out['AST/TO']=totals.AST/totals.TO.replace(0,float('nan'));st.dataframe(out.sort_values('PTS',ascending=False).round(2),use_container_width=True);st.caption('Per-game averages; TS% and eFG% are weighted by attempts. Missing values are not zero.');st.stop()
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
    st.subheader('Rolling 5-game scoring margin');st.line_chart(d.set_index('Date').Margin.rolling(5,min_periods=1).mean())
st.subheader('Game results');st.dataframe(d[['Date','Opponent','Venue','Result','PTS','OPP','Margin']].iloc[::-1],hide_index=True,use_container_width=True)
st.caption('No fabricated or substituted statistics. ESPN endpoints are unofficial and availability may vary.')
