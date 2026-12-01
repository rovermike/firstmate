# fm-mail-check budget: live validation against a real TLS IMAP mailbox

Setup: a disposable FM_HOME per scenario, armed with 'fm-mail-check.sh arm', dispatched exactly
the way bin/fm-watch.sh dispatches a standing check ('timeout $FM_CHECK_TIMEOUT bash state/mail.check.sh',
stderr discarded, .env NOT loaded into the environment). The mail plane (bin/fm-mail.sh + bin/fm-mail.py)
polls a lab IMAP4 server over real TLS whose SELECT response is delayed to imitate the slow Gmail in the report.

--------------------------------------------------------------------
=== Scenario A (regression repro): BASE commit df53ac9f ===
home .env sets FM_MAIL_CHECK_BUDGET=25; lab Gmail answers SELECT after 18s
.env:          FM_MAIL_CHECK_BUDGET=25
armed shim:    exec /var/folders/cb/8rpk_9b972q8fy4jm3vy_vgw0000gn/T/fm-maillab.S8LYUH/basewt/bin/fm-mail-check.sh check
watcher wake:  mail: poll did not finish within the 15s budget
elapsed:       15s
durable mail wake rows queued: 0

--------------------------------------------------------------------
=== Scenario B: FIX 35e02231 - the same slow mailbox and the same .env ===
.env:          FM_MAIL_CHECK_BUDGET=25
armed shim:    exec /Users/mikephilip/.no-mistakes/worktrees/2aef680c1b2d/01M8QBS8DX812FK8CMZEZJNPHE/bin/fm-mail-check.sh check
watcher wake:  mail: new mail: woke for 42
elapsed:       18s
durable wake queue:
  1796081266	1	check	mail:77002/42	check: mail 42 - mail from gmail-sender@example.invalid - Overnight digest
mail journal (.mail-woken): 77002/42/retry 

--------------------------------------------------------------------
=== Scenario C: an operator's environment value overrides the .env ===
.env says 25, watcher environment says 5
watcher wake:  mail: poll did not finish within the 5s budget   elapsed=5s

=== Scenario D: a zero-padded .env budget (025) is the number it names ===
.env: FM_MAIL_CHECK_BUDGET=025  (default 15 would cut this 18s poll off)
watcher wake:  mail: new mail: woke for 42   elapsed=19s
queued:        1796081303	1	check	mail:77002/42	check: mail 42 - mail from gmail-sender@example.invalid - Overnight digest

=== Scenario E: the .env budget is still cut to fit FM_CHECK_TIMEOUT ===
.env says 25, watcher per-check bound FM_CHECK_TIMEOUT=10
watcher wake:  mail: poll did not finish within the 7s budget   elapsed=7s

--------------------------------------------------------------------
=== Scenario F: an annotated .env budget must not silence the mail plane ===
operator leaves:  FM_MAIL_CHECK_BUDGET=25 # slow Gmail   (new mail uid 7 waiting)

-- BASE commit df53ac9f --
watcher wake:  mail: new mail: woke for 7
exit status:   0
queued mail:   1 rows
stderr the watcher discards: 

-- FIX 35e02231 --
watcher wake:  mail: new mail: woke for 7; FM_MAIL_CHECK_BUDGET=25 # slow Gmail is not a whole number from 5 to 25; polling on the 15s budget
exit status:   0
lines printed: 1
durable queue: 1796081329	1	check	mail:77001/7	check: mail 7 - mail from alice@example.invalid - Quarterly numbers

=== Scenario G: arm and disarm stay usable on a home with a rejected budget ===
-- BASE --
armed: state/mail.check.sh
base arm rc=0
disarmed: state/mail.check.sh
base disarm rc=0
shim still present after base disarm: no
-- FIX --
armed: state/mail.check.sh
fix arm rc=0
disarmed: state/mail.check.sh
fix disarm rc=0
shim present after fix disarm: no

