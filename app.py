import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="USDTRY Pro Analiz", layout="wide")
SYMBOL = "USDTRY=X"

# --- VERİ ÇEKME VE İŞLEME ---
@st.cache_data
def get_data():
    # Veriyi indir
    df = yf.download(SYMBOL, period="5y", interval="1wk", auto_adjust=True)
    
    # Veri boş mu kontrol et
    if df.empty:
        return pd.DataFrame()

    # MultiIndex sorununu çöz (Yahoo Finance bazen çift başlık döndürür)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    # İndeksi sütuna çevir (Grafik hatasını çözer)
    df.reset_index(inplace=True)
    
    # --- HESAPLAMALAR ---
    # 1. Range (Oynaklık): Mumun boyu (High - Low)
    df['Range_Abs'] = df['High'] - df['Low']
    # Volatilite Yüzdesi: Mum boyunun açılışa oranı
    df['Volatility_Pct'] = (df['Range_Abs'] / df['Open']) * 100
    
    # 2. Momentum (Yönsel Değişim): Kapanış - Açılış farkı
    df['Change_Pct'] = ((df['Close'] - df['Open']) / df['Open']) * 100
    
    # Tarih formatını temizle (Saat bilgisini at)
    df['Date'] = pd.to_datetime(df['Date']).dt.date
    
    return df

