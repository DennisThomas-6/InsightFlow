from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="InsightFlow",
    page_icon="📊",
    layout="wide",
)

st.title("📊 InsightFlow")
st.subheader("Retail Purchase & Customer Analysis")
st.write(
    "Explore historical retail purchases by date, country, and product."
)

file_path = (
    Path(__file__).resolve().parent
    / "data"
    / "processed"
    / "retail_purchases.csv"
)

if not file_path.exists():
    st.error(
        "Purchase data not found. Run "
        "notebooks/01_data_exploration.py first."
    )
    st.stop()


@st.cache_data
def load_data(path):
    return pd.read_csv(
        path,
        parse_dates=["InvoiceDate"],
        dtype={
            "InvoiceNo": "string",
            "StockCode": "string",
            "CustomerID": "string",
        },
    )


st.sidebar.header("Data source")

uploaded_file = st.sidebar.file_uploader(
    "Upload a retail CSV file",
    type=["csv"],
)

required_columns = [
    "InvoiceNo",
    "StockCode",
    "Description",
    "InvoiceDate",
    "CustomerID",
    "Country",
    "LineAmount",
]

if uploaded_file is not None:
    try:
        sales_df = pd.read_csv(
            uploaded_file,
            dtype={
                "InvoiceNo": "string",
                "StockCode": "string",
                "CustomerID": "string",
            },
        )
    except Exception as error:
        st.error(f"Could not read the CSV file: {error}")
        st.stop()

    missing_columns = [
        column
        for column in required_columns
        if column not in sales_df.columns
    ]

    if missing_columns:
        st.error(
            "The uploaded file is missing these columns: "
            + ", ".join(missing_columns)
        )
        st.stop()

    sales_df["InvoiceDate"] = pd.to_datetime(
        sales_df["InvoiceDate"],
        errors="coerce",
    )
    sales_df["LineAmount"] = pd.to_numeric(
        sales_df["LineAmount"],
        errors="coerce",
    )

    invalid_rows = (
        sales_df["InvoiceDate"].isna()
        | sales_df["LineAmount"].isna()
    )

    if invalid_rows.any():
        st.error(
            f"{invalid_rows.sum():,} rows have a missing or invalid "
            "InvoiceDate or LineAmount. Please correct them and upload again."
        )
        st.stop()

    if sales_df.empty:
        st.error("The uploaded CSV has no data rows.")
        st.stop()

    st.sidebar.success(f"Using uploaded file: {uploaded_file.name}")

else:
    sales_df = load_data(file_path)
    st.sidebar.info("Using the sample retail dataset.")

st.sidebar.header("Filters")

countries = sorted(sales_df["Country"].dropna().unique())

selected_countries = st.sidebar.multiselect(
    "Select countries",
    options=countries,
    default=[],
    placeholder="All countries",
)

min_date = sales_df["InvoiceDate"].min().date()
max_date = sales_df["InvoiceDate"].max().date()

