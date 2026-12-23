# UNKNOWN and unlock

UNKNOWN means the controller could not independently prove one operation's result. Inspect the original Operation, then unlock if later work must proceed. Unlock retires that original's protection. It does not settle the UNKNOWN, stop leftover work, undo effects, or replay the operation. Reconcile remains optional when independent proof exists. Use [UNKNOWN manual recovery](../process/UNKNOWN_MANUAL_RECOVERY.md) for the current operator path. The Chinese explanation below is the same current contract.

# UNKNOWN 和解锁：这套系统在干什么

UNKNOWN 不是盒子坏了，也不是网络断了。它只表示：**这一次操作的结果，控制器没能独立证明。**

比如启动请求已经发出去了，回执丢了；或者控制器重启时，那次操作做到一半。这时候不能假装成功，也不能假装没发生，更不能拿同一个请求再做一遍。账本就把这次操作记成 UNKNOWN。

把它想成一张没对完的账：账还在，不等于门还锁着。

## 以前为什么会卡住

以前 UNKNOWN 同时干了两件事：

1. 记下“结果没证明”。
2. 挡住后面可能冲突的操作。

挡住本身是对的。问题是，解开这把锁的路又窄又碎：有的只能本机 root 审，有的只认某几种动作，有的要求盒子已经停、回执还在、以前处理过同类问题。结果就是锁加上了，钥匙却配不齐。十几条 UNKNOWN 可以一直解不开。

## 现在怎么拆开

只留四层，各管一件事：

1. **结果**：这条操作可以继续显示 UNKNOWN。历史就是历史。用原来的幂等键重放，还是返回原来的收据，不会再对 Incus 做一次。
2. **防御**：只要这条还是 UNKNOWN，并且还没解锁，冲突操作继续被挡住。进行中的操作仍然按“忙，请等原来那条”处理。那不是 UNKNOWN 解锁的对象。
3. **解锁**：对指定的一条 UNKNOWN，做一次 unlock。MCP 和 CLI 走同一笔账本事务。解锁只拿掉防御。
4. **结算**：如果后来证据够了，reconcile 仍可以把原件改成成功或失败。这是可选项，不是解锁前提。

解锁成功后：

- 原件还是 UNKNOWN
- 保护状态变成已解除
- 后面所有判断只问一句：这条还在挡吗？

### 用大白话走一遍

1. 你让盒子执行一条命令。
2. 控制器把这件事记进账本，再去让 Incus 干活。
3. 如果中途控制器重启，或者回执对不上，账本不敢写成成功，也不敢写成失败，于是写成 UNKNOWN。
4. 这时同一台盒子上可能冲突的后续操作会被挡住，避免两件事抢同一份现场。
5. 收据下一步会指向 inspect。你先 inspect，确认这就是那条原件。
6. 若后面还要干活，你 unlock。控制器只做一件事：记下“这把锁拿掉了”。
7. 原件还是 UNKNOWN。Incus 里的机器该在还在，该跑还跑。
8. 再看 leftover：盒子、文件、产物、Peer、转发。用普通停止、删除、中止或重新授权处理。这些后续操作不改写原来的 UNKNOWN。
9. 后面的启动、停止、删除、新建、Doctor、升级、卸载，都按普通规则走，不再因为这条历史 UNKNOWN 失败。证据够了，仍可选择 reconcile 结算原件。

## 解锁会做什么、不会做什么

会做：给这条 UNKNOWN 记一笔解锁收据，让它不再当锁。账本上会留下：

- 一条成功的 `operation_recover` 收据，键是 `unlock:` 加上原件 ID
- 一条 `recovery_audit`，决定是 `UNKNOWN_UNLOCKED`
- 原件上一条 `UNKNOWN_UNLOCKED_NO_REPLAY` 事件

不会做：不改 Incus，不删盒子，不收养机器，不把 UNKNOWN 改成成功，不重放原来的操作。

