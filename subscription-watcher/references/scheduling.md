# Renewal reminders

One recurring job checks the whole list. Set it up once, after the list is saved, and reuse it.

## The job prompt

Whatever the scheduler, the scheduled prompt is the same, with the dashboard link filled in:

```
Run my subscription check: use the subscription-watcher skill on my Subscriptions
dashboard (<dashboard URL>). Roll renewal dates forward and save them, then tell me
about anything renewing in the next few days, free trials ending within a week, and
anything charged since the last check. This is an unattended run: do not cancel
or change any subscription; only remind me.
```

The "unattended" line matters: nobody is there to say yes, so the run only reminds.

## Pick a scheduler

Use the first one this session has. Look for the tools with ToolSearch before deciding one is missing.

| Environment | Tool | Notes |
|---|---|---|
| Claude Code on the web / cloud sessions | `create_trigger` (claude-code-remote) | A cron routine. Each run is a fresh session, so the prompt must carry the dashboard URL. |
| Claude Code CLI or desktop with scheduled tasks | `CronCreate`, or the app's scheduled tasks | Runs while the app or machine is on. |
| Claude.ai / Cowork with scheduled tasks | the scheduled-task tool or the Schedule button | Same prompt. |
| None of these | Tell the user | Suggest saying "check my subscriptions" each week, or a calendar reminder on the 1st of the month. |

## Frequency

Daily at a morning time is right for renewals: `13 9 * * *` (9:13 AM in the user's time zone; pick a minute other than :00 so runs don't all start at once). Weekly (`13 9 * * 1`) is fine if the user only wants a Monday summary; then use `--days 10` so nothing between Mondays is missed. Tell the user the schedule in their own time zone ("daily at 9:13 AM"). If the time zone is unknown and the scheduler needs one, use UTC and say so.

Before creating a job, list existing ones (`list_triggers`, `CronList`) and reuse any that already runs the subscription check. When everything is cancelled, offer to delete the job.
