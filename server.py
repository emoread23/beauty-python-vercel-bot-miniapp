import json
import os
import urllib.error
import urllib.parse
import urllib.request
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from flask import Flask, jsonify, request

app = Flask(__name__)

ADMIN_PIN = os.getenv("ADMIN_PIN", "2468")
MINI_APP_URL = os.getenv("MINI_APP_URL", "").rstrip("/")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
KV_REST_API_URL = os.getenv("KV_REST_API_URL", "").rstrip("/")
KV_REST_API_TOKEN = os.getenv("KV_REST_API_TOKEN", "")
STORAGE_KEY = "beauty-python-miniapp-state"
LOCAL_DB = Path(".data/db.json")

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAY_LABELS = {
    "mon": "Пн",
    "tue": "Вт",
    "wed": "Ср",
    "thu": "Чт",
    "fri": "Пт",
    "sat": "Сб",
    "sun": "Вс",
}

DEFAULT_STATE = {
    "services": [
        {
            "id": "haircut",
            "title": "Женская стрижка",
            "duration": 60,
            "price": 2800,
            "description": "Консультация, стрижка, укладка по форме",
        },
        {
            "id": "color",
            "title": "Окрашивание",
            "duration": 120,
            "price": 5200,
            "description": "Подбор оттенка, окрашивание и уход",
        },
        {
            "id": "manicure",
            "title": "Маникюр с покрытием",
            "duration": 90,
            "price": 2400,
            "description": "Комбинированный маникюр, покрытие, дизайн 1 ногтя",
        },
        {
            "id": "brows",
            "title": "Брови: форма + окрашивание",
            "duration": 45,
            "price": 1500,
            "description": "Коррекция формы, окрашивание и уход",
        },
    ],
    "masters": [
        {
            "id": "maria",
            "name": "Мария",
            "role": "Стилист-колорист",
            "avatar": "М",
            "color": "#E85D75",
            "serviceIds": ["haircut", "color"],
            "workingDays": ["mon", "tue", "wed", "fri", "sat"],
        },
        {
            "id": "alina",
            "name": "Алина",
            "role": "Nail-мастер",
            "avatar": "А",
            "color": "#009688",
            "serviceIds": ["manicure"],
            "workingDays": ["mon", "wed", "thu", "fri", "sat"],
        },
        {
            "id": "dina",
            "name": "Дина",
            "role": "Бровист",
            "avatar": "Д",
            "color": "#5C6BC0",
            "serviceIds": ["brows", "haircut"],
            "workingDays": ["tue", "wed", "thu", "fri", "sun"],
        },
    ],
    "schedule": {
        "mon": {"enabled": True, "start": "10:00", "end": "20:00", "slotStep": 30},
        "tue": {"enabled": True, "start": "10:00", "end": "20:00", "slotStep": 30},
        "wed": {"enabled": True, "start": "10:00", "end": "20:00", "slotStep": 30},
        "thu": {"enabled": True, "start": "10:00", "end": "20:00", "slotStep": 30},
        "fri": {"enabled": True, "start": "10:00", "end": "21:00", "slotStep": 30},
        "sat": {"enabled": True, "start": "11:00", "end": "19:00", "slotStep": 30},
        "sun": {"enabled": False, "start": "11:00", "end": "18:00", "slotStep": 30},
    },
    "blockedDates": [{"date": "2026-07-12", "reason": "Санитарный день"}],
    "appointments": [
        {
            "id": "demo-1",
            "serviceId": "haircut",
            "masterId": "maria",
            "date": "2026-07-08",
            "time": "12:00",
            "name": "Анна",
            "phone": "+7 900 111-22-33",
            "status": "confirmed",
            "createdAt": "2026-07-05T09:00:00.000Z",
        }
    ],
}

MEMORY_STATE = deepcopy(DEFAULT_STATE)


def json_response(data, status=200):
    response = jsonify(data)
    response.status_code = status
    response.headers["Cache-Control"] = "no-store"
    return response


