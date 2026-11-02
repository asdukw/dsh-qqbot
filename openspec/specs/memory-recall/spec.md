# memory-recall Specification

## Purpose

每轮回复前从同一会话的历史消息中选择与当前发言相关的片段，确保注入内容不与模型当前上下文重复、带可读时间，并且不重复注入相同文本。

## Requirements

### Requirement: 每轮召回排除当前上下文
系统 SHALL 只在模型当前上下文之外选择“相关历史”：DSH 路径排除活动 session 开始之后的消息，thin-client 路径排除已渲染进 history 窗口的消息。无法确定边界时，系统 SHALL 保持现有召回行为，而不是返回空结果。

#### Scenario: 当前 DSH session 的消息不重复召回
- **WHEN** 某条消息属于当前活动 DSH session 且命中查询词
- **THEN** 它不会出现在本轮 `[相关历史]` 中

#### Scenario: 上一 session 的消息仍可召回
- **WHEN** 某条消息早于当前活动 session 的开始时间且命中查询词
- **THEN** 它仍可出现在本轮 `[相关历史]` 中

#### Scenario: thin-client 排除已渲染的 history
- **WHEN** thin-client 已把最近 N 条消息放进 history 窗口
- **THEN** 这 N 条消息不会再次出现在 `[相关历史]` 中

#### Scenario: 边界不可用时保持旧行为
- **WHEN** 当前会话没有可用的 session 或 history 边界
- **THEN** 召回仍按原有下界执行，不因缺少上界而关闭

### Requirement: 召回行带时间
每条召回结果 SHALL 以 Asia/Shanghai 时区显示 `MM-DD HH:MM` 时间；没有有效时间戳时 MUST 省略时间而不是显示 1970 年。

#### Scenario: 显示消息时间
- **WHEN** 一条召回消息带有有效时间戳
- **THEN** 该行包含对应的 `MM-DD HH:MM`

#### Scenario: 缺少时间戳
- **WHEN** 一条召回消息的时间戳缺失或小于等于 0
- **THEN** 该行只显示角色和内容

### Requirement: 重复内容只出现一次
同一轮召回中，空白归一化后内容相同的消息 SHALL 只保留一条。

#### Scenario: 多个 session 中的同一句话
- **WHEN** 两条命中消息的空白归一化后内容相同
- **THEN** `[相关历史]` 只包含其中一条

### Requirement: 保留现有召回边界
本轮改动 MUST NOT 改变 `persona.cutoff` 下界、短查询 LIKE 回退、最多 3 条和 600 字的输出预算。

#### Scenario: 人设切换前的内容仍被排除
- **WHEN** 消息早于当前 persona 的 cutoff
- **THEN** 它不会出现在 `[相关历史]` 中

#### Scenario: 短查询
- **WHEN** 查询去空白后不足 3 个字符
- **THEN** 召回按原有 LIKE 回退处理

#### Scenario: 输出预算
- **WHEN** 命中超过 3 条或总长度超过 600 字
- **THEN** 输出仍按原有上限截断
