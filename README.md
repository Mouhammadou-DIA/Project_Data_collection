# Final Exam Project: Data Collection

Web scraping, data cleaning and deployment of a Streamlit application on used-car listings in Senegal.

**Deployed app:** [_paste the Streamlit link here_](https://datacollectionaims.streamlit.app/)
**Author:** Mouhammadou DIA

## Data sources

| Source | URL | Pages |
|---|---|---|
| Dakar-Auto | https://dakar-auto.com/senegal/voitures-4?&page=1 | 1 to last page |
| Gaaraas | https://www.gaaraas.com/fr/users/dakar-auto?page=2 | 100 pages |

## Repository content

| File / folder | Role |
|---|---|
| `Project_Selenium_part.ipynb` | Scraping with **Selenium only** and cleaning of both sources, then creation of the SQL database (task 3.1 and 3.4) |
| `data_no_code/` | Raw, uncleaned data scraped with the **Web Scraper** Chrome extension (task 3.2): `dakar-auto.csv`, `gaaraas.csv` |
| `app.py` | Streamlit application (task 3.3) |
| `.streamlit/config.toml` | Streamlit theme and server settings |
| `requirements.txt` | Python dependencies |
| `packages.txt` | System packages (Chromium and its driver) needed by Selenium on Streamlit Cloud |
| `Link_Forms.docx` | Links of the two evaluation forms |

## How the application works

1. **At launch**, if the database is empty, the app starts a headless Chrome with **Selenium**, scrapes the first pages of each source, cleans the data and stores it in the SQLite database `Project_Selenium.db` (one table per source: `dakar_auto` and `gaaraas`). A notification reports the result.
2. **Scrape data**: the user chooses a source and a range of pages, scrapes them live with Selenium, can download the cleaned result and save it in the database (listings already stored are skipped, based on their URL).
3. **Download raw data**: preview and download of the uncleaned files produced with Web Scraper.
4. **Dashboard**: charts of the cleaned data read from the SQL database (top brands, categories, price by year, price distribution, fuel, transmission, regions, price vs mileage).
5. **Evaluate the app**: direct links to the Kobo and Google Forms evaluation forms.

## Database

SQLite file `Project_Selenium.db`, created automatically by the app if it does not exist.

- `dakar_auto`: brand, model, year, vehicle_condition, price, mileage, transmission, fuel, owner, image_url, category, url
- `gaaraas`: brand, model, year, price, mileage, gearbox, region, url

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Google Chrome must be installed; Selenium finds the matching driver by itself.

## Deployment

The app is deployed on Streamlit Community Cloud from this repository (main file: `app.py`). `packages.txt` installs Chromium so that Selenium works online. The evaluation form links can be overridden with Streamlit secrets (see `.streamlit/secrets.toml.example`).