def kv_request(method, path, payload=None):
    if not KV_REST_API_URL or not KV_REST_API_TOKEN:
        return None

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{KV_REST_API_URL}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {KV_REST_API_TOKEN}",
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def load_state():
    kv_data = kv_request("GET", f"/get/{STORAGE_KEY}")
    if kv_data and kv_data.get("result"):
        try:
            return json.loads(kv_data["result"])
        except json.JSONDecodeError:
            return kv_data["result"]

    if os.getenv("VERCEL") != "1" and LOCAL_DB.exists():
        return json.loads(LOCAL_DB.read_text(encoding="utf-8"))

    return deepcopy(MEMORY_STATE)


def save_state(state):
    global MEMORY_STATE
    MEMORY_STATE = deepcopy(state)

    if KV_REST_API_URL and KV_REST_API_TOKEN:
        encoded = urllib.parse.quote(json.dumps(state, ensure_ascii=False), safe="")
        kv_request("POST", f"/set/{STORAGE_KEY}/{encoded}")
        return state

    if os.getenv("VERCEL") != "1":
        LOCAL_DB.parent.mkdir(parents=True, exist_ok=True)
        LOCAL_DB.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    return state


def require_admin():
    return request.headers.get("x-admin-pin") == ADMIN_PIN or request.args.get("pin") == ADMIN_PIN


def minutes_from_time(value):
    hours, minutes = [int(part) for part in value.split(":")]
    return hours * 60 + minutes


def time_from_minutes(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def weekday_from_date(value):
    return WEEKDAYS[datetime.fromisoformat(value).weekday()]


def get_service(state, service_id):
    return next((item for item in state["services"] if item["id"] == service_id), None)


def get_master(state, master_id):
    return next((item for item in state["masters"] if item["id"] == master_id), None)


def appointment_overlaps(start, duration, appointment, booked_duration):
    booking_start = minutes_from_time(appointment["time"])
    booking_end = booking_start + booked_duration
    end = start + duration
    return start < booking_end and end > booking_start


def get_available_slots(state, day_value, service_id, master_id):
    service = get_service(state, service_id)
    master = get_master(state, master_id)
    if not service or not master or service_id not in master["serviceIds"]:
        return []
    if any(item["date"] == day_value for item in state["blockedDates"]):
        return []

    weekday = weekday_from_date(day_value)
    day_schedule = state["schedule"][weekday]
    if not day_schedule["enabled"] or weekday not in master["workingDays"]:
        return []

    start = minutes_from_time(day_schedule["start"])
    end = minutes_from_time(day_schedule["end"])
    step = int(day_schedule["slotStep"])
    slots = []

    cursor = start
    while cursor + int(service["duration"]) <= end:
        conflict = False
        for appointment in state["appointments"]:
            if appointment["masterId"] != master_id or appointment["date"] != day_value:
                continue
            if appointment.get("status") == "canceled":
                continue
            booked_service = get_service(state, appointment["serviceId"])
            booked_duration = int(booked_service["duration"]) if booked_service else 60
            if appointment_overlaps(cursor, int(service["duration"]), appointment, booked_duration):
                conflict = True
                break
        if not conflict:
            slots.append(time_from_minutes(cursor))
        cursor += step

    return slots


def telegram_api(method, payload):
    if not TELEGRAM_BOT_TOKEN:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN is empty"}

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


@app.get("/")
def mini_app():
    return CLIENT_HTML


@app.get("/admin")
def admin_page():
    return ADMIN_HTML


@app.get("/api/demo")
def api_demo():
    return json_response(load_state())


@app.get("/api/availability")
def api_availability():
    state = load_state()
    day_value = request.args.get("date", "")
    service_id = request.args.get("serviceId", "")
    master_id = request.args.get("masterId", "")
    if not day_value or not service_id or not master_id:
        return json_response({"error": "date, serviceId and masterId are required"}, 400)
    return json_response({"slots": get_available_slots(state, day_value, service_id, master_id)})


@app.route("/api/appointments", methods=["GET", "POST", "PATCH"])
def api_appointments():
    state = load_state()

    if request.method == "GET":
        return json_response({"appointments": state["appointments"]})

    if request.method == "PATCH":
        if not require_admin():
            return json_response({"error": "Invalid admin pin"}, 401)
        body = request.get_json(force=True, silent=True) or {}
        allowed = {"new", "confirmed", "done", "canceled"}
        if body.get("status") not in allowed:
            return json_response({"error": "Valid status is required"}, 400)
        for appointment in state["appointments"]:
            if appointment["id"] == body.get("id"):
                appointment["status"] = body["status"]
        return json_response(save_state(state))

    body = request.get_json(force=True, silent=True) or {}
    required = ["serviceId", "masterId", "date", "time", "name", "phone"]
    missing = [field for field in required if not body.get(field)]
    if missing:
        return json_response({"error": f"Missing fields: {', '.join(missing)}"}, 400)

    slots = get_available_slots(state, body["date"], body["serviceId"], body["masterId"])
    if body["time"] not in slots:
        return json_response({"error": "This slot is not available anymore"}, 409)

    appointment = {
        "id": str(uuid4()),
        "serviceId": body["serviceId"],
        "masterId": body["masterId"],
        "date": body["date"],
        "time": body["time"],
        "name": body["name"].strip(),
        "phone": body["phone"].strip(),
        "telegramUserId": body.get("telegramUserId"),
        "status": "new",
        "createdAt": datetime.utcnow().isoformat(timespec="milliseconds") + "Z",
    }
    state["appointments"].insert(0, appointment)
    save_state(state)
    return json_response({"appointment": appointment}, 201)


@app.post("/api/admin/state")
def api_admin_state():
    if not require_admin():
        return json_response({"error": "Invalid admin pin"}, 401)

    state = load_state()
    body = request.get_json(force=True, silent=True) or {}
    for key in ["services", "masters", "schedule", "blockedDates"]:
        if key in body:
            state[key] = body[key]
    return json_response(save_state(state))


@app.post("/api/telegram/webhook")
def telegram_webhook():
    update = request.get_json(force=True, silent=True) or {}
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text", "")
    first_name = (message.get("from") or {}).get("first_name", "")

    if chat_id and text.startswith("/start"):
        url = MINI_APP_URL or request.url_root.rstrip("/")
        greeting = f"{first_name}, здравствуйте!" if first_name else "Здравствуйте!"
        telegram_api(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": f"{greeting} Нажмите кнопку ниже, чтобы открыть онлайн-запись.",
                "reply_markup": {
                    "inline_keyboard": [
                        [{"text": "Открыть онлайн-запись", "web_app": {"url": url}}]
                    ]
                },
            },
        )

    return json_response({"ok": True})


