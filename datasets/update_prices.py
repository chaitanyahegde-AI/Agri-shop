"""
Downloads the newest daily mandi prices from data.gov.in (Agmarknet) and adds them to the database,
so the price forecasts always start from recent prices.

1. Get a free API key: https://data.gov.in -> Sign up / Login -> My Account -> "Generate API Key".
2. Put it in the .env file:   DATA_GOV_IN_API_KEY=your_key_here
3. Run (from the project folder, with the virtual environment active):
       python datasets/update_prices.py            # last 14 days
       python datasets/update_prices.py --days 45  # catch up after a longer break
   Run it once a week (or daily) - for example with Windows Task Scheduler or cron.

Notes
 * data.gov.in serves the same Agmarknet records as agmarknet.gov.in. It may block requests from outside India.
 * The daily feed has prices but no arrival quantities; the supply outlook therefore keeps using the newest
   arrival figures that are stored (the page says how old they are).
 * You can also upload a CSV downloaded from agmarknet.gov.in in Admin -> Market Data.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)
os.environ.setdefault("AGRI_SKIP_AUTO_SEED", "1")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=14, help="how many past days to download (default 14)")
    ap.add_argument("--csv", help="import this CSV file instead of downloading (Agmarknet / data.gov.in export)")
    ap.add_argument("--state", help="state for a CSV that has no State column")
    args = ap.parse_args()

    from app import create_app
    from services import market_import

    app = create_app()
    with app.app_context():
        try:
            if args.csv:
                with open(args.csv, "rb") as fh:
                    report = market_import.import_csv(fh, args.state)
            else:
                key = os.getenv("DATA_GOV_IN_API_KEY", "").strip()
                if not key:
                    sys.exit("DATA_GOV_IN_API_KEY is not set in .env - see the instructions at the top of this file.")
                print(f"Downloading the last {args.days} days of mandi prices from data.gov.in ...")
                daily = market_import.fetch_datagovin(key, args.days)
                print(f"Downloaded {len(daily):,} daily records.")
                report = market_import.import_daily(daily, "data.gov.in")
        except market_import.ImportProblem as e:
            sys.exit(f"Nothing imported: {e}")
        for k, v in report.items():
            print(f"  {k.replace('_', ' ')}: {v}")
        print("Done. New forecasts will use these prices immediately.")


if __name__ == "__main__":
    main()