--------------------------------------------------------------------
=== Scenario F2: an out-of-range budget (30) in the watcher environment, new mail uid 7 waiting ===
-- BASE commit df53ac9f: the check refuses before the poll --
watcher wake:  <nothing: the watcher never wakes, the mail stays invisible>
exit status:   2
durable mail wake rows: 0
discarded stderr: fm-mail-check: FM_MAIL_CHECK_BUDGET must be a whole number from 5 to 25
base arm with the same value:    fm-mail-check: FM_MAIL_CHECK_BUDGET must be a whole number from 5 to 25
rc=2
base disarm with the same value: fm-mail-check: FM_MAIL_CHECK_BUDGET must be a whole number from 5 to 25
rc=2

-- FIX 35e02231: the poll runs on the default and the value is named in the wake --
watcher wake:  mail: new mail: woke for 7; FM_MAIL_CHECK_BUDGET=30 is not a whole number from 5 to 25; polling on the 15s budget
exit status:   0
durable queue: 1796081347	1	check	mail:77001/7	check: mail 7 - mail from alice@example.invalid - Quarterly numbers
fix arm with the same value:    armed: state/mail.check.sh
rc=0
fix disarm with the same value: disarmed: state/mail.check.sh
rc=0

--------------------------------------------------------------------
=== Scenario H: a long annotated budget must not cost the poll its own finding ===
the mailbox endpoint refuses connections (FM_IMAP_PORT=1) and the .env comment is 200 chars
watcher wake (full line, 240 bytes):
  mail: fm-mail poll error: [Errno 61] Connection refused; FM_MAIL_CHECK_BUDGET=25 # xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx [truncated]
lines printed: 1
poll's own finding first?  yes
capped marker present?    yes

=== Scenario I: an absurd digit string cannot become the poll budget ===
watcher wake:  mail: new mail: woke for 7; FM_MAIL_CHECK_BUDGET=999999999999999999999 is not a whole number from 5 to 25; polling on the 15s budget
exit status=0  elapsed=0s (a poll that adopted that value would hang to the watcher's own cut)
durable queue: 1796081365	1	check	mail:77001/7	check: mail 7 - mail from alice@example.invalid - Quarterly numbers

--------------------------------------------------------------------
=== Scenario J: with the .env budget honored, a quiet mailbox still stays silent ===
cycle 1 (uid 7 new):   mail: new mail: woke for 7
cycle 2 (nothing new): <silent, as the reporting contract requires>
cycle 3 (nothing new): <silent>
queue rows still awaiting the agent: 1

=== Scenario K: a home whose .env does not set the budget keeps the documented 15s default ===
.env budget lines: 0
watcher wake:  mail: poll did not finish within the 15s budget   elapsed=15s

--------------------------------------------------------------------
=== Scenario M (boundary): a mailbox slower than any budget still wakes the agent, never goes quiet ===
.env budget 25; lab mailbox stalls 30s on SELECT (longer than any budget the range allows)
watcher wake:  mail: poll did not finish within the 25s budget
exit status=0  elapsed=25s

--------------------------------------------------------------------
=== Scenario L: a change to the shared .env parser now selects the mail-check suite ===
working-tree change: bin/fm-env-lib.sh 
--- FIX 35e02231 selection ---
  tests/fm-check-unregister.test.sh
  tests/fm-park.test.sh
  tests/fm-pipeline-spend.test.sh
  tests/fm-pr-check-security.test.sh
  tests/fm-pr-follow.test.sh
  tests/fm-pr-health.test.sh
  tests/fm-pr-merge.test.sh
  tests/fm-pr-reviewers.test.sh
  tests/fm-pr-state.test.sh
  tests/fm-review-diff.test.sh
  tests/fm-teardown.test.sh
  tests/fm-x-mode.test.sh
  tests/fm-dispatch-resolve.test.sh
  tests/fm-mail-check.test.sh

