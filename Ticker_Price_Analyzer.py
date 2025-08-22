import streamlit as st
import yfinance as yf
import pandas as pd

st.set_page_config(page_title="Ticker Price Analyzer", layout="wide")
st.title("Ticker Price Analyzer")

# Case-insensitive ticker (convert to uppercase)
ticker = st.text_input("Ticker Symbol").upper()

period_options = {
    "1D": "1d", "1W": "7d", "1M": "1mo", "3M": "3mo",
    "6M": "6mo", "YTD": "ytd", "1Y": "1y", "2Y": "2y",
    "5Y": "5y", "10Y": "10y"
}
selected_period = st.selectbox("Select Period", list(period_options.keys()))
interval_options = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
selected_interval = st.selectbox("Select Interval", list(interval_options.keys()))

if st.button("Fetch and Analyze"):
    df = yf.download(ticker, period=period_options[selected_period], interval=interval_options[selected_interval])
    df.reset_index(inplace=True)

    if df.empty:
        st.error("No data found.")
    else:
        if selected_interval == "Daily":  # ensure consistent key
            df['DayOfWeek'] = df['Date'].dt.day_name()
            df['YearWeek'] = df['Date'].dt.strftime('%G-%V')

            # Weekend analysis (Fri→Sun or Fri→Mon)
            fridays = df[df['DayOfWeek'] == 'Friday'][['Date','Close','YearWeek']].rename(columns={'Close':'FriClose'})
            sundays = df[df['DayOfWeek'] == 'Sunday'][['Date','Open','YearWeek']].rename(columns={'Open':'SunOpen'})
            weekend = pd.merge(fridays, sundays, on='YearWeek', how='inner')
            if weekend.empty:
                mondays = df[df['DayOfWeek'] == 'Monday'][['Date','Open','YearWeek']].rename(columns={'Open':'MonOpen'})
                weekend = pd.merge(fridays, mondays, on='YearWeek', how='inner')
                weekend.rename(columns={'MonOpen':'SunOpen'}, inplace=True)
            weekend['ChangePercent'] = (weekend['SunOpen']/weekend['FriClose'] - 1)*100
            total_weekend = len(weekend)
            if total_weekend>0:
                median_weekend = weekend['ChangePercent'].median()
                pos_weekend = (weekend['ChangePercent']>0).sum()
                neg_weekend = (weekend['ChangePercent']<0).sum()
            else:
                median_weekend = pos_weekend = neg_weekend = None
        else:
            weekend = pd.DataFrame()
            median_weekend = pos_weekend = neg_weekend = None
            total_weekend = None

        # Weekly/period analysis
        if selected_interval == "Daily":
            mondays = df[df['DayOfWeek'] == 'Monday'][['Date','Open','YearWeek']].rename(columns={'Open':'MonOpen'})
            fridays_wk = df[df['DayOfWeek'] == 'Friday'][['Date','Close','YearWeek']].rename(columns={'Close':'FriClose'})
            week = pd.merge(mondays, fridays_wk, on='YearWeek', how='inner')
            week['ChangePercent'] = (week['FriClose']/week['MonOpen'] - 1)*100
        else:
            week = df.copy()
            week['ChangePercent'] = (week['Close']/week['Open'] - 1)*100

        median_week = week['ChangePercent'].median()
        pos_week = (week['ChangePercent']>0).sum()
        neg_week = (week['ChangePercent']<0).sum()
        total_week = len(week)

        # ---- NEW: Best Buy/Sell Day Analysis ----
        if selected_interval == "Daily":
            df['DailyReturn'] = df['Close'].pct_change() * 100
            day_perf = df.groupby('DayOfWeek')['DailyReturn'].mean().sort_values()
            best_buy_day = day_perf.idxmin()
            best_sell_day = day_perf.idxmax()
        else:
            best_buy_day = best_sell_day = "Only for Daily interval"

        # Display
        st.subheader("Summary Statistics")
        st.write(f"Ticker: {ticker}")
        st.write(f"Period: {selected_period}")
        st.write(f"Interval: {selected_interval}")
        if median_weekend is not None:
            st.write(f"Number of weekends analyzed: {total_weekend}")
            st.write(f"Median weekend change (Fri→Sun or Fri→Mon): {median_weekend:.2f}%")
            st.write(f"Positive weekends: {pos_weekend} ({pos_weekend/total_weekend*100:.1f}%)")
            st.write(f"Negative weekends: {neg_weekend} ({neg_weekend/total_weekend*100:.1f}%)")
        else:
            st.write("No weekend data available.")
        st.write(f"Number of periods analyzed (Mon→Fri or period): {total_week}")
        st.write(f"Median week change: {median_week:.2f}%")
        st.write(f"Positive periods: {pos_week} ({pos_week/total_week*100:.1f}%)")
        st.write(f"Negative periods: {neg_week} ({neg_week/total_week*100:.1f}%)")

        # Show best day to buy/sell
        st.write(f"Best day to BUY (lowest avg return): {best_buy_day}")
        st.write(f"Best day to SELL (highest avg return): {best_sell_day}")
