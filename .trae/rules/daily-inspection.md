# 每日巡检协议（Trae CN 项目规则）

每天首次在 Trae 中开始工作时，先执行以下巡检动作，再处理用户新任务：

1. 读当日巡检报告：`F:\知识库\05_工作日志\reports\<当日日期>\daily_check.md`；
   不存在时先执行：
   `powershell -NoProfile -ExecutionPolicy Bypass -File "F:\知识库\03_代码仓库\tools\daily_check.ps1" -Software trae`
   再继续。
2. 复盘昨日：读 `F:\知识库\05_工作日志\reports\<昨日日期>\` 报告，及 `F:\知识库\_index\today_tasks.md` 中未勾选任务。
3. 查漏补缺：对报告「待补缺项」逐项处置——能当场补的立即执行，不能的登记进任务清单。
4. 回流：把处置结论写入当日报告末尾「Agent 处置记录」小节，注明 trae 与时间。

知识库根目录：`F:\知识库`；总入口：`F:\知识库\00-INDEX.md`；完整规则：`F:\知识库\00-AGENTS.md`。

降级约定：`F:\知识库` 不可访问时跳过巡检并提示用户，不得阻塞正常工作。
