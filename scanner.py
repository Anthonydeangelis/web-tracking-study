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
    title = ""
    final_url = ""
    context = browser.new_context()
    try:
        page = context.new_page()
        page.on("request", lambda request: request_urls.append(request.url))
        response = page.goto(url, wait_until="domcontentloaded")
        status = response.status if response else None
        page.wait_for_timeout(wait_ms)
        title, final_url = page.title(), page.url
        error = f"HTTP {status}" if status and status >= 400 else ""
        if not error and (
            any(word in title.lower() for word in ("robot check", "captcha", "access denied", "just a moment", "pardon our interruption"))
            or "captcha" in urlsplit(final_url).path.lower()
            or page.locator("input#captchacharacters, form[action*='validateCaptcha']").count()
        ):
            error = "Possible challenge page"
    except Error as exc:
        error = str(exc).splitlines()[0]
    finally:
        context.close()

    return request_urls, error, title, final_url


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
        site = {"category": scan["category"], "website": scan["website"], "round": scan["round"]}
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
            "page_title": scan["page_title"], "final_url": scan["final_url"],
        })

    pd.DataFrame(details, columns=[
        "category", "website", "round", "hostname", "request_count", "tracker_domain",
        "tracking_categories", "classification",
    ]).to_csv(output / "request_domains.csv", index=False)
    summary = pd.DataFrame(summaries)
    summary.to_csv(output / "visit_summary.csv", index=False)
    return summary


def write_findings(summary, output):
    successful = summary[summary["error"] == ""]
    site_keys = ["category", "website"]
    sites = summary.groupby(site_keys, sort=False).size().rename("attempted_visits").to_frame()
    averages = successful.groupby(site_keys, sort=False).agg(
        valid_visits=("round", "size"),
        distinct_tracker_domains=("distinct_tracker_domains", "mean"),
        min_domains=("distinct_tracker_domains", "min"),
        max_domains=("distinct_tracker_domains", "max"),
        matched_requests=("matched_requests", "mean"),
        min_requests=("matched_requests", "min"),
        max_requests=("matched_requests", "max"),
    )
    sites = sites.join(averages).reset_index()
    sites["valid_visits"] = sites["valid_visits"].fillna(0).astype(int)
    sites.to_csv(output / "site_summary.csv", index=False, float_format="%.2f")
    comparable = sites[sites["valid_visits"] > 0]
    lines = [
        "# Web tracking results", "",
        "Each site was visited in a fresh browser context with the cookie banner left untouched.",
        "Site averages exclude failed visits and detected challenge pages. Category averages "
        "give each site with a valid visit equal weight.",
        "The scanner matched request hostnames against selected Tracker Radar categories.",
        "Matches show contact with a listed domain. Unclassified requests may still involve "
        "tracking, and a match alone cannot establish what data was collected.", "",
    ]
    for category in WEBSITES:
        group = comparable[comparable["category"] == category]
        if group.empty:
            lines.append(f"- {category}: no successful visits.")
            continue
        average = group["distinct_tracker_domains"].mean()
        lines.append(f"- {category}: {average:.1f} matched domains per site on average "
                     f"across {len(group)} sites and {group['valid_visits'].sum()} valid visits.")
    if not comparable.empty:
        maximum = comparable["distinct_tracker_domains"].max()
        leaders = comparable.loc[comparable["distinct_tracker_domains"] == maximum, "website"]
        lines.extend(["", f"Highest site average: {maximum:.1f} distinct matched domains "
                      f"({', '.join(leaders)})."])
    for row in summary[summary["error"] != ""].itertuples():
        lines.append(f"- Excluded from comparisons: round {row.round}, {row.website} ({row.error})")
    (output / "findings.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if successful.empty:
        return

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [f"{row.category} · {urlsplit(row.website).hostname} ({row.valid_visits}/{row.attempted_visits})"
              for row in comparable.itertuples()]
    for column, low, high, title in (
        ("distinct_tracker_domains", "min_domains", "max_domains", "Distinct matched tracker domains"),
        ("matched_requests", "min_requests", "max_requests", "Requests to matched tracker domains"),
    ):
        figure, axis = plt.subplots(figsize=(10, 5))
        bars = axis.barh(labels, comparable[column])
        for bar, minimum, maximum in zip(bars, comparable[low], comparable[high]):
            center = bar.get_y() + bar.get_height() / 2
            axis.hlines(center, minimum, maximum, color="black")
            axis.plot([minimum, maximum], [center, center], "|", color="black")
        axis.margins(x=0.15)
        axis.set_xlabel(f"{title} per visit")
        axis.set_title("Bars show averages · lines show lowest to highest observed counts")
        axis.invert_yaxis()
        figure.tight_layout()
        figure.savefig(output / f"{column}.png", dpi=160)
        plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description="Compare tracking domains across nine websites")
    parser.add_argument("--output", type=Path, default=Path("results-five-rounds"))
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--tracker-csv", type=Path, help="Use a local Tracker Radar CSV")
    parser.add_argument("--headed", action="store_true", help="Show browser windows")
    parser.add_argument("--wait-ms", type=int, default=10_000)
    args = parser.parse_args()
    if args.wait_ms < 0:
        parser.error("--wait-ms must be nonnegative")
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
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
            for round_number in range(1, args.rounds + 1):
                for category, websites in WEBSITES.items():
                    for website in websites:
                        print(f"Round {round_number}/{args.rounds} · {category}: {website}", flush=True)
                        requests, error, title, final_url = scan_site(browser, website, args.wait_ms)
                        network_requests.append({
                            "category": category, "website": website, "round": round_number,
                            "requests": requests, "error": error, "page_title": title, "final_url": final_url,
                        })
                        print(f"  {len(requests)} requests · {error or title}", flush=True)
        finally:
            browser.close()

    summary = summarize(network_requests, trackers, args.output)
    write_findings(summary, args.output)
    print(f"Results saved in {args.output}")


if __name__ == "__main__":
    main()
