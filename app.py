import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import timedelta

# --- AYARLAR ---
st.set_page_config(page_title="USDTRY Analiz Paneli", layout="wide")
SYMBOL = "USDTRY=X"

# --- VERİ ÇEKME ---
@st.cache_data
def get_data():
    # Son 5 yıllık veri, haftalık
    df = yf.download(SYMBOL, period="5y", interval="1wk")
    
    # Çok seviyeli (MultiIndex) sütunları düzeltme (Yahoo Finance yeni formatı için)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    df.dropna(inplace=True)
    
    # HESAPLAMALAR
    # Haftalık Range (Yüksek - Düşük)
    df['Range_Abs'] = df['High'] - df['Low']
    # Haftalık Volatilite Yüzdesi (Range / Açılış)
    df['Volatility_Pct'] = (df['Range_Abs'] / df['Open']) * 100
    # Haftalık Değişim Yüzdesi (Kapanış vs Açılış)
    df['Change_Pct'] = ((df['Close'] - df['Open']) / df['Open']) * 100
    
    return df

try:
    df = get_data()
    
    # Son güncel veri (Son tamamlanmış hafta veya mevcut hafta)
    last_row = df.iloc[-1]
    prev_row = df.iloc[-2]
    
    # --- ARAYÜZ ---
    st.title("🇹🇷 USDTRY Haftalık Strateji & Swap Analizi")
    
    # 1. SOL MENÜ (SWAP HESAPLAYICI)
    st.sidebar.header("💰 İşlem Maliyet Hesaplayıcı")
    lot_size = st.sidebar.number_input("İşlem Büyüklüğü ($)", value=500, step=100)
    # Varsayılan swap maliyeti (Senin verine göre 500$ için 1.10$)
    daily_swap = st.sidebar.number_input("Günlük Swap Maliyeti ($)", value=1.10, step=0.10, format="%.2f")
    hold_days = st.sidebar.slider("Pozisyonu Kaç Gün Tutacaksın?", 1, 30, 3)
    
    total_swap_cost = daily_swap * hold_days
    st.sidebar.markdown(f"---")
    st.sidebar.write(f"**Toplam Taşıma Maliyeti:** {total_swap_cost:.2f} $")
    
    # Başabaş noktası hesabı (Lira bazında ne kadar artmalı?)
    # 500 Dolar'ın varsa, swap maliyetini çıkarmak için kur ne kadar artmalı?
    # Maliyet ($) / Dolar Miktarı = Gereken Kur Artışı ($ bazında değil oran bazında) * Kur
    breakeven_move_try = (total_swap_cost / lot_size) * last_row['Close']
    st.sidebar.error(f"⚠️ Kâra geçmek için kurun en az **{breakeven_move_try:.4f} TL** yükselmesi lazım!")

    # --- ANA EKRAN BÖLÜMLERİ ---

    # 2a. GEÇEN HAFTANIN KAPANIŞI & DURUM
    col1, col2, col3 = st.columns(3)
    col1.metric("Son Fiyat (Kapanış)", f"{last_row['Close']:.4f} ₺", f"%{last_row['Change_Pct']:.2f}")
    col2.metric("Geçen Haftanın Tepesi", f"{prev_row['High']:.4f} ₺")
    col3.metric("Geçen Haftanın Dibi", f"{prev_row['Low']:.4f} ₺")

    # 2b. PROJEKSİYON (BU HAFTA İÇİN)
    st.subheader("🎯 Bu Hafta İçin Olası Hedef Bölgeler")
    # Son 4 haftanın ortalama volatilitesini al
    recent_volatility = df['Volatility_Pct'].tail(4).mean()
    
    projected_high = last_row['Close'] * (1 + (recent_volatility/100))
    projected_low = last_row['Close'] * (1 - (recent_volatility/100))
    
    st.info(f"Son 4 haftalık ortalama volatilite: **%{recent_volatility:.2f}**")
    c1, c2 = st.columns(2)
    c1.success(f"📈 Olası Tepe Hedefi: **{projected_high:.4f}** (TP Bölgesi)")
    c2.warning(f"📉 Olası Dip Desteği: **{projected_low:.4f}** (Alım Bölgesi)")

    # 2c. VOLATİLİTE ANALİZİ & BENZERLİK
    st.subheader("📊 Fiyat ve Volatilite Geçmişi")
    
    # Çift eksenli grafik
    fig = go.Figure()
    # Fiyat Çizgisi
    fig.add_trace(go.Scatter(x=df.index, y=df['Close'], name="Fiyat (TL)", line=dict(color='blue')))
    # Volatilite Barları (Hangi hafta ne kadar oynakmış)
    fig.add_trace(go.Bar(x=df.index, y=df['Volatility_Pct'], name="Haftalık Oynaklık (%)", yaxis='y2', opacity=0.3, marker_color='red'))
    
    fig.update_layout(
        yaxis=dict(title="Fiyat (TL)"),
        yaxis2=dict(title="Oynaklık (%)", overlaying='y', side='right'),
        template="plotly_dark",
        height=500
    )
    st.plotly_chart(fig, use_container_width=True)

    # 2f. YÜKSEK VOLATİLİTE TARİHLERİ
    st.subheader("⚠️ Tarihsel Yüksek Oynaklık Dönemleri (Son 4 Yıl)")
    st.write("Aşağıdaki tarihlerde haftalık oynaklık %5'in üzerine çıkmıştır. (Olası Müdahale/Toplantı Haftaları)")
    
    high_vol_weeks = df[df['Volatility_Pct'] > 5].sort_index(ascending=False)
    if not high_vol_weeks.empty:
        st.dataframe(high_vol_weeks[['Open', 'High', 'Low', 'Close', 'Volatility_Pct']].style.format("{:.4f}"))
    else:
        st.write("Son dönemde %5 üzeri ekstrem oynaklık görülmedi.")

    # 2e. UNUTULAN DİPLER (SON 3 AY)
    st.subheader("🔍 Son 3 Ayın Dip Analizi")
    last_3m = df.tail(12) # Yaklaşık 12 hafta
    min_val = last_3m['Low'].min()
    min_date = last_3m['Low'].idxmin()
    
    st.write(f"Son 3 ayın en düşük seviyesi **{min_date.date()}** tarihinde **{min_val:.4f}** olarak görüldü.")
    st.write("Fiyat şu an bu seviyenin üzerinde tutunuyor. Bu seviyenin altı 'Stop Loss' olarak düşünülebilir.")

except Exception as e:
    st.error(f"Bir hata oluştu: {e}")
