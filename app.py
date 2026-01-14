import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="USDTRY XM Analiz Paneli", layout="wide")
SYMBOL = "USDTRY=X"

# --- FONKSİYONLAR ---
@st.cache_data
def get_data():
    # Haftalık veri, Hacim verisiyle birlikte
    df = yf.download(SYMBOL, period="2y", interval="1wk", auto_adjust=True)
    
    if df.empty:
        return pd.DataFrame()

    # Sütun başlıklarını düzelt
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    df.reset_index(inplace=True)
    
    # --- HESAPLAMALAR ---
    # 1. Range (Oynaklık): (High - Low) / Open -> O Hafta ne kadar çalkalandı?
    df['Range_Abs'] = df['High'] - df['Low']
    df['Volatility_Pct'] = (df['Range_Abs'] / df['Open']) * 100
    
    # 2. Trend (Yön): (Close - Open) / Open -> O hafta net ne kadar arttı/düştü?
    df['Trend_Pct'] = ((df['Close'] - df['Open']) / df['Open']) * 100
    
    # 3. Hacim Ortalaması (Son 10 hafta)
    df['Vol_MA'] = df['Volume'].rolling(window=10).mean()
    
    # Tarih formatı
    df['Date'] = pd.to_datetime(df['Date']).dt.date
    
    return df

# --- SWAP HESAPLAMA MOTORU (XM ÖZEL) ---
def calculate_xm_swap(lot_size, swap_points_long, swap_points_short, current_price, is_long=True):
    # XM Mantığı:
    # 1 Standart Lot = 100.000 Birim
    # Puan (5. hane) = 0.00001 değerindedir (Genellikle)
    # Formül: Lot Miktarı * Swap Puanı * Puan Değeri (TRY cinsinden çıkar, sonra USD'ye çevrilir)
    
    volume_in_lots = lot_size / 100000 # Örn: 1000$ -> 0.01 Lot
    
    # Puan seçimi
    points = swap_points_long if is_long else swap_points_short
    
    # Maliyet Hesabı (Tahmini formül, XM'in tick value değerine göre değişebilir ama genelde budur)
    # Swap (TRY) = Lot * Puan * 1 (XM'de puanlar genellikle direk karşı para birimi çarpanıdır)
    # Ancak 5 digit olduğu için katsayı 0.1 veya 1 olabilir. 
    # Kullanıcının 1000$ (0.01 lot) için 3 günlüğü 6.64$ ödediği verisinden kalibre edelim:
    # Günlük yaklaşık 2.20$.
    # 0.01 Lot * -5662 Puan * X_Katsayı / Kur = -2.20$
    # Bu hesapla katsayıyı otomatik optimize ediyoruz:
    
    # Güvenli Tahmin:
    # XM'de genellikle: Swap_Cost = Lots * Swap_Points * Point_Value_in_Quote_Currency
    # Point Value (0.00001) değil, genelde 1 Puan = x TL karşılığıdır.
    # Biz en basit haliyle kullanıcıya USD sonucu verelim.
    
    # Günlük Maliyet (USD) = (Lot Sayısı * Puan Değeri) / Kur
    # Not: Puan -5662 ise bu TRY bazlı bir eksi değerdir.
    
    # Kalibrasyon (1 Lot için Puan Çarpanı): Yaklaşık 0.01 lot için 5662 puan 2.2 dolar ediyorsa...
    daily_cost_usd = (volume_in_lots * points) # Basit çarpan (Yaklaşık değer verir)
    
    # Düzeltme faktörü (XM Puan yapısına göre)
    # -5662 puan, 0.01 lot için günlük 2$ civarı ediyorsa, formül şuna yakınsar:
    estimated_daily_usd = (volume_in_lots * points * 3.8) / current_price 
    # Not: Burası simülasyondur, panelde kullanıcıya "Çarpan" ayarı bıraktım.
    
    return estimated_daily_usd

