import streamlit as st
import pandas as pd
import plotly.express as px
from nba_api.stats.endpoints import leaguedashteamstats, leaguedashplayerstats, leaguedashlineups, teamgamelog, teamplayeronoffsummary
st.set_page_config(page_title='Hawks Analytics Lab',page_icon='🏀',layout='wide')
ATL=1610612737
st.title('🏀 Hawks Analytics Lab')
st.caption('Atlanta basketball intelligence • NBA Stats data • No fabricated statistics')
season=st.sidebar.text_input('Season','2026-27')
last=st.sidebar.selectbox('Sample',[0,5,10,20],format_func=lambda x:'Full season' if not x else f'Last {x} games')
@st.cache_data(ttl=3600,show_spinner=False)
def fetch(kind,season,last=0):
    kw=dict(season=season,season_type_all_star='Regular Season',timeout=35)
    if kind=='teams': return leaguedashteamstats.LeagueDashTeamStats(measure_type_detailed_defense='Advanced',last_n_games=last,**kw).get_data_frames()[0]
    if kind=='players': return leaguedashplayerstats.LeagueDashPlayerStats(measure_type_detailed_defense='Advanced',last_n_games=last,**kw).get_data_frames()[0]
    if kind=='lineups': return leaguedashlineups.LeagueDashLineups(team_id_nullable=ATL,measure_type_detailed_defense='Advanced',last_n_games=last,**kw).get_data_frames()[0]
    if kind=='games': return teamgamelog.TeamGameLog(team_id=ATL,**kw).get_data_frames()[0]
    if kind=='onoff': return teamplayeronoffsummary.TeamPlayerOnOffSummary(team_id=ATL,measure_type_detailed_defense='Advanced',**kw).get_data_frames()
if st.sidebar.button('Refresh data'): st.cache_data.clear()
page=st.sidebar.radio('Explore',['Team dashboard','Player laboratory','Lineup laboratory','On/off splits','Game analysis','Opponent scouting'])
def load(kind,n=last):
    try:
        with st.spinner('Requesting NBA statistics…'): return fetch(kind,season,n)
    except Exception as e:
        st.error('NBA Stats could not be reached. Try again later or run locally on another network. No sample data substituted.')
        st.caption(str(e)); st.stop()
def table(df,cols): st.dataframe(df[[c for c in cols if c in df]],hide_index=True,use_container_width=True)
if page in ['Team dashboard','Opponent scouting']:
    d=load('teams'); a=d[d.TEAM_ID==ATL]
    if a.empty: st.warning('No Atlanta data for this selection.'); st.stop()
    a=a.iloc[0]
    metrics={'OFF_RATING':'Offensive rating','DEF_RATING':'Defensive rating','NET_RATING':'Net rating','PACE':'Pace','TS_PCT':'True shooting','EFG_PCT':'Effective FG%','OREB_PCT':'Offensive rebound %','DREB_PCT':'Defensive rebound %','TM_TOV_PCT':'Turnover %'}
    if page=='Team dashboard':
        for row in [list(metrics)[:4],list(metrics)[4:]]:
            for c,k in zip(st.columns(len(row)),row):
                if k in d:
                    rank=int(d[k].rank(ascending=k in ['DEF_RATING','TM_TOV_PCT'],method='min')[a.name]); c.metric(metrics[k],f'{a[k]:.2f}',f'NBA rank {rank}' if k!='PACE' else 'Tempo',delta_color='off')
        st.subheader('League comparison'); k=st.selectbox('Metric',list(metrics),format_func=metrics.get); p=d.sort_values(k,ascending=k in ['DEF_RATING','TM_TOV_PCT']); p=p.assign(Atlanta=p.TEAM_ID==ATL); st.plotly_chart(px.bar(p,x=k,y='TEAM_NAME',color='Atlanta',orientation='h',height=780).update_yaxes(autorange='reversed'),use_container_width=True)
    else:
        name=st.selectbox('Opponent',sorted(d[d.TEAM_ID!=ATL].TEAM_NAME)); b=d[d.TEAM_NAME==name].iloc[0]; st.dataframe(pd.DataFrame([{'Metric':v,'Atlanta':a[k],'Opponent':b[k]} for k,v in metrics.items() if k in d]),hide_index=True); st.caption('Select the upcoming opponent manually. These are descriptive comparisons, not predictions.')
elif page=='Player laboratory':
    d=load('players'); a=d[d.TEAM_ID==ATL].copy(); minimum=st.slider('Minimum minutes per game',0,35,10); a=a[a.MIN>=minimum]; cols=['PLAYER_NAME','GP','MIN','OFF_RATING','DEF_RATING','NET_RATING','TS_PCT','USG_PCT','AST_PCT','REB_PCT','PIE']; table(a,cols); st.caption('Player ratings reflect team performance during minutes played; they are not isolated causal impact estimates.')
    if not a.empty: st.plotly_chart(px.scatter(a,x='USG_PCT',y='TS_PCT',text='PLAYER_NAME',size='MIN',hover_data=['NET_RATING']),use_container_width=True)
elif page=='Lineup laboratory':
    d=load('lineups'); minimum=st.slider('Minimum total minutes',0,200,20); d=d[d.MIN>=minimum]; table(d.sort_values('NET_RATING',ascending=False),['GROUP_NAME','GP','MIN','OFF_RATING','DEF_RATING','NET_RATING','TS_PCT','EFG_PCT']); st.caption('Small samples and opponent quality can distort lineup ratings.')
elif page=='On/off splits':
    st.caption('Full season only. On/off differences are descriptive, not adjusted for teammates or opponents.'); frames=load('onoff',0)
    for i,d in enumerate(frames): st.subheader(['Team baseline','On court','Off court'][i] if i<3 else f'Split {i+1}'); st.dataframe(d,hide_index=True,use_container_width=True)
else:
    d=load('games',0); d['Date']=pd.to_datetime(d.GAME_DATE); d=d.sort_values('Date'); d['eFG%']=(d.FGM+0.5*d.FG3M)/d.FGA; d['TS%']=d.PTS/(2*(d.FGA+0.44*d.FTA)); d['Rolling margin']=d.PLUS_MINUS.rolling(5,min_periods=1).mean(); st.plotly_chart(px.line(d,x='Date',y='Rolling margin',title='Five-game rolling scoring margin (not net rating)'),use_container_width=True); table(d.sort_values('Date',ascending=False),['GAME_DATE','MATCHUP','WL','PTS','PLUS_MINUS','eFG%','TS%','TOV','OREB','FTA']); st.caption('Game log provides Atlanta box-score factors; opponent possession-level factors are not included in this version.')
st.sidebar.caption('Data source: stats.nba.com via nba_api. Endpoint access may vary by network. Cached for one hour.')
