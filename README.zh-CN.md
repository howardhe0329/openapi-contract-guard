# Cloopen API Contract Guard

[English](./README.md) | **简体中文**

一个 Spec Kit 扩展，在 `after_plan` 阶段将**已发布的基线 OpenAPI 合同**与当前功能的**候选 OpenAPI 合同**进行比对，报告可能破坏现有调用方的接口变更。

- **三态结论**：`PASS` / `FAIL` / `UNVERIFIABLE` → 退出码 `0` / `1` / `2`。
- **advisory 默认**（`optional: true` hook——不阻塞 `/plan → /tasks`）。
- **离线只读**：无网络出站、不读取密钥、不修改合同或源文件。
- **可追溯**：每项风险携带接口路径、HTTP 方法、规则 id、before→after 实际值、严重度和建议动作。

## 结论语义

| 退出码 | 结论 | 含义 |
|--------|------|------|
| `0` | `PASS` | 无破坏性变更，或全部已被例外清单覆盖 |
| `1` | `FAIL` | 存在未确认的破坏性变更 |
| `2` | `UNVERIFIABLE` | 输入缺失/不可解析/不支持/候选非唯一或越界/主版本不一致/无法分类——**绝不输出 PASS** |

## 破坏性变更规则（13 条）

接口：`endpoint.removed`、`method.changed`
请求参数：`request_param.required_added`、`request_param.required_tightened`、`request_param.type_changed`
请求体：`request_body.required_added`、`request_body.type_changed`、`request_body.enum_shrunk`、`request_body.media_type_changed`
响应：`response_field.removed`、`response_field.type_changed`、`response_enum.shrunk`、`response_status.removed`

非破坏性增量（新增接口/可选参数/枚举取值/2xx 字段/状态码、放宽约束、删除必填请求字段）**不报告**。

## 命令

| 命令 | 说明 |
|------|------|
| `speckit.contract-guard.check` | 运行合同兼容性检查并生成报告 |

## Hooks

| 事件 | 命令 | 可选 | 说明 |
|------|------|------|------|
| `after_plan` | `speckit.contract-guard.check` | 是 | 比对基线与候选合同；advisory（设计为不阻断，经 R3 验证） |

## 配置

存放于 `.specify/extensions/contract-guard/contract-guard-config.yml`（由 `config-template.yml` 拷贝）：

```yaml
baseline_path: "samples/baseline.openapi.yaml"
candidate_path: "contracts/candidate.openapi.json"  # 功能目录内单文件；禁止 glob
allowlist_path: ""
candidate_scope: "full"
rules: { endpoint.removed: true, ... }   # 13 个开关，默认全开
api_major_version_source: "info_version"  # explicit | info_version | server_prefix
block_on_fail: false                      # advisory 默认
```

候选路径 MUST 解析为恰好一个功能目录内相对路径文件。非唯一 → `candidate_ambiguous`；路径逃逸功能目录 → `candidate_out_of_bounds`；均输出 UNVERIFIABLE。

## 安装

```bash
# 本地安装（从本仓库）
specify extension add ./extension --dev

# 远程安装（从 GitHub）
specify extension add contract-guard \
  --from https://github.com/howardhe0329/cloopen-api-contract-guard/archive/refs/heads/master.tar.gz

# 验证
specify extension list | grep contract-guard
```

Python 3.9+，需要 `PyYAML` 和 `jsonschema`（可离线安装）。

## 安全降级

任何输入问题均输出 `UNVERIFIABLE`（退出码 2）并注明原因——扩展在无法验证安全性时**绝不**静默输出 PASS。

## 报告

写入 `<feature_dir>/reports/contract-guard-report.{json,md}` 并在 stdout 打印摘要。报告仅含定位与判定所需的最小信息——不含示例数据、PII、内部主机名或密钥占位。
