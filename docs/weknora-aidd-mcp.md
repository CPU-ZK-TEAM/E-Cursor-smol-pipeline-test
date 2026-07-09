# WeKnora 接入 AIDD —— MCP 开发文档 & 对接规格

本文档分两部分：
- **Part A**：在 smol-pipeline 里开发 MCP 服务器（能力提供方）。
- **Part B**：要交给 WeKnora 做的对接配置（能力使用方）。

目标是一个 demo 级"药物研发 Agent"：用户在 WeKnora 聊天里发分子，LLM 判断是否调用工具；能真跑的（RDKit 性质计算 / 过滤）真跑，重计算阶段（生成 / 对接 / MD）返回 `examples/output/` 的示例数据并标注"演示数据"。

---

## 总体数据流

```mermaid
flowchart LR
    User["用户: 发 SMILES + 需求"] --> Agent["WeKnora AIDD Agent (LLM)"]
    Agent -->|"知识类问题"| KB["知识库: EGFR/AIDD 领域知识 + 示例结果"]
    Agent -->|"计算类问题, 传 SMILES"| MCP["smol-pipeline MCP 服务器 (SSE)"]
    MCP --> Chem["utils/chem.py (真跑 RDKit)"]
    MCP --> Examples["examples/output/*.csv (演示数据)"]
    MCP --> Agent
    KB --> Agent
    Agent --> User
```

分工：知识库负责"答"，MCP 工具负责"算"，LLM 负责决定何时答、何时算。

---

# Part A —— MCP 服务器开发文档（smol-pipeline 侧）

## A.1 技术选型

- **SDK**：官方 Python `mcp` 包的 `FastMCP`。
- **传输**：**SSE**（`transport="sse"`）。原因：WeKnora 出站 MCP 连接禁用 stdio，只接受 `sse` 和 `http-streamable`。
- **监听**：`0.0.0.0:8010`，SSE 端点为 `http://<host>:8010/sse`。
- **进程形态**：独立常驻进程，与 WeKnora 分开部署。

## A.2 文件与依赖

- 新增文件：`smol_pipeline/mcp_server.py`
- `requirements.txt` 增加：`mcp`（Python MCP SDK；确认后锁版本）
- 复用现有代码：
  - `smol_pipeline/utils/chem.py` → `filter_molecule`、`safe_sa_score`（真跑）
  - `smol_pipeline/config.py` → `load_config`（读 `config.yaml` 的过滤阈值）
  - `examples/output/*.csv`（演示数据来源）

## A.3 工具清单

每个工具标注【真跑】或【演示】。真跑 = 实时调用 RDKit；演示 = 读示例 CSV 返回。

### 1. `describe_pipeline()` 【真跑/静态】
- **入参**：无
- **出参**：8 个阶段的说明文本（来源 `README.md` 概览）。
- **用途**：让 Agent/用户了解流水线全貌。

### 2. `calc_molecule_properties(smiles: str)` 【真跑】
- **入参**：`smiles` —— 单个分子的 SMILES 字符串。
- **实现**：`Chem.MolFromSmiles(smiles)` → 复用 `filter_molecule` 内部同款 RDKit 计算。
- **出参**（JSON）：
  - `mw`（分子量）、`logp`、`tpsa`、`rotatable`（可旋转键数）、`sa_score`、`qed`、`lipinski_violations`（Lipinski 违反项数）
  - `valid`：SMILES 是否可解析
- **失败处理**：SMILES 非法时返回 `{"valid": false, "error": "..."}`。

### 3. `filter_molecule(smiles: str, thresholds?: object)` 【真跑】
- **入参**：`smiles`；可选 `thresholds` 覆盖默认阈值（默认取 `config.yaml` 的 `filter` 段）。
- **实现**：复用 `utils/chem.filter_molecule(mol, cfg)`。
- **出参**：`{ "passed": bool, "properties": {...同上...}, "thresholds_used": {...} }`
- **用途**：判断单个分子是否符合成药性过滤标准（Stage 2 的核心逻辑）。

### 4. `filter_molecules(smiles_list: string[], thresholds?: object)` 【真跑】
- **入参**：一批 SMILES。
- **出参**：每个分子的 `passed` + 属性；外加汇总 `{ "total", "passed_count", "rejected_count" }`。
- **用途**：批量过滤（Stage 2 批处理的轻量版，不含 Butina 聚类，避免大批量耗时）。

