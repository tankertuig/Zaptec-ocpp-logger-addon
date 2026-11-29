#!/usr/bin/env python3
import os, time, sqlite3, csv, logging
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG=logging.getLogger("zaptec_logger")

OPTIONS="/data/options.json"
# Home Assistant add-on options are supplied as environment variables by the supervisor.
HA_URL=os.getenv("HA_URL","http://homeassistant:8123").rstrip("/")
TOKEN=os.getenv("HA_TOKEN","")
ENERGY_ENTITY=os.getenv("ENERGY_ENTITY","")
TX_ENTITY=os.getenv("TX_ENTITY","")
POWER_ENTITY=os.getenv("POWER_ENTITY","")
POLL=int(os.getenv("POLL_SECONDS","30"))
TZ=ZoneInfo("Europe/Amsterdam")
DB="/data/zaptec_ocpp.sqlite3"
OUT="/share/zaptec_ocpp_reports"
os.makedirs(OUT,exist_ok=True)

if not TOKEN:
    LOG.error("HA_TOKEN ontbreekt. Stel een Long-Lived Access Token in bij de add-on configuratie.")
    raise SystemExit(2)
if not ENERGY_ENTITY or not TX_ENTITY:
    LOG.error("Configureer energy_entity en transaction_entity in de add-on opties.")
    raise SystemExit(2)

headers={"Authorization":f"Bearer {TOKEN}","Content-Type":"application/json"}

def get_state(entity):
    if not entity:
        return None, {}
    try:
        r=requests.get(f"{HA_URL}/api/states/{entity}",headers=headers,timeout=10)
        r.raise_for_status()
        j=r.json()
        s=j.get("state")
        attrs=j.get("attributes",{})
        return s,attrs
    except Exception as e:
        LOG.warning("API fout voor %s: %s",entity,e)
        return None,{}

def numeric(s):
    try:
        x=float(s)
        if x>=0 and x<1e15: return x
    except (TypeError,ValueError):
        pass
    return None

def now_utc():
    return datetime.now(timezone.utc)