@app.route("/api/telegram/set-webhook", methods=["GET", "POST"])
def telegram_set_webhook():
    if not require_admin():
        return json_response({"error": "Invalid admin pin"}, 401)
    if not TELEGRAM_BOT_TOKEN:
        return json_response({"error": "TELEGRAM_BOT_TOKEN is required"}, 400)

    url = MINI_APP_URL or request.url_root.rstrip("/")
    webhook_url = f"{url}/api/telegram/webhook"
    result = telegram_api("setWebhook", {"url": webhook_url})
    return json_response({"webhookUrl": webhook_url, "telegram": result})


CLIENT_HTML = r"""
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>BeautyBook</title>
  <style>
    :root{--bg:#f6f7f5;--surface:#fff;--soft:#f1f4f0;--ink:#17191c;--muted:#667085;--line:#d8ded7;--coral:#e85d75;--teal:#009688;--shadow:0 18px 60px rgba(25,32,38,.12)}
    *{box-sizing:border-box} body{margin:0;background:linear-gradient(135deg,rgba(232,93,117,.12),transparent 32%),linear-gradient(315deg,rgba(0,150,136,.12),transparent 36%),var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
    button,input{font:inherit} button{cursor:pointer}.shell{min-height:100vh;padding:24px}.phone{width:min(100%,440px);min-height:calc(100vh - 48px);margin:0 auto;padding:18px;border:1px solid rgba(23,25,28,.08);border-radius:8px;background:rgba(255,255,255,.94);box-shadow:var(--shadow)}
    .top,.title,.master,.summary{display:flex;align-items:center;gap:14px}.top{justify-content:space-between}.brand,.icon,.successIcon{display:grid;place-items:center;color:#fff;background:var(--ink);border-radius:8px}.brand{width:46px;height:46px}.icon{width:38px;height:38px;background:var(--teal)}
    .eyebrow{margin:0;color:var(--coral);font-size:12px;font-weight:850;text-transform:uppercase}.top h1{margin:2px 0 0;font-size:24px;line-height:1.1}.panel{margin-top:18px;padding:20px;border:1px solid var(--line);border-radius:8px;background:var(--surface)}.hero{min-height:190px;margin-bottom:18px;padding:18px;border-radius:8px;background:linear-gradient(135deg,rgba(23,25,28,.05),rgba(0,150,136,.18)),repeating-linear-gradient(45deg,#fff,#fff 12px,#f4e8ea 12px,#f4e8ea 24px)}
    h2{margin:0;font-size:22px;line-height:1.18}p{color:var(--muted);line-height:1.5}.primary,.secondary,.ghost{display:inline-flex;min-height:44px;align-items:center;justify-content:center;gap:8px;border-radius:8px;border:1px solid transparent;font-weight:850}.primary{width:100%;margin-top:16px;padding:0 16px;color:#fff;background:var(--ink)}.secondary{padding:0 14px;color:var(--ink);background:var(--soft);border-color:var(--line)}.ghost{margin-top:16px;padding:0 10px;background:transparent;color:var(--ink)}
    .grid{display:grid;gap:12px}.card,.master,.summary{width:100%;padding:15px;border:1px solid var(--line);border-radius:8px;background:#fff;text-align:left}.card{display:grid;gap:7px}.card strong{font-size:17px}.meta{color:var(--teal);font-size:14px;font-weight:850}.selected{border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)}.avatar{display:grid;width:44px;height:44px;place-items:center;border-radius:8px;color:#fff;font-weight:900}.master small{display:block;margin-top:4px;color:var(--muted)}
    .dates{display:flex;gap:8px;overflow:auto;padding-bottom:4px;margin-bottom:14px}.pill,.slot{min-height:40px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--ink);font-weight:850}.pill{min-width:104px;padding:0 10px}.slots{display:grid;grid-template-columns:repeat(3,1fr);gap:9px}.field{display:grid;gap:7px;margin-bottom:12px}.field span{color:var(--muted);font-size:13px;font-weight:850}.field input{width:100%;min-height:44px;border:1px solid var(--line);border-radius:8px;padding:0 12px}.notice{margin-top:14px;padding:12px;border:1px solid #ffd5d2;border-radius:8px;color:#9b1c12;background:#fff1f0;font-weight:800}.success{text-align:center}.successIcon{width:72px;height:72px;margin:0 auto 16px;border-radius:50%;background:var(--teal);font-size:34px}.summary{display:grid;background:var(--soft);margin-bottom:14px}@media(max-width:520px){.shell{padding:0}.phone{min-height:100vh;border-radius:0;border-left:0;border-right:0}.slots{grid-template-columns:repeat(2,1fr)}}
  </style>
</head>
<body>
  <main class="shell"><section class="phone">
    <header class="top"><div><p class="eyebrow">BeautyBook</p><h1>Онлайн-запись в салон</h1></div><div class="brand">✂</div></header>
    <div id="app"></div>
  </section></main>
  <script>
    const tg = window.Telegram && window.Telegram.WebApp; if (tg) { tg.ready(); tg.expand(); }
    let state, step='welcome', serviceId='', masterId='', pickedDate='', pickedTime='', clientName=(tg?.initDataUnsafe?.user?.first_name || ''), clientPhone='', error='';
    const $ = (id)=>document.getElementById(id); const api=(url,opts)=>fetch(url,opts).then(r=>r.ok?r.json():r.json().then(e=>Promise.reject(e)));
    const todayDates=()=>Array.from({length:14},(_,i)=>{const d=new Date();d.setDate(d.getDate()+i);return d.toISOString().slice(0,10)});
    const dateLabel=(v)=>new Intl.DateTimeFormat('ru-RU',{weekday:'short',day:'numeric',month:'short'}).format(new Date(v+'T12:00:00'));
    const service=()=>state.services.find(x=>x.id===serviceId); const master=()=>state.masters.find(x=>x.id===masterId);
    const esc=(v)=>String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
    function minutes(t){const [h,m]=t.split(':').map(Number);return h*60+m} function time(m){return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')}
    function weekday(d){return ['sun','mon','tue','wed','thu','fri','sat'][new Date(d+'T12:00:00').getDay()]}
    function slots(){ if(!pickedDate||!serviceId||!masterId) return []; const s=service(), m=master(); if(!s||!m||!m.serviceIds.includes(serviceId))return[]; if(state.blockedDates.some(x=>x.date===pickedDate))return[]; const w=weekday(pickedDate), day=state.schedule[w]; if(!day.enabled||!m.workingDays.includes(w))return[]; const out=[]; for(let c=minutes(day.start);c+s.duration<=minutes(day.end);c+=day.slotStep){let conflict=state.appointments.some(a=>{if(a.masterId!==masterId||a.date!==pickedDate||a.status==='canceled')return false; const bs=state.services.find(x=>x.id===a.serviceId)||{duration:60}; return c<minutes(a.time)+bs.duration && c+s.duration>minutes(a.time)}); if(!conflict)out.push(time(c));} return out; }
    function back(){ step = step==='service'?'welcome':step==='master'?'service':step==='datetime'?'master':'datetime'; render(); }
    async function submit(){ clientName=document.getElementById('clientNameInput')?.value ?? clientName; clientPhone=document.getElementById('clientPhoneInput')?.value ?? clientPhone; if(!clientName.trim()||!clientPhone.trim()){error='Заполните имя и телефон';render();return} try{ await api('/api/appointments',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({serviceId,masterId,date:pickedDate,time:pickedTime,name:clientName,phone:clientPhone,telegramUserId:tg?.initDataUnsafe?.user?.id})}); state=await api('/api/demo'); step='success'; error=''; render(); }catch(e){error=e.error||'Не удалось создать запись';render();}}
    function render(){ const root=$('app'); let html= error?`<div class="notice">${error}</div>`:''; if(step!=='welcome'&&step!=='success') html+=`<button class="ghost" onclick="back()">← Назад</button>`;
      if(step==='welcome') html+=`<section class="panel"><div class="hero"></div><p class="eyebrow">Демо Mini App</p><h2>Клиент выбирает услугу, мастера и время без переписки</h2><p>Рабочий пример записи прямо внутри Telegram.</p><button class="primary" onclick="step='service';render()">Записаться</button></section>`;
      if(step==='service') html+=`<section class="panel"><div class="title"><div class="icon">✂</div><div><h2>Выберите услугу</h2><p>Цены и длительность видны сразу</p></div></div><div class="grid">${state.services.map(s=>`<button class="card" onclick="serviceId='${s.id}';masterId='';pickedDate='';pickedTime='';step='master';render()"><strong>${s.title}</strong><span>${s.description}</span><span class="meta">${s.duration} мин · ${s.price.toLocaleString('ru-RU')} ₽</span></button>`).join('')}</div></section>`;
      if(step==='master') html+=`<section class="panel"><div class="title"><div class="icon">👤</div><div><h2>Выберите мастера</h2><p>${service()?.title||''}</p></div></div><div class="grid">${state.masters.filter(m=>m.serviceIds.includes(serviceId)).map(m=>`<button class="master" onclick="masterId='${m.id}';step='datetime';render()"><span class="avatar" style="background:${m.color}">${m.avatar}</span><span><strong>${m.name}</strong><small>${m.role}</small></span></button>`).join('')}</div></section>`;
      if(step==='datetime') html+=`<section class="panel"><div class="title"><div class="icon">◷</div><div><h2>Выберите дату и время</h2><p>${master()?.name||''}</p></div></div><div class="dates">${todayDates().map(d=>`<button class="pill ${pickedDate===d?'selected':''}" onclick="pickedDate='${d}';pickedTime='';render()">${dateLabel(d)}</button>`).join('')}</div><div class="slots">${pickedDate?(slots().length?slots().map(t=>`<button class="slot" onclick="pickedTime='${t}';step='contacts';render()">${t}</button>`).join(''):'<p>На эту дату свободных слотов нет.</p>'):'<p>Сначала выберите дату.</p>'}</div></section>`;
      if(step==='contacts') html+=`<section class="panel"><h2>Подтвердите запись</h2><div class="summary"><span>${service()?.title}</span><strong>${dateLabel(pickedDate)} · ${pickedTime}</strong><span>Мастер: ${master()?.name}</span></div><label class="field"><span>Имя</span><input id="clientNameInput" value="${esc(clientName)}" oninput="clientName=this.value" placeholder="Екатерина" autocomplete="name"></label><label class="field"><span>Телефон</span><input id="clientPhoneInput" value="${esc(clientPhone)}" oninput="clientPhone=this.value" placeholder="+7 900 000-00-00" autocomplete="tel"></label><button class="primary" onclick="submit()">Подтвердить запись</button></section>`;
      if(step==='success') html+=`<section class="panel success"><div class="successIcon">✓</div><h2>Запись создана</h2><p>${clientName}, вы записаны на ${service()?.title} к мастеру ${master()?.name}.</p><div class="summary"><strong>${dateLabel(pickedDate)} · ${pickedTime}</strong><span>Администратор видит заявку в панели.</span></div><button class="secondary" onclick="step='service';serviceId='';masterId='';pickedDate='';pickedTime='';render()">Новая запись</button></section>`;
      root.innerHTML=html;
    }
    api('/api/demo').then(data=>{state=data;render()}).catch(()=>{$('app').innerHTML='<div class="notice">Не удалось загрузить демо.</div>'});
  </script>
</body>
</html>
"""

