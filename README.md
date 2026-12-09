# Web Tracking Across Nine Websites

A digital humanities class project comparing the tracking domains contacted across **45 homepage visits** to nine shopping, news, and education websites.

## What I found

**News sites contacted the most matched tracking domains in this sample.** They averaged 22.4 distinct matches per visit, compared with 16.3 for shopping and 3.9 for education. NBC News had the highest site average at 37.8, with counts ranging from 34 to 50.

![Average distinct matched tracking domains per visit, with ranges for all nine sites.](results-five-rounds/distinct_tracker_domains.png)

| Category | Sites and average distinct matched domains | Category average |
| --- | --- | ---: |
| Shopping | Amazon (34), Walmart (3), Target (12) | 16.3 |
| News | CNN (4), NBC News (37.8), ABC News (25.4) | 22.4 |
| Education | Khan Academy (3.6), edX (6), Coursera (2) | 3.9 |

**How many domains and how many requests tell different stories.** Walmart and Target averaged about 135 and 133 requests to matched domains, respectively. Walmart contacted 3 distinct matched domains per visit and Target contacted 12.

![Average requests to matched tracking domains per visit, with ranges for all nine sites.](results-five-rounds/matched_requests.png)

[Site averages](results-five-rounds/site_summary.csv) · [Individual visits](results-five-rounds/visit_summary.csv) · [Request counts by hostname](results-five-rounds/request_domains.csv)

## How I measured it

The Python script visits each homepage once per round for five rounds. It opens a fresh Playwright browser context for every visit, records requests during page load and for 10 seconds after the page's DOM is ready, and leaves cookie banners untouched. It checks request hostnames against the Ad Motivated Tracking, Analytics, and Session Replay categories in DuckDuckGo Tracker Radar. All 45 visits were included in the averages.

A match means the browser contacted a listed domain. The data cannot show what personal information was collected. In the original single-visit pilot, Amazon generated only six requests. In the five-round study, it generated 231–264 requests per visit and contacted 34 matched domains every time. The pilot is stored separately in `results/`.

## Run the project

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python scanner.py --tracker-csv results/categorized_trackers.csv --output new-results
```

The command writes fresh charts and CSVs to `new-results/`. The saved five-round results are in `results-five-rounds/`. Codex helped explain the Python data structure, implement the scanner, and organize the results.

The included [Tracker Radar dataset](https://github.com/duckduckgo/tracker-radar/blob/main/build-data/static/categorized_trackers.csv) is © 2020 Duck Duck Go, Inc. The dataset and its classifications used in the results are shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