### 5. `run_pipeline_stage(stage: int, smiles?: str)` 【混合】
- **入参**：`stage`（1-8）；部分阶段需要 `smiles`。
- **行为**：
  - `stage == 2`：真跑 RDKit 过滤。
  - 其他阶段：返回 `examples/output/` 中对应示例数据 + 字段 `"note": "演示数据（当前环境未接入 NIM/Vina/GROMACS）"`。
- **用途**：统一入口，让 Agent 能"触发某一阶段"。

### 6. `get_example_candidates(top_n: int = 10)` 【演示】
- **数据源**：`examples/output/stage2_final_candidates.csv`
- **列**：`parent_id, original_smiles, generated_smiles, sa_score, mw, logp, tpsa, qed`
- **出参**：前 `top_n` 行候选分子（按 qed 或指定列排序）。

### 7. `get_docking_results(top_n: int = 10)` 【演示】
- **数据源**：`examples/output/stage4_diffdock_rescored.csv` 与 `stage5_vina_summary.csv`
- **关键列**：`generated_smiles, diffdock_score, vina_score`
- **出参**：对接打分排名（Vina score 越负越好）。

### 8. `get_md_summary()` 【演示】
- **数据源**：`examples/output/stage8_md_analysis.csv`
- **列**：`Ligand, Protein_CA_RMSD_Avg, Ligand_RMSD_Avg, Frames, Stability`
- **出参**：MD 稳定性汇总（`Stability` = Good/… 的判定）。

## A.3.1 输入规格速查

以下输入由 LLM 从对话中自动提取并填入，用户无需知道参数名。

| 工具 | 必填输入 | 可选输入 |
|------|---------|---------|
| `describe_pipeline` | 无 | 无 |
| `calc_molecule_properties` | `smiles`（字符串，单个分子） | 无 |
| `filter_single_molecule` | `smiles`（字符串） | `thresholds`（字典，覆盖阈值） |
| `filter_molecules` | `smiles_list`（字符串数组） | `thresholds`（字典） |
| `get_example_candidates` | 无 | `top_n`（整数，默认 10） |
| `get_docking_results` | 无 | `top_n`（整数，默认 10） |
| `get_md_summary` | 无 | 无 |
| `run_pipeline_stage` | `stage`（整数 1-8） | `smiles`（仅 `stage=2` 需要） |

输入格式说明：

- `smiles`：单个分子的 SMILES 字符串，如 `CN(C)CCn1ccc2cc(Nc3nccc(N4CCC4=O)n3)ccc21`。非法时返回 `{"valid": false, "error": ...}`。
- `smiles_list`：SMILES 字符串数组，如 `["CCO", "c1ccccc1", ...]`。
- `thresholds`：覆盖默认过滤阈值（默认取 `config.yaml` 的 `filter` 段）。可用键：
  ```json
  {"max_mw": 450, "max_logp": 5.0, "max_tpsa": 140,
   "max_rotatable_bonds": 10, "max_sa_score": 5.0,
   "min_qed": 0.4, "max_lipinski_violations": 0}
  ```
- `run_pipeline_stage`：`stage` 传 1-8；仅 `stage=2` 需额外传 `smiles`（真跑 RDKit 过滤），其余阶段直接读示例数据。

## A.4 启动方式

```bash
# smol-pipeline 根目录
pip install -r requirements.txt
python -m smol_pipeline.mcp_server        # 监听 0.0.0.0:8010, SSE 端点 /sse
```

## A.5 验收（本地，不依赖 WeKnora）

- 用 MCP Inspector 或简单客户端连 `http://localhost:8010/sse`，确认能列出 8 个工具。
- 调 `calc_molecule_properties("CN(C)CCn1ccc2cc(Nc3nccc(N4CCC4=O)n3)ccc21")`，确认返回真实 RDKit 数值（对照 `examples/output` 里该分子 mw≈350.43、qed≈0.692）。
- 调 `get_example_candidates(5)`，确认读到示例 CSV。

---

# Part B —— 要交给 WeKnora 对接的规格（WeKnora 侧）

以下都在 WeKnora 里做，**不写 MCP 服务器代码**，只做配置/灌数据。认证统一用租户 `X-API-Key`。

## B.1 注册 MCP 服务

