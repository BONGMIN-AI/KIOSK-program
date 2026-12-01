"""Summarize face detector CSV logs into a slide-ready SVG and summary CSV."""
from __future__ import annotations

import argparse
import csv
import html
import statistics
from collections import defaultdict
from pathlib import Path


def summarize(paths):
    groups = defaultdict(list)
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                groups[(row["condition"], row["detector"])].append(row)
    result = []
    for (condition, detector), rows in sorted(groups.items()):
        latencies = [float(row["latency_ms"]) for row in rows]
        truth = [row for row in rows if row["ground_truth_count"] in ("0", "1", "2")]
        misses = sum(int(row["count"]) < int(row["ground_truth_count"]) for row in truth)
        extras = sum(int(row["count"]) > int(row["ground_truth_count"]) for row in truth)
        ordered = sorted(latencies)
        result.append({"condition": condition, "detector": detector, "frames": len(rows),
                       "labeled_frames": len(truth), "miss_frames": misses, "extra_frames": extras,
                       "mean_ms": round(statistics.mean(latencies), 2),
                       "p95_ms": round(ordered[max(0, int(.95 * len(ordered)) - 1)], 2),
                       "mean_fps": round(statistics.mean(float(row["frame_fps"]) for row in rows), 2)})
    return result


def svg_chart(rows):
    width = 1500
    row_h = 92
    height = 250 + len(rows) * row_h
    max_ms = max((row["p95_ms"] for row in rows), default=1)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#fffdf9"/>',
             '<text x="65" y="78" font-family="Malgun Gothic,Arial" font-size="42" font-weight="700" fill="#3d220f">얼굴 검출기 처리 시간 비교</text>',
             '<text x="65" y="120" font-family="Malgun Gothic,Arial" font-size="21" fill="#756557">막대는 프레임당 평균 ms, 오른쪽 숫자는 95백분위 ms · 낮을수록 빠름</text>']
    for i, row in enumerate(rows):
        y = 190 + i * row_h
        label = html.escape(f'{row["condition"]} / {row["detector"]}')
        color = "#b77942" if row["detector"] == "YuNet" else "#366e8c"
        bar = max(3, int(650 * row["mean_ms"] / max_ms))
        parts += [f'<text x="65" y="{y + 29}" font-family="Malgun Gothic,Arial" font-size="22" fill="#3d220f">{label}</text>',
                  f'<rect x="560" y="{y}" width="{bar}" height="42" rx="7" fill="{color}"/>',
                  f'<text x="{590 + bar}" y="{y + 30}" font-family="Malgun Gothic,Arial" font-size="22" fill="#3d220f">평균 {row["mean_ms"]} / p95 {row["p95_ms"]}</text>',
                  f'<text x="65" y="{y + 62}" font-family="Malgun Gothic,Arial" font-size="18" fill="#756557">정답 표시 {row["labeled_frames"]}프레임 · 미검출 {row["miss_frames"]} · 추가 검출 {row["extra_frames"]}</text>']
    parts.append('</svg>')
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("logs", type=Path, nargs="+", help="detections.csv 파일 여러 개")
    parser.add_argument("--output", type=Path, required=True, help="결과 폴더")
    args = parser.parse_args()
    rows = summarize(args.logs)
    if not rows:
        raise SystemExit("로그에 데이터가 없습니다")
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "summary.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (args.output / "latency_chart.svg").write_text(svg_chart(rows), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
