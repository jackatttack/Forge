"""
Execution engine: runs each parsed op and records its result.

Role: run · Part of: forge/core

Executes parsed ops against a plain context dict and returns structured results.

Safety rule:
Only APPLIED results are clean. Any non-APPLIED result is recorded on
run['errors'] so the runner can classify the whole run as FAILED.
"""

import time
import traceback

from forge.core.operation_policy import resolve_policy
from forge.core.events import emit_event
from forge.core.models import make_result
from forge.core.registry import get_op
from forge.core.hinting import render_hints_for_result


# How much traceback to attach to an unexpected operation failure in dev
# mode. Enough to locate the fault; not so much that it dominates a packet
# being carried back through a clipboard.
DEV_TRACEBACK_LINE_LIMIT = 15


def _is_clean_status(status):
    return str(status or '').strip().upper() == 'APPLIED'


def _attach_hint(mod, result):
    if mod is None:
        return
    try:
        hint = render_hints_for_result(mod, result)
    except Exception as e:
        hint = 'HINT: hint rendering failed: %s: %s' % (type(e).__name__, e)
    if hint:
        result['hint'] = hint


def _record_run_error(run, result):
    if _is_clean_status(result.get('status')):
        return

    op = result.get('op') or '?'
    status = result.get('status') or 'FAILED'
    message = result.get('message') or ''
    text = '%s | %s' % (status, op)
    if message:
        text += ' :: ' + message

    run.setdefault('errors', []).append(text)

def validate_ops(parsed_ops):
    """
    Check every operation's static rules before any operation runs.

    Parsing proves each line is well formed; this proves each op's
    directives make sense together (a plain-file INSERT needs LINE or
    ANCHOR, and so on). Both happen before execution, so a bundle refused
    here has run nothing, which is exactly what FAILED_PARSE promises.

    validate() sees only the parsed op, never the filesystem. Checks that
    depend on file contents stay in each op's execute().

    Returns (errors, hints): error strings in the packet's usual
    'STATUS | OP :: message' shape, and hint dicts for run['parse_hints'].
    """
    errors = []
    hints = []
    for parsed_op in parsed_ops or []:
        op_name = parsed_op.get('op') or '?'
        target = parsed_op.get('target') or ''
        mod = get_op(op_name)
        if mod is None:
            errors.append('FAILED_PARSE | %s :: Unknown op: %s' % (op_name, op_name))
            continue
        validate = getattr(mod, 'validate', None)
        if not callable(validate):
            continue
        try:
            messages = validate(parsed_op)
        except Exception as e:
            messages = [type(e).__name__ + ': ' + str(e)]
        if not messages:
            continue

        result = make_result(op_name, target)
        result['status'] = 'FAILED_PARSE'
        result['message'] = '; '.join(str(message) for message in messages)
        errors.append('FAILED_PARSE | %s :: %s' % (op_name, result['message']))
        try:
            hint = render_hints_for_result(mod, result)
        except Exception as e:
            hint = 'HINT: hint rendering failed: %s: %s' % (type(e).__name__, e)
        hints.append({'op': op_name, 'target': target or '?', 'hint': hint})
    return errors, hints


def _finish_result(
    run,
    results,
    mod,
    result,
    on_event=None,
    index=None,
    total=None,
    started_at=None,
):
    control = result.get('surface_control')
    if isinstance(control, dict) and control:
        run.setdefault('surface', {}).update(control)

    _attach_hint(mod, result)
    results.append(result)

    # Keep the in-progress run observable by later ops in the same bundle.
    # This enables read-only inspection ops such as DIFF current.
    run['results'] = results

    _record_run_error(run, result)

    elapsed_seconds = None
    if started_at is not None:
        elapsed_seconds = round(
            time.monotonic() - started_at,
            6,
        )
        result['elapsed_ms'] = round(elapsed_seconds * 1000, 1)

    emit_event(
        on_event,
        'operation_finished',
        stamp=(run or {}).get('stamp') or '',
        index=index,
        total=total,
        op=result.get('op') or '?',
        target=result.get('target') or '',
        status=result.get('status') or '',
        elapsed_seconds=elapsed_seconds,
    )

