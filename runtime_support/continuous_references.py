"""Evidence reference wiring only, not a second decision or order owner."""


def pin_desired_inputs(sink, *, symbol, side, level, generation, snapshot, admission):
    """Pin the exact native decision inputs BEFORE calling set_desired[_intent].

    Pass the actual portfolio batch/venue or close-planner results, not a later
    reconstruction from ctx. The sink detaches once, only on an actual desired
    change. This token acknowledges queue acceptance, not disk persistence.
    Store only the returned token beside the caller's existing native identity;
    this module does not maintain a parallel slot/generation ledger.
    """
    token = sink.enqueue_pinned('lifecycle', dict(
        event='desired_generation_inputs', symbol=symbol, side=side, level=level,
        generation=generation, snapshot=snapshot, admission=admission),
        reference_id=('desired', symbol, side, level, generation), symbol=symbol)
    if token is None:
        return None  # Native caller must fail closed and leave desired unchanged.
    return token


def release_retired_desired_pin(sink, token, slots, *, symbol, side, level):
    """Delegate retirement verification to the native desired-state reader.

    Unknown/absent native state and unchanged generations retain the pin. The
    sink calls ``desired_reference_view`` itself and compares its exact native
    tuple to the pin identity. No order terminal/fence claim is synthesized.
    The sink retains queued records until append succeeds.
    """
    try:
        status = sink.reference_status(token)
    except (KeyError, TypeError):
        return False
    identity = status.get('reference_identity')
    if (not isinstance(identity, tuple) or len(identity) != 5
            or identity[:4] != ('desired', symbol, side, level)):
        return False
    return sink.release_desired_reference(token, native_slots=slots,
        symbol=symbol, side=side, level=level)


def release_acknowledged_references(sink,identities,*,acknowledged_order_ids):
    """Only use IDs from Cache's verified durable retirement ACK.

    That owner has already checked terminality/dependencies and installed the
    late-event fence; the object may already be absent from Cache at this point.
    """
    for order_id in acknowledged_order_ids:
        identity=identities.get(str(order_id))
        if identity is not None:
            release_terminal_reference(sink,identity,terminal=True,late_event_fence=True)

def pin_command_inputs(sink,identity,*,order_id,symbol,snapshot,admission):
    if 'evidence_reference_token' in identity:
        raise ValueError('dispatch input reference already bound')
    token=sink.enqueue_pinned('lifecycle',dict(event='command_consumed_inputs',
        order_id=order_id,snapshot=snapshot,admission=admission,
        generation=identity['generation'],purpose=identity.get('purpose'),
        position_id=identity.get('position_id')),reference_id=order_id,symbol=symbol)
    if token is None:raise ValueError('command evidence reference rejected')
    identity['evidence_reference_token']=token

def release_terminal_reference(sink,identity,*,terminal,late_event_fence):
    token=identity.get('evidence_reference_token')
    if token is None:return True
    if terminal is not True or late_event_fence is not True:return False
    if sink.reference_status(token)['state']!='written':return False
    sink.release_reference(token,terminal=True,late_event_fence=True)
    del identity['evidence_reference_token']
    return True

def sweep_terminal_references(sink,identities,*,lookup,completed_ids,late_fenced_ids=frozenset()):
    """Require Cache terminal, router completion and explicit native late fence.

    A router completion alone is not proof of late-event retirement. Unknown or
    missing native acknowledgements retain the reference conservatively.
    """
    for order_id,identity in list(identities.items()):
        if ('evidence_reference_token' not in identity or order_id not in completed_ids
                or order_id not in late_fenced_ids):
            continue
        order=lookup(order_id)
        if order is None or order.is_closed is not True:
            continue
        release_terminal_reference(sink,identity,terminal=True,late_event_fence=True)
