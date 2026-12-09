import hashlib
import json
from collections import Counter
import numpy as np
import pandas as pd
from .fontes import DATA, LEAGUES, SEASONS, read_events

COLUMNS={"gols":("FTHG","FTAG"),"escanteios":("HC","AC"),"amarelos":("HY","AY"),
         "vermelhos":("HR","AR"),"chutes":("HS","AS"),"no_alvo":("HST","AST"),"faltas":("HF","AF")}
SB_STATS=(*COLUMNS,"cartoes","pontos_disciplina","sofridas","impedimentos","defesas","penaltis")
PERIODS=("FT","1T","2T")


def verify_cache():
    manifest={}
    for p in sorted(DATA.rglob("*.meta.json")):
        m=json.loads(p.read_text(encoding="utf-8"))
        target=p.with_name(p.name.removesuffix(".meta.json"))
        if hashlib.sha256(target.read_bytes()).hexdigest()!=m["sha256"]:
            raise ValueError(f"Arquivo corrompido: {target.name}")
        manifest[str(target.relative_to(DATA))]=m
    return manifest


def football_games():
    frames=[]
    for season in SEASONS:
        for league in LEAGUES:
            p=DATA/f"fd/{season}/{league}.csv"
            df=pd.read_csv(p,encoding="utf-8-sig")
            df=df[df.HomeTeam.notna()].copy()
            df["date"]=pd.to_datetime(df.Date,dayfirst=True,format="mixed").dt.normalize()
            df["home"],df["away"]=df.HomeTeam,df.AwayTeam
            df["league"],df["season"],df["source"]=league,season,"Football-Data"
            df["ref"]=df.get("Referee",pd.Series("",index=df.index)).fillna("")
            df["event"]=league+"|"+df.date.dt.strftime("%Y-%m-%d")+"|"+df.home+"|"+df.away
            if not df.Div.eq(league).all() or df.event.duplicated().any():
                raise ValueError("Eventos inconsistentes: "+str(p))
            for stat,(h,a) in COLUMNS.items():
                for col,side in [(h,"H"),(a,"A")]:
                    if col in df:
                        df[f"{stat}_FT_{side}"]=df[col]
            for side,ft,ht in [("H","FTHG","HTHG"),("A","FTAG","HTAG")]:
                df[f"gols_1T_{side}"]=df[ht]
                df[f"gols_2T_{side}"]=df[ft]-df[ht]
                df[f"cartoes_FT_{side}"]=df[f"amarelos_FT_{side}"]+df[f"vermelhos_FT_{side}"]
            frames.append(df)
    return pd.concat(frames,ignore_index=True)


def seconds(value):
    m,s=map(float,value.split(":"))
    return m*60+s


def tournament():
    matches,players=[],[]
    for season in ("2020","2024"):
        for m in read_events(DATA/f"sb/{season}.json.gz"):
            mid=m["match_id"]
            ev=read_events(DATA/f"sb/events/{mid}.json.gz")
            lineups=read_events(DATA/f"sb/lineups/{mid}.json.gz")
            if len({e["id"] for e in ev})!=len(ev) or not all(any(e["type"]["name"]=="Half End" and e["period"]==k for e in ev) for k in (1,2)):
                raise ValueError(f"Eventos incompletos: {mid}")
            home=m["home_team"]["home_team_id"]
            sides={home:"H",m["away_team"]["away_team_id"]:"A"}
            row=dict(event=f"SB|{mid}",date=pd.Timestamp(m["match_date"]),league="EURO",season=season,source="StatsBomb",
                     home=m["home_team"]["home_team_name"],away=m["away_team"]["away_team_name"],ref=m.get("referee",{}).get("name",""))
            counts=Counter()
            by_player=Counter()
            for e in ev:
                t=e["type"]["name"]
                period=e["period"]
                if period not in (1,2):
                    continue
                side=sides[e["team"]["id"]]
                pid=e.get("player",{}).get("id")
                flags=[]
                if t=="Shot":
                    shot=e["shot"]
                    result=shot["outcome"]["name"]
                    flags.append("chutes")
                    if result in ("Goal","Saved","Saved to Post"):
                        flags.append("no_alvo")
                    if result=="Goal":
                        flags.append("gols")
                    if shot["type"]["name"]=="Penalty":
                        flags.append("penaltis")
                    if shot["type"]["name"]=="Corner":
                        flags.append("escanteios")
                if t=="Own Goal For":
                    counts[("gols",period,side)]+=1
                if t=="Pass":
                    pas=e["pass"]
                    if pas.get("type",{}).get("name")=="Corner":
                        flags.append("escanteios")
                    if pas.get("outcome",{}).get("name")=="Pass Offside":
                        flags.append("impedimentos")
                if t=="Offside":
                    flags.append("impedimentos")
                if t=="Foul Committed":
                    flags.append("faltas")
                if t=="Foul Won":
                    flags.append("sofridas")
                if t=="Goal Keeper" and e["goalkeeper"]["type"]["name"] in ("Shot Saved","Shot Saved to Post","Penalty Saved"):
                    flags.append("defesas")
                for stat in flags:
                    counts[stat,period,side]+=1
                    actor=e["pass"].get("recipient",{}).get("id") if stat=="impedimentos" and t=="Pass" else pid
                    by_player[actor,stat]+=1
            for team in lineups:
                for pl in team["lineup"]:
                    pid=pl["player_id"]
                    positions=[p for p in pl["positions"] if p["from_period"]<=2]
                    for c in pl["cards"]:
                        if c["period"] not in (1,2):
                            continue
                        # Convenção de pesquisa: somente atletas em campo no cartão.
                        clock=seconds(c["time"])
                        if not any(seconds(p["from"])<=clock and (p["to"] is None or clock<=seconds(p["to"])) for p in positions):
                            continue
                        ct=c["card_type"]
                        if ct not in ("Yellow Card","Second Yellow","Red Card"):
                            raise ValueError("Cartão desconhecido: "+ct)
                        for stat,weight in [("amarelos",int(ct=="Yellow Card")),("vermelhos",int(ct!="Yellow Card")),
                                            ("cartoes",1),("pontos_disciplina",10 if ct=="Yellow Card" else 25)]:
                            counts[stat,c["period"],sides[team["team_id"]]]+=weight
                            by_player[pid,stat]+=weight
                    if positions:
                        players.append(dict(event=row["event"],date=row["date"],season=season,team=team["team_name"],player=pid,
                                            name=pl["player_name"],position=positions[0]["position"],starter=positions[0]["start_reason"]=="Starting XI",
                                            **{s:by_player[pid,s] for s in SB_STATS if s!="escanteios"}))
            for stat in SB_STATS:
                for side in ("H","A"):
                    a,b=counts[stat,1,side],counts[stat,2,side]
                    for period,v in zip(PERIODS,(a+b,a,b)):
                        row[f"{stat}_{period}_{side}"]=v
            if not any(e["period"]>2 for e in ev) and (row["gols_FT_H"],row["gols_FT_A"])!=(m["home_score"],m["away_score"]):
                raise ValueError(f"Placar regulamentar divergente {mid}")
            matches.append(row)
    return pd.DataFrame(matches),pd.DataFrame(players)
