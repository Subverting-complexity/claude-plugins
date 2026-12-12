# Example: a full spec

This is a full spec as `spec.md` in the work folder holds it after step 9. The product, the names, the issue and the links are invented. Use it for the shape and the level of detail, not for facts about any product. The sign-off of its 2 tables and its coverage list is in `state.md`, not in the spec.

````
# Email the support team about failed background jobs

## Overview

The support team gets 1 email each morning that lists the background jobs that failed in the last 24 hours. The team then sees a failure on the same day, before users report missing data. The work adds a daily job that collects the failed runs, and an email to the Support Team distribution list.

## Problem

A failed background job shows only on the job dashboard. Nobody opens the dashboard each day. In October 2026, a failed position import stayed unseen for 4 days, and the Daily Risk page showed old positions.

## Daily email

- The email goes at 07:00 London time, every day, also at weekends. This is a fixed time.
- It goes to each address on the **Support Team** distribution list. (see Examples: Who gets the email)
- It lists each recurring job that failed in the 24 hours before 07:00. (see Examples: Which runs are listed)
- A job that failed and then ran successfully in the same 24 hours is listed as **Recovered**.
- Each line shows the job name, the time of the last failed run and a link to that run on the job dashboard.
- When no recurring job failed, no email is sent.
- This replaces the request in #401 — Alert on failed imports (Open).

## What does not change

- The job dashboard and the retry settings of each job stay as they are.
- Jobs that a person starts by hand are not in the email.

---

## Technical

### Daily job

- Add a recurring job to [the job schedule](https://github.com/example-org/example-app/blob/main/src/Jobs/JobScheduler.cs). It runs at 07:00 London time.
- Read the failed runs from [the job history](https://github.com/example-org/example-app/blob/main/src/Jobs/JobHistoryQuery.cs). It returns each run with its state and end time now. Add a filter for recurring runs in a time window.

### Email

- Compose the email in its own alert sender type, as the upload failure alerts do.
- Get the recipients from the Support Team distribution list, with the existing configuration value as the fallback.

### Out of scope

- Notifications in Teams or in the mobile app.

### Examples

**Which runs are listed** (Daily email). A recurring job is listed when it failed in the 24 hours before 07:00. A job that failed and then succeeded is listed as Recovered. Every row is new.

| Runs of the job before 07:00 | Listed as |
| --- | --- |
| Recurring run failed at 02:00 | Failed |
| Recurring run failed at 02:00, then succeeded at 04:00 | Recovered |
| Recurring run succeeded at 02:00, then failed at 04:00 | Failed |
| Recurring run failed exactly 24 hours before | Failed |
| Recurring run failed 24 hours and 1 minute before | Not listed |
| Run started by hand failed at 03:00 | Not listed |

**Who gets the email** (Daily email). Each address on the list gets 1 email. A day with no failed job sends no email. Every row is new.

| Starting state | What happens | Expected effects |
| --- | --- | --- |
| 2 failed jobs, 2 addresses on the list | It is 07:00 in London | 1 email to each address, with 2 lines |
| No failed job, 2 addresses on the list | It is 07:00 in London | No email |
| 1 failed job, the list is empty | It is 07:00 in London | 1 email to the fallback address from configuration |

### Coverage

| Rule or criterion | How it is tested |
| --- | --- |
| The email goes at 07:00 London time, every day | 1 test, no table: 1 obvious result |
| It goes to each address on the Support Team list | Table "Who gets the email", rows 1 and 3 |
| It lists each recurring job that failed in the 24 hours | Table "Which runs are listed", rows 1 and 3-6 |
| A failed and then successful job is Recovered | Table "Which runs are listed", row 2 |
| Each line shows the name, the time and a link | 1 test, no table: 1 obvious result |
| No email when no job failed | Table "Who gets the email", row 2 |
| The email arrives in a real mailbox | Not tested locally: it needs the real mail service. Manual test steps for a person |

## Acceptance criteria

* **Added** a daily email that lists the failed background jobs, so that the support team sees failures on the same day. Test the following:
   * In the test environment, make a recurring job fail. At 07:00 London time, confirm that each address on the Support Team list gets 1 email that lists the job.
   * Open the link in the email, and confirm that it opens that run on the job dashboard.
   * Make a job fail, then run it again successfully before 07:00. Confirm that the next email lists it as Recovered.
   * On a day with no failed recurring job, confirm that no email arrives.
````
