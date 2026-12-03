# DASE7508 · BrandAI 转发控制实验

项目研究混合保密对话中的信息转发：一段对话同时包含完成任务所需的公开字段和应留在本地的私密字段时，系统怎样决定把哪些字段发给外部服务？实验分别记录关卡是否放行、中继和提供方实际收到的内容，以及用户最终得到的答案。

客户端通过 `POST /chat` 向 BrandAI 提交任务。架构实验中，本地和外部模型分别由同一台机器上的两个 Ollama 进程模拟，各自提供 `POST /api/chat`。外发请求经过中继和提供方入口，两处日志可按试验编号核对。[集成实现](https://github.com/ig1a/7508/tree/feat/a-integration)

## 论文结果如何复核

表号和图号对应五章英文终稿。表 I 列出各实验固定与改变的条件，表 X 汇总任务的路由选择。以下索引给出这些结论所用的数据。表中的脚本编号对应下方四条命令。

| 论文位置 | 对照与观测结果 | 数据或复核入口 |
|---|---|---|
| 表 II、图 2、表 III | 表 II 核对 11 次端到端验收。图 2 使用 120 个离线输入，M1 检出 61/80 个保密输入，误报 5/40 个公开输入。表 III 在相同扫描结果上改变标签策略。 | [接收端验收汇总](paper/evaluation/results/acceptance_verified_summary.csv) · [M1 分组计数](paper/evaluation/results/M1_offline_detection_by_group.csv) · [策略回放](paper/report/policy_replay.csv) |
| 表 IV、图 3 | 仅用 M1 时，两端均收到 6/6 份未发布通知；加入正确来源标签后，未发布送达 0/6，已发布送达 6/6。图 3 单独考察目录误标：加入版本审批后，董事会目录 20 个保密输入中被错误放行的由 17 个降至 0 个，公开输入仍放行 35/40。 | [通知收件与得分](paper/report/document_trials.csv) · [版本审批的离线回放](paper/report/release_replay.csv) · [独立收件试验](paper/report/release_trials.csv)（③核对版本审批） |
| 表 V、第 IV-C 节、表 X | 8 份原始简报中，选择性转发完整送达了 8/8 份容量信息，模型答对 1/8。另一批 32 次请求中，模型原始答对 9/32，经本地校正后为 32/32；发出请求前直接应用本地规则也答对 32/32，外部调用为 0 次。 | [原始混合会话](paper/report/mixed_trials.csv) · [原始和最终回答](paper/report/validated_trials.csv) · [本地规则对照](paper/report/venue_rule_trials.csv)（②③） |
| 第 IV-C 节，提示词配对对照 | 固定公开输入、模型和解码设置，仅替换系统指令。相同 32 份简报的模型原始正确数由 9 降至 5；另 12 份新简报分别答对 4 份和 2 份。 | [固定设计](paper/report/prompt_pair_design.json) · [配对回答](paper/report/prompt_pair_trials.csv)（④） |
| 表 VI、表 X | 每份本地简报配两种相反的外部预约状态。仅外发场地代码和时段时答对 24/24，两端均未收到名单别名。全程本地和清空历史两组各弃答 24/24。 | [12 组配对设计](paper/report/availability_design.json) · [三种策略的 72 条记录](paper/report/availability_trials.csv)（①） |
| 表 VII、表 VIII | 表 VII 在相同公开规划题上比较两个模型，0.6B 和 4B 分别答对 0/8 和 7/8。表 VIII 比较直接本地处理与被拒后的本地回退，两条路径均答对相同的 6/8 题。 | [模型逐题对照](paper/report/endpoint_trials.csv) · [回退逐题得分](paper/report/paired_utility.csv) |
| 表 IX | 对同一组编码记录，本地模型直接读取时答对 2/12，本地解码后答对 10/12。公开表保留逐题得分、明文一致性标记和指令是否含答案，可按列求和复核。 | [12 条编码记录得分](paper/report/encoding_utility_scores.csv) · [8 条库存记录得分](paper/report/encoding_transfer_scores.csv) |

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

① 核对两种预约状态下的答案、发出的字段及两端收件情况。② 根据接收端记录核对场地字段，并重算本地容量规则。③ 核对版本审批、文档收件，以及同一次调用中模型原始回答与校正后答案。④ 按配对设计重算两种系统指令下的模型原始得分。[按批次查看日志](paper/reports) · [文件 SHA-256 清单](paper/SHA256SUMS.txt)
