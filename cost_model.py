"""模型选型成本测算模板。

输入月调用量与 token 分布，输出各候选模型月成本对照。
价格来自 models.json（2026-12 核查，使用前复核官方定价页）。

用法示例：
  python cost_model.py --calls 100000 --input-tokens 3000 --output-tokens 800
  python cost_model.py --calls 1000000 --input-tokens 2000 --output-tokens 500 --cache-hit-rate 0.6 --batch-rate 0.3
"""
import argparse
import json


def monthly_cost(model, calls, in_tok, out_tok, cache_hit_rate=0.0, batch_rate=0.0):
    cache_price = model.get("cache_read")
    if cache_price is None:
        cache_hit_rate = 0.0
        cache_price = model["input"]
    eff_input = model["input"] * (1 - cache_hit_rate) + cache_price * cache_hit_rate
    cost = calls * (in_tok * eff_input + out_tok * model["output"]) / 1e6
    # Batch 普遍 5 折（Anthropic/OpenAI/Google 均有 Batch -50%）
    cost *= (1 - batch_rate) + batch_rate * 0.5
    return cost


def main():
    p = argparse.ArgumentParser(description="模型月成本测算")
    p.add_argument("--calls", type=int, default=100_000, help="月调用次数")
    p.add_argument("--input-tokens", type=int, default=3000, help="单次平均输入 token")
    p.add_argument("--output-tokens", type=int, default=800, help="单次平均输出 token（含思考）")
    p.add_argument("--cache-hit-rate", type=float, default=0.0, help="输入缓存命中率 0~1")
    p.add_argument("--batch-rate", type=float, default=0.0, help="走 Batch 的调用占比 0~1（5 折）")
    args = p.parse_args()

    data = json.load(open("models.json"))
    rows = []
    for m in data["models"]:
        c = monthly_cost(m, args.calls, args.input_tokens, args.output_tokens,
                         args.cache_hit_rate, args.batch_rate)
        rows.append((c, m))
    rows.sort(key=lambda x: x[0])

    print(f"月调用 {args.calls:,} 次 · 单次输入 {args.input_tokens} / 输出 {args.output_tokens} token"
          f" · 缓存命中率 {args.cache_hit_rate:.0%} · Batch 占比 {args.batch_rate:.0%}\n")
    print(f"{'模型':32s} {'档位':10s} {'月成本 USD':>12s} {'单次成本':>10s} {'相对最便宜':>10s}")
    base = rows[0][0]
    for c, m in rows:
        print(f"{m['name']:32s} {m['tier']:10s} {c:12,.2f} {c/args.calls:10.4f} {c/base:9.1f}x")


if __name__ == "__main__":
    main()