所以如果 Create 其实已经把机器建出来了，解锁不会误删它。后面如果再建同名盒子失败，那是名字或实物冲突，用普通的查看和删除处理，不再叫 UNKNOWN 锁。

native 还在跑也可以解锁。解锁不是停机，也不是回收。盒子还在跑时，Delete 仍会按普通规则要求先 Stop。那是删除合同，不是 UNKNOWN 锁。

## 谁能解锁

- 远程 MCP：`operation_recover`，`mode=unlock`，带上原件 ID 和新的幂等键。
- 本机 CLI：`boxweave recover --action unlock --operation <原件ID> --recovery-key <新键> --approve-local -project <项目>`。

两边调用同一笔解锁事务。远程 Actor 和本机 CLI 在这件事上是同一类能力。任何动作、任何 `error_class`、以前没见过的问题，都可以解。拒绝只应来自：看不到这条原件、它不是 UNKNOWN、缺幂等键、同一把键用在了不同意图上。

同一把解锁键重放，返回原来那张解锁收据，不会再解一次，也不会改原件结果。已经解开的 UNKNOWN 再用一把新键 unlock，只会再记一笔“已经解开”，不会把原件改成成功。`operation_get` 看解锁收据时，应能顺着找到原来那条 UNKNOWN。

活动列表和 host_status 不再把已经解锁的 Peer / 转发 UNKNOWN 历史当成还在挡路的问题。

嵌套层各解各的账本。外层 MCP 解不了内层控制器里的 UNKNOWN。要解哪一层，就对哪一层的 MCP 或 CLI 说话。

## 解锁前和解锁后

解锁前：冲突操作继续返回 `UNKNOWN_BLOCKER`。先 inspect 原件，再决定是否 unlock。

解锁后：同一台盒子的后续操作、删除、就绪检查、新建、容量、Doctor、升级、排空、卸载，都不应再因为这条历史 UNKNOWN 失败。再 inspect 这条原件时，保护状态是已解除，处置是不必再为了解锁去做恢复。`operation_get`、`operation_list`、同一把键的原件重放，以及 `box_activity_get` 的总览和证据页，都按已解除历史来读下一步，不再要求本机复审或 inspect。若 Exec 输出元数据缺失，`operation_output_get` 仍诚实报告结果不明，但下一步改成读原件，而不是继续把它当成还在挡路的锁。原件记录还在，只是不再挡路。如果后来证据够了，仍可选择 reconcile 去结算。卸载看的是“还挡不挡”，不是“历史上有没有出现过 UNKNOWN”。

如果当初是产物或文件传输变成 UNKNOWN，解锁也不会把结果改成成功，也不会让这份没证明的对象继续上传或提交。解锁后它按历史处理：不再占活的产物或传输名额，也不再挡住升级。这份对象本身仍是结果不明，不能接着传。要清掉留下的文件，用中止；产物也可以删除。中止或删除是另一次普通操作，不会改写原来的 UNKNOWN。清掉之后，控制器重启也不能因为这条历史产物记录起不来。

Doctor 仍可能把已解锁的 UNKNOWN 显示成历史记录。那是给人看的旧账，不是还在挡路的锁。

如果当初是 Peer 或端口转发变成 UNKNOWN，解锁也不会改 Incus，也不会把那条授权记录改写成已撤销。中断后那条授权记录可能仍是 PENDING，也可能是 UNKNOWN。只要原件已经解锁，它就不再挡住别的操作。那条授权记录本身还在，属于留下的网络历史；同一方向以后要不要重新授权，按普通 Peer / 转发规则处理。停止和启动只保留已经确认的转发，已解锁的转发残留不当成还要保留的现场。以后若要在同一监听上再建转发，或删除这台盒子，这次普通操作会把那条已解锁残留改成已撤销，好让监听名额空出来；原件仍是 UNKNOWN。盒子都删掉以后，卸载和离线归档也把这条已解锁、已撤销的转发残留当成历史。原来已经确认成功、再普通删除的转发，仍然要有对应的成功删除证明。

