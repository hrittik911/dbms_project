# Universal Database Query & Visualization Tool

This Streamlit app provides a simple, read-only-first interface to query and visualize SQLite/MySQL/PostgreSQL databases.

## Features

- Connect to any database using SQLAlchemy connection strings
- Lists tables and views with row counts
- Write and save custom SQL queries
- Query history persisted locally
- Parameterized queries via JSON input
- Automatic chart generation from query results (Bar, Line, Pie)
- Export results as CSV or Excel
- Read-only mode by default (prevent accidental modifications)

## Files

- `streamlit_app.py`: main application code
- `requirements.txt`: Python dependencies
- `data/query_history.json`: persistent query history (auto-created)
- `data/saved_queries.json`: saved user queries (auto-created)

## Setup

1. `cd d:\github_projects\dbms_project`
2. `python -m pip install -r requirements.txt`
3. `streamlit run streamlit_app.py`

## Connection string examples

- SQLite: `sqlite:///./sample.db`
- MySQL: `mysql+pymysql://user:pass@host:3306/dbname`
- PostgreSQL: `postgresql+psycopg2://user:pass@host:5432/dbname`

## Usage

1. Enter connection string in sidebar and click **Connect**.
2. Pick mode (**Read-only** default). 
3. SQL editor: type `SELECT` query and run.
4. Optional: provide query params as JSON object.
5. View result table, download CSV/XLSX, and generate charts.
6. Save query with name for later use.

## Notes

- Read-only mode blocks DML/DDL commands (`INSERT`, `UPDATE`, `DELETE`, `DROP`, etc.).
- For non-read-only operations, switch to **Full** mode, but use with caution.

## Future improvements

- Add authentication
- Add pagination for huge result sets
- Add saved connection profiles
- Better table/view count handling with schema quoting
