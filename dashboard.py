
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

from src.benchmark_engine import BenchmarkEngine
from src.insights_engine import InsightsEngine
from src.forecast_engine import ForecastEngine
from src.scenario_engine import ScenarioEngine


st.set_page_config(
    page_title="Corporate Financial Intelligence",
    layout="wide"
)

st.markdown("""
<style>

.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
    max-width: 1600px;
}

[data-testid="stMetric"] {
    background-color: #111C2E;
    border: 1px solid #243247;
    border-radius: 8px;
    padding: 20px;
}

[data-testid="stMetricLabel"] {
    color: #94A3B8;
    font-size: 13px;
}

[data-testid="stMetricValue"] {
    font-size: 30px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
}

[data-testid="stSidebar"] {
    border-right: 1px solid #243247;
}

h1 {
    font-size: 30px !important;
    font-weight: 650 !important;
    letter-spacing: -0.8px;
}

h2 {
    font-size: 24px !important;
}

h3 {
    font-size: 18px !important;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 20px;
}

.stTabs [data-baseweb="tab"] {
    height: 48px;
    font-size: 14px;
}

.stButton > button {
    border: 1px solid #334155;
    border-radius: 6px;
}

</style>
""", unsafe_allow_html=True)


st.title("Corporate Financial Intelligence")
st.caption(
    "Financial Research | Corporate Performance | Forecasting"
)


class EmptyFinancialData(Exception):
    pass


@st.cache_data(ttl=3600, show_spinner=False)
def load_data():
    results = {ticker: frame for ticker, frame in BenchmarkEngine().run_benchmark().items() if not frame.empty}
    if not results:
        raise EmptyFinancialData
    return results


st.sidebar.title("Research Controls")
st.sidebar.button("Refresh Financial Data", on_click=load_data.clear, key="refresh_data")
try:
    with st.spinner("Loading SEC financial data..."):
        results = load_data()
except EmptyFinancialData:
    st.error("Unable to retrieve financial data. Use Refresh Financial Data to try again.")
    st.stop()


ticker = st.sidebar.selectbox(
    "Select Company",
    list(results.keys())
)

periods = st.sidebar.slider(
    "Historical Years",
    min_value=3,
    max_value=10,
    value=5
)


st.sidebar.divider()
st.sidebar.caption("Source: SEC EDGAR Company Facts")
st.sidebar.caption("Educational financial research project")


# Selected company

df = results[ticker].copy()
df.index = pd.to_datetime(df.index)
df = df.sort_index()

latest = df.iloc[-1]
historical = df.tail(periods).copy()

st.header(f"{latest['Company']} ({ticker})")

st.caption(
    f"Fiscal period ending: {df.index[-1].date()}"
)


# Key performance indicators

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Annual Revenue",
    f"${latest['Revenue'] / 1e9:,.2f}B",
    f"{latest['Revenue Growth (%)']:.2f}% YoY"
)

col2.metric(
    "Net Income",
    f"${latest['Net Income'] / 1e9:,.2f}B",
    f"{latest['Net Income Growth (%)']:.2f}% YoY"
)

col3.metric(
    "Net Profit Margin",
    f"{latest['Net Profit Margin (%)']:.2f}%"
)

col4.metric(
    "Free Cash Flow",
    f"${latest['Free Cash Flow'] / 1e9:,.2f}B"
)


# Dashboard navigation

tabs = st.tabs([
    "Overview",
    "Financial Ratios",
    "Benchmarking",
    "Forecasting",
    "Scenario Analysis",
    "Analyst Report"
])


# Historical performance

with tabs[0]:

    st.subheader("Historical Financial Performance")

    metrics = [
        "Revenue",
        "Net Income",
        "Gross Profit",
        "Operating Income",
        "Operating Cash Flow",
        "Free Cash Flow"
    ]

    selected = st.multiselect(
        "Financial Metrics",
        metrics,
        default=["Revenue", "Net Income"]
    )

    if selected:

        chart_data = historical[selected] / 1e9

        fig = px.line(
            chart_data,
            markers=True,
            labels={"value": "USD Billions"}
        )

        st.plotly_chart(
            fig,
            width="stretch"
        )

    st.subheader("Financial Statements")

    financial_columns = [
        "Revenue",
        "Net Income",
        "Gross Profit",
        "Operating Income",
        "Total Assets",
        "Total Liabilities",
        "Shareholder Equity",
        "Operating Cash Flow",
        "Capital Expenditures",
        "Free Cash Flow"
    ]

    st.dataframe(
        (historical[financial_columns] / 1e9)
        .round(2),
        width="stretch"
    )

    st.caption("Financial figures in USD billions.")

    st.download_button(
        "Download Financial Data",
        df.to_csv(),
        file_name=f"{ticker}_financials.csv",
        mime="text/csv"
    )


# Financial ratios

