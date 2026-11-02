# 第二批default-off Stage0–5：当前接线与门禁

状态：LOCAL_WIRING_PARTIAL，Production关闭。前置三样交付不等于缺失referenceID契约和政策已获批准。

|Stage|现有owner/caller|本轮验证/缺项|
|---|---|---|
|0|canonical策略 + native lifecycle/router + entry gates|本地身份/门禁测试；不能只改native_caller_available=False|
|1|MakerExposureLedger→canonical submit/accept/fill/terminal|既有ledger与eventcallback，暂停残留不是已提交能力|
|2|_continuous_reconcile_quote→maker_slots双侧 + NT Clock driver|现有单层/三层caller测试；owned-state及外部scope需进一步联接|
|3|native live_portfolio_batch_admission + reservations|quote阶段batch已存在；最终dispatch continuous_submit_admission目前只venue复核，并拒绝其它symbol open/inflight。不能冒充完整连续多标的pending-aware组合重验|
|4|Rust maker_inventory及MakerCloseAdmission|sizing本地；app maker_close_wire是failclosed残留，Hedge原生路由未证明，不自动接入或放行|
|5|三档slots+timer；maker_transport_wire|三档/driver本地通过；transporthelper未接真实dispatch，Strategy调用不等于真实HTTP。5/10分组仅local seam，endpoint/weight/order-count未验收|

## 本轮真实测试

命令：.venv-nt-wheel/bin/python -m pytest tests/test_continuous_driver.py tests/test_canonical_three_level_opening.py tests/test_maker_command_admission.py tests/test_maker_transport_wire.py tests/test_native_transport_api.py tests/test_maker_close_binding.py -q

结果从 /tmp/lattice-second-batch-existing-wiring.log 提取后记入当前报告。mock transport或detachedfixtures只证明本地，不证明账户/HTTP。

## 不自动实施的变更

- 将最终组合重验接入dispatch涉及跨模块，并需scope/reservation契约；自动wire规则下待批准，不能将其它symbol有open都拒绝当持续做市已完成。
- batch改为先全部准备再统一发送改变caller时序；必须独立设计/批准，禁止这轮顺手改变。
- Hedge close是控制写入、跨模块及venue语义依赖；待批准且必须先证明route，绝不通过fixture假装支持。
- referenceID外部schema/lookup规则尚未定义；现有operation/epoch字段关系已实测，但不造新拼接ID冒充契约。

因此本轮推进无依赖现有default-off接线的真实本地验证与缺失清单；不扩大控制接口，不新增跨模块计算，不启用Production，不声明Stage0–5全部接通。