ADMIN_HTML = r"""
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>BeautyBook Admin</title>
  <style>
    :root{--bg:#f6f7f5;--surface:#fff;--soft:#f1f4f0;--ink:#17191c;--muted:#667085;--line:#d8ded7;--coral:#e85d75;--teal:#009688;--shadow:0 18px 60px rgba(25,32,38,.12)}
    *{box-sizing:border-box}body{margin:0;background:linear-gradient(135deg,rgba(232,93,117,.12),transparent 32%),linear-gradient(315deg,rgba(0,150,136,.12),transparent 36%),var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif}button,input,select{font:inherit}button{cursor:pointer}.shell{min-height:100vh;padding:24px}.layout{display:grid;grid-template-columns:300px minmax(0,1fr);gap:20px;width:min(1180px,100%);margin:0 auto}.side,.content,.login{border:1px solid var(--line);border-radius:8px;background:rgba(255,255,255,.94);box-shadow:var(--shadow)}.side{align-self:start;padding:18px}.content{min-height:calc(100vh - 48px);padding:20px}.login{width:min(420px,calc(100% - 32px));margin:12vh auto;padding:20px}.eyebrow{margin:0;color:var(--coral);font-size:12px;font-weight:850;text-transform:uppercase}h1{margin:2px 0 0;font-size:24px}h2{margin:0;font-size:22px}p{color:var(--muted)}.tabs,.list{display:grid;gap:10px}.tabs{margin:22px 0}.btn,.tab,.danger{display:inline-flex;min-height:44px;align-items:center;justify-content:center;gap:8px;border-radius:8px;border:1px solid var(--line);font-weight:850}.btn{padding:0 14px;background:var(--ink);color:#fff}.tab{justify-content:flex-start;padding:0 12px;background:#fff;color:var(--ink)}.tab.active{background:var(--ink);color:#fff}.danger{padding:0 12px;color:#b42318;background:#fff1f0;border-color:#ffd5d2}.header{display:flex;align-items:center;justify-content:space-between;gap:14px;margin-bottom:16px}.card{display:grid;gap:12px;padding:15px;border:1px solid var(--line);border-radius:8px;background:#fff}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.field{display:grid;gap:7px}.field span{color:var(--muted);font-size:13px;font-weight:850}.field input,.field select{width:100%;min-height:44px;border:1px solid var(--line);border-radius:8px;padding:0 12px}.checks,.pills{display:flex;flex-wrap:wrap;gap:8px}.check{display:inline-flex;align-items:center;gap:8px;font-weight:750}.pill{min-height:38px;padding:0 12px;border:1px solid var(--line);border-radius:8px;background:#fff;font-weight:850}.pill.active{background:var(--teal);color:#fff;border-color:var(--teal)}.appt{display:grid;grid-template-columns:1.2fr 1.4fr 1fr 160px;gap:14px;align-items:center}.msg{margin-top:12px;padding:10px;border-radius:8px;background:#ecfdf3;color:#05603a;font-weight:850}@media(max-width:860px){.layout{grid-template-columns:1fr}.content{min-height:auto}.grid,.appt{grid-template-columns:1fr}}@media(max-width:520px){.shell{padding:0}.side,.content{border-radius:0;border-left:0;border-right:0}}
  </style>
</head>
<body><main class="shell"><div id="app"></div></main>
<script>
let pin=localStorage.getItem('beauty-admin-pin')||'', authed=!!pin, state=null, tab='services', msg='';
const api=(url,opts)=>fetch(url,opts).then(r=>r.ok?r.json():r.json().then(e=>Promise.reject(e)));
const dateLabel=(v)=>new Intl.DateTimeFormat('ru-RU',{weekday:'short',day:'numeric',month:'short'}).format(new Date(v+'T12:00:00'));
const serviceTitle=(id)=>(state.services.find(x=>x.id===id)||{}).title||'Услуга'; const masterName=(id)=>(state.masters.find(x=>x.id===id)||{}).name||'Мастер';
function esc(v){return String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')}
function save(){api('/api/admin/state',{method:'POST',headers:{'Content-Type':'application/json','x-admin-pin':pin},body:JSON.stringify({services:state.services,masters:state.masters,schedule:state.schedule,blockedDates:state.blockedDates})}).then(s=>{state=s;msg='Изменения сохранены';render()}).catch(e=>{msg=e.error||'Ошибка сохранения';render()})}
function patchAppt(id,status){api('/api/appointments',{method:'PATCH',headers:{'Content-Type':'application/json','x-admin-pin':pin},body:JSON.stringify({id,status})}).then(s=>{state=s;msg='Статус обновлен';render()})}
function login(){pin=document.getElementById('pin').value;localStorage.setItem('beauty-admin-pin',pin);authed=true;render()}
function layout(inner){return `<section class="layout"><aside class="side"><p class="eyebrow">BeautyBook</p><h1>Админ-панель</h1><p>Услуги, мастера, график и заявки.</p><nav class="tabs">${['services:Услуги','masters:Мастера','schedule:График','appointments:Заявки'].map(x=>{const [id,t]=x.split(':');return `<button class="tab ${tab===id?'active':''}" onclick="tab='${id}';render()">${t}</button>`}).join('')}</nav><button class="btn" onclick="save()">Сохранить</button>${msg?`<div class="msg">${msg}</div>`:''}</aside><section class="content">${inner}</section></section>`}
function input(label,value,on,type='text'){return `<label class="field"><span>${label}</span><input type="${type}" value="${esc(value)}" onchange="${on}=this.value;render()"></label>`}
function services(){return `<div class="header"><h2>Услуги</h2><button class="btn" onclick="state.services.push({id:'service-'+Date.now(),title:'Новая услуга',duration:60,price:2000,description:'Описание услуги'});render()">Добавить</button></div><div class="list">${state.services.map((s,i)=>`<article class="card"><div class="grid">${input('Название',s.title,`state.services[${i}].title`)}${input('Длительность',s.duration,`state.services[${i}].duration`,'number')}${input('Цена',s.price,`state.services[${i}].price`,'number')}${input('Описание',s.description,`state.services[${i}].description`)}</div><button class="danger" onclick="state.services.splice(${i},1);render()">Удалить</button></article>`).join('')}</div>`}
function masters(){return `<div class="header"><h2>Мастера</h2><button class="btn" onclick="state.masters.push({id:'master-'+Date.now(),name:'Новый мастер',role:'Специалист',avatar:'Н',color:'#E85D75',serviceIds:state.services.slice(0,1).map(s=>s.id),workingDays:['mon','tue','wed','thu','fri']});render()">Добавить</button></div><div class="list">${state.masters.map((m,i)=>`<article class="card"><div class="grid">${input('Имя',m.name,`state.masters[${i}].name`)}${input('Роль',m.role,`state.masters[${i}].role`)}${input('Буква',m.avatar,`state.masters[${i}].avatar`)}${input('Цвет',m.color,`state.masters[${i}].color`,'color')}</div><div class="checks">${state.services.map(s=>`<label class="check"><input type="checkbox" ${m.serviceIds.includes(s.id)?'checked':''} onchange="this.checked?state.masters[${i}].serviceIds.push('${s.id}'):state.masters[${i}].serviceIds=state.masters[${i}].serviceIds.filter(x=>x!=='${s.id}');render()">${s.title}</label>`).join('')}</div><div class="pills">${['mon:Пн','tue:Вт','wed:Ср','thu:Чт','fri:Пт','sat:Сб','sun:Вс'].map(x=>{const [d,l]=x.split(':');return `<button class="pill ${m.workingDays.includes(d)?'active':''}" onclick="state.masters[${i}].workingDays.includes('${d}')?state.masters[${i}].workingDays=state.masters[${i}].workingDays.filter(x=>x!=='${d}'):state.masters[${i}].workingDays.push('${d}');render()">${l}</button>`}).join('')}</div><button class="danger" onclick="state.masters.splice(${i},1);render()">Удалить</button></article>`).join('')}</div>`}
function schedule(){const days=['mon:Пн','tue:Вт','wed:Ср','thu:Чт','fri:Пт','sat:Сб','sun:Вс'];return `<div class="header"><h2>График</h2><button class="btn" onclick="state.blockedDates.push({date:new Date().toISOString().slice(0,10),reason:'Выходной'});render()">Закрыть дату</button></div><div class="list">${days.map(x=>{const [d,l]=x.split(':'),s=state.schedule[d];return `<article class="card"><label class="check"><input type="checkbox" ${s.enabled?'checked':''} onchange="state.schedule.${d}.enabled=this.checked;render()">${l}</label><div class="grid">${input('Начало',s.start,`state.schedule.${d}.start`,'time')}${input('Конец',s.end,`state.schedule.${d}.end`,'time')}${input('Шаг слота',s.slotStep,`state.schedule.${d}.slotStep`,'number')}</div></article>`}).join('')}${state.blockedDates.map((b,i)=>`<article class="card"><div class="grid">${input('Дата',b.date,`state.blockedDates[${i}].date`,'date')}${input('Причина',b.reason,`state.blockedDates[${i}].reason`)}</div><button class="danger" onclick="state.blockedDates.splice(${i},1);render()">Удалить</button></article>`).join('')}</div>`}
function appointments(){return `<div class="header"><h2>Заявки</h2></div><div class="list">${state.appointments.length?state.appointments.map(a=>`<article class="card appt"><div><strong>${esc(a.name)}</strong><p>${esc(a.phone)}</p></div><div><strong>${serviceTitle(a.serviceId)}</strong><p>${masterName(a.masterId)}</p></div><div><strong>${dateLabel(a.date)}</strong><p>${a.time}</p></div><label class="field"><select onchange="patchAppt('${a.id}',this.value)"><option value="new" ${a.status==='new'?'selected':''}>Новая</option><option value="confirmed" ${a.status==='confirmed'?'selected':''}>Подтверждена</option><option value="done" ${a.status==='done'?'selected':''}>Выполнена</option><option value="canceled" ${a.status==='canceled'?'selected':''}>Отменена</option></select></label></article>`).join(''):'<p>Заявок пока нет.</p>'}</div>`}
function render(){const root=document.getElementById('app'); if(!authed){root.innerHTML=`<section class="login"><h1>Вход администратора</h1><p>PIN по умолчанию: 2468.</p><label class="field"><span>PIN</span><input id="pin" type="password" value="${esc(pin)}"></label><button class="btn" onclick="login()">Войти</button></section>`;return} if(!state){root.innerHTML='<section class="login"><h1>Загрузка...</h1></section>';return} root.innerHTML=layout(tab==='services'?services():tab==='masters'?masters():tab==='schedule'?schedule():appointments())}
api('/api/demo').then(s=>{state=s;render()}); render();
</script></body></html>
"""


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    app.run(host="0.0.0.0", port=port, debug=True)