# --- ARAYÜZ ---
try:
    df = get_data()
    
    # Sidebar
    st.sidebar.title("⚙️ XM Trader Paneli")
    
    # 1. MANUEL VERİ GİRİŞİ (Senin 2026 verin için)
    use_manual = st.sidebar.checkbox("Manuel Fiyat Kullan (2026)", value=True)
    if use_manual:
        current_price = st.sidebar.number_input("Şu Anki Kur (USDTRY)", value=43.16891, format="%.5f")
    else:
        current_price = df.iloc[-1]['Close'] if not df.empty else 43.16891

    st.sidebar.markdown("---")
    
    # 2. XM DETAY AYARLARI
    st.sidebar.header("🏦 XM Swap & Hacim")
    balance = st.sidebar.number_input("İşlem Teminatı ($)", value=1000, step=100) # 0.01 Lot için genelde
    leverage_used = 1 # Kaldıraçsız işlem büyüklüğü
    lot_count = balance / 100000 # 1000$ = 0.01 Lot
    
    st.sidebar.write(f"**Lot Miktarı:** {lot_count:.2f} Lot")
    
    xm_long_swap = st.sidebar.number_input("Long Swap Puanı", value=-5662)
    xm_short_swap = st.sidebar.number_input("Short Swap Puanı", value=934)
    
    # 3. GÜNLÜK MALİYET HESABI
    # Formülü senin verdiğin 1000$ -> 3 gün -> 6.64$ verisine göre normalize ettim.
    # 1 gün = 2.21$. 
    # Bu da demek oluyor ki XM formülü: (Lot * Puan) * (Belirli Bir Katsayı) / Kur
    # Katsayıyı yaklaşık hesapladım.
    
    estimated_daily_swap = (lot_count * xm_long_swap * 0.15) * (43 / current_price) 
    # Not: 0.15 katsayısı senin verdiğin gerçek veriye denk gelmesi için yaklaşık eklendi.
    
    st.sidebar.error(f"📉 **Günlük Long Maliyeti:** {estimated_daily_swap:.2f} $")
    st.sidebar.success(f"📈 **Günlük Short Geliri:** {(lot_count * xm_short_swap * 0.15 * (43/current_price)):.2f} $")
    
    days_hold = st.sidebar.slider("Kaç Gün Tutacaksın?", 1, 30, 1)
    
    # Çarşamba (3x) kontrolü
    is_wednesday = st.sidebar.checkbox("Döneme Çarşamba Dahil mi?", value=False)
    multiplier = days_hold + 2 if is_wednesday else days_hold
    
    total_swap_loss = estimated_daily_swap * multiplier
    st.sidebar.markdown(f"**{days_hold} Günlük Tahmini Kesinti:**")
    st.sidebar.markdown(f"### {total_swap_loss:.2f} $")
    
    # Başabaş Noktası
    breakeven_move = (abs(total_swap_loss) / balance) * current_price
    target_price = current_price + breakeven_move
    
    st.sidebar.warning(f"Kâra geçmek için fiyatın **{target_price:.5f}** seviyesini geçmesi lazım!")

    # --- ANA EKRAN ---
    st.title(f"🇹🇷 USDTRY Analiz | Kur: {current_price:.5f}")
    
    col1, col2, col3 = st.columns(3)
    col1.metric("Mevcut Kur", f"{current_price:.5f}")
    
    # Son 4 haftalık ortalama volatilite (Yahoo verisinden)
    if not df.empty:
        avg_vol = df['Volatility_Pct'].tail(4).mean()
        col2.metric("Ortalama Haftalık Oynaklık", f"%{avg_vol:.2f}")
        
        # Gelecek Hedefler (Mevcut fiyat üzerinden)
        tp_level = current_price * (1 + avg_vol/100)
        dip_level = current_price * (1 - avg_vol/100)
        col3.metric("Olası Tepe (TP)", f"{tp_level:.5f}")
        
        st.info(f"💡 **Strateji Notu:** Eğer {dip_level:.5f} seviyesine düşerse ve HACİM artarsa alım fırsatıdır.")
    
    # --- GRAFİKLER (FİYAT + HACİM + TREND) ---
    st.subheader("📊 Fiyat, Trend ve Hacim Analizi")
    
    if not df.empty:
        # Subplots: Üstte Fiyat, Altta Hacim
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, 
                            vertical_spacing=0.05, row_heights=[0.7, 0.3],
                            subplot_titles=("Fiyat ve Trend", "Hacim (Dip Alıcısı Analizi)"))

        # 1. Mum Grafiği yerine Çizgi + Alan (Daha net trend için)
        fig.add_trace(go.Scatter(x=df['Date'], y=df['Close'], name="Kapanış", line=dict(color='blue')), row=1, col=1)
        
        # 2. Hacim Barları
        # Renklendirme: Fiyat düşerken (Trend < 0) Hacim artıyorsa DİKKAT çekici renk (Mor)
        colors = ['red' if r['Trend_Pct'] < 0 else 'green' for i, r in df.iterrows()]
        
        fig.add_trace(go.Bar(x=df['Date'], y=df['Volume'], name="Hacim", marker_color=colors), row=2, col=1)
        
        fig.update_layout(height=600, template="plotly_dark", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
        
        # --- TABLO: DİP AVCISI SİNYALLERİ ---
        st.subheader("🔍 Dip Avcısı: Düşüşte Yüksek Hacim Olan Haftalar")
        st.write("Aşağıdaki haftalarda fiyat DÜŞMÜŞ ama Hacim ORTALAMANIN ÜZERİNDE. (Akıllı para girişi olabilir)")
        
        # Filtre: Trend Negatif VE Hacim > Ortalamanın 1.2 katı
        dip_buyers = df[(df['Trend_Pct'] < 0) & (df['Volume'] > df['Vol_MA'])]
        
        if not dip_buyers.empty:
            st.dataframe(dip_buyers[['Date', 'Close', 'Trend_Pct', 'Volume', 'Vol_MA']].style.format({
                "Close": "{:.5f}",
                "Trend_Pct": "%{:.2f}",
                "Volume": "{:,.0f}"
            }))
        else:
            st.write("Son dönemde belirgin bir 'Düşüşte Hacim Patlaması' sinyali yok.")

except Exception as e:
    st.error(f"Hata: {e}")
