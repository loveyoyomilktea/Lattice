use super::*;

fn config() -> BTreeMap<String, String> {
    [
        ("max_daily_loss_amount", "50"),
        ("max_volatility", "3"),
        ("max_consecutive_losses", "3"),
        ("rapid_drawdown_threshold", "0.5"),
        ("rapid_drawdown_window_ms", "10000"),
        ("cooldown_duration_ms", "0"),
    ]
    .into_iter()
    .map(|(k, v)| (k.into(), v.into()))
    .collect()
}
fn identity() -> BTreeMap<String, String> {
    [
        ("account", "real-owner-test"),
        ("currency", "USDT"),
        ("environment", "OFFLINE"),
        ("policy", "MMRS_CASHFLOW_NEUTRAL_V2"),
        ("source_cut", "baseline"),
    ]
    .into_iter()
    .map(|(k, v)| (k.into(), v.into()))
    .collect()
}
#[test]
fn audit_owner_complete_flow_is_not_loss() {
    let mut owner = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    let row = [
        ("tranId", "1"),
        ("incomeType", "TRANSFER"),
        ("asset", "USDT"),
        ("income", "100"),
        ("time", "1500"),
    ]
    .into_iter()
    .map(|(k, v)| (k.into(), v.into()))
    .collect();
    assert_eq!(
        owner
            .observe_reported_income_equity_v2(
                "1100",
                vec![row],
                1000,
                2000,
                2000,
                "USDT",
                0,
                "cut-1",
                true,
                "cut-1",
                Some(100)
            )
            .unwrap(),
        "100"
    );
    assert_eq!(owner.inner.daily_loss(), Decimal::ZERO);
    assert!(owner.normal_maker_allowed());
}

#[test]
fn audit_owner_nonatomic_facts_never_upgrade_permission() {
    let mut owner = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    let facts = IncomeEvidenceFacts {
        response_complete: true,
        atomic_snapshot: false,
        no_inflight_proof: false,
        no_late_arrivals_proof: false,
    };
    assert_eq!(
        owner.accept_income_facts(facts).unwrap(),
        IncomeEvidenceClass::ObservedNonatomic
    );
    assert!(!owner.normal_maker_allowed());
    assert_eq!(owner.last_equity_report_ms(), 1000);
}

