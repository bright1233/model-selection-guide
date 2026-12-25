"""量化分析：任务分级 + 大小模型混用（路由/级联）的成本-质量权衡。

假设明示（均为可调参数，不是实测结论）：
- 流量按难度分三级：简单 70% / 中等 20% / 困难 10%（典型生产分布假设）
- 单次 token：输入 3000 / 输出 800
- 各档模型在各级任务上的成功率假设见 SUCCESS 表（需用自有评测集替换）
- 策略：全大模型 / 全中模型 / 全小模型 / 路由（按级分派）/ 级联（小先答，失败升级）
价格取 models.json 代表模型：大=Claude Opus 5.6，中=Claude Sonnet 5.6，小=Claude Haiku 5.5。
"""
import json

CALLS = 100_000
IN_TOK, OUT_TOK = 3000, 800
MIX = {"easy": 0.70, "medium": 0.20, "hard": 0.10}
SUCCESS = {  # 假设成功率：行=模型档位，列=任务难度
    "flagship": {"easy": 0.99, "medium": 0.95, "hard": 0.85},
    "mid":      {"easy": 0.98, "medium": 0.90, "hard": 0.70},
    "small":    {"easy": 0.95, "medium": 0.75, "hard": 0.40},
}
MODELS = {m["name"]: m for m in json.load(open("models.json"))["models"]}
TIER_MODEL = {"flagship": "Claude Opus 5.6", "mid": "Claude Sonnet 5.6", "small": "Claude Haiku 5.5 (≤100K)"}


def per_call(tier):
    m = MODELS[TIER_MODEL[tier]]
    return (IN_TOK * m["input"] + OUT_TOK * m["output"]) / 1e6


def evaluate(name, plan):
    """plan: dict difficulty -> list of tiers tried in order (cascade)."""
    cost = quality = 0.0
    for diff, share in MIX.items():
        tiers = plan[diff]
        # 级联：前一档失败才调用下一档；成功率按独立假设合并
        fail = 1.0
        for t in tiers:
            cost += share * fail * per_call(t)
            fail *= 1 - SUCCESS[t][diff]
        quality += share * (1 - fail)
    print(f"{name:28s} 月成本 ${cost*CALLS:9,.0f}  预期成功率 {quality:.3f}  "
          f"每成功任务 ${cost/quality:.4f}")
    return cost * CALLS, quality


if __name__ == "__main__":
    print(f"月调用 {CALLS:,} · 输入 {IN_TOK}/输出 {OUT_TOK} token · 难度分布 {MIX}\n")
    base = evaluate("全大模型", {d: ["flagship"] for d in MIX})
    evaluate("全中模型", {d: ["mid"] for d in MIX})
    evaluate("全小模型", {d: ["small"] for d in MIX})
    evaluate("路由：简单小/中等中/困难大",
             {"easy": ["small"], "medium": ["mid"], "hard": ["flagship"]})
    evaluate("级联：小→中→大（失败升级）",
             {d: ["small", "mid", "flagship"] for d in MIX})
    evaluate("级联：中→大（失败升级）",
             {d: ["mid", "flagship"] for d in MIX})
    print("\n注：成功率为假设值，结论方向（混用大幅降本、质量损失小）与 FrugalGPT/RouteLLM")
    print("公开结果一致，但具体数字必须用自有评测集校准后才可用于预算。")