def execute_ops(
    parsed_ops,
    project_root,
    run,
    environment=None,
    on_event=None,
    carried=None,
    step=None,
):
    """Run every operation in order and return their results.

    step(ctx, number, parsed_op) is asked before each operation that is about
    to run. None lets it. A (status, message) pair is its result instead, and
    any status but APPLIED stops every later effect. Dry runs use it to stand
    in for what is not tried, and confirmed runs to check that each step finds
    what was shown (forge.core.dryrun).
    """
    environment = (
        environment
        or (run or {}).get('environment')
        or {}
    )

    ctx = {
        'environment': environment,

        # Compatibility field for existing operations.
        # New code should prefer ctx["environment"]["project_root"].
        'project_root': project_root,

        'run': run,
        'last': None,
    }

    # Hash every file a pinned op targets before anything runs, so each
    # IF_VERSION pin is checked against the workspace the model read,
    # not against edits made earlier in this same bundle. If the snapshot
    # cannot be taken, check_pin falls back to hashing at check time.
    from forge.core.file_versions import (
        check_pin,
        is_versioned_op,
        note_version_after,
        pins_for_resume,
        snapshot_pins,
    )
    from forge.core.bundle_controls import (
        gate_name,
        requests_stop_on_failure,
    )

    # FORGE resume passes the operations that already applied in the run
    # being resumed (forge.core.resume). They are listed, not executed.
    carried = carried or {}
    carried_results = list(carried.get('results') or [])
    carried_count = len(carried_results)
    carried_stamp = str(carried.get('stamp') or '')

    try:
        pin_snapshot = snapshot_pins(ctx, parsed_ops)
        if carried_results:
            pin_snapshot = pins_for_resume(
                ctx, parsed_ops, pin_snapshot, carried,
            )
    except Exception:
        pin_snapshot = {}

    if run is not None:
        # Kept with the stored run so FORGE resume can check later pins
        # against the workspace this bundle started from.
        run['pin_snapshot'] = dict(pin_snapshot)

    results = []
    # Zero means later effects are allowed. Otherwise retain the
    # operation number responsible for the current stop.
    blocked_by = 0
    stop_reason = ''
    total_ops = len(parsed_ops)

    def policy_for(parsed_op):
        """Resolve this op's declared effect; see forge.core.operation_policy."""
        return resolve_policy(get_op((parsed_op or {}).get('op')), parsed_op)

    def parsed_is_mutating(parsed_op):
        # 'mutating' survives as the progress-event field name. It now means
        # any effect other than read, including undeclared extensions.
        return not policy_for(parsed_op)['runs_after_failure']

    def failure_blocks(parsed_op):
        """
        Return True when this op's failure should stop later effectful ops.

        STOP_ON_FAIL and assertion directives always gate. Otherwise the
        op's declared policy decides: read ops never block, and RUN
        declares that its own non-zero exit is an observation reported in
        the packet rather than a broken step.
        """
        if requests_stop_on_failure(parsed_op):
            return True
        return policy_for(parsed_op)['own_failure_blocks']

    def parsed_can_continue_after_failure(parsed_op):
        """Return True for read-only ops, which still run after a failure."""
        return policy_for(parsed_op)['runs_after_failure']

    def result_failed(result):
        status = str((result or {}).get('status') or '').strip().upper()
        return status != 'APPLIED'

    # Refuse the whole bundle before anything runs. See validate_ops.
    preflight_errors, preflight_hints = validate_ops(parsed_ops)
    if preflight_errors:
        if run is not None:
            run.setdefault('errors', []).extend(preflight_errors)
            run['parse_hints'] = (run.get('parse_hints') or []) + preflight_hints
        return []
    for index, parsed_op in enumerate(parsed_ops, 1):
        op_name = parsed_op.get('op')
        target = parsed_op.get('target') or ''
        result = make_result(op_name, target)
        if not target:
            # Targetless ops (FORGE, MEMORY, GIT...) carry their subcommand
            # in ARGS. Keep it so the packet can say which one this was.
            result['args'] = str(
                (parsed_op.get('directives') or {}).get('ARGS') or ''
            ).strip()
        mod = get_op(op_name)

        emit_event(
            on_event,
            'operation_started',
            stamp=(run or {}).get('stamp') or '',
            index=index,
            total=total_ops,
            op=op_name or '?',
            target=target,
            mutating=parsed_is_mutating(parsed_op),
        )

        started_at = time.monotonic()

        if index <= carried_count:
            # This operation applied in the run being resumed. It keeps
            # its line in the packet, so the packet still shows one line
            # per operation of the bundle, but it is not executed again.
            original = carried_results[index - 1] or {}
            applied_in = original.get('carried_from') or carried_stamp
            result['status'] = 'APPLIED'
            result['message'] = 'Applied in run %s; not run again' % applied_in
            result['carried_from'] = applied_in
            if original.get('version_after'):
                result['version_after'] = original.get('version_after')
            _finish_result(
                run,
                results,
                None,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            ctx['last'] = result
            continue

        if (
            blocked_by
            and parsed_is_mutating(parsed_op)
            and not parsed_can_continue_after_failure(parsed_op)
        ):
            result['status'] = 'SKIPPED_AFTER_FAILURE'
            result['blocked_by'] = blocked_by
            result['message'] = 'Skipped mutating op after earlier failure: ' + stop_reason
            _finish_result(
                run,
                results,
                mod,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            ctx['last'] = result
            continue

        if mod is None:
            result['status'] = 'FAILED_PARSE'
            result['message'] = 'Unknown op: ' + str(op_name)
            _finish_result(
                run,
                results,
                mod,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            ctx['last'] = result
            continue

        validate = getattr(mod, 'validate', None)
        if callable(validate):
            try:
                errors = validate(parsed_op)
            except Exception as e:
                errors = [type(e).__name__ + ': ' + str(e)]
            if errors:
                result['status'] = 'FAILED_PARSE'
                result['message'] = '; '.join(errors)
                _finish_result(
                    run,
                    results,
                    mod,
                    result,
                    on_event=on_event,
                    index=index,
                    total=total_ops,
                    started_at=started_at,
                )
                if failure_blocks(parsed_op):
                    blocked_by = index
                    stop_reason = '%s on %s' % (op_name, target or '?')
                ctx['last'] = result
                continue

        instead = step(ctx, index, parsed_op) if step is not None else None
        if instead:
            result['status'], result['message'] = instead
            _finish_result(
                run,
                results,
                mod,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            if result_failed(result):
                blocked_by = index
                stop_reason = '%s on %s' % (op_name, target or '?')
            ctx['last'] = result
            continue

        stale_message = check_pin(ctx, parsed_op, pin_snapshot)
        if stale_message:
            result['status'] = 'SKIPPED_STALE_READ'
            result['message'] = stale_message
            _finish_result(
                run,
                results,
                mod,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            if failure_blocks(parsed_op):
                blocked_by = index
                stop_reason = '%s on %s' % (op_name, target or '?')
            ctx['last'] = result
            continue

        execute = getattr(mod, 'execute', None)
        if not callable(execute):
            result['status'] = 'FAILED_PARSE'
            result['message'] = 'Op has no execute(): ' + str(op_name)
            _finish_result(
                run,
                results,
                mod,
                result,
                on_event=on_event,
                index=index,
                total=total_ops,
                started_at=started_at,
            )
            if failure_blocks(parsed_op):
                blocked_by = index
                stop_reason = '%s on %s' % (op_name, target or '?')
            ctx['last'] = result
            continue

        try:
            execute(ctx, parsed_op, result)
        except Exception as e:
            result['status'] = 'FAILED_RUNTIME'
            result['message'] = type(e).__name__ + ': ' + str(e)

            # An operation raising is a Forge bug, not a user error, and
            # the packet is the only diagnostic that reaches the chat.
            # Dev mode carries a bounded traceback so the next turn can
            # see where it broke.
            if str((run or {}).get('mode') or '').strip().lower() == 'dev':
                lines = traceback.format_exc().splitlines()
                result.setdefault('data', {})['traceback'] = '\n'.join(
                    lines[-DEV_TRACEBACK_LINE_LIMIT:]
                )

        if result.get('status') == 'APPLIED':
            # An op may declare check_expectations(parsed_op, result) to
            # judge its own assertion directives, such as SEARCH EXPECT_HITS.
            check_expectations = getattr(mod, 'check_expectations', None)
            if callable(check_expectations):
                try:
                    check_expectations(parsed_op, result)
                except Exception as e:
                    result['status'] = 'FAILED_EXPECTATION'
                    result['message'] = 'Expectation check raised: %s: %s' % (
                        type(e).__name__,
                        e,
                    )

        if result.get('status') == 'APPLIED' and is_versioned_op(op_name):
            note_version_after(ctx, parsed_op, result)

        _finish_result(
            run,
            results,
            mod,
            result,
            on_event=on_event,
            index=index,
            total=total_ops,
            started_at=started_at,
        )

        if result_failed(result) and failure_blocks(parsed_op):
            blocked_by = index
            stop_reason = '%s on %s' % (op_name, target or '?')
            # Record when the bundle asked for this stop, so the packet
            # can tell a gate from a broken edit.
            gate = gate_name(parsed_op)
            if gate:
                result['gate'] = gate

        ctx['last'] = result

    return results
