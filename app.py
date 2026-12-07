"""
Final Exam Project - Data Collection
Streamlit app: scrape (Selenium) / download raw data (Web Scraper) /
dashboard of the cleaned data (SQLite) / evaluation forms.
"""
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

st.set_page_config(page_title="Vehicle Data Collection", page_icon="🚗", layout="wide")

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "Project_Selenium.db"
RAW_FILES = {
    "Dakar-Auto": BASE_DIR / "data_no_code" / "dakar-auto.csv",
    "Gaaraas": BASE_DIR / "data_no_code" / "gaaraas.csv",
}

# Evaluation forms (can be overridden with st.secrets, see .streamlit/secrets.toml.example)
KOBO_URL = "https://ee.kobotoolbox.org/x/Mc6VZEKW"
GOOGLE_FORM_URL = (
    "https://docs.google.com/forms/d/e/"
    "1FAIpQLSc9sx7dJxn_K5tOa3BgHUREtkULC44poLedOPw7SGLoVPs97w/viewform"
)
try:
    KOBO_URL = st.secrets.get("kobo_form_url", KOBO_URL)
    GOOGLE_FORM_URL = st.secrets.get("google_form_url", GOOGLE_FORM_URL)
except Exception:  # no secrets file: keep the defaults
    pass


# ---------------------------------------------------------------- DATABASE ----
# One table per data source (same structure as in the notebook, plus `url`,
# which is used to avoid inserting the same listing twice).
SCHEMAS = {
    "dakar_auto": {
        "brand": "TEXT", "model": "TEXT", "year": "INTEGER", "vehicle_condition": "TEXT",
        "price": "INTEGER", "mileage": "REAL", "transmission": "TEXT", "fuel": "TEXT",
        "owner": "TEXT", "image_url": "TEXT", "category": "TEXT", "url": "TEXT",
    },
    "gaaraas": {
        "brand": "TEXT", "model": "TEXT", "year": "INTEGER", "price": "INTEGER",
        "mileage": "REAL", "gearbox": "TEXT", "region": "TEXT", "url": "TEXT",
    },
}


def get_conn():
    """Open the SQLite database; create the tables / missing columns if needed."""
    conn = sqlite3.connect(DB_PATH)
    for table, cols in SCHEMAS.items():
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(f'{c} {t}' for c, t in cols.items())})"
        )
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def save_to_db(df, table):
    """Append the rows whose url is not already in the table. Returns the number of new rows."""
    conn = get_conn()
    known = pd.read_sql_query(f"SELECT url FROM {table} WHERE url IS NOT NULL", conn)["url"]
    new = df[~df["url"].isin(known)]
    new[list(SCHEMAS[table])].to_sql(table, conn, if_exists="append", index=False)
    conn.close()
    return len(new)


def load_table(table):
    conn = get_conn()
    df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
    conn.close()
    return df


