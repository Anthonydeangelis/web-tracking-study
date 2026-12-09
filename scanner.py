import argparse
import csv
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

import pandas as pd
from playwright.sync_api import Error, sync_playwright


WEBSITES = {
    "Shopping": ("https://www.amazon.com/", "https://www.walmart.com/", "https://www.target.com/"),
    "News": ("https://www.cnn.com/", "https://www.nbcnews.com/", "https://abcnews.go.com/"),
    "Education": ("https://www.khanacademy.org/", "https://www.edx.org/", "https://www.coursera.org/"),
}
TRACKER_CSV = (
    "https://raw.githubusercontent.com/duckduckgo/tracker-radar/main/"
    "build-data/static/categorized_trackers.csv"
)
TRACKING_CATEGORIES = ("Ad Motivated Tracking", "Analytics", "Session Replay")


def scan_site(browser, url, wait_ms):
    request_urls = []
    context = browser.new_context()
    try:
        page = context.new_page()
        page.on("request", lambda request: request_urls.append(request.url))
        response = page.goto(url, wait_until="domcontentloaded")
        status = response.status if response else None
        page.wait_for_timeout(wait_ms)
        error = f"HTTP {status}" if status and status >= 400 else ""
    except Error as exc:
        error = str(exc).splitlines()[0]
    finally:
        context.close()

    return request_urls, error


def load_trackers(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"domain", *TRACKING_CATEGORIES}.issubset(reader.fieldnames or []):
            raise ValueError("Expected the Tracker Radar categorized_trackers.csv header")
        trackers = {}
        for row in reader:
            categories = [category for category in TRACKING_CATEGORIES if row[category].strip() == "1"]
            if categories:
                trackers[row["domain"].strip().lower()] = ", ".join(categories)
        return trackers


def match_tracker(hostname, trackers):
    # Try the full hostname first, then remove one subdomain label at a time.
    while hostname:
        if hostname in trackers:
            return hostname
        hostname = hostname.partition(".")[2]
    return ""


def summarize(network_requests, trackers, output):
    details = []
    summaries = []
    for scan in network_requests:
        hosts = Counter((urlsplit(url).hostname or "").lower().rstrip(".") for url in scan["requests"])
        hosts.pop("", None)
        matched_domains = set()
        matched_requests = 0
        site = {"category": scan["category"], "website": scan["website"]}
        for hostname, count in sorted(hosts.items()):
            domain = match_tracker(hostname, trackers)
            if domain:
                matched_domains.add(domain)
                matched_requests += count
            details.append({
                **site, "hostname": hostname, "request_count": count,
                "tracker_domain": domain, "tracking_categories": trackers.get(domain, ""),
                "classification": "matched" if domain else "unclassified",
            })
        summaries.append({
            **site, "total_requests": len(scan["requests"]), "matched_requests": matched_requests,
            "distinct_tracker_domains": len(matched_domains), "error": scan["error"],
        })

    pd.DataFrame(details, columns=[
        "category", "website", "hostname", "request_count", "tracker_domain",
        "tracking_categories", "classification",
    ]).to_csv(output / "request_domains.csv", index=False)
    summary = pd.DataFrame(summaries)
    summary.to_csv(output / "site_summary.csv", index=False)
    return summary


def write_findings(summary, output):
    successful = summary[summary["error"] == ""]
    lines = [
        "# Web tracking results", "",
        "Each site was visited in a fresh browser context with the cookie banner left untouched.",
        "The scanner matched request hostnames against selected Tracker Radar categories.",
        "Matches show contact with a listed domain. Unclassified requests may still involve "
        "tracking, and a match alone cannot establish what data was collected.", "",
    ]
    for category in WEBSITES:
        sites = successful[successful["category"] == category]
        if sites.empty:
            lines.append(f"- {category}: no successful visits.")
            continue
        average = sites["distinct_tracker_domains"].mean()
        lines.append(f"- {category}: {average:.1f} matched domains per site on average "
                     f"across {len(sites)} successful visits.")
    if not successful.empty:
        maximum = successful["distinct_tracker_domains"].max()
        leaders = successful.loc[successful["distinct_tracker_domains"] == maximum, "website"]
        lines.extend(["", f"Highest observed count: {maximum} distinct matched domains "
                      f"({', '.join(leaders)})."])
    for row in summary[summary["error"] != ""].itertuples():
        lines.append(f"- Excluded from comparisons: {row.website} ({row.error})")
    (output / "findings.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if successful.empty:
        return

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [f"{row.category} · {urlsplit(row.website).hostname}"
              for row in successful.itertuples()]
    for column, title in (
        ("distinct_tracker_domains", "Distinct matched tracker domains"),
        ("matched_requests", "Requests to matched tracker domains"),
    ):
        figure, axis = plt.subplots(figsize=(10, 5))
        bars = axis.barh(labels, successful[column])
        axis.bar_label(bars, padding=3)
        axis.margins(x=0.15)
        axis.set_xlabel(title)
        axis.invert_yaxis()
        figure.tight_layout()
        figure.savefig(output / f"{column}.png", dpi=160)
        plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description="Compare tracking domains across nine websites")
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--tracker-csv", type=Path, help="Use a local Tracker Radar CSV")
    parser.add_argument("--headed", action="store_true", help="Show browser windows")
    parser.add_argument("--wait-ms", type=int, default=10_000)
    args = parser.parse_args()
    if args.wait_ms < 0:
        parser.error("--wait-ms must be nonnegative")
    args.output.mkdir(parents=True, exist_ok=True)
    tracker_path = args.tracker_csv or args.output / "categorized_trackers.csv"
    if args.tracker_csv is None and not tracker_path.exists():
        with urlopen(TRACKER_CSV, timeout=30) as response:
            tracker_path.write_bytes(response.read())
    trackers = load_trackers(tracker_path)

    network_requests = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed)
        try:
            for category, websites in WEBSITES.items():
                for website in websites:
                    print(f"Scanning {category}: {website}", flush=True)
                    requests, error = scan_site(browser, website, args.wait_ms)
                    network_requests.append({
                        "category": category, "website": website,
                        "requests": requests, "error": error,
                    })
                    if error:
                        print(f"  {error}", flush=True)
        finally:
            browser.close()

    summary = summarize(network_requests, trackers, args.output)
    write_findings(summary, args.output)
    print(f"Results saved in {args.output}")


if __name__ == "__main__":
    main()
