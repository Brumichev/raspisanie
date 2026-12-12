"""Нагрузочная проверка публичного API на отдельном тестовом стенде."""

import argparse
import json
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen


def request(url):
    started = time.perf_counter()
    try:
        with urlopen(url, timeout=10) as response:
            data = json.load(response)
            if response.status != 200 or not isinstance(data, dict):
                raise ValueError("Некорректный ответ API")
        return (time.perf_counter() - started) * 1000, None
    except Exception as error:
        return (time.perf_counter() - started) * 1000, type(error).__name__


def benchmark(url, concurrency, samples, threshold):
    # Отдельный прогрев не включается в статистику.
    _, error = request(url)
    if error:
        raise RuntimeError(f"Проверка стенда: {error}")
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(request, [url] * samples))
    elapsed = time.perf_counter() - started
    timings = sorted(duration for duration, error in results if error is None)
    errors = [error for _, error in results if error is not None]
    p95 = timings[math.ceil(len(timings) * 0.95) - 1] if timings else None
    return {
        "parallel": concurrency,
        "requests": samples,
        "errors": len(errors),
        "mean_ms": round(statistics.mean(timings), 2) if timings else None,
        "p95_ms": round(p95, 2) if p95 is not None else None,
        "max_ms": round(max(timings), 2) if timings else None,
        "requests_per_second": round(samples / elapsed, 2),
        "over_threshold": sum(duration > threshold for duration in timings),
        "passed": not errors and bool(timings) and max(timings) <= threshold,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--group-id", type=int, required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--room", required=True)
    parser.add_argument("--threshold-ms", type=float, default=250)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--parallel", type=int, nargs="+", default=[10, 25, 50])
    args = parser.parse_args()
    if (
        not 1 <= args.samples <= 1000
        or not all(1 <= workers <= 50 and workers <= args.samples for workers in args.parallel)
        or args.threshold_ms <= 0
    ):
        parser.error("Некорректные параметры нагрузки")
    base = args.base_url.rstrip("/")
    if urlsplit(base).scheme not in {"http", "https"}:
        parser.error("Требуется HTTP(S)-адрес отдельного тестового стенда")
    scenarios = {
        "schedule": "/api/v1/schedule?"
        + urlencode(
            {"group_id": args.group_id, "date_from": args.date, "date_to": args.date}
        ),
        "room": "/api/v1/rooms?" + urlencode({"query": args.room}),
    }
    results = [
        {"scenario": name, **benchmark(base + path, workers, args.samples, args.threshold_ms)}
        for name, path in scenarios.items()
        for workers in args.parallel
    ]
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(result["passed"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