fn row(id: &str, kind: &str, amount: &str, time: u64) -> BTreeMap<String, String> {
    [
        ("tranId", id.to_string()),
        ("incomeType", kind.to_string()),
        ("asset", "USDT".into()),
        ("income", amount.into()),
        ("time", time.to_string()),
    ]
    .into_iter()
    .map(|(k, v)| (k.into(), v))
    .collect()
}
fn observe(
    owner: &mut ProtectionOwner,
    balance: &str,
    rows: Vec<BTreeMap<String, String>>,
    start: u64,
    end: u64,
    cut: &str,
    complete: bool,
) -> OwnerResult<String> {
    owner.observe_reported_income_equity_v2(
        balance,
        rows,
        start,
        end,
        end,
        "USDT",
        end / 86_400_000,
        cut,
        complete,
        cut,
        None,
    )
}
#[test]
fn audit_owner_missing_complete_cut_halts_without_commit() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    assert!(observe(&mut o, "1000", vec![], 1000, 2000, "a", false).is_err());
    assert_eq!(o.last_equity_report_ms(), 1000);
    assert!(o.income_checkpoint().is_none());
    assert!(!o.normal_maker_allowed());
}
#[test]
fn audit_owner_late_transfer_halts_without_advancing_watermark() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    observe(&mut o, "1000", vec![], 1000, 2000, "a", true).unwrap();
    assert!(observe(
        &mut o,
        "1100",
        vec![row("1", "TRANSFER", "100", 1500)],
        1000,
        3000,
        "b",
        true
    )
    .is_err());
    assert_eq!(o.income_checkpoint().unwrap().end_ms, 2000);
    assert!(!o.normal_maker_allowed());
}
#[test]
fn audit_owner_replay_is_idempotent_conflict_halts() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    let rows = vec![row("1", "TRANSFER", "100", 1500)];
    observe(&mut o, "1100", rows.clone(), 1000, 2000, "a", true).unwrap();
    assert_eq!(
        observe(&mut o, "1100", rows, 1000, 2000, "a", true).unwrap(),
        "0"
    );
    assert_eq!(o.inner.daily_loss(), Decimal::ZERO);
    assert!(observe(
        &mut o,
        "1101",
        vec![row("1", "TRANSFER", "101", 1500)],
        1000,
        2000,
        "a",
        true
    )
    .is_err());
    assert!(!o.normal_maker_allowed());
}
#[test]
fn audit_owner_withdrawal_funding_and_real_loss() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    let rows = vec![
        row("1", "TRANSFER", "-100", 1500),
        row("2", "FUNDING_FEE", "-10", 1600),
        row("3", "REALIZED_PNL", "-20", 1700),
    ];
    assert_eq!(
        observe(&mut o, "870", rows, 1000, 2000, "a", true).unwrap(),
        "-100"
    );
    assert_eq!(o.inner.daily_loss().to_string(), "30");
    assert!(o.normal_maker_allowed());
}
#[test]
fn audit_owner_crossday_keeps_checkpoint_and_halt() {
    let t = 86_399_000;
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", t, 0).unwrap();
    observe(&mut o, "940", vec![], t, t + 500, "a", true).unwrap();
    assert!(!o.normal_maker_allowed());
    observe(
        &mut o,
        "1040",
        vec![row("1", "TRANSFER", "100", 86_400_001)],
        t + 500,
        86_401_000,
        "b",
        true,
    )
    .unwrap();
    assert_eq!(o.income_checkpoint().unwrap().baseline_ms, t);
    assert_eq!(o.income_checkpoint().unwrap().end_ms, 86_401_000);
    assert!(!o.normal_maker_allowed());
}
#[test]
fn audit_owner_atomic_class_requires_every_flag_and_never_resumes_halt() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    for missing in 0..3 {
        let mut f = IncomeEvidenceFacts {
            response_complete: true,
            atomic_snapshot: true,
            no_inflight_proof: true,
            no_late_arrivals_proof: true,
        };
        match missing {
            0 => f.atomic_snapshot = false,
            1 => f.no_inflight_proof = false,
            _ => f.no_late_arrivals_proof = false,
        };
        assert_eq!(
            o.accept_income_facts(f).unwrap(),
            IncomeEvidenceClass::ObservedNonatomic
        );
    }
    assert_eq!(
        o.accept_income_facts(IncomeEvidenceFacts {
            response_complete: true,
            atomic_snapshot: true,
            no_inflight_proof: true,
            no_late_arrivals_proof: true
        })
        .unwrap(),
        IncomeEvidenceClass::Atomic
    );
    assert!(!o.normal_maker_allowed());
}

#[test]
fn audit_owner_full_restore_keeps_native_halt_and_replay_cursor() {
    let mut o = ProtectionOwner::new_v2(config(), identity(), "1000", 1000, 0).unwrap();
    observe(&mut o, "940", vec![], 1000, 2000, "a", true).unwrap();
    let state = ProtectionOwnerState {
        schema_version: 2,
        identity: o.identity().unwrap().clone(),
        native: o.inner.clone(),
        last_timestamp_ms: o.last_timestamp_ms(),
        last_equity_report_ms: o.last_equity_report_ms(),
        equity_baseline_ms: o.equity_baseline_ms(),
        income_checkpoint: o.checkpoint_state(),
    };
    let mut restored =
        ProtectionOwner::restore_state(state, config(), o.identity().unwrap().clone()).unwrap();
    assert!(!restored.normal_maker_allowed());
    assert_eq!(
        observe(&mut restored, "940", vec![], 1000, 2000, "a", true).unwrap(),
        "0"
    );
    assert_eq!(restored.inner.daily_loss().to_string(), "60");
}
