# local_api.py mutmut survivors

10 survivors in `local_api.py` from the 704-survivor run after `4aac402`, grouped by behavior.

## Real behaviors

| Behavior | Why it is real | Test |
|---|---|---|
| A host written as `http://ip/` is posted to `http://ip/messages` | `_url` `rstrip("/")` mutated so a trailing slash is kept, producing `//messages` | `test_local_ir_accepts_any_2xx_and_normalizes_host_slash` |
| Any HTTP 2xx from `POST /messages` is a successful local send | `status // 100 != 2` mutated to `/` treats 201 as failure | same test (`local_post_status=201`) |

## Skipped: equivalent

| Group | Count | Reason |
|---|---|---|
| `text[:200]` vs `text[:201]` in `NatureRemoLocalError` | 1 | Error message truncation length is not a user-visible oracle; the 500 fallback test only requires that "500" appears |

## Skipped: out of contract

| Group | Count | Reason |
|---|---|---|
| Timeout omitted, `timeout=None`, or `ClientTimeout(total=None)` on `__init__`, `send_signal`, and `get_last_signal` | 6 | Timeout policy; FakeSession is not time-bound |

Do not add tests only to raise the mutation score.
