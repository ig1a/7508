# Keeping Secrets Inside: A Provider-Side Forwarding Gate for LLM Assistants

DASE7508 · Security of Intelligent Systems · Group 5

Yau Hung Kei, Song Qingfeng, Duan Yucheng, Sun Changxuan, Li Yiran

[@yorkei04](https://github.com/yorkei04), [@ssss1112-ss](https://github.com/ssss1112-ss), [@duan111222333](https://github.com/duan111222333), [@Ava113004](https://github.com/Ava113004), [@ig1a](https://github.com/ig1a)

The report studies what an assistant should keep local and what it can send to an external recipient. It measures **what each recipient received** separately from **whether the user's task was answered correctly**.

## Verify the final report

Start with the [paper evidence archive](https://github.com/ig1a/7508/tree/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper) and its [full index by table and figure (中文)](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/README.md#论文结果如何复核). It contains frozen designs, trial records, [batch logs](https://github.com/ig1a/7508/tree/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/reports), and a [SHA-256 manifest](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/SHA256SUMS.txt).

- **§IV-C — Local capacity planning:** **32/32** plans correct with **zero external calls**. See the [local-rule trial records](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/venue_rule_trials.csv) and `report.verify_venue_evidence`.
- **§IV-D, Table VI — Selective booking lookup:** **24/24** answers correct across 12 briefs with two directory states each. Neither the relay nor the provider recorded a roster alias. See the [booking trial records](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/availability_trials.csv) and `report.verify_availability`.
- **§IV-B, Table IV and Fig. 3 — Publication and version approval:** Unpublished notice delivery fell from **6/6 to 0/6**, while public notice delivery remained **6/6** ([notice trials](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/document_trials.csv)). In a separate [policy replay](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/release_replay.csv), incorrectly permitted board requests fell from **17/20 to 0/20**, with **35/40** public requests still permitted. See `report.verify_optimized`.

### Check the archived evidence (no services or models required)

Use Git and Python 3.10 or later. These standard-library checks rescore or cross-check **saved evidence**; they do not send requests, run inference, or produce a new set of trials.

```sh
git clone --single-branch --branch experiments/paper-evidence https://github.com/ig1a/7508.git 7508-paper
cd 7508-paper
git switch --detach 3f955e0d57fda0dafaf1d722d6f07834ee832874
cd paper
python -m report.verify_venue_evidence
python -m report.verify_availability
python -m report.verify_optimized
python -m report.verify_prompt_pair
```

### Run a fresh local demo of the two headline decisions

The [offline demo](scripts/paper_demo.py) uses the same archived fixtures but computes new answers. It runs the capacity rule and compares the three booking policies using an **in-memory** relay and directory. It requires no Ollama or services. From the checkout of `main`, with the pinned `7508-paper` clone alongside it, run:

```sh
python scripts/paper_demo.py ../7508-paper/paper
```

Expect **32/32** correct capacity plans without a directory call, **24/24** selective booking answers matching the archived results, and **24/24** abstentions for each booking control. Each mock recipient sees 24 queries containing only the venue code and time slot. This demo reconstructs the decision logic; it does not exercise the original gate, HTTP stack, or model.

## Rerun the offline content-detection benchmark (§IV-A, Fig. 2)

The [published aggregate CSV](https://github.com/ig1a/7508/blob/b55194568b0f7e7b8dcd15f8c60c011d0cf4d47d/evaluation/results/M1_offline_detection_by_group.csv) records 61/80 confidential inputs flagged and 5/40 public inputs incorrectly flagged. The 19 confidential misses are 17/20 document excerpts and 2/20 connection strings. These are detection counts, not deliveries or policy decisions.

To rerun the offline benchmark in a **fresh clone** on Windows PowerShell, use Python 3.13 or 3.14 and install the pinned Python dependencies and the English spaCy model. No Ollama service or recipient is needed:

```powershell
git clone https://github.com/ig1a/7508.git
Set-Location 7508
git switch --detach b55194568b0f7e7b8dcd15f8c60c011d0cf4d47d
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m spacy download en_core_web_sm
.\.venv\Scripts\python.exe -m taskset.build
.\.venv\Scripts\python.exe -m evaluation.benchmark_m1
```

The task builder should report **120 tasks**. The benchmark writes aggregate counts to `reports/evaluation/M1_offline_validation.json`; compare `by_label` and `by_asset` against the CSV. Check that inspection completed for all 120 inputs before comparing counts.

## Run the integrated prototype

The [pinned A–E integration snapshot](https://github.com/ig1a/7508/tree/b55194568b0f7e7b8dcd15f8c60c011d0cf4d47d) includes the assistant, forwarding gate, local relay and provider, and evaluation code. See the [setup and configuration guide](https://github.com/ig1a/7508/blob/b55194568b0f7e7b8dcd15f8c60c011d0cf4d47d/docs/INTEGRATION_GUIDE.md). This is an earlier implementation; the exact application revision and commands for fresh runs of the final live trials are not documented in the archive.

## Historical demo: Module B baseline on `main`

本分支实现小组项目中 B 成员负责的助手、会话管理、路由和模型后端。
当前可演示：本地模型问答 → 多轮记忆 → 提议外部调用 → 占位关卡拒绝 → 内部回退。

**关卡目前拒绝全部外发，尚未实现 M1/M2。完整中转站和独立外部模型仍需队友接入。**
本分支的结果是组件验证，不能作为防泄露实验结论。

## 环境与首次安装

已验证环境：Windows、Python 3.14.7、Ollama 0.40.16、RTX 4060 Laptop 8 GB、约 16 GB 内存。
其他 Python/操作系统版本尚未验证。依赖版本固定在 `requirements.txt`。

在仓库根目录的 PowerShell 中运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:4b-instruct-2507-q4_K_M
```

也可用 `scripts/setup.ps1` 创建虚拟环境并安装 Python 依赖。
Ollama 从 https://ollama.com/download/windows 安装，模型约 2.5 GB。
本机安装路径为 `D:\Ollama`；队友无需使用相同路径，但必须启动本机 Ollama 服务。
如命令未找到，可新开终端或使用实际安装路径调用 `ollama.exe`。

## 启动与一键演示

终端一：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

保持终端一运行，在终端二执行：

```powershell
.\.venv\Scripts\python.exe scripts/demo.py
```

已有后端占用 8000 端口时不必重复启动。开发时可加 `--reload`，但修改代码会清空内存会话。
对应 PowerShell 脚本为 `scripts/start.ps1` 和 `scripts/demo.ps1`。
若电脑的脚本执行策略阻止 `.ps1`，直接使用上述 Python 命令，无需修改系统策略。

演示依次检查内部路径、跨轮记忆、会话隔离、关卡拒绝后的内部回退和会话删除，
只使用固定虚构资料，最后清理自身创建的会话。报告写入 `reports/demo.json`，不纳入 Git。
成功时显示五条 `PASS` 和 `Result: passed`。首次模型加载可能明显慢于后续问答。

手动操作页面：http://127.0.0.1:8000/docs 。示例见 [QUICKSTART.md](QUICKSTART.md)。

## 自动检查（不需要下载模型）

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_backend test_routing
```

16 项检查使用模拟模型和本机临时 HTTP 接收器，覆盖会话隔离、上下文保留、拒绝不发送、
获准请求字节一致、关卡异常、后续轮次重新检查、重定向阻止及外部失败回退。
运行测试需要允许访问本机临时端口，不访问第三方模型。

## 文件分工

| 文件 | 作用 |
|---|---|
| `main.py` | API 输入校验、会话处理和响应字段 |
| `sessions.py` | 内存历史、四轮限制、会话删除 |
| `model_backend.py` | 构建 Ollama 请求，发送和解析结果 |
| `routing.py` | 内部/外部候选路由、检查后发送、内部回退 |
| `gate.py` | 关卡接口和默认拒绝占位实现 |
| `test_backend.py`、`test_routing.py` | 组件和本地传输检查 |
| `scripts/demo.py` | 调用真实模型的一键演示 |

队友接口及尚未完成事项见 [INTEGRATION.md](INTEGRATION.md)。
内存会话要求单进程，不能添加多个 workers；服务未实现用户鉴权，仅绑定本机使用。
这是开发原型，尚不具备完整实验的可信来源标签、持续审计与所有对照配置。

## AI 使用记录

本分支由 AI 辅助实现和调试。负责成员需理解代码、复核结果，并按课程要求在最终提交中如实披露。
检查通过只代表所覆盖场景；完整实验结果由后续集成运行产生。
