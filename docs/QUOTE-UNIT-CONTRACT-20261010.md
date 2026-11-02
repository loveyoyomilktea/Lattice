# Quote Unit Contract

Date: 2026-10-10
Scope: task 7 configuration schema for the canonical quote path.

## Decision

The quote model uses an explicit relative-price coordinate. Let `R` be the
observed midpoint used for the quote plan and `s` be a price in quote currency
per base unit. The model price coordinate is `x = s / R` and is dimensionless.
The native quote plan converts the model distance back to an absolute price by
multiplying by `R`. `R` is recorded as `scale_source=OBSERVED_MID`; there is no
implicit conversion or parameter rewrite.

The contract fields are:

- `contract_version=RELATIVE_MID_V1`: the coordinate interpretation is
  versioned and cannot be silently applied to legacy parameters.
- `model_price_unit=RELATIVE_TO_MID`: model prices and distances are relative
  to the observed midpoint.
- `gamma_unit=INVERSE_RELATIVE_PRICE`: risk aversion is defined in the
  dimensionless model price coordinate.
- `kappa_unit=INVERSE_RELATIVE_PRICE`: order-intensity distance decay is
  defined in the same coordinate.
- `sigma_unit=ANNUALIZED_LOG_RETURN`: volatility is the MMRS annualized
  standard deviation of log returns.
- `inventory_unit=BASE_UNITS`: inventory is signed base-asset quantity.
- `time_unit=YEARS`: the GLFT horizon is converted from milliseconds to years
  before model evaluation.
- `scale_source=OBSERVED_MID`: the observed midpoint supplies the explicit
  price scale for conversion back to quote currency.
- `quantity_scale_source=ORDER_BASE_QTY_PER_SYMBOL`: the model quantity unit
  is the symbol's configured `order.base_qty_per_symbol`; inventory must be
  expressed in base units and converted explicitly against that unit.

## Rationale

The pinned MMRS volatility owner returns annualized log-return volatility, not
absolute price volatility. The existing consumer already converts the horizon
to the MMRS time convention, but previously passed that volatility and the
absolute midpoint into an undocumented mixed-coordinate contract. The prior
SOL audit correctly rejected an implicit midpoint multiplication under the old
contract. This schema introduces a versioned, explicit coordinate contract;
it does not claim that the existing gamma or kappa values are calibrated for
every symbol and does not loosen the spread gate.

For local price-scale invariance, the intended normalized diffusion input is
`v = x * sigma`, evaluated at the current normalized price `x=1` when the
quote midpoint is the reference. Inventory remains base units and its model
quantity scale is the configured `order.base_qty_per_symbol`. Any conversion
must be represented in the schema and receipt; it must not be inferred from a
symbol name or changed per order.

## Exact model mapping and limitations

Let `Q` be NT signed base inventory, `L` the configured base quantity,
`R=mid`, `x=s/R`, `q=Q/L`, and `tau=horizon_ms/31_536_000_000` years.
The existing MMRS owner receives normalized midpoint `x=1`, inventory `q`,
volatility `v=x*sigma`, and the normalized gamma, kappa and penalty. Its
reservation price and full spread are:

`r_x = x - q*gamma*v^2*tau - q*phi*f(tau)`

`D_x = gamma*v^2*tau + (2/gamma)*ln(1+gamma/kappa)`

The absolute outputs are `bid=R*(r_x-D_x/2)` and
`ask=R*(r_x+D_x/2)`. Equivalently the absolute-price MMRS API may receive
`gamma_abs=gamma/R`, `kappa_abs=kappa/R`, `sigma_abs=s*sigma`,
`phi_abs=R*phi`, and inventory `q`. The two calls are algebraically equal.
Lattice Rust owns the conversion; MMRS remains the sole formula owner.
Python and PyO3 only transport configured inputs and native outputs.

Multiplying every market price and tick by `c>0` leaves log returns and `q`
unchanged. The raw outputs multiply by `c`; their side distances in bps
remain equal. Tick quantization can introduce symbol-specific discretization
and must retain the existing final bounds checks. Equal relative spreads
across different symbols require equal return cohorts and equal normalized
inventory, not merely equal gamma and kappa.

The mapping freezes diffusion at the current midpoint; it is a local
arithmetic approximation of log-price dynamics. Rolling the numeraire while
holding gamma fixed defines relative-wealth risk, rather than fixed absolute
CARA risk. For `U(W)=-exp(-alpha*W)`, `gamma=alpha*R*L`. For intensity
`lambda(d)=A*exp(-K*d)`, `kappa=K*R`: kappa is a distance decay slope, not
an arrival rate. Calibration must therefore bind quantity, instrument,
direction, observation window and data provenance. No calibration result is
claimed by this schema.

In particular, interpreting the legacy values gamma `0.5`, kappa `1.5` as
relative parameters yields `10000/gamma*ln(1+gamma/kappa)` =
`5753.641449035618` bps per side before the variance term. These values
cannot silently migrate and do not solve the 50 bps gate. The schema chooses
consistent coordinates; usable live parameters require explicit migration
and provenance. Neither a default parameter nor a fixture proves calibration.
The existing rolling MMRS clock and Linear penalty make the phi contribution
zero at `current_time=0`; this contract does not alter that clock behavior.

## Boundary

This task defines the configuration contract only. Parser enforcement is task
8, strategy consumption is task 9, removal of legacy fields is task 11, and
multi-symbol runner wiring is task 12. Until those tasks are independently
implemented and verified, the current runtime consumer remains on its existing
absolute-price native API and the SOL Testnet quote gate remains blocked.