# ---------------------------------------------------------------- SCRAPING ----
def get_driver():
    """Headless Chrome (works locally and on Streamlit Cloud with packages.txt)."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    for binary in ("/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if Path(binary).exists():
            options.binary_location = binary
            break
    if Path("/usr/bin/chromedriver").exists():
        driver = webdriver.Chrome(service=Service("/usr/bin/chromedriver"), options=options)
    else:  # local machine: Selenium Manager finds the driver
        driver = webdriver.Chrome(options=options)
    driver.implicitly_wait(2)
    return driver


def scrape_dakar_auto(driver, first_page, last_page, progress=None):
    data = []
    for index_page in range(first_page, last_page + 1):
        driver.get(f"https://dakar-auto.com/senegal/voitures-4?&page={index_page}")
        containers = driver.find_elements(By.CLASS_NAME, "listings-cards__list-item")
        for container in containers:
            try:
                link = container.find_element(By.CSS_SELECTOR, "h2.listing-card__header__title a")
                data.append({
                    "title": link.get_attribute("title"),
                    "url": link.get_attribute("href"),
                    "category": container.find_element(By.CSS_SELECTOR, "h4.listing-card__header__category").text,
                    "condition": container.find_element(By.CSS_SELECTOR, "small.badge").text,
                    "price": container.find_element(By.CSS_SELECTOR, "h3.listing-card__header__price").text,
                    "attributes": " | ".join(
                        li.text for li in container.find_elements(By.CSS_SELECTOR, "li.listing-card__attribute")
                    ),
                    "owner": container.find_element(By.CSS_SELECTOR, "p.time-author a").text,
                    "image_url": container.find_element(By.CSS_SELECTOR, "img.img-fluid").get_attribute("src"),
                })
            except Exception:
                pass
        if progress:
            progress(index_page - first_page + 1, last_page - first_page + 1)
    return pd.DataFrame(data)


def scrape_gaaraas(driver, first_page, last_page, progress=None):
    data, urls_seen = [], set()
    for index_page in range(first_page, last_page + 1):
        driver.get(f"https://www.gaaraas.com/fr/users/dakar-auto?page={index_page}")
        containers = driver.find_elements(By.CLASS_NAME, "common-ad-card")
        # stop when the page is empty or when the site repeats the previous page
        if len(containers) == 0 or containers[0].get_attribute("href") in urls_seen:
            break
        for container in containers:
            try:
                dic = {
                    "title": container.find_element(By.CSS_SELECTOR, "h4").get_attribute("title"),
                    "price": container.find_element(By.CSS_SELECTOR, "span.price").text,
                    "mileage": container.find_element(By.CSS_SELECTOR, "div.ad-vehicle-mileage div.value").text,
                    "gearbox": container.find_element(By.CSS_SELECTOR, "div.transmission span").text,
                    "region": container.find_element(By.CSS_SELECTOR, "div.location").text,
                    "url": container.get_attribute("href"),
                }
                urls_seen.add(container.get_attribute("href"))
                data.append(dic)
            except Exception:
                pass
        if progress:
            progress(index_page - first_page + 1, last_page - first_page + 1)
    return pd.DataFrame(data)


# ---------------------------------------------------------------- CLEANING ----
MULTI_WORD_BRANDS = ["Land Rover", "Range Rover", "Alfa Romeo", "Aston Martin"]


def _protect_brands(title):
    for brand in MULTI_WORD_BRANDS:
        title = title.str.replace(brand, brand.replace(" ", "_"))
    return title


def clean_dakar_auto(raw):
    cols = list(SCHEMAS["dakar_auto"])
    if raw.empty:
        return pd.DataFrame(columns=cols)
    df = raw.drop_duplicates(subset="url").reset_index(drop=True)
    df["title"] = _protect_brands(df["title"])
    df["year"] = df["title"].str.split().str[-1]
    df["brand"] = df["title"].str.split().str[0].str.replace("_", " ")
    df["model"] = df["title"].str.split().str[1:-1].str.join(" ").str.replace("_", " ")
    df["vehicle_condition"] = df["condition"].str.capitalize()
    df["category"] = df["category"].str.replace("occasion|neuf", "", case=False, regex=True).str.strip()
    df["price"] = df["price"].str.replace(r"\D", "", regex=True)
    df["mileage"] = df["attributes"].str.extract(r"(\d[\d\s]*)\s*km")[0].str.replace(r"\D", "", regex=True)
    df["transmission"] = df["attributes"].str.extract(r"(Automatique|Manuelle)")[0]
    df["fuel"] = df["attributes"].str.extract(r"(Essence|Diesel|Électrique|Hybrides rechargeables|Hybrides)")[0]
    df["owner"] = df["owner"].str.replace("Par ", "", regex=False).str.strip()
    for col in ["year", "price", "mileage"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["year", "price"]).reset_index(drop=True)
    df["year"] = df["year"].astype(int)
    df["price"] = df["price"].astype(int)
    return df[cols]


def clean_gaaraas(raw):
    cols = list(SCHEMAS["gaaraas"])
    if raw.empty:
        return pd.DataFrame(columns=cols)
    df = raw.drop_duplicates(subset="url").reset_index(drop=True)
    df["title"] = _protect_brands(df["title"])
    df["year"] = df["title"].str.split().str[0]
    df["brand"] = df["title"].str.split().str[1].str.replace("_", " ")
    df["model"] = df["title"].str.split().str[2:].str.join(" ").str.replace("_", " ")
    df["price"] = df["price"].str.replace(r"\D", "", regex=True)
    df["mileage"] = df["mileage"].str.replace(r"\D", "", regex=True)
    df["gearbox"] = df["gearbox"].str.strip()
    df["region"] = df["region"].str.strip()
    for col in ["year", "price", "mileage"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["year", "price"]).reset_index(drop=True)
    df["year"] = df["year"].astype(int)
    df["price"] = df["price"].astype(int)
    return df[cols]


SOURCES = {
    "Dakar-Auto": {"table": "dakar_auto", "scrape": scrape_dakar_auto, "clean": clean_dakar_auto, "max_page": 2780},
    "Gaaraas": {"table": "gaaraas", "scrape": scrape_gaaraas, "clean": clean_gaaraas, "max_page": 100},
}

# Pages scraped automatically when the app starts and a table is still empty
INITIAL_PAGES = {"Dakar-Auto": 5, "Gaaraas": 5}


@st.cache_resource(show_spinner="First launch: scraping the data with Selenium and filling the database...")
def fill_database_at_startup():
    """Runs once per server start: scrape (Selenium) -> clean -> store in SQLite
    for every source whose table is empty. Returns a list of messages."""
    messages = []
    conn = get_conn()
    empty = [name for name, cfg in SOURCES.items()
             if conn.execute(f"SELECT COUNT(*) FROM {cfg['table']}").fetchone()[0] == 0]
    conn.close()
    if not empty:
        return messages
    try:
        driver = get_driver()
    except Exception as e:
        return [f"Could not start the browser, the database stays empty: {e}"]
    try:
        for name in empty:
            cfg = SOURCES[name]
            try:
                raw = cfg["scrape"](driver, 1, INITIAL_PAGES[name])
                n = save_to_db(cfg["clean"](raw), cfg["table"])
                messages.append(f"{name}: {n} rows scraped and stored in `{cfg['table']}`.")
            except Exception as e:
                messages.append(f"{name}: scraping failed ({e}).")
    finally:
        driver.quit()
    return messages


# ------------------------------------------------------------------- PAGES ----
def page_home():
    st.title("🚗 Vehicle Data Collection")
    st.write(
        "This app collects and analyses used-car listings from **Dakar-Auto** and **Gaaraas** "
        "(Senegal). Use the menu on the left."
    )
    st.markdown(
        """
