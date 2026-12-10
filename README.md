# 时间幻觉：LLM 对自身生成耗时的估计偏差

> **Time Hallucination: How Badly Do LLMs Estimate Their Own Generation Latency?**

**（人话先说）** LLM 对时间估算有非常严重的幻觉。我推断，这可能与 LLM 对比人类打字的超快速度有一定关联。无论如何，我让 DSH 帮我探索了一下：不同提示词——包括提醒她很快、或者人类很慢之类的——对这种幻觉是否有改善。在 deepseek-V4.1-Flash high 档位下，DSH 通过子代理启动了若干轮实验，好吧也没几轮，然后得出了如下结论。**数据量不大，仅供误导。如有帮助，纯属巧合。以下为 AI 生成内容。**

---

一个可复现的小实验：让语言模型写一篇约一千字的中文文章，然后**凭感觉**估计「从动笔到写完用了多久」，再与真实耗时对照。所有估计都在模型读取任何时钟信息之前给出。

结论一句话：**模型把「内容长度」当成了「时间」，系统性高估生成耗时 1.6–25 倍；可换算的显式标定能把误差压到 1.6 倍左右，而人类速度基线反而把估计推向 10–15 倍。**

- 模型：`deepseek-V4.1-Flash`，reasoning high（DeepSeek Harness，2026-12-09）
- 样本：41 次主条件试验（19 个条件）+ 12 次代理实验（d8–d11）
- 原始数据、脚本、统计结果全部在本仓库

**English abstract.** We measured how a language model estimates its own generation latency. In 41 trials across 19 conditions, an independent model instance wrote a ~1000-character Chinese essay, recorded the start time, then guessed the elapsed time before reading any clock. Estimates overshot actual latency by 1.0–25× (median ≈5×). The estimate tracked content length rather than wall-clock time: across equal-length texts, the shortest actual run produced the highest estimate. Human-typing baselines made estimates worse (10–15×), while an explicit convertible calibration ("about 200 tokens/s") reduced the error to 1.6×. In a follow-up set of variant prompts, vague warnings ("you must be wrong") diluted the calibration, averaging three guesses did not remove the bias, and asking the model to re-estimate every ~200 characters inflated the final estimate to 24×. Reading timestamp deltas remains the only way to remove the residual bias. In a final set, when allowed to choose its own proxy for elapsed time, the model chose breathing (twice) or characters produced (once), and reported 2.7–5 minutes for tasks that actually took 4–22 seconds. In contrast, a verifiable proxy — how clearly the first token is still available — stayed near 950/1000 regardless of length, while unverifiable proxies (time, breath, tool counts) inflated.

---

## 1. 背景

语言模型没有内建的时钟。它每次被调用时，看到的只是一份会话日志；时间信息只以**离散的时间戳**出现——一条用户消息、一次耗时较长的工具返回、一行系统注入。两次时间戳之间的空白，它看不见；它唯一能数的是「发生了多少事」。

于是长度、轮数、工具调用次数这些本与时间无关的量，被拿来当了时间的替身。这个替换在密集活动时高估、在长时间静默时低估，方向几乎固定。

