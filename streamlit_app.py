import json
import os
import re
from io import BytesIO

import altair as alt
import pandas as pd
import sqlalchemy
import streamlit as st
from sqlalchemy import create_engine, inspect, text

DATA_DIR = "data"
HISTORY_FILE = os.path.join(DATA_DIR, "query_history.json")
SAVED_FILE = os.path.join(DATA_DIR, "saved_queries.json")

FORBIDDEN_SQL = ["insert", "update", "delete", "drop", "alter", "create", "truncate", "grant", "revoke"]

os.makedirs(DATA_DIR, exist_ok=True)


def is_readonly_sql(sql: str) -> bool:
    normalized = re.sub(r"/\*.*?\*/", "", sql, flags=re.S).strip().lower()
    normalized = re.sub(r"--.*?$", "", normalized, flags=re.M).strip()
    if not normalized:
        return False
    first = normalized.split()[0]
    if first not in ("select", "with", "pragma", "explain", "show"):
        return False
    for term in FORBIDDEN_SQL:
        if re.search(rf"\b{term}\b", normalized):
            return False
    return True


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def add_history(entry):
    history = load_json(HISTORY_FILE, [])
    history.insert(0, entry)
    history = history[:100]
    save_json(HISTORY_FILE, history)


def add_saved_query(name, sql, params):
    saved = load_json(SAVED_FILE, [])
    existing = [q for q in saved if q["name"] == name]
    if existing:
        saved = [q for q in saved if q["name"] != name]
    saved.insert(0, {"name": name, "sql": sql, "params": params})
    save_json(SAVED_FILE, saved)


def connect_db(connection_string):
    if connection_string.startswith("sqlite:///") or connection_string.startswith("sqlite://"):
        engine = create_engine(connection_string, connect_args={"check_same_thread": False})
    else:
        engine = create_engine(connection_string)
    return engine


def get_tables_views(engine):
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    views = inspector.get_view_names()
    rows = []
    with engine.connect() as conn:
        for obj_type, names in [("Table", tables), ("View", views)]:
            for n in names:
                count = 0
                try:
                    cnt = conn.execute(text(f"SELECT COUNT(*) as c FROM {n}"))
                    row = cnt.fetchone()
                    count = int(row[0] if row is not None else 0)
                except Exception:
                    try:
                        cnt = conn.execute(text(f"SELECT COUNT(*) as c FROM (SELECT 1 FROM {n} LIMIT 1) as t"))
                        row = cnt.fetchone()
                        count = int(row[0] if row is not None else 0)
                    except Exception:
                        count = -1
                rows.append({"object": n, "type": obj_type, "row_count": count})
    return pd.DataFrame(rows)


def to_excel(df):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="result")
    return output.getvalue()