- 接口：`POST /api/v1/mcp-services`（或用管理 UI 添加）
- 关键字段：
  - `transport_type`: `"sse"`
  - `url`: `http://host.docker.internal:8010/sse`
    - WeKnora 跑在 Docker 里，`host.docker.internal` 指向宿主机；
    - Linux 需在 `docker-compose.yml` 给对应服务加 `extra_hosts: ["host.docker.internal:host-gateway"]`。
  - `auth_config`: demo 阶段可无鉴权（或后续加 bearer/api_key）。
- 验证连通：`POST /api/v1/mcp-services/:id/test`。
- 注册成功后，工具会以 `mcp_{service}_{tool}` 命名注入 Agent，例如 `mcp_aidd_calc_molecule_properties`。

## B.2 建知识库 + 上传知识（对应"知识接入"）

知识由使用者**在 WeKnora Web UI 中预先手动上传**（这是 WeKnora 本身的常规功能，属于"用 Agent 之前的一次性准备"，不在 Agent 运行时触发）。

- 在 UI 里新建知识库，名如"EGFR / AIDD 药物研发"。
- 上传 AIDD 相关文档；建议内容涵盖：EGFR 靶点背景、流水线 8 阶段含义、指标解释（QED / SA score / Lipinski / DiffDock score / Vina score / RMSD 稳定性），以及需要问答的示例结果。
- 本仓库提供 `docs/aidd_domain_knowledge.md` 作为可选的领域知识素材，可直接上传，也可换成你自己的资料。

> 说明：Agent 运行时只做检索（`knowledge_search`），不会往知识库写入。无需任何灌库脚本。

## B.3 建 AIDD Agent（把知识 + 工具串起来）

- 位置：`config/builtin_agents.yaml` 新增 `builtin-aidd`（参考现有 `builtin-smart-reasoning`）。
- 关键配置：
  - `agent_mode: "smart-reasoning"`
  - `kb_selection_mode: "selected"`，指向 B.2 的知识库 ID
  - `allowed_tools`: `knowledge_search`、`grep_chunks`、`get_document_info`（知识库工具）
  - `mcp_selection_mode: "selected"` + `mcp_services: [<B.1 服务 ID>]`（注入 MCP 工具）
  - `web_search_enabled: false`（demo 可关）

## B.4 Agent Skill（可选，教 Agent 何时调工具）

- 位置：`skills/preloaded/aidd/SKILL.md`
- 内容：AIDD 工作流说明、何时调 `mcp_aidd_*`、如何解释各项指标、提示重计算为演示数据。
- 生效前提：`WEKNORA_SANDBOX_MODE` 已开启；若不开沙箱，则退化为"系统提示词 + MCP 工具"，去掉 Skill 层。

## B.5 对接前置条件（清单）

- [ ] WeKnora 已 `docker compose up -d` 起来，Web UI 可访问。
- [ ] 拿到租户 `X-API-Key`（`POST /api/v1/tenants/:id/api-key`，需 Owner）。
- [ ] 宿主机 8010 端口能被 WeKnora 容器访问（`host.docker.internal`，Linux 配 `extra_hosts`）。
- [ ] smol-pipeline 的 `mcp_server.py` 已在宿主机常驻运行。

## B.6 验收用例（端到端）

- **知识问答**：问"Stage 4 在做什么 / Vina score 怎么解读" → 命中知识库，不调工具。
- **能力调用**：发一个 SMILES 让它算性质或判断成药性 → 触发 `mcp_aidd_calc_molecule_properties` / `filter_molecule` 真跑 RDKit。
- **混合**：问"给我 top 候选分子并解释筛选依据" → 调 `get_example_candidates` 取数据 + 知识库解释指标。

---

## 附：字段速查（示例数据列）

- `stage2_final_candidates.csv`: `parent_id, original_smiles, generated_smiles, sa_score, mw, logp, tpsa, qed`
- `stage4_diffdock_rescored.csv`: `Index, parent_id, original_smiles, generated_smiles, sa_score, mw, logp, tpsa, qed, diffdock_score, status, rescored, rescored_time`
- `stage5_vina_summary.csv`: `index, parent_id, diffdock_score, vina_score`
- `stage8_md_analysis.csv`: `Ligand, Protein_CA_RMSD_Avg, Ligand_RMSD_Avg, Frames, Stability`
- `filter_molecule` 返回属性: `mw, logp, tpsa, rotatable, sa_score, qed, lipinski_violations`
