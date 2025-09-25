from flask import Flask, render_template_string, jsonify
import pandas as pd, numpy as np, requests, threading, time, datetime, random

app = Flask(__name__)

TOP_10 = ["BTCUSDT","ETHUSDT","BNBUSDT","XRPUSDT","SOLUSDT","ADAUSDT","DOGEUSDT","TRXUSDT","DOTUSDT","MATICUSDT"]
TOTAL_CAPITAL = 100.0
signals, test_results = [], []

HTML = """<!DOCTYPE html><html lang="fa" dir="rtl">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>سیگنال ارز دیجیتال دمو</title>
<style>
body{font-family:Arial,sans-serif;margin:0;padding:0;background:#1e1e1e;color:#eee;}
header{background:#111;padding:15px;display:flex;justify-content:space-between;align-items:center;}
header h1{margin:0;font-size:20px;}#menuBtn{cursor:pointer;font-size:20px}
.container{padding:20px}table{width:100%;border-collapse:collapse;margin-bottom:20px}
th,td{border:1px solid #444;padding:8px;text-align:center}th{background:#222;color:#fff}
.buy{color:#0f0;font-weight:bold}.sell{color:#f55;font-weight:bold}.hold{color:#fb3;font-weight:bold}
.sidenav{height:100%;width:0;position:fixed;z-index:1;top:0;left:0;background:#111;overflow-x:hidden;transition:0.3s;padding-top:60px}
.sidenav a{padding:8px 8px 8px 32px;text-decoration:none;font-size:18px;color:#f1f1f1;display:block;transition:0.3s}
.sidenav a:hover{color:#f39c12}.sidenav .closebtn{position:absolute;top:0;right:25px;font-size:36px}
</style></head>
<body>
<header><span id="menuBtn" onclick="openNav()">☰ منو</span><h1>سیگنال ارز دیجیتال دمو</h1></header>
<div id="mySidenav" class="sidenav">
<a href="javascript:void(0)" class="closebtn" onclick="closeNav()">&times;</a>
<a href="#" onclick="loadTests()">📊 تست سیگنال</a>
</div>
<div class="container" id="mainContainer">
<h2>آخرین سیگنال‌ها</h2>
<table id="signalTable">
<tr><th>ارز</th><th>قیمت</th><th>سیگنال</th><th>اهرم</th><th>ورودی (دلار)</th><th>حد سود</th><th>حد ضرر</th></tr>
{% for s in signals %}
<tr><td>{{ s.symbol }}</td><td>${{ s.price }}</td><td class="{{ s.signal_class }}">{{ s.signal }}%</td><td>{{ s.leverage }}x</td><td>${{ s.position_size }}</td><td>${{ s.tp }}</td><td>${{ s.sl }}</td></tr>
{% endfor %}
</table></div>
<script>
function openNav(){document.getElementById("mySidenav").style.width="250px"}
function closeNav(){document.getElementById("mySidenav").style.width="0"}
function loadTests(){
fetch("/tests").then(r=>r.json()).then(data=>{
let html='<h2>گزارش تست سیگنال‌ها</h2>';
for(let day in data){
html+='<h3>'+day+'</h3><table><tr><th>ارز</th><th>سیگنال</th><th>سود/زیان</th></tr>';
for(let t of data[day]){
let cls=t.signal_class;
html+='<tr><td>'+t.symbol+'</td><td class="'+cls+'">'+t.signal+'%</td><td>$'+t.profit+'</td></tr>'
}
html+='</table>'
}
document.getElementById("mainContainer").innerHTML=html;
closeNav()})
}
</script></body></html>
"""

# --- اندیکاتور با pandas و numpy ---
def ema(series, period=20):
    return series.ewm(span=period, adjust=False).mean()

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain/(avg_loss+1e-9)
    return 100 - 100/(1+rs)

def bollinger_bands(series, period=20):
    ma = series.rolling(period).mean()
    std = series.rolling(period).std()
    upper = ma + 2*std
    lower = ma - 2*std
    return upper, ma, lower

def macd(series, fast=12, slow=26, signal=9):
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    return macd_line, signal_line

# --- دریافت دیتا ---
def fetch_klines(symbol, interval='1h', limit=100):
    try:
        df = pd.DataFrame(requests.get(f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}",timeout=5).json(),
                         columns=["Time","Open","High","Low","Close","Volume","Close_time","Quote_asset_volume","Number_of_trades","Taker_buy_base_volume","Taker_buy_quote_volume","Ignore"])
    except: return None
    for col in ["Open","High","Low","Close"]: df[col] = df[col].astype(float)
    return df

# --- تحلیل ---
def analyze_symbol(symbol):
    df = fetch_klines(symbol)
    if df is None or len(df)<50: price=random.uniform(10,50000); return {"symbol":symbol,"price":price,"signal":50,"signal_class":"hold","leverage":1,"position_size":0,"tp":price,"sl":price}
    close = df["Close"]
    ema20 = ema(close,20)
    ema50 = ema(close,50)
    rsi_val = rsi(close,14).iloc[-1]
    macd_line, macd_signal = macd(close)
    upper, mid, lower = bollinger_bands(close)
    last_price = close.iloc[-1]
    score = 50
    # محاسبه ساده سیگنال
    if ema20.iloc[-1]>ema50.iloc[-1]: score+=10
    else: score-=10
    if rsi_val<30: score+=15
    elif rsi_val>70: score-=15
    if macd_line.iloc[-1]>macd_signal.iloc[-1]: score+=10
    else: score-=10
    if last_price<lower.iloc[-1]: score+=10
    elif last_price>upper.iloc[-1]: score-=10
    score = max(0,min(100,score))
    signal_class = "buy" if score>=70 else "sell" if score<=30 else "hold"
    risk_amount = TOTAL_CAPITAL*0.02*(score/100)
    sl_price = last_price*0.99 if signal_class=="buy" else last_price*1.02 if signal_class=="sell" else last_price
    tp_price = last_price + (last_price - sl_price)*2
    position_size = round(risk_amount/abs(last_price-sl_price+1e-6),2)
    leverage = max(1,min(3,round(position_size*last_price/TOTAL_CAPITAL)))
    return {"symbol":symbol,"price":round(last_price,2),"signal":int(score),"signal_class":signal_class,
            "leverage":leverage,"position_size":position_size,"tp":round(tp_price,2),"sl":round(sl_price,2)}

# --- بروزرسانی سیگنال ---
def update_loop():
    global signals
    while True:
        signals = sorted([analyze_symbol(s) for s in TOP_10], key=lambda x:x["signal"], reverse=True)
        time.sleep(60)

# --- تست دمو ---
def test_loop():
    global test_results
    while True:
        day = datetime.datetime.now().strftime("%Y-%m-%d")
        if day not in test_results: test_results.append({day:[]})
        for s in signals:
            if s["signal"]>=85:
                profit = round(s["tp"]-s["price"],2) if s["signal_class"]=="buy" else round(s["price"]-s["tp"],2)
                test_results[-1][day].append({"symbol":s["symbol"],"signal":s["signal"],"signal_class":s["signal_class"],"profit":profit})
        time.sleep(300)

# --- مسیر Flask ---
@app.route("/")
def home(): return render_template_string(HTML, signals=signals)

@app.route("/tests")
def tests(): return jsonify(test_results)

# --- اجرای خودکار ---
if __name__=="__main__":
    t1 = threading.Thread(target=update_loop); t1.daemon=True; t1.start()
    t2 = threading.Thread(target=test_loop); t2.daemon=True; t2.start()
    app.run(debug=True, host="0.0.0.0", port=5000)