# --- ANA UYGULAMA ---
try:
    df = get_data()
    
    if df.empty:
        st.error("Veri çekilemedi. Lütfen daha sonra tekrar deneyin.")
        st.stop()

    # Son veriler
    last_row = df.iloc[-1]     # Bu hafta (Tamamlanmamış olabilir)
    prev_row = df.iloc[-2]     # Geçen hafta (Tamamlanmış)
    
    # --- BAŞLIK ---
    st.title("🇹🇷 USDTRY: Volatilite ve Swap Analizi")
    st.markdown("---")

    # --- SOL PANEL (AYARLAR & SİMÜLASYON) ---
    st.sidebar.header("⚙️ Ayarlar & Simülasyon")
    
    # 1. SWAP AYARLARI
    st.sidebar.subheader("💰 Maliyet Hesabı")
    lot_size = st.sidebar.number_input("Pozisyon Büyüklüğü ($)", value=1000, step=100)
    daily_swap = st.sidebar.number_input("Günlük Swap ($)", value=2.20, step=0.10, help="1000$ için tahmini maliyet")
    hold_days = st.sidebar.slider("Vade (Gün)", 1, 30, 7)
    
    total_cost = daily_swap * hold_days
    # Başabaş (Breakeven) hesaplama: Maliyeti çıkarmak için kur ne kadar artmalı?
    breakeven_delta_try = (total_cost / lot_size) * last_row['Close']
    
    st.sidebar.info(f"🛑 **Toplam Maliyet:** {total_cost:.2f} $\n\n"
                    f"📈 **Başabaş Noktası:** +{breakeven_delta_try:.4f} TL\n"
                    f"(Kâr etmek için kur en az bu kadar artmalı)")

    # 2. TARİHSEL KIYASLAMA (YENİ ÖZELLİK)
    st.sidebar.markdown("---")
    st.sidebar.subheader("🕰️ Tarihsel Senaryo Analizi")
    st.sidebar.write("Geçmişte yaşanan bir dönemi seç, bugüne uyarla:")
    
    start_date = st.sidebar.date_input("Başlangıç", value=datetime(2023, 5, 1))
    end_date = st.sidebar.date_input("Bitiş", value=datetime(2023, 6, 1))
    
    if start_date < end_date:
        # Seçilen tarih aralığını filtrele
        mask = (df['Date'] >= start_date) & (df['Date'] <= end_date)
        history_df = df.loc[mask]
        
        if not history_df.empty:
            avg_vol_hist = history_df['Volatility_Pct'].mean()
            max_vol_hist = history_df['Volatility_Pct'].max()
            
            st.sidebar.success(f"Seçilen Dönem Ort. Volatilite: **%{avg_vol_hist:.2f}**")
            
            # Senaryo Hedefleri
            sim_high = last_row['Close'] * (1 + (avg_vol_hist/100))
            sim_low = last_row['Close'] * (1 - (avg_vol_hist/100))
            
            st.sidebar.write("👇 **Eğer piyasa o dönemki gibi olursa:**")
            st.sidebar.write(f"Olası Tepe: **{sim_high:.4f}**")
            st.sidebar.write(f"Olası Dip: **{sim_low:.4f}**")
        else:
            st.sidebar.warning("Bu tarihlerde veri yok.")
    else:
        st.sidebar.error("Bitiş tarihi başlangıçtan büyük olmalı.")

    # --- ANA EKRAN ---

    # BÖLÜM 1: GÜNCEL DURUM
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Güncel Fiyat", f"{last_row['Close']:.4f} ₺", f"%{last_row['Change_Pct']:.2f} (Haftalık Değ.)")
    col2.metric("Geçen Hafta Yüksek", f"{prev_row['High']:.4f} ₺")
    col3.metric("Geçen Hafta Düşük", f"{prev_row['Low']:.4f} ₺")
    
    # Son 4 haftanın ortalama 'Mum Boyu' (Oynaklık)
    recent_range_pct = df['Volatility_Pct'].tail(4).mean()
    col4.metric("Son 4 Hafta Ort. Oynaklık", f"%{recent_range_pct:.2f}", help="Haftalık (High-Low)/Open ortalaması")

    # BÖLÜM 2: HEDEF BÖLGELER (SWAP DAHİL)
    st.subheader("🎯 Bu Hafta İçin İşlem Seviyeleri")
    
    # Hedef Hesaplama: Fiyatın üzerine volatiliteyi ve swap maliyetini ekliyoruz
    # Güvenli TP = Şu anki fiyat + Volatilite potansiyeli
    safe_tp = last_row['Close'] * (1 + (recent_range_pct/100))
    # Swap'tan arındırılmış net kar hedefi (Sadece göstermelik)
    
    # Dip Hesabı: Trend desteği
    support_level = last_row['Close'] * (1 - (recent_range_pct/100))

    c1, c2 = st.columns(2)
    with c1:
        st.success(f"**YUKARI HEDEF (TP): {safe_tp:.4f}**")
        st.write(f"*Mantık:* Fiyat son haftaların ortalaması kadar (%{recent_range_pct:.2f}) yukarı atarsa buraya gelir.")
        if safe_tp > (last_row['Close'] + breakeven_delta_try):
            st.write("✅ **Bu hedef Swap maliyetini kurtarıyor.**")
        else:
            st.write("⚠️ **Bu hedef Swap maliyetini kurtarmayabilir!**")
            
    with c2:
        st.warning(f"**AŞAĞI DESTEK (ALIM YERİ): {support_level:.4f}**")
        st.write(f"*Mantık:* Fiyat ortalama oynaklık kadar geri çekilirse burası alım fırsatı olabilir.")

    # BÖLÜM 3: GRAFİK (DÜZELTİLMİŞ)
    st.subheader("📊 Fiyat ve Volatilite Grafiği")

    fig = go.Figure()

    # Çizgi Grafik (Fiyat)
    fig.add_trace(go.Scatter(
        x=df['Date'], 
        y=df['Close'], 
        name="Fiyat (TL)", 
        line=dict(color='#00CC96', width=2)
    ))

    # Bar Grafik (Volatilite) - İkincil Eksen
    fig.add_trace(go.Bar(
        x=df['Date'], 
        y=df['Volatility_Pct'], 
        name="Haftalık Oynaklık (%)", 
        yaxis='y2', 
        marker_color='rgba(239, 85, 59, 0.5)'
    ))

    # Grafik Ayarları
    fig.update_layout(
        template="plotly_dark",
        height=500,
        yaxis=dict(title="Fiyat (TL)"),
        yaxis2=dict(
            title="Oynaklık (%)", 
            overlaying='y', 
            side='right', 
            range=[0, df['Volatility_Pct'].max() * 1.5] # Barlar grafiği ezmesin diye ölçekleme
        ),
        legend=dict(orientation="h", y=1.1)
    )

    st.plotly_chart(fig, use_container_width=True)

    # BÖLÜM 4: UNUTULAN DİPLER
    st.subheader("🔍 Son 12 Haftanın Dip Seviyeleri")
    st.write("Fiyatın iğne atıp döndüğü en düşük seviyeler:")
    
    last_12_weeks = df.tail(12)[['Date', 'Low', 'Volatility_Pct']].sort_values(by='Low')
    st.dataframe(last_12_weeks.style.format({"Low": "{:.4f}", "Volatility_Pct": "%{:.2f}"}))

except Exception as e:
    st.error(f"Bir hata oluştu: {e}")