selected_dates = st.sidebar.date_input(
    "Select date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

if len(selected_dates) != 2:
    st.info("Choose both a start date and an end date.")
    st.stop()

start_date, end_date = selected_dates

filtered_df = sales_df[
    sales_df["InvoiceDate"].dt.date.between(start_date, end_date)
].copy()

if selected_countries:
    filtered_df = filtered_df[
        filtered_df["Country"].isin(selected_countries)
    ].copy()

if uploaded_file is None:
    st.caption(
        "Sample purchase values are before returns and cancellations. "
        "December 2011 includes data only through 9 December. "
        "Customer counts include only rows with known customer IDs."
    )
else:
    st.caption(
        "Results are based on the rows in your uploaded file. "
        "Customer counts include only rows with known customer IDs."
    )

if filtered_df.empty:
    st.warning("No purchases match the selected filters.")
    st.stop()

st.divider()

# Summary cards
purchase_value = filtered_df["LineAmount"].sum()
invoice_count = filtered_df["InvoiceNo"].nunique()
customer_count = filtered_df["CustomerID"].nunique()

card1, card2, card3 = st.columns(3)

card1.metric("Purchase value", f"{purchase_value:,.2f}")
card2.metric("Distinct invoices", f"{invoice_count:,}")
card3.metric("Known customers", f"{customer_count:,}")

st.divider()

# Monthly trend
st.subheader("Monthly purchase trend")

monthly = (
    filtered_df.assign(
        Month=filtered_df["InvoiceDate"].dt.to_period("M").astype(str)
    )
    .groupby("Month")["LineAmount"]
    .sum()
)

st.line_chart(monthly)

# Country and product comparisons
country_col, product_col = st.columns(2)

with country_col:
    st.subheader("Top countries")

    top_countries = (
        filtered_df.groupby("Country")["LineAmount"]
        .sum()
        .sort_values(ascending=False)
        .head(10)
    )

    st.bar_chart(top_countries)

with product_col:
    st.subheader("Top products")

    product_df = filtered_df[
        ~filtered_df["StockCode"].isin(["DOT", "POST", "M"])
    ]

    top_products = (
        product_df.groupby("Description")["LineAmount"]
        .sum()
        .sort_values(ascending=False)
        .head(10)
    )

    st.bar_chart(top_products)
    st.caption("Excludes the DOT, POST, and M special codes.")

with st.expander("View selected purchase data"):
    st.dataframe(filtered_df.head(100))
    st.caption("Showing up to the first 100 matching purchase lines.")

    # Customer segments calculated from the sample dataset.
# Calculate customer segments from the currently selected data.
st.divider()
st.subheader("Customer segments")

st.caption(
    "Segments use the selected date range and countries. "
    "Only rows with a customer ID and invoice number are included. "
    "Scores use fixed boundaries based on the original sample."
)

customer_data = filtered_df.dropna(
    subset=["CustomerID", "InvoiceNo"]
).copy()

if customer_data.empty:
    st.info("No customers with known IDs and invoice numbers were found.")
else:
    # The reference date is the day after the latest selected purchase.
    reference_date = (
        customer_data["InvoiceDate"].max().normalize()
        + pd.Timedelta(days=1)
    )

    # Calculate one row per customer.
    rfm = customer_data.groupby("CustomerID").agg(
        LastPurchase=("InvoiceDate", "max"),
        Frequency=("InvoiceNo", "nunique"),
        Monetary=("LineAmount", "sum"),
    )

    rfm["Recency"] = (
        reference_date - rfm["LastPurchase"].dt.normalize()
    ).dt.days

    # Use the same recency and frequency boundaries as our RFM script.
    rfm["R_Score"] = pd.cut(
        rfm["Recency"],
        bins=[0, 18, 51, 142, float("inf")],
        labels=[4, 3, 2, 1],
    ).astype(int)

    rfm["F_Score"] = pd.cut(
        rfm["Frequency"],
        bins=[0, 1, 2, 5, float("inf")],
        labels=[1, 2, 3, 4],
    ).astype(int)

    def assign_segment(row):
        r = row["R_Score"]
        f = row["F_Score"]

        if r == 4 and f == 4:
            return "Champions"
        if r >= 3 and f >= 3:
            return "Loyal customers"
        if r >= 3 and f <= 2:
            return "Recent / occasional"
        if r <= 2 and f >= 3:
            return "At risk"
        return "Inactive / occasional"

    rfm["Segment"] = rfm.apply(assign_segment, axis=1)

    segment_counts = (
        rfm["Segment"]
        .value_counts()
        .rename_axis("Segment")
        .rename("Customers")
    )

    st.write(f"Customers segmented: **{len(rfm):,}**")
    st.write(f"RFM reference date: **{reference_date.date()}**")
    st.bar_chart(segment_counts)

    with st.expander("View customer RFM details"):
        st.dataframe(
            rfm[
                [
                    "LastPurchase",
                    "Recency",
                    "Frequency",
                    "Monetary",
                    "R_Score",
                    "F_Score",
                    "Segment",
                ]
            ]
        )
    
