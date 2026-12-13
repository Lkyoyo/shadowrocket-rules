# Shadowrocket Rules

自动同步并将 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat)（`meta` 分支）规则转换为 Shadowrocket 原生 `DOMAIN-SET` 与 `RULE-SET` 格式。

## 目录结构

```text
.
├── .github/workflows/sync-shadowrocket.yml  # 每日自动同步工作流
├── scripts/sync_shadowrocket.py             # 规则拉取、转换与校验脚本
└── shadowrocket/
    ├── domain/                              # 17 个 DOMAIN-SET 域名规则集
    └── ip/                                  # 5 个 RULE-SET IP CIDR 规则集
```

## 自动同步与校验

- **GitHub Actions 自动同步**：每天 UTC `02:00`（`0 2 * * *`）定时运行，也支持通过 `workflow_dispatch` 手动触发。工作流运行 `python scripts/sync_shadowrocket.py --proxy ""` 拉取并校验全部规则，若 `shadowrocket/` 目录存在变更则由 `github-actions[bot]` 自动提交并推送到 `main`。
- **本地运行**：
  - 直连同步并校验：`python scripts/sync_shadowrocket.py --proxy ""`
  - 指定代理同步并校验：`python scripts/sync_shadowrocket.py --proxy http://127.0.0.1:7897`
  - 仅校验现有规则文件：`python scripts/sync_shadowrocket.py --verify-only`

## 订阅地址清单

### DOMAIN-SET（`shadowrocket/domain/`，共 17 个）

| 规则文件 | 上游来源 | Raw 订阅地址 |
| --- | --- | --- |
| `private.list` | `geosite/private` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/private.list` |
| `category-ads-all.list` | `geosite/category-ads-all` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/category-ads-all.list` |
| `cn.list` | `geosite/cn` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/cn.list` |
| `scholar-noncn.list` | `geosite/category-scholar-!cn` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/scholar-noncn.list` |
| `ai-noncn.list` | `geosite/category-ai-!cn` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/ai-noncn.list` |
| `apple.list` | `geosite/apple` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/apple.list` |
| `youtube.list` | `geosite/youtube` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/youtube.list` |
| `google.list` | `geosite/google` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/google.list` |
| `meta.list` | `geosite/meta` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/meta.list` |
| `paypal.list` | `geosite/paypal` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/paypal.list` |
| `cloudflare.list` | `geosite/cloudflare` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/cloudflare.list` |
| `reddit.list` | `geosite/reddit` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/reddit.list` |
| `category-ecommerce.list` | `geosite/category-ecommerce` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/category-ecommerce.list` |
| `stripe.list` | `geosite/stripe` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/stripe.list` |
| `telegram.list` | `geosite/telegram` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/telegram.list` |
| `x.list` | `geosite/x` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/x.list` |
| `microsoft.list` | `geosite/microsoft` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/domain/microsoft.list` |

### RULE-SET（`shadowrocket/ip/`，共 5 个）

| 规则文件 | 上游来源 | Raw 订阅地址 |
| --- | --- | --- |
| `private.list` | `geoip/private` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/ip/private.list` |
| `cn.list` | `geoip/cn` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/ip/cn.list` |
| `telegram.list` | `geoip/telegram` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/ip/telegram.list` |
| `google.list` | `geoip/google` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/ip/google.list` |
| `cloudflare.list` | `geoip/cloudflare` | `https://raw.githubusercontent.com/Lkyoyo/shadowrocket-rules/main/shadowrocket/ip/cloudflare.list` |