如果这次中断发生在 Root 已经把授权写进 native ACL 和已发布策略之后，后面的新建、删除仍按那份已发布策略核对现场。解锁不会把已经生效的授权从 ACL 里拿掉。如果中断发生在策略还没发布之前，后面的核对也不会再被这份已解锁的未发布日志挡住。盒子都删掉以后，卸载和离线归档也把这份已解锁、已发布的残留授权当成历史，不再要求 Root 策略先变回空。还在生效的已确认授权仍会挡住卸载。

## 代码放在哪

- 写出 UNKNOWN：仍走原来的不确定结果路径。
- 判断还挡不挡：统一用同一套保护谓词 `effectiveClaimReleasedPredicate`。旧的本机收口、Update 释放、历史 `RELEASED`，以及新的解锁见证，都算“已经不挡”。
- 解锁：`internal/state/unknown_unlock.go`。
- MCP / CLI：只调用这笔事务。
- 结算：继续留在 recovery 里，不再决定能不能解开。
- 维护：Doctor、升级、排空、卸载都问同一句“还挡不挡”。已解锁的 UNKNOWN 可以留在完整历史见证里，但不能再当未了结原件。

Schema 仍是 10。解锁记在现有 recovery 账本上，不新开一张表，也不为这件事单独升 schema。

## 嵌套验收时实际看到的事

在独立的嵌套实验室里，用控制器重启做出真实 UNKNOWN 后：

- 解锁前，后续 Exec 和 Stop 会被挡住
- MCP unlock 和 CLI unlock 都能拿掉防御
- 原件仍是 UNKNOWN，同一把原幂等键重放仍返回原来的 UNKNOWN
- Incus 里的盒子身份和 Running 状态不变
- 解锁后可以继续 Exec、wait_ready、再新建、Doctor、先 Stop 再 Delete
- 内层盒子清掉后，卸载计划可以变成 ready
- Peer 解锁后若 Root 已经发布了那条授权，盒子删掉后卸载仍把这份残留当成历史

这只证明该候选构建在那台嵌套实验室里的这些断言。外层 L0 没有升级。同版本不同构建的升级仍会被产品拒绝。

第二轮在新实验室里又看到：内层控制器重启或被 SIGKILL，都能做出 UNKNOWN 并解锁。只把内层盒子强行停掉，不一定会留下 UNKNOWN。更深一层的 enforce 宿主需要实验室自己的 inherited-enforce 配置才能初始化内层 Incus；产品安装默认不会改这一点。第三层安装必须带上完整安装器，不能只拷薄封装。

使用上还有几条边角，不是这次要改的产品能力：解锁仍是一条一条解，没有批量解锁。解锁不会收养 Create 留下的机器；后面同名再建失败，那是名字或实物冲突。同版本不同构建不能原地升级。外层已发布控制器要等升级后，才能解开自己的 UNKNOWN。

## 后续再优化

这次已经做的简单理顺：未解锁 UNKNOWN 的收据下一步改为 inspect；inspect 之后若结果仍证明不了，下一步改为读证据，不再把本机复审当成默认下一步；活动证据在未解锁时标 `PROTECTION_RETAINED_NO_REPLAY`，解锁后标结果仍不明；使用路径写成“找原件 → inspect → 需要继续就 unlock → 看 leftover → 普通后续”。

UNKNOWN 出现后，产品里没有单独叫“还原现场”的机制。配套名字仍是 recovery。解锁不改 Incus。Agent 调查环境是使用上的核对。写出修复代码再升级，属于开发 BoxWeave 本身。

留给下次的复杂工作：

- 把 reconcile、discard_create、project_repair、本机收口按动作收成一份可选结算说明，不再散落在多份恢复文档里。
- 没有批量解锁。
- 解锁不收养 Create 留下的机器；同名再建失败仍是名字或实物冲突。
- Create、Delete、Peer、转发的结算证据规则仍然各不相同。
- 外层已发布控制器要等升级后，才能使用这套新的下一步提示。
