import os
import gspread
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Executive Lead Explorer", layout="wide")

st.title("Executive Lead Explorer")
st.caption("Step 2 Capstone — Live Google Sheets, Analytics & Shortlist Manager")

SPREADSHEET_NAME = "CEOs"
CREDENTIALS_FILE = "credentials.json"
CSV_FALLBACK = "clean_ceos_day3.csv"

# --- INITIALIZE SESSION STATE (APP MEMORY) ---
if "shortlist" not in st.session_state:
    st.session_state.shortlist = []


@st.cache_data(ttl=60)
def get_sheet_tabs():
    if not os.path.exists(CREDENTIALS_FILE):
        return []
    try:
        gc = gspread.service_account(filename=CREDENTIALS_FILE)
        return [ws.title for ws in gc.open(SPREADSHEET_NAME).worksheets()]
    except Exception:
        return []


@st.cache_data(ttl=60)
def load_tab_data(tab_name):
    gc = gspread.service_account(filename=CREDENTIALS_FILE)
    ws = gc.open(SPREADSHEET_NAME).worksheet(tab_name)
    return pd.DataFrame(ws.get_all_records())


# --- SIDEBAR: DATA SOURCE & FILTERS ---
st.sidebar.header("1. Data Source")
tabs = get_sheet_tabs()
uploaded_csv = st.sidebar.file_uploader("Upload Extra CSV (Optional)", type=["csv"])

if uploaded_csv is not None:
    df = pd.read_csv(uploaded_csv)
    source_label = uploaded_csv.name
elif tabs:
    selected_tab = st.sidebar.selectbox("Select Google Sheet Tab", options=tabs)
    if st.sidebar.button("Refresh Sheet Data"):
        st.cache_data.clear()
        st.rerun()
    df = load_tab_data(selected_tab)
    source_label = f"{SPREADSHEET_NAME} → {selected_tab}"
else:
    df = pd.read_csv(CSV_FALLBACK)
    source_label = CSV_FALLBACK

if "#" in df.columns:
    df = df.drop(columns=["#"])
if "LinkedIn Profile URL" in df.columns and "Profile URL" not in df.columns:
    df = df.rename(columns={"LinkedIn Profile URL": "Profile URL"})

st.sidebar.success(f"Loaded: {source_label}")

st.sidebar.header("2. Filter Leads")
search_query = st.sidebar.text_input("Search Name, Title, or Company", placeholder="e.g., CEO, Shopify...")

locations = sorted(df["Location"].dropna().astype(str).unique()) if "Location" in df.columns else []
selected_locations = st.sidebar.multiselect("Filter by Location", options=locations, default=locations)

# --- APPLY FILTERS ---
filtered_df = df.copy()
if selected_locations and "Location" in filtered_df.columns:
    filtered_df = filtered_df[filtered_df["Location"].astype(str).isin(selected_locations)]

if search_query:
    search_cols = [c for c in ["Name", "Title", "Company"] if c in filtered_df.columns]
    mask = pd.Series(False, index=filtered_df.index)
    for col in search_cols:
        mask = mask | filtered_df[col].astype(str).str.contains(search_query, case=False, na=False)
    filtered_df = filtered_df[mask]

# --- TOP KPI METRICS ---
col1, col2, col3, col4 = st.columns(4)
col1.metric("Matching Leads", len(filtered_df), delta=f"{len(filtered_df) - len(df)} from total")
col2.metric("Unique Companies", filtered_df["Company"].nunique() if "Company" in filtered_df.columns else 0)
col3.metric("Locations Covered", filtered_df["Location"].nunique() if "Location" in filtered_df.columns else 0)
col4.metric("Shortlisted Leads", len(st.session_state.shortlist))

st.divider()

# --- TABS LAYOUT ---
tab_dir, tab_charts, tab_shortlist = st.tabs([
    "Lead Directory",
    "Analytics & Charts",
    f"Shortlist ({len(st.session_state.shortlist)})",
])

with tab_dir:
    st.subheader("Filtered Executive Directory")
    column_cfg = {}
    if "Profile URL" in filtered_df.columns:
        column_cfg["Profile URL"] = st.column_config.LinkColumn("LinkedIn Profile", display_text="Open Profile")

    st.dataframe(filtered_df, use_container_width=True, column_config=column_cfg, hide_index=True)

    # Form to add an executive to session_state shortlist without premature reruns
    if "Name" in filtered_df.columns and not filtered_df.empty:
        with st.form("shortlist_form"):
            st.markdown("**Add Executive to Outreach Shortlist**")
            f_col1, f_col2 = st.columns([2, 3])
            chosen_name = f_col1.selectbox("Select Executive", options=filtered_df["Name"].tolist())
            note = f_col2.text_input("Outreach Note", placeholder="e.g., Reach out regarding Q1 partnership")
            submitted = st.form_submit_button("Add to Shortlist")

            if submitted:
                row_data = filtered_df[filtered_df["Name"] == chosen_name].iloc[0].to_dict()
                row_data["Outreach Note"] = note or "No note"
                # Avoid duplicate entries in session state
                if not any(item.get("Name") == chosen_name for item in st.session_state.shortlist):
                    st.session_state.shortlist.append(row_data)
                    st.rerun()
                else:
                    st.warning(f"{chosen_name} is already in your shortlist.")

    st.download_button(
        label="Download Filtered Directory CSV",
        data=filtered_df.to_csv(index=False).encode("utf-8"),
        file_name="filtered_executives.csv",
        mime="text/csv",
    )

with tab_charts:
    st.subheader("Visual Breakdown")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Top Locations**")
        if "Location" in filtered_df.columns and not filtered_df.empty:
            st.bar_chart(filtered_df["Location"].value_counts().head(10))
    with c2:
        st.markdown("**Top Titles**")
        if "Title" in filtered_df.columns and not filtered_df.empty:
            st.bar_chart(filtered_df["Title"].value_counts().head(10))

with tab_shortlist:
    st.subheader("Saved Outreach Shortlist")
    if st.session_state.shortlist:
        shortlist_df = pd.DataFrame(st.session_state.shortlist)
        st.dataframe(shortlist_df, use_container_width=True, hide_index=True)

        b_col1, b_col2 = st.columns([1, 4])
        b_col1.download_button(
            label="Export Shortlist CSV",
            data=shortlist_df.to_csv(index=False).encode("utf-8"),
            file_name="shortlisted_executives.csv",
            mime="text/csv",
        )
        if b_col2.button("Clear Shortlist"):
            st.session_state.shortlist = []
            st.rerun()
    else:
        st.info("Your shortlist is empty. Use the form under 'Lead Directory' to bookmark executives.")