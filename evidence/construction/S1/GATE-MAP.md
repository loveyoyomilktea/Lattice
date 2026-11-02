# S1 source and runtime gate map

Only two stage exits are used: SOURCE_LOCAL_ACCEPTED and DELIVERED_AT_Qn. Individual unresolved predicates remain PARTIAL/BLOCKED, with reasons in failures.json; those do not create alternate stage exits.

After latest local source revisions:
- Cache lifecycle: local SOURCE_LOCAL_ACCEPTED, RED2failed→GREEN3passed; native Cache regression436passed2ignored; actual Redis/installed PyCache not exercised.
- Cooldown: local SOURCE_LOCAL_ACCEPTED; original MMRS risk predicates reevaluated, parent scoped suite exit0.
- Income V2: local pure checkpoint5tests passed; typed PyO3 cargo check exit0; explicit QueryAccount native path typecheck exit0; loaded strict behavior and persisted actual caller remain unexercised.
- Native time fact: helper6tests and adapter check passed. No shared native monotonic-domain current-time accessor yet; Python monotonic must not be used as if same epoch.
- Protection startup: request→poll→scope validation and dispatch denial wired. Present payload still requires original native state/policy validation; Missing still requires verified baseline and backend checkpoint confirmation. These states do not grant permissions.
- Continuous account cut: original generation/ingress fence remains fail-closed for unproven deltas. Stateless envelope arithmetic does not manufacture fact completeness or ready permissions.

Therefore S1 cannot yet exit SOURCE_LOCAL_ACCEPTED. S1 real predicates deferred to B1/Q1 and S6/Q2 per original plan, but unimplemented required source cannot be deferred as if it were only a missing venue event.