def quarter_floor(dt):
    local=dt.astimezone(TZ)
    minute=(local.minute//15)*15
    return local.replace(minute=minute,second=0,microsecond=0)

def iso(dt):
    return dt.astimezone(timezone.utc).isoformat()

db=sqlite3.connect(DB,timeout=30)
db.execute("PRAGMA journal_mode=WAL")
db.execute("""CREATE TABLE IF NOT EXISTS samples(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 ts_utc TEXT NOT NULL, session_id TEXT, meter_kwh REAL NOT NULL, power_w REAL
)""")
db.execute("""CREATE TABLE IF NOT EXISTS quarter_segments(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 quarter_start_local TEXT NOT NULL,
 session_id TEXT,
 energy_kwh REAL NOT NULL,
 UNIQUE(quarter_start_local,session_id)
)""")
db.execute("""CREATE TABLE IF NOT EXISTS state(
 key TEXT PRIMARY KEY, value TEXT
)""")
db.commit()

def state_get(key):
    row=db.execute("SELECT value FROM state WHERE key=?",(key,)).fetchone()
    return row[0] if row else None

def state_set(key,val):
    db.execute("INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,str(val)))
    db.commit()

def add_segment(qstart,tx,energy):
    if energy<=0: return
    qkey=qstart.strftime("%Y-%m-%d %H:%M")
    tx=str(tx) if tx not in (None,"","unknown","unavailable","None") else "ONBEKEND"
    db.execute("""INSERT INTO quarter_segments(quarter_start_local,session_id,energy_kwh)
                  VALUES(?,?,?) ON CONFLICT(quarter_start_local,session_id)
                  DO UPDATE SET energy_kwh=energy_kwh+excluded.energy_kwh""",
               (qkey,tx,energy))
    db.commit()

def distribute(t0,t1,delta,tx):
    if delta<=0 or t1<=t0: return
    duration=(t1-t0).total_seconds()
    cursor=t0
    while cursor<t1:
        q=quarter_floor(cursor)
        qnext=q+timedelta(minutes=15)
        end=min(t1,qnext)
        portion=(end-cursor).total_seconds()/duration
        add_segment(q,tx,delta*portion)
        cursor=end

def export_month(year,month):
    start=datetime(year,month,1,tzinfo=TZ)
    if month==12: end=datetime(year+1,1,1,tzinfo=TZ)
    else: end=datetime(year,month+1,1,tzinfo=TZ)
    prefix=start.strftime("%Y-%m")
    rows=db.execute("""SELECT quarter_start_local,session_id,energy_kwh
                       FROM quarter_segments
                       WHERE quarter_start_local>=? AND quarter_start_local<?
                       ORDER BY quarter_start_local,session_id""",
                    (start.strftime("%Y-%m-%d %H:%M"),end.strftime("%Y-%m-%d %H:%M"))).fetchall()
    path=os.path.join(OUT,f"zaptec_kwartier_{prefix}.csv")
    with open(path,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f,delimiter=";")
        w.writerow(["Datum","Kwartier vanaf","Session ID","Verbruik kWh"])
        for q,tx,e in rows:
            d,t=q.split(" ")
            w.writerow([d,t,tx,f"{e:.6f}".replace(".",",")])
    sessions=db.execute("""SELECT session_id,MIN(quarter_start_local),MAX(quarter_start_local),SUM(energy_kwh)
                           FROM quarter_segments
                           WHERE quarter_start_local>=? AND quarter_start_local<?
                           GROUP BY session_id ORDER BY MIN(quarter_start_local)""",
                        (start.strftime("%Y-%m-%d %H:%M"),end.strftime("%Y-%m-%d %H:%M"))).fetchall()
    path2=os.path.join(OUT,f"zaptec_sessies_{prefix}.csv")
    with open(path2,"w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f,delimiter=";")
        w.writerow(["Session ID","Eerste kwartier","Laatste kwartier","Totaal kWh"])
        for tx,first,last,e in sessions:
            w.writerow([tx,first,last,f"{e:.6f}".replace(".",",")])
    total=sum(x[2] for x in rows)
    LOG.info("Rapporten bijgewerkt %s: %.3f kWh; %d kwartierregels; %d sessies",prefix,total,len(rows),len(sessions))

def report_previous_month():
    today=datetime.now(TZ)
    first=today.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    prev=first-timedelta(days=1)
    export_month(prev.year,prev.month)

def main_loop():
    LOG.info("Zaptec OCPP Logger actief. Energie=%s Transactie=%s polling=%ss",
             ENERGY_ENTITY,TX_ENTITY,POLL)
    last_ts_s=state_get("last_ts")
    last_meter_s=state_get("last_meter")
    last_tx=state_get("last_tx")
    last_ts=datetime.fromisoformat(last_ts_s) if last_ts_s else None
    last_meter=float(last_meter_s) if last_meter_s else None
    last_report_month=state_get("last_report_month")

    while True:
        t=now_utc()
        energy_state,_=get_state(ENERGY_ENTITY)
        tx_state,_=get_state(TX_ENTITY)
        power_state,_=get_state(POWER_ENTITY)
        meter=numeric(energy_state)
        power=numeric(power_state)
        tx=tx_state if tx_state not in (None,"unknown","unavailable","None","0") else None

        if meter is None:
            LOG.warning("Meterwaarde ongeldig: %s",energy_state)
        else:
            db.execute("INSERT INTO samples(ts_utc,session_id,meter_kwh,power_w) VALUES(?,?,?,?)",
                       (iso(t),str(tx) if tx else None,meter,power))
            db.commit()
            if last_ts is not None and last_meter is not None:
                delta=meter-last_meter
                elapsed=(t-last_ts).total_seconds()
                # Ignore meter reset/negative deltas and large gaps; retain new baseline.
                if delta>=0 and 0<elapsed<=900:
                    # For small idle deltas, still record; assign session id from current,
                    # falling back to previous transaction if current is absent.
                    assign_tx=tx or last_tx
                    distribute(last_ts,t,delta,assign_tx)
                elif delta<0:
                    LOG.warning("Meterstand teruggelopen (%.4f -> %.4f); baseline reset.",last_meter,meter)
                elif elapsed>900:
                    LOG.warning("Meetgat %.0f sec; delta niet verdeeld (meter %.3f kWh)",elapsed,delta)
            last_ts=t
            last_meter=meter
            last_tx=tx or last_tx
            state_set("last_ts",iso(last_ts))
            state_set("last_meter",last_meter)
            state_set("last_tx",last_tx or "")

        # Refresh current and previous month reports during runtime.
        local_now=datetime.now(TZ)
        current_key=local_now.strftime("%Y-%m")
        export_month(local_now.year,local_now.month)
        if local_now.day==1 and local_now.hour>=0:
            prev=(local_now.replace(day=1)-timedelta(days=1))
            prevkey=prev.strftime("%Y-%m")
            if last_report_month!=prevkey:
                export_month(prev.year,prev.month)
                state_set("last_report_month",prevkey)
                last_report_month=prevkey
        time.sleep(max(10,POLL))

try:
    main_loop()
except KeyboardInterrupt:
    LOG.info("Logger gestopt")
finally:
    db.close()
