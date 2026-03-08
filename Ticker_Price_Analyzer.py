import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

st.set_page_config(page_title="Ticker Price Analyzer", layout="wide")
st.title("📈 Ticker Price Analyzer")

# ── Inputs ────────────────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
with col1:
    ticker = st.text_input("Ticker Symbol (e.g. AAPL, BTC-USD)").upper().strip()
with col2:
    period_options = {
        "1W": "7d", "1M": "1mo", "3M": "3mo",
        "6M": "6mo", "YTD": "ytd", "1Y": "1y",
        "2Y": "2y", "5Y": "5y", "10Y": "10y"
    }
    selected_period = st.selectbox("Select Period", list(period_options.keys()), index=5)
with col3:
    interval_options = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
    selected_interval = st.selectbox("Select Interval", list(interval_options.keys()))

# ── Period / interval validation ──────────────────────────────────────────────
PERIOD_DAYS = {
    "1W": 7, "1M": 30, "3M": 90, "6M": 180,
    "YTD": 180, "1Y": 365, "2Y": 730, "5Y": 1825, "10Y": 3650
}
MIN_DAYS_REQUIRED = {"Daily": 7, "Weekly": 14, "Monthly": 60}
period_days = PERIOD_DAYS.get(selected_period, 365)
min_days = MIN_DAYS_REQUIRED[selected_interval]

if period_days < min_days:
    st.warning(
        f"⚠️ '{selected_period}' period may be too short for '{selected_interval}' interval. "
        f"Consider choosing a longer period."
    )

