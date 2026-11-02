# S1 active integration input manifest

This checkpoint is not a freeze for B1. S1 source integration is still in progress.

- Parent HEAD before this note: eb370b05fc32d62d83c508d70925ab62280b3c9c; MMRS7519e362637ac77cfe6387ab976b7a749cad4e5c; committed NT baseece4e1bcb892ee647e749294d1384c64d07b8b5a plus current dirty S1 source.
- Current compile CHECK proc_14ba9eddc2cc / PID187832, log native-integration-check2.log. First check proc_e209dc98a79a exited101 because generated stub trait rejects &[u8]; fixed PyCache signature to borrowed Bound<PyBytes>, retaining pre-copy size limit. Ordinary type fix, no live permission change or escalation.
- Original targeted parser current-source tests done: exact zero-wallet RED1failed101→GREEN1passed0; account parser regression5passed0. The initial short-exact zero-test exit is retained but explicitly excluded.
- Raw provenance new inline test is staged but has not executed actual RED. Do not implement until a current-source executable runs this exact test and fails expected state.info assertion. Existing stale parser executable lacks the new test and zero-test result is invalid.
- Income interval planner source now wired to native HTTP and execution bootstrap; needs Cargo typecheck/behavior. Current bootstrap explicitly says UTC_DAY_BOOTSTRAP_NOT_CONTINUOUS_WATERMARK; persistent cross-day interval caller still pending. Parent added positive tranId and (asset,type,id) identity; compile validates actual error conversions.
- Native async protection request/poll uses existing Redis CAS worker; direct mailbox4tests passed after owner replacement RED. Real Redis integration, PyCache installed behavior and startup async readback remain pending. Receipt IDs are process-unique, invalid across restart; never restore pending IDs.
- ProtectionV2/clock source committed0f717b8; parent lattice cargo check exit0, clock18passed/income2passed. No native wheel or installed artifact promotion. Old-loaded V2 tests1passed14skipped—not V2 PASS.

All no-network protection state and M1a receipt hashes unchanged; source new native interfaces do not authorize Q1. No active runner/lease. Remaining S1 work is explicit in evidence/construction/checkpoint.json. Resume current check/process; do not duplicate a compile. Four planned B1/B2 release artifact builds have not started.


Latest live input: original native check proc_fcb31339a3be PID208417 for read/timeout-hardening. First check failed ReplySender Clone (ordinary trait compatibility); parent derived Clone and retried. Must verify child has stopped writing database.rs before calling this source freeze—test source may have progressed during check. Current NT head4cea1efcfbb5204b40ba57fe53dfa4828f4ff868 plus dirty read/timeout source; parentHEAD71ea118... plus later commits. Clock tests on old loaded artifact currently FAIL10 missing ExchangeClockV1; this is expected missing installation, NOT a green current suite. Parent envelope actual10passed local arithmetic only. B1 build still required.
