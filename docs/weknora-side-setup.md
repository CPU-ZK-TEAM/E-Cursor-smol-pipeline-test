# WeKnora 侧接入 AIDD —— 操作清单

本文件列出**在 WeKnora 侧需要做的事**，供部署/演示时照着执行。代码/配置改动已完成（见文末"已完成的改动"），以下是需要你手动操作的运行步骤。

前提：smol-pipeline 的 MCP 服务器已在宿主机启动（`py -V:3.12 -m smol_pipeline.mcp_server`，监听 8010）。

---

## 步骤 1. 重启 WeKnora 加载新配置

新增的内置 Agent（`config/builtin_agents.yaml`）与 Skill（`skills/preloaded/aidd-drug-discovery/`）在启动时加载，改完需重启：

```bash
cd E:\Cursor\WeKnora
docker compose up -d        # 或对应服务的 restart
```

重启后在 Agent 列表里应能看到"药物研发助手"(🧬)。

## 步骤 2. 确认沙箱模式（Skill 生效的前提）

Skill 需要沙箱开启才会加载。检查 `.env`：

```
WEKNORA_SANDBOX_MODE=docker      # 或 local
```

- 已开启：Skill 正常加载，Agent 会被引导何时调用 `mcp_aidd_*` 工具。
- 未开启且不便开：接入仍可用，只是退化为"系统提示词 + MCP 工具"，去掉 Skill 引导层。可把 Agent 的 `skills_selection_mode` 视为无效。

## 步骤 3. 注册 MCP 服务（接入的关键步骤）

让 WeKnora 连上 smol-pipeline 的 MCP 服务器。二选一：

### 方式 A：REST API（需 Admin，用租户 X-API-Key）

```bash
curl -X POST http://localhost:8080/api/v1/mcp-services \
  -H "X-API-Key: sk-xxxx" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "aidd",
    "description": "smol-pipeline AIDD 工具",
    "transport_type": "sse",
    "url": "http://host.docker.internal:8010/sse",
    "enabled": true
  }'
```

### 方式 B：Web UI

在设置里的 MCP 服务处新增：
- 名称：`aidd`
- 传输类型：`SSE`
- URL：`http://host.docker.internal:8010/sse`
- 启用：是

> 关键点
> - 名称必须填 `aidd`：工具会注册为 `mcp_aidd_{工具名}`，与 Skill 中引用的 `mcp_aidd_*` 对应。
> - 传输必须是 SSE：WeKnora 出站连接禁用 stdio。
> - Docker 里访问宿主机用 `host.docker.internal`；Linux 需在 `docker-compose.yml` 给对应服务加 `extra_hosts: ["host.docker.internal:host-gateway"]`。

## 步骤 4. 验证 MCP 已被发现

```bash
# 测试连通
curl -X POST http://localhost:8080/api/v1/mcp-services/<service_id>/test -H "X-API-Key: sk-xxxx"

# 列出工具，应看到 8 个 (describe_pipeline / calc_molecule_properties / filter_single_molecule / ...)
curl http://localhost:8080/api/v1/mcp-services/<service_id>/tools -H "X-API-Key: sk-xxxx"
```

能列出工具即表示发现成功。

## 步骤 5. 预先上传知识（你原有的手动流程）

在 Web UI 新建知识库（如"EGFR / AIDD 药物研发"），上传 AIDD 相关文档。
可选素材：本仓库的 `docs/aidd_domain_knowledge.md`。
（Agent 运行时只检索，不写入，无需任何灌库脚本。）

## 步骤 6. 选用 Agent 并测试

在会话中选择"药物研发助手"，验证三类问题：

| 类型 | 示例 | 预期走向 |
|------|------|----------|
| 知识问答 | "Vina score 怎么解读 / Stage 4 在做什么" | 走知识库检索，不调工具 |
| 能力调用 | 发一个 SMILES："算下这个分子的成药性" | 调 `mcp_aidd_calc_molecule_properties` 真跑 RDKit |
| 看结果 | "给我 top 候选分子" / "对接排名" | 调 `mcp_aidd_get_example_candidates` 等，返回演示数据并标注 |

---

## 已完成的改动（无需你再动代码）

WeKnora 仓库：
- `config/builtin_agents.yaml`：新增 `builtin-aidd`（"药物研发助手"），已设 `mcp_selection_mode: all`（自动纳入已启用的 MCP 服务）、绑定 Skill。
- `skills/preloaded/aidd-drug-discovery/SKILL.md`：AIDD 工作流与工具使用说明。

smol-pipeline 仓库：
- `smol_pipeline/mcp_server.py`：SSE MCP 服务器（8 个工具）。
- `requirements.txt`：新增 `mcp`。
- `docs/aidd_domain_knowledge.md`：可选的领域知识素材。

## 常见问题

- 看不到"药物研发助手"：未重启 WeKnora，或 `builtin_agents.yaml` 未被容器加载（确认挂载/镜像已更新）。
- 工具没被调用：MCP 服务未注册成功或名称不是 `aidd`；用步骤 4 验证。
- 连接失败：MCP 服务器未启动、端口不是 8010、或容器无法解析 `host.docker.internal`（Linux 配 `extra_hosts`）。
- Skill 未加载：`WEKNORA_SANDBOX_MODE` 未开启。