with tabs[1]:

    st.subheader("Financial Ratio Analysis")

    ratio_options = [
        "Revenue Growth (%)",
        "Net Income Growth (%)",
        "Gross Margin (%)",
        "Operating Margin (%)",
        "Net Profit Margin (%)",
        "Return on Assets (%)",
        "Return on Equity (%)",
        "Asset Turnover",
        "Current Ratio",
        "Liabilities to Equity",
        "Liabilities to Assets (%)",
        "Operating Cash Flow Margin (%)",
        "Cash Conversion Ratio",
        "Free Cash Flow Margin (%)",
        "Capital Expenditure Ratio (%)"
    ]

    ratio = st.selectbox(
        "Select Financial Ratio",
        ratio_options
    )

    fig = px.line(
        historical,
        x=historical.index,
        y=ratio,
        markers=True
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.dataframe(
        historical[ratio_options].round(2),
        width="stretch"
    )


# Competitor benchmarking

with tabs[2]:

    st.subheader("Multi-Company Benchmarking")

    records = []

    for symbol, company_data in results.items():

        company_latest = company_data.iloc[-1]

        records.append({
            "Ticker": symbol,
            "Fiscal Period End":
                company_data.index[-1],
            "Revenue ($B)":
                company_latest["Revenue"] / 1e9,
            "Net Income ($B)":
                company_latest["Net Income"] / 1e9,
            "Revenue Growth (%)":
                company_latest["Revenue Growth (%)"],
            "Net Profit Margin (%)":
                company_latest["Net Profit Margin (%)"],
            "Return on Assets (%)":
                company_latest["Return on Assets (%)"],
            "Current Ratio":
                company_latest["Current Ratio"],
            "Free Cash Flow ($B)":
                company_latest["Free Cash Flow"] / 1e9
        })

    comparison = pd.DataFrame(records)

    benchmark_metric = st.selectbox(
        "Comparison Metric",
        comparison.select_dtypes(
            include="number"
        ).columns.tolist()
    )

    fig = px.bar(
        comparison.sort_values(
            benchmark_metric,
            ascending=False
        ),
        x="Ticker",
        y=benchmark_metric,
        color="Ticker"
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.dataframe(
        comparison,
        width="stretch"
    )

    st.caption(
        "Companies have different fiscal year-end dates."
    )


# Revenue forecasting

with tabs[3]:

    st.subheader("Revenue Forecasting")

    horizon = st.slider(
        "Forecast Horizon",
        1, 5, 3
    )

    try:
        engine = ForecastEngine(df)

        forecast, scores = engine.forecast(
            horizon=horizon
        )

        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=historical.index.year,
            y=historical["Revenue"] / 1e9,
            mode="lines+markers",
            name="Historical Revenue"
        ))

        fig.add_trace(go.Scatter(
            x=[df.index[-1].year]
            + forecast["Fiscal Year"].tolist(),
            y=[latest["Revenue"] / 1e9]
            + (
                forecast["Forecast Revenue"] / 1e9
            ).tolist(),
            mode="lines+markers",
            name="Projected Revenue",
            line=dict(dash="dash")
        ))

        fig.update_layout(
            yaxis_title="USD Billions",
            xaxis_title="Fiscal Year"
        )

        st.plotly_chart(
            fig,
            width="stretch"
        )

        st.subheader("Model Backtesting")

        st.dataframe(
            scores.round(2),
            width="stretch"
        )

        st.caption(
            "Historical errors do not guarantee "
            "future forecasting accuracy."
        )

    except Exception as error:
        st.error(str(error))


# Scenario analysis

with tabs[4]:

    st.subheader("Financial Scenario Analysis")

    try:
        scenarios = ScenarioEngine(
            df
        ).generate_scenarios(horizon=3)

        scenario_metric = st.selectbox(
            "Projected Financial Metric",
            ["Revenue", "Net Income", "Free Cash Flow"]
        )

        display = scenarios.copy()
        display[scenario_metric] /= 1e9

        fig = px.line(
            display,
            x="Fiscal Year",
            y=scenario_metric,
            color="Scenario",
            markers=True,
            color_discrete_map={
                "Pessimistic": "#DC2626",
                "Base Case": "#64748B",
                "Optimistic": "#16A34A"
            }
        )

        fig.update_layout(
            yaxis_title="USD Billions"
        )

        st.plotly_chart(
            fig,
            width="stretch"
        )

        st.dataframe(
            scenarios,
            width="stretch"
        )

        st.download_button(
            "Download Scenario Analysis",
            scenarios.to_csv(index=False),
            file_name=f"{ticker}_scenarios.csv",
            mime="text/csv"
        )

        st.caption(
            "Scenarios use illustrative growth "
            "and margin assumptions."
        )

    except Exception as error:
        st.error(str(error))


# Automated analyst report

with tabs[5]:

    st.subheader("Automated Financial Analysis")

    insights = InsightsEngine(
        df
    ).generate_insights()

    for category, insight in insights.items():
        st.markdown(f"### {category}")
        st.write(insight)

    report = "\n\n".join(
        f"{category}: {insight}"
        for category, insight in insights.items()
    )

    st.download_button(
        "Download Analyst Report",
        report,
        file_name=f"{ticker}_analysis.txt",
        mime="text/plain"
    )


st.divider()

st.caption(
    "Corporate Financial Intelligence Engine | "
    "SEC EDGAR | Python | Streamlit | Plotly"
)

st.caption(
    "Educational research only. Financial figures "
    "require independent source verification. "
    "Not investment advice."
)
