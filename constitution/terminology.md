> 当前接口以[数据合同](../docs/DATA_CONTRACT.md)和[核心原则](core_principles.md)为准；本词汇表保留研究概念，不代表相关功能均已实现。

# Terminology
## BSHL Alpha Agent 术语表

---

## A

### Alpha
超额收益，相对于市场基准的超额表现。

### Alpha Thesis
投研假设，关于某个标的为什么可能产生超额收益的核心逻辑。

### ATR
Average True Range，平均真实波动范围，用于衡量价格波动性。

---

## B

### Base Building
筑底，价格在一定范围内横盘整理，可能形成新的上升趋势。

### Breakdown
破位，价格跌破关键支撑位。

### Breakout
突破，价格突破关键阻力位。

### BSHL
历史名称Buy-Sell-High-Low；当前是证据驱动投研与交易准备工具，不是实盘交易系统。

---

## C

### Catalyst
催化剂，可能驱动价格变化的事件或因素。

### Crowded
拥挤，某个标的或主题受到过度关注，可能存在回调风险。

### Confidence
置信度，对某个判断的确定性程度。

---

## D

### Demand
需求侧，产品的市场需求情况。

### DePIN
Decentralized Physical Infrastructure Networks，去中心化物理基础设施网络。

### DeSci
Decentralized Science，去中心化科学。

---

## E

### Evidence
证据，支持或反驳某个判断的事实或数据。

### Evidence Ledger
证据账本，结构化管理所有证据的系统。

### Exhaustion
过热，价格过度上涨，可能即将回调。

---

## F

### Freshness
新鲜度，证据的时效性。

---

## K

### Kill Switch
一票否决，某个条件触发后直接否决整个交易准备。

---

## L

### Liquidity
流动性，资产能够快速买卖而不影响价格的能力。

---

## M

### Macro Liquidity
宏观流动性，整体市场资金充裕程度。

### Market Regime
市场状态，整体市场的风险偏好和趋势状态。

### Margin
毛利率，收入减去成本后的比例。

---

## P

### Pullback
回踩，价格上涨后的小幅下跌，可能是健康的回调。

---

## R

### RWA
Real World Assets，现实世界资产代币化。

### Risk Governor
风控总闸，系统中的最高权限风控模块。

### Risk On/Off
风险偏好上升/下降，市场对风险的偏好程度。

### Rotation
轮动，资金从一个板块流向另一个板块。

---

## S

### Supply Chain Bottleneck
供应链卡点，供应链中供给受限的关键环节。

### Strong Evidence
强证据，来自官方或权威来源的高质量证据。

### Stale Evidence
过期证据，已失去时效性的证据。

---

## T

### Thesis
论题，关于某个标的为什么可能上涨或下跌的完整逻辑。

### Trade Ready
经证据、结构与完整风险门控的研究准备状态；不是订单，也不授权自动交易。

---

## V

### Veto
否决，Risk Governor 的否决决策。

---

## W

### Watchlist
观察池，值得持续关注但尚未满足交易条件的标的。

### Weak Evidence
弱证据，来自非官方或非权威来源的低质量证据。

---

## 输出状态等级

| 状态 | 英文 | 含义 |
|------|------|------|
| 仅研究 | Research Only | 值得研究，暂不交易 |
| 观察池 | Watchlist | 进入观察池，等待条件 |
| 可准备 | Trade Ready | 具备交易准备 |
| 等回踩 | Wait Pullback | 等待回踩确认 |
| 回避 | Avoid | 逻辑不成立或有重大缺陷 |
| 否决 | Veto | 风控否决 |

---

## 证据强度分级

| 强度 | 英文 | 说明 |
|------|------|------|
| 强 | Strong | 公司官方文件、权威报告 |
| 中 | Medium | 权威媒体、行业协会声明 |
| 弱 | Weak | 社媒讨论、分析师推测 |
| 过期 | Stale | 超过 6 个月或被推翻 |

---

## 市场状态

| 状态 | 英文 | 含义 |
|------|------|------|
| 风险开启 | Risk On | 研究关注权重可提高；不自动加仓 |
| 中性 | Neutral | 只做强逻辑强结构 |
| 风险关闭 | Risk Off | 降低研究准备等级或只观察 |
| 拥挤 | Crowded | 防止高位接盘 |
| 轮动 | Rotation | 注意板块切换 |
| 破位 | Breakdown | 风控优先 |

---

## K线结构

| 结构 | 英文 | 含义 |
|------|------|------|
| 筑底 | Base Building | 筑底观察 |
| 突破观察 | Breakout Watch | 突破观察 |
| 确认突破 | Confirmed Breakout | 确认突破 |
| 回踩区 | Pullback Entry Zone | 回踩准备区 |
| 过热 | Exhaustion | 过热 |
| 破位 | Breakdown | 破位 |
| 无交易结构 | No Trade | 没有交易结构 |

---

## 风控决策

| 决策 | 英文 | 含义 |
|------|------|------|
| 通过 | Pass | 通过风控检查 |
| 缩小计划 | Reduce Size | 计划规模需缩小并重新评估；不是自动调仓指令 |
| 仅观察 | Watch Only | 只观察，不交易 |
| 等确认 | Wait Confirmation | 等待进一步确认 |
| 等待 | Wait | 条件失败，等待后重评 |
| 否决 | Veto | 硬风险否决 |

---

## 证据来源类型

| 类型 | 说明 |
|------|------|
| filing | 公司官方文件（10-K, 10-Q, 8-K） |
| transcript | 财报电话会议记录 |
| company_release | 公司新闻稿 |
| industry_report | 行业报告 |
| media | 媒体报道 |
| social | 社交媒体 |

---

## 证据影响对象

| 对象 | 说明 |
|------|------|
| demand | 需求侧判断 |
| supply | 供给侧判断 |
| margin | 毛利率判断 |
| valuation | 估值判断 |
| catalyst | 催化剂判断 |
| risk | 风险判断 |

---

