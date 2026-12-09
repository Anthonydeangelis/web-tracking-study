# Web Tracking Across Nine Websites

A digital humanities class project comparing the tracking domains contacted during a single visit to each of nine shopping, news, and education websites.

## What I found

**News sites contacted the most matched tracking domains in this sample.** They averaged 24 distinct matches per site, compared with 5.3 for shopping and 4.0 for education. NBC News had the highest count at 43.

![Horizontal bar chart of distinct matched tracking domains for the nine sites. NBC News leads with 43.](results/distinct_tracker_domains.png)

| Category | Sites and distinct matched domains | Average |
| --- | --- | ---: |
| Shopping | Amazon (1), Walmart (3), Target (12) | 5.3 |
| News | CNN (4), NBC News (43), ABC News (25) | 24.0 |
| Education | Khan Academy (4), edX (6), Coursera (2) | 4.0 |

**How many domains and how many requests tell different stories.** Walmart and Target each made 135 requests to matched domains. Walmart contacted 3 distinct matched domains and Target contacted 12.

![Horizontal bar chart of requests to matched tracking domains for the nine sites.](results/matched_requests.png)

[Site totals](results/site_summary.csv) · [Request counts by hostname](results/request_domains.csv)

## How I measured it

The Python script opens each homepage in a fresh Playwright browser session, records requests during page load and for 10 seconds after the page's DOM is ready, and leaves cookie banners untouched. It checks request hostnames against the Ad Motivated Tracking, Analytics, and Session Replay categories in DuckDuckGo Tracker Radar.

A match means the browser contacted a listed domain. The data cannot show what personal information was collected. These results describe one visit per site and can vary across runs. Amazon generated only six requests in this run, so its low count should be interpreted with care.

## Run the project

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python scanner.py --output new-results
```

The command writes fresh charts and CSVs to `new-results/`. The saved class-project results are in `results/`. Codex helped explain the Python data structure, implement the scanner, and organize the results.

The included [Tracker Radar dataset](https://github.com/duckduckgo/tracker-radar/blob/main/build-data/static/categorized_trackers.csv) is © 2020 Duck Duck Go, Inc. The dataset and its classifications used in the results are shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