def main():
    st.set_page_config(page_title="Universal DB Query & Viz", layout="wide")
    st.title("Universal Database Query & Visualization Tool")

    st.sidebar.header("Connection")
    conn_str = st.sidebar.text_input(
        "SQLAlchemy connection string",
        value="sqlite:///./sample.db",
        help="Examples: sqlite:///./data.db, mysql+pymysql://user:pass@host/db, postgresql+psycopg2://user:pass@host/db",
    )
    connect_button = st.sidebar.button("Connect")
    mode = st.sidebar.selectbox("Mode", ["Read-only", "Full"], index=0)
    st.sidebar.markdown("Read-only mode prevents mutating SQL commands.")

    st.sidebar.header("Query Metadata")
    saved_queries = load_json(SAVED_FILE, [])
    saved_names = [q["name"] for q in saved_queries]
    selected_saved = st.sidebar.selectbox("Load saved query", [""] + saved_names)
    if selected_saved:
        saved = next((q for q in saved_queries if q["name"] == selected_saved), None)
        if saved:
            st.session_state.setdefault("query", saved["sql"])
            st.session_state.setdefault("params", json.dumps(saved.get("params", {}), indent=2))

    query_history = load_json(HISTORY_FILE, [])
    st.sidebar.markdown("### Query History")
    for h in query_history[:30]:
        st.sidebar.write(f"- {h.get('short')}")

    if "query" not in st.session_state:
        st.session_state.query = "SELECT 1 AS sample"
    if "params" not in st.session_state:
        st.session_state.params = "{}"

    st.header("SQL Query")
    query = st.text_area("Query", value=st.session_state.query, height=200)
    params_text = st.text_area("Parameters (JSON)", value=st.session_state.params, height=120)

    col1, col2, col3 = st.columns(3)
    with col1:
        run = st.button("Run Query")
    with col2:
        save_query_name = st.text_input("Save query as", value="")
        if st.button("Save Query") and save_query_name.strip():
            try:
                params_obj = json.loads(params_text or "{}")
            except json.JSONDecodeError:
                st.error("Parameters must be valid JSON")
                params_obj = None
            if params_obj is not None:
                add_saved_query(save_query_name.strip(), query, params_obj)
                st.success("Saved")
    with col3:
        clear = st.button("Clear Query")
        if clear:
            query = ""
            params_text = "{}"

    st.session_state.query = query
    st.session_state.params = params_text

    if connect_button:
        if not conn_str:
            st.error("Provide connection string")
            return
        try:
            engine = connect_db(conn_str)
            st.success("Connected")
            st.session_state.engine = engine
        except Exception as e:
            st.error(f"Connection failed: {e}")
            st.session_state.engine = None

    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Enter connection string and click Connect")
        return

    st.subheader("Tables and Views")
    try:
        tv_df = get_tables_views(engine)
        st.dataframe(tv_df)
    except Exception as e:
        st.warning(f"Could not fetch tables/views: {e}")

    if run:
        if not query.strip():
            st.warning("Enter a query")
        else:
            if mode == "Read-only" and not is_readonly_sql(query):
                st.error("Read-only mode: only SELECT/PRAGMA/SHOW/EXPLAIN queries allowed.")
            else:
                try:
                    params = json.loads(params_text or "{}")
                except json.JSONDecodeError as e:
                    st.error(f"Invalid JSON parameters: {e}")
                    params = None
                if params is not None:
                    try:
                        with engine.connect() as conn:
                            df = pd.read_sql_query(text(query), conn, params=params)
                        st.success(f"Query returned {len(df)} rows")
                        st.dataframe(df)
                        add_history({"short": query.replace("\n", " ")[:120], "query": query, "params": params})

                        st.markdown("### Export")
                        csv = df.to_csv(index=False).encode("utf-8")
                        st.download_button("Download CSV", data=csv, file_name="query_result.csv", mime="text/csv")
                        xlsx_data = to_excel(df)
                        st.download_button("Download Excel", data=xlsx_data, file_name="query_result.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

                        st.markdown("### Chart")
                        chart_type = st.selectbox("Chart type", ["Bar", "Line", "Pie"])
                        if not df.empty and st.checkbox("Enable chart from result"):
                            numeric_columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
                            if chart_type == "Pie":
                                cat_columns = [c for c in df.columns if pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_categorical_dtype(df[c])]
                                if cat_columns and numeric_columns:
                                    col_cat = st.selectbox("Category field", cat_columns)
                                    col_val = st.selectbox("Value field", numeric_columns)
                                    chart = alt.Chart(df).mark_arc().encode(
                                        theta=alt.Theta(field=col_val, type="quantitative"),
                                        color=alt.Color(field=col_cat, type="nominal"),
                                    )
                                    st.altair_chart(chart, use_container_width=True)
                                else:
                                    st.warning("Pie chart requires one categorical and one numeric column.")
                            else:
                                if len(df.columns) < 2:
                                    st.warning("Need at least two columns")
                                else:
                                    x_col = st.selectbox("X field", df.columns, key="xfield")
                                    y_col = st.selectbox("Y field", numeric_columns or df.columns, key="yfield")
                                    if y_col not in df.columns:
                                        y_col = df.columns[1]
                                    if chart_type == "Bar":
                                        chart = alt.Chart(df).mark_bar().encode(x=x_col, y=y_col)
                                    else:
                                        chart = alt.Chart(df).mark_line().encode(x=x_col, y=y_col)
                                    st.altair_chart(chart, use_container_width=True)

                    except Exception as e:
                        st.error(f"Query failed: {e}")


if __name__ == "__main__":
    main()