# ── Fetch ─────────────────────────────────────────────────────────────────────
if st.button("Fetch and Analyze", type="primary"):
    if not ticker:
        st.error("Please enter a ticker symbol.")
        st.stop()

    with st.spinner(f"Fetching data for {ticker}..."):
        raw = yf.download(
            ticker,
            period=period_options[selected_period],
            interval=interval_options[selected_interval],
            auto_adjust=True,
            progress=False,
        )

    if raw.empty:
        st.error(f"No data found for **{ticker}**. Check the symbol and try again.")
        st.stop()

    # Flatten MultiIndex columns (modern yfinance returns them)
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)

    df = raw.reset_index()

    # Normalise date column name (yfinance uses 'Date' for daily, 'Datetime' for intraday)
    if "Datetime" in df.columns:
        df.rename(columns={"Datetime": "Date"}, inplace=True)
    df["Date"] = pd.to_datetime(df["Date"])

    # ── Ticker info ───────────────────────────────────────────────────────────
    try:
        info = yf.Ticker(ticker).info
        company_name = info.get("longName") or info.get("shortName") or ticker
        current_price = info.get("currentPrice") or info.get("regularMarketPrice")
        week52_high = info.get("fiftyTwoWeekHigh")
        week52_low = info.get("fiftyTwoWeekLow")
    except Exception:
        company_name = ticker
        current_price = week52_high = week52_low = None

    st.subheader(f"{company_name} ({ticker})")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Current Price", f"${current_price:,.2f}" if current_price else "N/A")
    m2.metric("52-Week High", f"${week52_high:,.2f}" if week52_high else "N/A")
    m3.metric("52-Week Low", f"${week52_low:,.2f}" if week52_low else "N/A")
    period_return = (df["Close"].iloc[-1] / df["Close"].iloc[0] - 1) * 100
    m4.metric(f"{selected_period} Return", f"{period_return:.2f}%",
              delta=f"{period_return:.2f}%")

    # ── Price chart ───────────────────────────────────────────────────────────
    st.subheader("Price History")
    fig_price = go.Figure()
    fig_price.add_trace(go.Scatter(
        x=df["Date"], y=df["Close"],
        mode="lines", name="Close",
        line=dict(color="#2196F3", width=2)
    ))
    fig_price.update_layout(
        xaxis_title="Date", yaxis_title="Price (USD)",
        hovermode="x unified", height=350,
        margin=dict(l=0, r=0, t=10, b=0)
    )
    st.plotly_chart(fig_price, use_container_width=True)

    # ── Daily-only analysis ───────────────────────────────────────────────────
    if selected_interval == "Daily":
        df["DayOfWeek"] = df["Date"].dt.day_name()
        df["DayOfMonth"] = df["Date"].dt.day
        df["Month"] = df["Date"].dt.strftime("%b")
        df["MonthNum"] = df["Date"].dt.month
        df["YearWeek"] = df["Date"].dt.strftime("%G-%V")

        # Daily return (close-to-close)
        df["DailyReturn"] = df["Close"].pct_change() * 100

        # ── Best Day of Week ──────────────────────────────────────────────────
        DOW_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
        day_perf = (
            df[df["DayOfWeek"].isin(DOW_ORDER)]
            .groupby("DayOfWeek")["DailyReturn"]
            .agg(["mean", "median", "std", "count"])
            .reindex(DOW_ORDER)
            .dropna()
        )
        best_buy_dow = day_perf["mean"].idxmin()
        best_sell_dow = day_perf["mean"].idxmax()

        # ── Best Day of Month ─────────────────────────────────────────────────
        dom_perf = (
            df.groupby("DayOfMonth")["DailyReturn"]
            .agg(["mean", "median", "count"])
            .dropna()
        )
        # Only consider days with enough observations
        dom_perf = dom_perf[dom_perf["count"] >= 2]
        if not dom_perf.empty:
            best_buy_dom = dom_perf["mean"].idxmin()
            best_sell_dom = dom_perf["mean"].idxmax()
        else:
            best_buy_dom = best_sell_dom = None

        # ── Best Month of Year ────────────────────────────────────────────────
        month_perf = (
            df.groupby(["MonthNum", "Month"])["DailyReturn"]
            .mean()
            .reset_index()
            .set_index("MonthNum")
            .sort_index()
        )
        best_buy_month = month_perf["DailyReturn"].idxmin()
        best_sell_month = month_perf["DailyReturn"].idxmax()
        best_buy_month_name = month_perf.loc[best_buy_month, "Month"]
        best_sell_month_name = month_perf.loc[best_sell_month, "Month"]

        # ── Weekend analysis ──────────────────────────────────────────────────
        fridays = (
            df[df["DayOfWeek"] == "Friday"][["Date", "Close", "YearWeek"]]
            .rename(columns={"Close": "FriClose"})
        )
        sundays = (
            df[df["DayOfWeek"] == "Sunday"][["Date", "Open", "YearWeek"]]
            .rename(columns={"Open": "SunOpen"})
        )
        weekend = pd.merge(fridays, sundays, on="YearWeek", how="inner")
        if weekend.empty:
            mondays = (
                df[df["DayOfWeek"] == "Monday"][["Date", "Open", "YearWeek"]]
                .rename(columns={"Open": "MonOpen"})
            )
            weekend = pd.merge(fridays, mondays, on="YearWeek", how="inner")
            weekend.rename(columns={"MonOpen": "SunOpen"}, inplace=True)

        weekend["ChangePercent"] = (weekend["SunOpen"] / weekend["FriClose"] - 1) * 100
        total_weekend = len(weekend)
        if total_weekend > 0:
            median_weekend = weekend["ChangePercent"].median()
            pos_weekend = (weekend["ChangePercent"] > 0).sum()
            neg_weekend = (weekend["ChangePercent"] < 0).sum()
        else:
            median_weekend = pos_weekend = neg_weekend = None

        # ── Weekly analysis (Mon open → Fri close) ────────────────────────────
        mondays_wk = (
            df[df["DayOfWeek"] == "Monday"][["Date", "Open", "YearWeek"]]
            .rename(columns={"Open": "MonOpen"})
        )
        fridays_wk = (
            df[df["DayOfWeek"] == "Friday"][["Date", "Close", "YearWeek"]]
            .rename(columns={"Close": "FriClose"})
        )
        week = pd.merge(mondays_wk, fridays_wk, on="YearWeek", how="inner")

        if not week.empty:
            week["ChangePercent"] = (week["FriClose"] / week["MonOpen"] - 1) * 100
            median_week = week["ChangePercent"].median()
            pos_week = (week["ChangePercent"] > 0).sum()
            neg_week = (week["ChangePercent"] < 0).sum()
            total_week = len(week)
        else:
            median_week = pos_week = neg_week = total_week = None

        # ── Volatility ────────────────────────────────────────────────────────
        avg_daily_return = df["DailyReturn"].mean()
        std_daily = df["DailyReturn"].std()
        annualised_vol = std_daily * (252 ** 0.5)

        # ────────────────────────────── DISPLAY ──────────────────────────────

        st.markdown("---")

        # Best day of week chart
        st.subheader("📅 Best Day of Week to Buy / Sell")
        c1, c2 = st.columns([2, 1])
        with c1:
            colors = [
                "#ef5350" if d == best_sell_dow else
                "#66bb6a" if d == best_buy_dow else "#90caf9"
                for d in day_perf.index
            ]
            fig_dow = go.Figure(go.Bar(
                x=day_perf.index,
                y=day_perf["mean"].round(3),
                marker_color=colors,
                text=day_perf["mean"].round(3).astype(str) + "%",
                textposition="outside"
            ))
            fig_dow.update_layout(
                yaxis_title="Avg Daily Return (%)",
                height=300, margin=dict(l=0, r=0, t=10, b=0)
            )
            st.plotly_chart(fig_dow, use_container_width=True)
        with c2:
            st.markdown("### Signals")
            st.success(f"🟢 Best BUY day: **{best_buy_dow}**")
            st.error(f"🔴 Best SELL day: **{best_sell_dow}**")
            st.markdown("*Green bar = lowest avg return (buy dip)*")
            st.markdown("*Red bar = highest avg return (take profit)*")

        st.markdown("---")

        # Best day of month chart
        st.subheader("📆 Best Day of Month to Buy / Sell")
        if not dom_perf.empty:
            c1, c2 = st.columns([2, 1])
            with c1:
                colors_dom = [
                    "#ef5350" if d == best_sell_dom else
                    "#66bb6a" if d == best_buy_dom else "#90caf9"
                    for d in dom_perf.index
                ]
                fig_dom = go.Figure(go.Bar(
                    x=dom_perf.index.astype(str),
                    y=dom_perf["mean"].round(3),
                    marker_color=colors_dom,
                ))
                fig_dom.update_layout(
                    xaxis_title="Day of Month",
                    yaxis_title="Avg Daily Return (%)",
                    height=300, margin=dict(l=0, r=0, t=10, b=0)
                )
                st.plotly_chart(fig_dom, use_container_width=True)
            with c2:
                st.markdown("### Signals")
                if best_buy_dom:
                    st.success(f"🟢 Best BUY day: **{best_buy_dom}**")
                    st.error(f"🔴 Best SELL day: **{best_sell_dom}**")
                st.caption("Requires ≥2 months of data per day for reliability.")
        else:
            st.info("Not enough data for day-of-month analysis. Try a longer period (≥3M).")

        st.markdown("---")

        # Best month of year
        st.subheader("📊 Best Month of Year to Buy / Sell")
        c1, c2 = st.columns([2, 1])
        with c1:
            colors_mon = [
                "#ef5350" if row["Month"] == best_sell_month_name else
                "#66bb6a" if row["Month"] == best_buy_month_name else "#90caf9"
                for _, row in month_perf.iterrows()
            ]
            fig_mon = go.Figure(go.Bar(
                x=month_perf["Month"],
                y=month_perf["DailyReturn"].round(3),
                marker_color=colors_mon,
            ))
            fig_mon.update_layout(
                yaxis_title="Avg Daily Return (%)",
                height=300, margin=dict(l=0, r=0, t=10, b=0)
            )
            st.plotly_chart(fig_mon, use_container_width=True)
        with c2:
            st.markdown("### Signals")
            st.success(f"🟢 Best BUY month: **{best_buy_month_name}**")
            st.error(f"🔴 Best SELL month: **{best_sell_month_name}**")

        st.markdown("---")

        # Summary stats
        st.subheader("📋 Summary Statistics")
        s1, s2 = st.columns(2)
        with s1:
            st.markdown("**Weekend Effect (Fri Close → Mon Open)**")
            if median_weekend is not None:
                st.write(f"Weekends analyzed: {total_weekend}")
                st.write(f"Median change: {median_weekend:.2f}%")
                st.write(f"Positive: {pos_weekend} ({pos_weekend/total_weekend*100:.1f}%)")
                st.write(f"Negative: {neg_weekend} ({neg_weekend/total_weekend*100:.1f}%)")
            else:
                st.write("No weekend data available.")
        with s2:
            st.markdown("**Weekly Effect (Mon Open → Fri Close)**")
            if total_week:
                st.write(f"Weeks analyzed: {total_week}")
                st.write(f"Median change: {median_week:.2f}%")
                st.write(f"Positive: {pos_week} ({pos_week/total_week*100:.1f}%)")
                st.write(f"Negative: {neg_week} ({neg_week/total_week*100:.1f}%)")
            else:
                st.write("Not enough data for weekly analysis.")

        st.markdown("---")
        st.subheader("📉 Volatility")
        v1, v2, v3 = st.columns(3)
        v1.metric("Avg Daily Return", f"{avg_daily_return:.3f}%")
        v2.metric("Daily Std Dev", f"{std_daily:.3f}%")
        v3.metric("Annualised Volatility", f"{annualised_vol:.2f}%")

    else:
        # Weekly / Monthly interval — simpler stats
        df["ChangePercent"] = (df["Close"] / df["Open"] - 1) * 100
        median_ch = df["ChangePercent"].median()
        pos_ch = (df["ChangePercent"] > 0).sum()
        neg_ch = (df["ChangePercent"] < 0).sum()
        total_ch = len(df)

        st.subheader("📋 Summary Statistics")
        st.write(f"Periods analyzed: {total_ch}")
        st.write(f"Median period change: {median_ch:.2f}%")
        if total_ch > 0:
            st.write(f"Positive periods: {pos_ch} ({pos_ch/total_ch*100:.1f}%)")
            st.write(f"Negative periods: {neg_ch} ({neg_ch/total_ch*100:.1f}%)")
        st.info("Switch to **Daily** interval to unlock day-of-week, day-of-month, and month-of-year analysis.")

    # ── Raw data + download ───────────────────────────────────────────────────
    st.markdown("---")
    with st.expander("🗂 View Raw Data"):
        st.dataframe(df, use_container_width=True)

    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="⬇️ Download Data as CSV",
        data=csv,
        file_name=f"{ticker}_{selected_period}_{selected_interval}.csv",
        mime="text/csv",
    )