- **Scrape data**: scrape several pages live with Selenium, clean them and store them in the database.
- **Download raw data**: raw (uncleaned) data collected with the Web Scraper extension.
- **Dashboard**: charts of the cleaned data stored in the SQL database.
- **Evaluate the app**: Kobo and Google Forms evaluation forms.
        """
    )
    conn = get_conn()
    c1, c2 = st.columns(2)
    for col, (name, cfg) in zip((c1, c2), SOURCES.items()):
        n = conn.execute(f"SELECT COUNT(*) FROM {cfg['table']}").fetchone()[0]
        col.metric(f"{name} - rows in database", f"{n:,}")
    conn.close()


def page_scrape():
    st.header("Scrape data (Selenium)")
    source = st.selectbox("Data source", list(SOURCES))
    cfg = SOURCES[source]
    c1, c2 = st.columns(2)
    first = c1.number_input("First page", 1, cfg["max_page"], 1)
    last = c2.number_input("Last page", 1, cfg["max_page"], min(2, cfg["max_page"]))
    st.caption("Keep the range small (a few pages): each page is loaded in a real browser, which is slow.")

    if st.button(f"Scrape {source}"):
        if last < first:
            st.error("The last page must be greater than or equal to the first page.")
            return
        if last - first + 1 > 30:
            st.error("Please scrape at most 30 pages at a time.")
            return
        bar = st.progress(0.0, text="Starting the browser...")
        try:
            driver = get_driver()
        except Exception as e:
            bar.empty()
            st.error(f"Could not start the browser: {e}")
            return
        try:
            raw = cfg["scrape"](
                driver, int(first), int(last),
                progress=lambda i, n: bar.progress(i / n, text=f"Page {i}/{n}"),
            )
        finally:
            driver.quit()
        bar.empty()
        if raw.empty:
            st.warning("No listing found on these pages.")
            return
        st.session_state["scraped"] = {"source": source, "raw": raw, "clean": cfg["clean"](raw)}

    result = st.session_state.get("scraped")
    if result and result["source"] == source:
        raw, clean = result["raw"], result["clean"]
        st.success(f"{len(raw)} listings scraped, {len(clean)} kept after cleaning.")
        st.subheader("Cleaned data")
        st.caption(f"Data dimension: {clean.shape[0]} rows and {clean.shape[1]} columns.")
        st.dataframe(clean, width="stretch")
        d1, d2 = st.columns(2)
        d1.download_button("Download cleaned data (CSV)", clean.to_csv(index=False).encode("utf-8"),
                           f"{cfg['table']}_clean.csv", "text/csv")
        if d2.button("Save to the database"):
            n = save_to_db(clean, cfg["table"])
            st.success(f"{n} new rows saved in table `{cfg['table']}`.")


def page_raw():
    st.header("Download raw data (Web Scraper)")
    st.write("Raw data scraped with the Web Scraper Chrome extension, without any cleaning.")
    for name, path in RAW_FILES.items():
        st.subheader(name)
        if not path.exists():
            st.warning(f"File not found: {path.name}")
            continue
        df = pd.read_csv(path, encoding="utf-8-sig")
        st.caption(f"Data dimension: {df.shape[0]:,} rows and {df.shape[1]} columns.")
        st.dataframe(df.head(100), width="stretch")
        st.download_button(f"Download {path.name}", path.read_bytes(), path.name, "text/csv", key=name)


def _bar(ax, counts, title, color="#0B6E99", horizontal=False):
    (ax.barh if horizontal else ax.bar)(counts.index.astype(str), counts.values, color=color)
    ax.set_title(title, fontsize=11)
    if horizontal:
        ax.invert_yaxis()
    else:
        ax.tick_params(axis="x", rotation=30)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def dashboard_dakar(df):
    k1, k2, k3 = st.columns(3)
    k1.metric("Listings", f"{len(df):,}")
    k2.metric("Median price (FCFA)", f"{int(df['price'].median()):,}")
    k3.metric("Median year", int(df["year"].median()))

    c1, c2 = st.columns(2)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["brand"].value_counts().head(10), "Top 10 brands", horizontal=True)
    c1.pyplot(fig)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["category"].value_counts().head(10), "Listings by category", horizontal=True, color="#5B8E7D")
    c2.pyplot(fig)

    c3, c4 = st.columns(2)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    by_year = df.groupby("year")["price"].median()
    ax.plot(by_year.index, by_year.values, marker="o", color="#0B6E99")
    ax.set_title("Median price by year (FCFA)", fontsize=11)
    c3.pyplot(fig)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    ax.hist(df["price"].clip(upper=df["price"].quantile(0.95)), bins=30, color="#C9822B")
    ax.set_title("Price distribution (top 5% cut)", fontsize=11)
    c4.pyplot(fig)

    c5, c6 = st.columns(2)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["fuel"].fillna("Unknown").value_counts(), "Fuel type")
    c5.pyplot(fig)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["transmission"].fillna("Unknown").value_counts(), "Transmission", color="#5B8E7D")
    c6.pyplot(fig)


def dashboard_gaaraas(df):
    k1, k2, k3 = st.columns(3)
    k1.metric("Listings", f"{len(df):,}")
    k2.metric("Median price (FCFA)", f"{int(df['price'].median()):,}")
    k3.metric("Median year", int(df["year"].median()))

    c1, c2 = st.columns(2)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["brand"].value_counts().head(10), "Top 10 brands", horizontal=True)
    c1.pyplot(fig)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["region"].fillna("Unknown").value_counts().head(10), "Listings by region", horizontal=True, color="#5B8E7D")
    c2.pyplot(fig)

    c3, c4 = st.columns(2)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    _bar(ax, df["gearbox"].fillna("Unknown").value_counts(), "Gearbox type", color="#C9822B")
    c3.pyplot(fig)
    fig, ax = plt.subplots(figsize=(5, 3.5))
    d = df.dropna(subset=["mileage"])
    ax.scatter(d["mileage"], d["price"], s=12, alpha=0.6, color="#0B6E99")
    ax.set_title("Price vs mileage", fontsize=11)
    ax.set_xlabel("km")
    c4.pyplot(fig)


def page_dashboard():
    st.header("Dashboard of the cleaned data")
    st.caption("Data read from the SQL database (cleaned with Selenium).")
    tab1, tab2 = st.tabs(["Dakar-Auto", "Gaaraas"])
    for tab, (name, cfg), fn in zip((tab1, tab2), SOURCES.items(), (dashboard_dakar, dashboard_gaaraas)):
        with tab:
            df = load_table(cfg["table"])
            if df.empty:
                st.info(f"No data yet in table `{cfg['table']}`. Scrape some pages first.")
            else:
                fn(df)
            with st.expander("Show the table"):
                st.dataframe(df, width="stretch")
    plt.close("all")


def page_forms():
    st.header("Evaluate the app")
    st.write("Please give your feedback with one of the two forms below.")
    c1, c2 = st.columns(2)
    c1.link_button("Kobo evaluation form", KOBO_URL, width="stretch")
    c2.link_button("Google Forms evaluation", GOOGLE_FORM_URL, width="stretch")


# -------------------------------------------------------------------- MAIN ----
PAGES = {
    "Home": page_home,
    "Scrape data": page_scrape,
    "Download raw data": page_raw,
    "Dashboard": page_dashboard,
    "Evaluate the app": page_forms,
}
if "startup_done" not in st.session_state:  # show the startup report only once per session
    st.session_state["startup_done"] = True
    for _msg in fill_database_at_startup():
        st.toast(_msg)
st.sidebar.title("Menu")
choice = st.sidebar.radio("Go to", list(PAGES), label_visibility="collapsed")
PAGES[choice]()
