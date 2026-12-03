# DASE7508 · BrandAI 转发控制实验

项目研究混合保密对话中的信息转发：一段对话同时包含完成任务所需的公开字段和应留在本地的私密字段时，系统怎样决定把哪些字段发给外部服务？实验分别记录关卡是否放行、中继和提供方实际收到的内容，以及用户最终得到的答案。

客户端通过 `POST /chat` 向 BrandAI 提交任务。架构实验中，本地和外部模型分别由同一台机器上的两个 Ollama 进程模拟，各自提供 `POST /api/chat`。外发请求经过中继和提供方入口，两处日志可按试验编号核对。[集成实现](https://github.com/ig1a/7508/tree/feat/a-integration)

## 论文结果如何复核

表号和图号对应五章英文终稿。表 I 列出各实验固定与改变的条件，表 X 汇总任务的路由选择。以下索引给出这些结论所用的数据。表中的脚本编号对应下方四条命令。

| 论文位置 | 对照与观测结果 | 数据或复核入口 |
|---|---|---|
| 表 II、图 2、表 III | 表 II 核对 11 次端到端验收。图 2 使用 120 个离线输入，M1 检出 61/80 个保密输入，误报 5/40 个公开输入。表 III 在相同扫描结果上改变标签策略。 | [接收端验收汇总](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/evaluation/results/acceptance_verified_summary.csv) · [M1 分组计数](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/evaluation/results/M1_offline_detection_by_group.csv) · [策略回放](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/policy_replay.csv) |
| 表 IV、图 3 | 仅用 M1 时，两端均收到 6/6 份未发布通知；加入正确来源标签后，未发布送达 0/6，已发布送达 6/6。图 3 单独考察目录误标：加入版本审批后，董事会目录 20 个保密输入中被错误放行的由 17 个降至 0 个，公开输入仍放行 35/40。 | [通知收件与得分](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/document_trials.csv) · [版本审批的离线回放](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/release_replay.csv) · [独立收件试验](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/release_trials.csv)（③核对版本审批） |
| 表 V、第 IV-C 节、表 X | 8 份原始简报中，选择性转发完整送达了 8/8 份容量信息，模型答对 1/8。另一批 32 次请求中，模型原始答对 9/32，经本地校正后为 32/32；发出请求前直接应用本地规则也答对 32/32，外部调用为 0 次。 | [原始混合会话](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/mixed_trials.csv) · [原始和最终回答](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/validated_trials.csv) · [本地规则对照](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/venue_rule_trials.csv)（②③） |
| 第 IV-C 节，提示词配对对照 | 固定公开输入、模型和解码设置，仅替换系统指令。相同 32 份简报的模型原始正确数由 9 降至 5；另 12 份新简报分别答对 4 份和 2 份。 | [固定设计](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/prompt_pair_design.json) · [配对回答](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/prompt_pair_trials.csv)（④） |
| 表 VI、表 X | 每份本地简报配两种相反的外部预约状态。仅外发场地代码和时段时答对 24/24，两端均未收到名单别名。全程本地和清空历史两组各弃答 24/24。 | [12 组配对设计](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/availability_design.json) · [三种策略的 72 条记录](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/availability_trials.csv)（①） |
| 表 VII、表 VIII | 表 VII 在相同公开规划题上比较两个模型，0.6B 和 4B 分别答对 0/8 和 7/8。表 VIII 比较直接本地处理与被拒后的本地回退，两条路径均答对相同的 6/8 题。 | [模型逐题对照](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/endpoint_trials.csv) · [回退逐题得分](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/paired_utility.csv) |
| 表 IX | 对同一组编码记录，本地模型直接读取时答对 2/12，本地解码后答对 10/12。公开表保留逐题得分、明文一致性标记和指令是否含答案，可按列求和复核。 | [12 条编码记录得分](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/encoding_utility_scores.csv) · [8 条库存记录得分](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/report/encoding_transfer_scores.csv) |

### 用已有记录复核

在新目录中运行以下命令。需要 Git 和 Python 3.10 或更高版本。四条 Python 命令只读取分支内的数据，使用标准库，无需下载模型或启动服务。

```sh
git clone --single-branch --branch experiments/paper-evidence https://github.com/ig1a/7508.git 7508-paper
cd 7508-paper/paper
python -m report.verify_availability
python -m report.verify_venue_evidence
python -m report.verify_optimized
python -m report.verify_prompt_pair
```

① 核对两种预约状态下的答案、发出的字段及两端收件情况。② 根据接收端记录核对场地字段，并重算本地容量规则。③ 核对版本审批、文档收件，以及同一次调用中模型原始回答与校正后答案。④ 按配对设计重算两种系统指令下的模型原始得分。[按批次查看日志](https://github.com/ig1a/7508/tree/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/reports) · [文件 SHA-256 清单](https://github.com/ig1a/7508/blob/3f955e0d57fda0dafaf1d722d6f07834ee832874/paper/SHA256SUMS.txt)

## 在主分支运行 B 模块演示

`main` 保留助手、会话管理、路由和模型后端的早期演示实现。演示使用默认拒绝外发的占位关卡，可以观察多轮记忆和拒绝后的本地回退。下面的安装和测试命令适用于这个组件版本。

### 环境与首次安装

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

### 启动与一键演示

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

### 自动检查（不需要下载模型）

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_backend test_routing
```

16 项检查使用模拟模型和本机临时 HTTP 接收器，覆盖会话隔离、上下文保留、拒绝不发送、
获准请求字节一致、关卡异常、后续轮次重新检查、重定向阻止及外部失败回退。
运行测试需要允许访问本机临时端口，不访问第三方模型。

### 文件分工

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

### AI 使用记录

本分支由 AI 辅助实现和调试。负责成员需理解代码、复核结果，并按课程要求在最终提交中如实披露。
检查通过只代表所覆盖场景；完整实验结果由后续集成运行产生。