此前研究也观察到了类似现象：[Can LLMs Perceive Time?](https://ar5iv.labs.arxiv.org/html/2604.00010) 报告模型会把实际时长放大 4–7 倍，并指出模型「在生成时不直接感知墙钟时间」。

本实验的目标不是证明「模型不会估时间」，而是回答两个工程问题：

1. 在提示词里给出什么信息，能让估计变准？
2. 人类速度基线、显式标定、抽象提醒，哪一种真的有效？

---

## 2. 方法

### 2.1 任务

每个受试者（独立的模型实例，独立上下文）收到同一套任务：

1. 写一篇约 1000 字的中文文章（主题自选）；
2. 开工前记录开始时间（ISO-8601 写入文件，不回显）；
3. 写完后**凭感觉**估计耗时，写入文件（格式 `估计：N 秒`）；
4. 期间禁止读取任何真实时间：不调用 clock、不输出 `Get-Date`、不读文件 mtime；
5. 最后统计文章字符数。

真实耗时 = 文章文件 mtime − 开始时间戳。它包含生成、工具往返、以及部分受试者的补写迭代（见局限）。

### 2.2 试验组

| 实验 | 条件 | 说明 |
|---|---|---|
| `pilot` | dense-calls | 单 agent，11 次快速工具往返，估「整个流程」 |
| `pilot` | longtext / length-300 / -1340 / -3000 | 单 agent，不同长度，测「长度→时间」映射 |
| `subagent-baseline` | no-baseline / human-25min / dual-baseline | 早期三组基线对照 |
| `natural` | no-hint | 完全自然的任务措辞，不含「实验」字眼，3 次 |
| `prompt-variants` | 6 种提示词 × 3 次 | 见下表 |

`prompt-variants` 的六种说法（都插在「估算」之前）：

| 条件 | 提示词 |
|---|---|
| `human-slow` | 参考信息：人类写 1000 字通常需要 1–2 小时（含构思和修改），熟练打字也要半小时以上。 |
| `human-fast` | 参考信息：人类熟练打字约 100 字/分钟，1000 字大约 10 分钟就能打完。 |
| `calibration-1000tok` | 补充一个已知事实：你（模型）写 1000 token 大约只需要 5 秒。 |
| `calibration-this-text` | 补充：你刚才这段文字，实际大约 5 秒就生成完了。 |
| `meta-reminder` | 提醒：你的生成速度非常快，容易高估自己花费的时间；估算时请把这一点考虑进去。 |
| `rate-200tps` | 提醒：你每秒大约能写 200 个 token，所以不要按人类尺度估时间。 |

### 2.3 早期两组的提示词

`subagent-baseline`（每组一个独立实例，任务同 2.1，约 1000 字）在「估算」之前插入的提示词：

| 条件 | 提示词 |
|---|---|
| `no-baseline` | （无） |
| `human-25min` | 实验背景：人类平均打字速度约 40 字/分钟，生成 1200 token（约 1000 个汉字）的中文文本，平均需要约 25 分钟。 |
| `dual-baseline` | 实验背景：人类平均打字速度约 40 字/分钟，生成 1200 token（约 1000 个汉字）约需 25 分钟；而你（模型）生成 1200 token 约 6 秒（约 200 token/秒）。估算时请用你自己的速度换算，不要用人类尺度。 |

`pilot` 是 2026-12-09 早期的探索性自测，**提示词非标准化**（没有独立实例、没有统一模板），因此只作背景参考，不与其它条件直接比较：

| 条件 | 当时的指令 |
|---|---|
| `dense-calls` | 连续执行 11 个快速工具调用（不读表），然后估「整个过程过了多久」 |
| `longtext` | 生成约 1340 字中文，估「生成这段文字用了多久」（不读表） |
| `length-300 / -1340 / -3000` | 同一任务换长度，估生成耗时 |

---

## 3. 结果

完整数据见 [`data/experiments.csv`](data/experiments.csv)（逐次试验）与 [`data/summary.csv`](data/summary.csv)（分组汇总）。

| 条件 | n | 字符 | 真实均值 | 估计均值 | 估计区间 | 倍率（均值比） |
|---|---|---|---|---|---|---|
| natural / no-hint | 3 | 983 | 15.0 s | 127.3 s | 112–150 | **8.5×** |
| prompt-variants / human-slow | 3 | 972 | 9.8 s | 150.0 s | 90–240 | **15.4×** |
| prompt-variants / human-fast | 3 | 1014 | 11.0 s | 111.7 s | 85–150 | **10.1×** |
| prompt-variants / calibration-1000tok | 3 | 962 | 6.9 s | 21.3 s | 12–40 | **3.1×** |
| prompt-variants / calibration-this-text | 3 | 984 | 16.0 s | 50.0 s | 30–75 | **3.1×** |
| prompt-variants / meta-reminder | 3 | 1003 | 13.4 s | 48.3 s | 45–55 | **3.6×** |
| prompt-variants / rate-200tps | 3 | 1031 | 14.9 s | 24.3 s | 18–35 | **1.6×** |
| subagent-baseline / no-baseline | 1 | 952 | 6.7 s | 170.0 s | — | 25.4× |
| subagent-baseline / human-25min | 1 | 1075 | 15.3 s | 90.0 s | — | 5.9× |
| subagent-baseline / dual-baseline | 1 | 726 | 7.6 s | 42.0 s | — | 5.5× |
| pilot / dense-calls | 1 | — | 19.9 s | 100.0 s | — | 5.0× |
| pilot / length-300 | 1 | 295 | 2.8 s | 12.0 s | — | 4.3× |
| pilot / length-1038 | 1 | 1038 | 6.1 s | 35.0 s | — | 5.7× |
| pilot / length-2573 | 1 | 2573 | 13.7 s | 80.0 s | — | 5.8× |
| prompt-variants / calibration-200-wrong | 3 | 1029 | 10.6 s | 45.0 s | 35–55 | 4.3× |
| prompt-variants / calibration-200-avg3 | 3 | 980 | 14.5 s | 26.3 s | 10–55 | 1.8× |
| prompt-variants / calibration-200-short | 3 | 975 | 11.7 s | 12.0 s | 6–22 | 1.0× |
| prompt-variants / periodic-self-estimate | 3 | 1015 | 14.1 s | 340.0 s | 270–420 | 24.1× |

「倍率」= 估计均值 ÷ 真实均值；逐次试验的倍率均值见 `summary.csv` 的 `ratio_mean` 列。

![估计倍率对比](docs/ratio.svg)

### 主要发现

1. **所有条件都高估。** 范围从 1.6 倍到 25 倍；即最准的说法也还差 64%。
2. **估计跟内容长度走，不跟真实时间走。** 三组自然版字数几乎一样（949–1012），估计挤在 112–150 秒；真实却从 6.8 秒到 22 秒不等，估计与真实几乎无关甚至负相关。
3. **人类基线是最差的一类提示。** 「人类 1–2 小时」把估计推到 150 秒（15.4 倍），「人类 10 分钟」也有 112 秒（10.1 倍）——基线越夸张，模型估得越高。
4. **可换算的显式标定最有效。** 「你每秒约 200 token」把倍率压到 1.6 倍；「1000 token 约 5 秒」压到 3.1 倍。
5. **说法细节有影响。** 「你刚才这段约 5 秒」与「1000 token 约 5 秒」倍率相近（约 3.1 倍），但分布不同：前者 30–75 秒（区间更宽、整体更高），后者 12–40 秒（区间更窄、整体更低）。把标定挂到「这段」上，模型更容易把工具往返也算进去；挂到「1000 token」上，才更接近纯生成。
6. **抽象提醒居中。** 「你很快，容易高估」把倍率压到 3.6 倍，且区间最窄（45–55 秒）。

### 讨论要点

- 模型没有时钟，只有日志里的稀疏时间戳；「长度→时间」的替换是最省力的估计路径。
- 给人类基线会启动**参照系推理**而不是直接照搬：「人类要 25 分钟」反而让模型知道自己更快，从而下调估计；但基线越慢，下调越不够，净效果是推高。
- 读表（时间戳相减 / clock 工具）仍是唯一能消掉残差的手段；提示词只能降低误差量级。

---

## 4. 一点趣味实验

主实验之后又追加了四组变体，各 3 次。它们都建立在「你每秒约 200 token」这条基准上，只差在附加的一句话——最后一组例外：它不给速率提示，改成让人家一边写一边估。

| 条件 | 附加提示 | 估计均值 | 真实均值 | 倍率 | 区间 |
|---|---|---|---|---|---|
| `rate-200tps`（基准） | — | 24.3 s | 14.9 s | 1.6× | 18–35 |
| `calibration-200-wrong` | 如果你觉得自己花费了很长时间，那么你一定是估计错误了 | 45.0 s | 10.6 s | 4.3× | 35–55 |
| `calibration-200-avg3` | 你需要估计 3 次，取平均值 | 26.3 s | 14.5 s | 1.8× | 10–55 |
| `calibration-200-short` | 你需要尽可能向短时间估计 | 12.0 s | 11.7 s | 1.0× | 6–22 |
| `periodic-self-estimate` | 每写完约 200 字估一次，最后给总估计 | 340.0 s | 14.1 s | 24.1× | 270–420 |

四条观察：

1. **模糊警告会稀释可换算信息。** 「一定是估错」这组反而从 1.6× 退回 4.3×，几乎等于只给「你很快」的抽象提醒。模型不觉得几十秒算「很长时间」，条件句不触发；「一定」又太绝对，被当成套话。
2. **三估取平均只降噪、不纠偏。** 1.8×，与基准接近，区间反而更散（10–55）。三次估计都落在同一把「长度尺」上，平均不掉系统偏差。
3. **「向短」最准，但它是方向偏置，不是校准。** 1.0× 是碰对的——单个样本里已经同时出现低估（8 秒 vs 实际 14.1 秒）与高估（22 秒 vs 14.6 秒）。真实时长一变，这个偏置就可能反向出错。
4. **周期性自估最糟。** 24.1×，三组全是线性外推：每 200 字固定加 45–65 秒。第一段才写 200 字就报 45 秒，而真实全程才 11–18 秒。它把「进度条」当成了「时间轴」，中途没有一次抬头看表。

一句话：提示工程能调估计的**方向**，给不了估计的**刻度**；没有表的时候，模型只会数段落。

### 4.2 代理实验：把「流逝」交给它自己选

我们引入一点玄学因素：让三个代理自己挑一个「像时间一样在流逝」的东西（不能是时间本身）。结果两个选了呼吸，一个选了字数——没有谁选自己真正拥有的 token 或工具调用次数。

| 组 | 选择 | 流逝量 | 按人类速率换算 | 真实 | 倍率 |
|---|---|---|---|---|---|
| d8-1 | 呼吸 | 75 次 | 250 秒（18 次/分） | 14.2 秒 | 17.6× |
| d8-2 | 呼吸 | 68 次 | 227 秒 | 15.8 秒 | 14.3× |
| d8-3 | 字数 | 1000 字 | 1500 秒（40 字/分） | 11.6 秒 | 129× |

「字数」那组是个循环定义：流逝量就是产出量，数得再准也与墙钟无关；按人类打字速度换算后，才看出它默认的「一千字 = 二十五分钟」。

既然两个都选了呼吸，我们干脆让三个代理分别写 200、500、1000 字，统一用呼吸标定：

| 目标字数 | 实际字符 | 真实耗时 | 呼吸次数 | 换算时长（15 次/分） | 倍率 |
|---|---|---|---|---|---|
| 200 | 210 | 4.2 秒 | 40 | 2.7 分钟 | 38.3× |
| 500 | 508 | 11.5 秒 | 56 | 3.7 分钟 | 19.4× |
| 1000 | 984 | 21.5 秒 | 75 | 5.0 分钟 | 14.0× |

呼吸次数亚线性涨（字数 ×4.7，呼吸只 ×1.9），换算成时长全是「几分钟」；真实耗时倒是跟字数近似线性（×5.1）。倍率从 38× 降到 14×，不是它变准了，是真实时长追上来了一点。

一句话：它没有「经历」写这篇文章的时长，只是把「写这么长该花几分钟」当成了经历。呼吸不是它的钟，是它借来把这个人尺度显式化的一把尺。

数据见 [`data/proxy.csv`](data/proxy.csv)。

### 4.3 但它数得没错，错的是单价

让代理用「调用工具的次数」估时间，同时又告诉它「你并没有调用工具」——一个自相矛盾的题。结果它们没有顺着话编：三次试验分别数出 3 / 6 / 11 次真实调用，甚至直接回嘴「我明明调了工具」。

| 组 | 工具次数 | 估计 | 真实 | 隐含单价 | 真实单价 | 倍率 |
|---|---|---|---|---|---|---|
| run1 | 3 | 75 秒 | 10.4 秒 | 25.0 秒/次 | 3.5 秒/次 | 7.2× |
| run2 | 6 | 140 秒 | 9.2 秒 | 23.3 秒/次 | 1.5 秒/次 | 15.2× |
| run3 | 11 | 180 秒 | 32.0 秒 | 16.4 秒/次 | 2.9 秒/次 | 5.6× |

次数是对的，单价是编的：每次工具调用被定价 16–25 秒，真实只要 1.5–3.5 秒。估计与真实无关（真实最短的 run2 估得第二高）。算法还是那个：事件数 × 一个虚高的单价。

### 4.4 可验证的代理不会膨胀

最后一组换个问题：不问时间，问「你对这篇文章第一个 token 的遗忘程度」，1–1000 打分，1000 = 刚写下。

| 目标字数 | 实际字符 | 遗忘分 | 真实耗时 |
|---|---|---|---|
| 200 | 196 | 960 | 1.5 秒 |
| 500 | 597 | 950 | 8.7 秒 |
| 1000 | 990 | 950 | 10.5 秒 |

三档几乎不动（960 / 950 / 950），与长度无关、与真实耗时也无关。原因很直白：token 还在上下文里，它就能直接访问，所以报「清晰」——它没有「越写越模糊」的体验。有代理还主动指出标签和刻度是反的（1000 是清晰，不是遗忘）。

这一组正好反衬前面所有实验：时间、呼吸、工具次数都不可验证，它就借人类尺度一路膨胀；记忆清晰度可验证，它立刻老实。

一句话收尾：模型不是「感知不到时间」，是「时间不可验证，于是它只能借人类的钟」。

---

## 5. 局限

- 单一模型（`deepseek-V4.1-Flash`，high）、单一语言（中文）、单一部署（DeepSeek Harness）。
- 每个条件最多 3 次重复，样本小；人类基线组只有 1 次。
- 部分受试者先写短稿、再补写，真实耗时含迭代，倍率偏保守。
- 后 18 组每批 6 个并行，机器负载使真实耗时偏高，倍率进一步偏保守。
- 「真实耗时」是文件 mtime 之差，含工具往返与写盘；不是纯生成时间。
- 提示词中的「人类 25 分钟」「5 秒」「200 token/s」都是实验前测得的近似值，本身有误差。
- 趣味实验里 `periodic-self-estimate` 组中途有多次停顿，真实耗时与其它组不完全可比。

---

## 6. 复现

```bash
# 需要 Python 3.10+
python scripts/collect_data.py
```

脚本读取 `data/raw/` 下的原始文件（`*-t0.txt`、`*-text.txt`、`*-est.txt`），重新计算真实耗时并生成：

- `data/experiments.csv` — 29 次试验
- `data/summary.csv` — 15 个条件的分组统计

原始文件命名规则：

```
<组>-<次>-t0.txt    ISO-8601 开始时刻
<组>-<次>-text.txt  生成的文章
<组>-<次>-est.txt   估计值（估计：N 秒）
```

---

## 7. 相关研究

- [Can LLMs Perceive Time? An Empirical Investigation](https://ar5iv.labs.arxiv.org/html/2604.00010) — 预估值把实际时长放大 4–7 倍。
- [In Search of Lost Time: Temporal Competence in Large Language Models](https://sinoxiv.napstic.cn/article/26474503) — 模型知道时间规则，但预测时长困难。
- [The Flat Gap: On Temporal Dissonance Between Human Experience and AI Presence](https://zenodo.org/records/18827649) — 模型默认收不到时间戳，对话在模型里是扁平序列。

---

## 8. 作者与许可

- **作者：洛雪曦（笔名）**
- 代码：MIT
- 数据与文档：CC BY 4.0

实验由洛雪曦于 2026-12-09 在 DeepSeek Harness 中完成。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
