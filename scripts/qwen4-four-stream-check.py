#!/usr/bin/env python3
"""Verify one near-512K request and three short requests on an isolated Qwen4 trial."""

import json
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path


def memory():
    fields = {}
    with Path("/proc/meminfo").open() as source:
        for line in source:
            key, _, value = line.partition(":")
            if key in {"MemAvailable", "SwapTotal", "SwapFree"}:
                fields[key] = int(value.split()[0])
    return fields["MemAvailable"], fields["SwapTotal"] - fields["SwapFree"]


def sample_requests(client, base):
    with client.open(f"{base}/metrics", timeout=3) as response:
        metrics = response.read().decode()
    return tuple(
        int(re.search(rf"^{name} (\d+)$", metrics, re.MULTILINE).group(1))
        for name in ("tensorfold:requests_running", "tensorfold:requests_waiting")
    )


def run_request(base, model, label, content, code, limit, start_gate):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "max_tokens": limit,
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(
        f"{base}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    output = []
    usage = {}
    first_token = None
    done = False
    start_gate.wait(timeout=10)
    started = time.monotonic()
    with client.open(request, timeout=600) as response:
        for line in response:
            if not line.startswith(b"data: "):
                continue
            payload = line[6:].strip()
            if payload == b"[DONE]":
                done = True
                break
            event = json.loads(payload)
            if event.get("error"):
                raise RuntimeError(f"{label} returned a stream error")
            if event.get("usage"):
                usage = event["usage"]
            for choice in event.get("choices", []):
                piece = choice.get("delta", {}).get("content")
                if piece:
                    if first_token is None:
                        first_token = time.monotonic()
                    output.append(piece)
    if not done or first_token is None or not usage:
        raise RuntimeError(f"{label} did not complete with token usage")
    first_line = "".join(output).strip().partition("\n")[0].strip().strip(chr(96))
    return {
        "request": label,
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
        "first_token_s": round(first_token - started, 2),
        "elapsed_s": round(time.monotonic() - started, 2),
        "exact_recall": first_line == code,
    }


def check(base, model):
    # Each " pebble" encodes as two tokens with the pinned tokenizer.
    padding = " pebble" * (524288 * 47 // 200)
    long_prompt = (
        "Remember the test code LIME-7329. The repeated words are padding.\n"
        f"{padding}\n{padding}\nWhat was the test code? Reply with only the exact code."
    )
    requests = [("long", long_prompt, "LIME-7329", 32)]
    for label, code in enumerate(("AMBER-5714", "JADE-8930", "CORAL-1482"), 1):
        requests.append((
            f"short-{label}",
            f"The test code is {code}. The next words are padding.\n"
            + " pebble" * 2000
            + "\nOn the first line write only the exact test code. Then list numbers 1 to 200, one per line.",
            code,
            512,
        ))

    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    start_gate = threading.Barrier(len(requests) + 1)
    baseline_ram, peak_swap = memory()
    minimum_ram = baseline_ram
    peak_running = peak_waiting = queue_samples = 0
    gib = 1024**2
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        futures = [pool.submit(run_request, base, model, *args, start_gate) for args in requests]
        start_gate.wait(timeout=10)
        pending = set(futures)
        while pending:
            running, waiting = sample_requests(client, base)
            peak_running = max(peak_running, running)
            peak_waiting = max(peak_waiting, waiting)
            queue_samples += waiting > 0
            available, swap = memory()
            minimum_ram = min(minimum_ram, available)
            peak_swap = max(peak_swap, swap)
            _, pending = wait(pending, timeout=0.25)
        results = [future.result() for future in futures]
    passed = (
        peak_running == len(requests)
        and 480000 <= results[0]["prompt_tokens"] < 524288
        and all(row["exact_recall"] for row in results)
    )
    print("QWEN4_FOUR_STREAM_RESULT " + json.dumps({
        "passed": passed,
        "requests": results,
        "peak_running": peak_running,
        "peak_waiting": peak_waiting,
        "queue_samples": queue_samples,
        "baseline_host_ram_available_gib": round(baseline_ram / gib, 2),
        "minimum_host_ram_available_gib": round(minimum_ram / gib, 2),
        "peak_host_swap_used_gib": round(peak_swap / gib, 2),
        "elapsed_s": round(time.monotonic() - started, 2),
    }), flush=True)
    return passed


if __name__ == "__main__":
    raise SystemExit(0 if check(*sys.argv[1:]) else 1)
