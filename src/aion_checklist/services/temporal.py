"""Pure temporal planning. The repository commits the complete plan atomically."""
from dataclasses import dataclass, field

from aion_checklist.domain.activities import ACTIVITIES, TEMPORAL_RULES, FieldKind, Scope
from aion_checklist.domain.schedules import RuleMode, as_utc, parse_stamp, stamp
from aion_checklist.domain.validation import default_values


@dataclass(frozen=True)
class ValueUpdate:
    value: object
    at: str


@dataclass
class TemporalPlan:
    individual: dict = field(default_factory=dict)
    shared: dict = field(default_factory=dict)
    balances: dict = field(default_factory=dict)
    resets: dict = field(default_factory=dict)

    @property
    def has_work(self):
        return bool(self.individual or self.shared or self.balances or self.resets)


def build_plan(now, values, shared, balance_states, updated_at, reset_marks):
    now = as_utc(now)
    plan = TemporalPlan()
    defaults = default_values()
    shared_defaults = default_values(Scope.SHARED)
    for activity in ACTIVITIES:
        if not activity.rule or activity.kind == FieldKind.GROUP:
            continue
        rule = TEMPORAL_RULES[activity.rule]
        if rule.mode != RuleMode.CREDIT:
            continue
        for cid, character_values in values.items():
            value = character_values[activity.id]
            if value is None:
                continue  # Uninitialized is not an empty balance.
            key = (cid, activity.id)
            state = balance_states.get(key)
            if state is None:
                # Compatibility fallback for data created before balance metadata.
                anchor = updated_at.get(key, stamp(now))
                state = {"manual_updated_at": anchor, "processed_through": anchor,
                         "recovery_paused": rule.pause_at_cap and value == rule.cap}
                plan.balances[key] = state.copy()
            if rule.pause_at_cap and state["recovery_paused"]:
                continue
            anchor = max(parse_stamp(state["manual_updated_at"]), parse_stamp(state["processed_through"]))
            if now <= anchor:
                continue
            latest = rule.schedule.last_at_or_before(now)
            if latest <= anchor:
                continue
            current = value
            event = rule.schedule.next_after(anchor)
            last_credit = anchor
            # At most 56 energy credits or 7 ticket credits are needed to reach
            # the cap. Even a multi-year offline interval has bounded work.
            while event <= now and current < rule.cap:
                current = min(rule.cap, current + rule.credit)
                last_credit = event
                if rule.pause_at_cap and current == rule.cap:
                    break
                event = rule.schedule.next_after(event)
            paused = rule.pause_at_cap and current == rule.cap
            processed = last_credit if paused else latest
            if current != value:
                plan.individual.setdefault(cid, {})[activity.id] = ValueUpdate(current, stamp(processed))
            plan.balances[key] = state | {"processed_through": stamp(processed), "recovery_paused": paused}

    for rule_id, rule in TEMPORAL_RULES.items():
        if rule.mode != RuleMode.RESET:
            continue
        event = rule.schedule.last_at_or_before(now)
        previous = reset_marks.get(rule_id)
        if previous is not None and event <= parse_stamp(previous):
            continue
        event_stamp = stamp(event)
        plan.resets[rule_id] = event_stamp
        for activity in ACTIVITIES:
            if activity.rule != rule_id or activity.kind == FieldKind.GROUP:
                continue
            field_ids = [activity.id]
            if activity.kind in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK):
                field_ids.append(activity.id + ".done")
            for field_id in field_ids:
                if activity.scope == Scope.SHARED:
                    changed = updated_at.get((None, field_id))
                    if changed is not None and parse_stamp(changed) < event and shared[field_id] != shared_defaults[field_id]:
                        plan.shared[field_id] = ValueUpdate(shared_defaults[field_id], event_stamp)
                else:
                    for cid, character_values in values.items():
                        changed = updated_at.get((cid, field_id))
                        # A change made exactly on the boundary belongs to the
                        # new cycle: process reset first, then accept the edit.
                        if changed is not None and parse_stamp(changed) < event and character_values[field_id] != defaults[field_id]:
                            plan.individual.setdefault(cid, {})[field_id] = ValueUpdate(defaults[field_id], event_stamp)
    return plan
